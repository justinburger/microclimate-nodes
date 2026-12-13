#!/usr/bin/env python3
"""Microclimate field nodes: receive, store and report (added 2026-11-26).

  serve              HTTP ingest for the LoRa gateway(s), 0.0.0.0:8720
  status             one line per node: last reading, rain today, battery, signal
  nodes              list nodes with names and calibration
  name ID NAME       name a node; --zone, --lat, --lon
  cal ID             set calibration: --ml-per-tip, --lux-factor, --temp-offset, --rh-offset, --m-per-turn
  init               create the secrets file if it is missing
  firmware-secrets   print the C header the firmware needs (run from the Mac, saved to a file)
  simulate           post fake packets from test nodes (ids 0xFF00-0xFFFF) to a running server;
                     --th makes them temperature and humidity nodes (no rain gauge, no light),
                     --soil makes them soil nodes, --wind makes them wind nodes
  purge-test         delete everything that came from test nodes
  gateways           list the gateways: last check-in, WiFi signal, WiFi drops, failed posts
  gateway GW         --push-url URL: also report this gateway's health to a monitor (an Uptime Kuma push URL)
  survey             band survey by a gateway: `survey request [--minutes 3] [--wait]` asks for one,
                     `survey` or `survey show [--id N]` prints the latest, `survey list` lists them
  selftest           codec checks

Storage: ~/.hermes/data/microclimate.db. Secrets: ~/.hermes/secrets/microclimate.json.
Nodes send raw values. Calibration is applied on read (view v_readings), so changing a node's
calibration re-scales its whole history. Rain uses the node's running tip count, so a lost
packet never loses rain. A node built without a rain gauge says so in every packet: its rain is
stored as unknown (NULL), never as zero.

A soil node (two Watermark 200SS sensors and a soil thermistor) uses the same packet. Its three
readings are stored as soil water tension in kPa (the same number as centibar) and soil
temperature; its air columns stay empty.

A wind node (a cup rotor and a reed switch) uses the same packet too. It sends a running count of
the rotor's turns and the most turns in any 3 seconds since its last packet. They are stored as
turns and become speeds on read: metres of wind per turn is a calibration figure of the node.

The packet layout is defined in firmware/common/fieldnode_packet.h. Change both together.

Gateway health. Every status post carries the gateway's WiFi signal, how often it has lost WiFi and
how many posts failed since it powered up. With a push URL set (`gateway gw1 --push-url ...`) each
post is passed on to that monitor: up or down, a line of text, and the signal as the number the
monitor charts (78 means -78 dBm). It is reported DOWN when the signal has been weak for three posts
running, and up again after three good ones; the monitor's own timeout covers a gateway that stops
checking in.

Band survey. A gateway has one radio, so it can look at the rest of the 902 to 928 MHz band only
by not listening for nodes meanwhile. `survey request` leaves a note in the database; the gateway
is told in the answer to its next status post (within a minute), surveys, and posts the result to
/survey. NODES ARE NOT HEARD WHILE A SURVEY RUNS, so with nodes in the field keep it short.

Reading it from elsewhere. GET /api/sensors?hours=24 answers with every node's newest reading, its
readings over those hours averaged into even steps, the gateways, and, where the farm's weather
station database is on the same machine, the stations' temperature and humidity over the same hours
for comparison. It needs no token and changes nothing: it is meant for a dashboard on the same network.

Naming a node from that dashboard. POST /api/nodes/<id> with {"name": ..., "zone": ...} does what `name ID
NAME --zone` does, for a node that has already reported. It is taken only from the addresses listed in
MICROCLIMATE_ADMIN_HOSTS (this machine alone unless set), so only the dashboard's server can rename a node.
"""
from __future__ import annotations

import argparse
import hmac
import json
import math
import os
import random
import secrets
import sqlite3
import statistics
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
DB_PATH = os.environ.get("MICROCLIMATE_DB", f"{HOME}/.hermes/data/microclimate.db")
SECRETS_PATH = os.environ.get("MICROCLIMATE_SECRETS", f"{HOME}/.hermes/secrets/microclimate.json")
PORT = int(os.environ.get("MICROCLIMATE_PORT", "8720"))
WEATHER_DB = os.environ.get("MICROCLIMATE_WEATHER_DB", f"{HOME}/.hermes/data/weather_station.db")   # optional, for /api/sensors
ADMIN_HOSTS = tuple(h.strip() for h in os.environ.get("MICROCLIMATE_ADMIN_HOSTS", "127.0.0.1").split(",") if h.strip())
NAME_MAX, ZONE_MAX = 40, 24          # longest node name and zone POST /api/nodes/<id> will store
API_MAX_HOURS = 24 * 31              # the longest stretch /api/sensors will answer for
API_POINTS = 360                     # and about how many steps it cuts that stretch into

VERSION = 0xA1
PACKET_LEN = 22
BODY_LEN = 18
TEST_LO = 0xFF00                      # node ids from here up are test nodes
F_SHT_OK, F_ALS_OK, F_HEATER, F_RAIN, F_BOOT, F_HALL_HI, F_NO_RAIN, F_SOIL = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80
F_WIND = F_SOIL                       # wind nodes share the last flag bit: byte 15 of the packet tells them from soil nodes
SOIL_FORMAT, WIND_FORMAT = 1, 2       # byte 15 (als_cfg) of a soil node's and of a wind node's packet
WIND_GUST_S = 3                       # the node's gust window, seconds
WIND_M_PER_TURN = 0.94                # first estimate for the printed rotor (cup centres at 50 mm, factor 3); calibrate each node
WIND_MAX_SPAN_S = 1800                # a gap longer than this between packets: the turn count may have wrapped, so no wind figure
MPH = 2.236936                        # miles an hour in one metre a second
ALS_GAIN = (0.125, 0.25, 1.0, 2.0)
ALS_IT_MS = (25, 50, 100, 200, 400, 800)
MASK64 = (1 << 64) - 1
SURVEY_ASK_S = 3600                   # a survey request not picked up within this long is dropped
WIFI_WEAK_DBM, WIFI_OK_DBM, WIFI_RUN = -85, -80, 3   # a gateway's WiFi is called weak after 3 posts at -85 dBm or worse, fine again after 3 at -80 or better


# ------------------------------------------------------------------ codec ----
def _rotl(x, b):
    return ((x << b) | (x >> (64 - b))) & MASK64


def siphash24(key: bytes, data: bytes) -> int:
    """SipHash-2-4 with a 16-byte key, 64-bit result."""
    k0, k1 = int.from_bytes(key[:8], "little"), int.from_bytes(key[8:16], "little")
    v0, v1 = 0x736F6D6570736575 ^ k0, 0x646F72616E646F6D ^ k1
    v2, v3 = 0x6C7967656E657261 ^ k0, 0x7465646279746573 ^ k1

    def rnd(v0, v1, v2, v3):
        v0 = (v0 + v1) & MASK64; v1 = _rotl(v1, 13) ^ v0; v0 = _rotl(v0, 32)
        v2 = (v2 + v3) & MASK64; v3 = _rotl(v3, 16) ^ v2
        v0 = (v0 + v3) & MASK64; v3 = _rotl(v3, 21) ^ v0
        v2 = (v2 + v1) & MASK64; v1 = _rotl(v1, 17) ^ v2; v2 = _rotl(v2, 32)
        return v0, v1, v2, v3

    n = len(data)
    full = n - (n % 8)
    for i in range(0, full, 8):
        m = int.from_bytes(data[i:i + 8], "little")
        v3 ^= m
        v0, v1, v2, v3 = rnd(*rnd(v0, v1, v2, v3))
        v0 ^= m
    b = ((n & 0xFF) << 56) | int.from_bytes(data[full:], "little")
    v3 ^= b
    v0, v1, v2, v3 = rnd(*rnd(v0, v1, v2, v3))
    v0 ^= b
    v2 ^= 0xFF
    for _ in range(4):
        v0, v1, v2, v3 = rnd(v0, v1, v2, v3)
    return v0 ^ v1 ^ v2 ^ v3


def packet_check(key: bytes, body: bytes) -> bytes:
    return (siphash24(key, body) & 0xFFFFFFFF).to_bytes(4, "little")


def pack(r: dict, key: bytes) -> bytes:
    """Build a packet the way the node does (used by simulate and the tests)."""
    body = bytes([VERSION]) + r["node"].to_bytes(2, "little") + (r["seq"] & 0xFFFF).to_bytes(2, "little")
    body += bytes([r["session"] & 0xFF, r["flags"] & 0xFF]) + r["batt_mv"].to_bytes(2, "little")
    body += r["t_raw"].to_bytes(2, "little") + r["rh_raw"].to_bytes(2, "little") + r["als_raw"].to_bytes(2, "little")
    body += bytes([r["als_cfg"] & 0xFF]) + (r["tips"] & 0xFFFF).to_bytes(2, "little")
    return body + packet_check(key, body)


def unpack(pkt: bytes, key: bytes) -> dict:
    """Decode and verify a packet. Raises ValueError with a short reason."""
    if len(pkt) != PACKET_LEN:
        raise ValueError("length")
    if pkt[0] != VERSION:
        raise ValueError("version")
    if not hmac.compare_digest(packet_check(key, pkt[:BODY_LEN]), pkt[BODY_LEN:]):
        raise ValueError("check")
    u16 = lambda i: int.from_bytes(pkt[i:i + 2], "little")
    return {"node": u16(1), "seq": u16(3), "session": pkt[5], "flags": pkt[6], "batt_mv": u16(7),
            "t_raw": u16(9), "rh_raw": u16(11), "als_raw": u16(13), "als_cfg": pkt[15], "tips": u16(16)}


def sht_temp_c(ticks):
    return -45.0 + 175.0 * ticks / 65535.0


def sht_rh(ticks):
    return min(100.0, max(0.0, -6.0 + 125.0 * ticks / 65535.0))


def als_lux(raw, cfg):
    """VEML7700 counts to lux at the sensor (behind the printed window), per Vishay's app note."""
    gain = ALS_GAIN[cfg & 0x03]
    it = ALS_IT_MS[min((cfg >> 2) & 0x07, len(ALS_IT_MS) - 1)]
    lux = raw * 0.0042 * (800.0 / it) * (2.0 / gain)
    if gain < 1.0:      # the low gains are non-linear at high light
        lux = 6.0135e-13 * lux ** 4 - 9.3924e-9 * lux ** 3 + 8.1488e-5 * lux ** 2 + 1.0023 * lux
    return lux


def dew_point_c(t, rh):
    if rh is None or t is None or rh <= 0:
        return None
    g = math.log(rh / 100.0) + 17.62 * t / (243.12 + t)
    return 243.12 * g / (17.62 - g)


# ---- soil node ---------------------------------------------------------------
SOIL_RREF = 10000.0     # the resistor in series with each soil sensor on the node's board
SOIL_PIN_OHM = 40.0     # what the two pins that drive a sensor add (nRF52840 strong outputs, data sheet typical)
NTC_R25, NTC_B = 10000.0, 3950.0
WM_OPEN, WM_SHORT = 35000.0, 300.0      # Irrometer: at or above 35 kohm nothing is connected, under 300 ohm the leads are shorted
WM_DEFAULT_C = 24.0     # soil temperature Irrometer assumes when none is measured
WM_CF = 1.1             # Irrometer's factor "to match IRROMETER devices"


def soil_ohms(share):
    """Resistance of a soil sensor from its share (0..65535) of the voltage across it and the series resistor."""
    if share is None or share >= 65535:
        return None
    return SOIL_RREF * share / (65535.0 - share)


def ntc_temp_c(share):
    """Soil thermistor (10 kohm at 25 C, B 3950) to degrees C. None if it is shorted or not connected."""
    r = soil_ohms(share)
    if r is None or r < 100.0 or r > 990000.0:
        return None
    return 1.0 / (1.0 / 298.15 + math.log(r / NTC_R25) / NTC_B) - 273.15


def watermark_ohms(share):
    """Watermark resistance, less what the driving pins add. None if nothing is connected or the leads are shorted."""
    r = soil_ohms(share)
    if r is None:
        return None
    r = r * (1.0 + SOIL_PIN_OHM / SOIL_RREF) - SOIL_PIN_OHM
    return r if WM_SHORT <= r < WM_OPEN else None


def watermark_kpa(ohms, temp_c=None):
    """Soil water tension in kPa (centibar) from a Watermark 200SS's resistance and the soil temperature.

    This is the conversion in Irrometer's own example (WM_Read_Uno.ino, myCBvalue), which uses the
    Shock 1998 equation between 1 and 8 kohm. 0 = saturated; about 200 and up = very dry.
    """
    if ohms is None:
        return None
    t = WM_DEFAULT_C if temp_c is None else temp_c
    k = ohms / 1000.0
    td = 1.0 + 0.018 * (t - 24.0)
    if ohms > 8000.0:
        v = (-2.246 - 5.239 * k * td - 0.06756 * k * k * td * td) * WM_CF
    elif ohms > 1000.0:
        v = (-3.213 * k - 4.093) / (1.0 - 0.009733 * k - 0.01205 * t) * WM_CF
    elif ohms > 550.0:
        v = (k * 23.156 - 12.736) * td
    else:
        v = 0.0
    return abs(v)


def c_to_f(c):
    return None if c is None else c * 9.0 / 5.0 + 32.0


# --------------------------------------------------------------- storage ----
SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
  node INTEGER PRIMARY KEY,
  name TEXT, zone TEXT, lat REAL, lon REAL, note TEXT,
  ml_per_tip REAL NOT NULL DEFAULT 2.95,
  funnel_cm2 REAL NOT NULL DEFAULT 100.0,
  lux_factor REAL NOT NULL DEFAULT 10.0,
  temp_offset_c REAL NOT NULL DEFAULT 0.0,
  rh_offset REAL NOT NULL DEFAULT 0.0,
  first_seen INTEGER, last_seen INTEGER,
  session INTEGER, prev_session INTEGER, sess_no INTEGER NOT NULL DEFAULT 0,
  last_useq INTEGER, last_tips INTEGER, rain_tips_total INTEGER NOT NULL DEFAULT 0,
  wind_m_per_turn REAL NOT NULL DEFAULT 0.94
);
CREATE TABLE IF NOT EXISTS readings (
  id INTEGER PRIMARY KEY,
  ts INTEGER NOT NULL, node INTEGER NOT NULL, sess_no INTEGER NOT NULL, useq INTEGER NOT NULL,
  flags INTEGER, batt_mv INTEGER, t_raw INTEGER, rh_raw INTEGER, als_raw INTEGER, als_cfg INTEGER, tips INTEGER,
  rain_tips INTEGER, temp_c REAL, rh REAL, lux_sensor REAL,
  rssi REAL, snr REAL, gw TEXT,
  soil_temp_c REAL, soil1_kpa REAL, soil2_kpa REAL,
  wind_turns INTEGER, wind_span_s INTEGER, gust_turns INTEGER,
  UNIQUE (node, sess_no, useq)
);
CREATE INDEX IF NOT EXISTS readings_node_ts ON readings (node, ts);
CREATE INDEX IF NOT EXISTS readings_ts ON readings (ts);
CREATE TABLE IF NOT EXISTS gateways (
  gw TEXT PRIMARY KEY, first_seen INTEGER, last_seen INTEGER, ip TEXT,
  uptime_s INTEGER, wifi_rssi INTEGER, rx_total INTEGER, posts INTEGER NOT NULL DEFAULT 0,
  wifi_drops INTEGER, post_fails INTEGER, queued INTEGER,
  wifi_weak INTEGER NOT NULL DEFAULT 0, wifi_run INTEGER NOT NULL DEFAULT 0, push_url TEXT
);
CREATE TABLE IF NOT EXISTS rejects (id INTEGER PRIMARY KEY, ts INTEGER, gw TEXT, reason TEXT, hex TEXT);
CREATE TABLE IF NOT EXISTS surveys (
  id INTEGER PRIMARY KEY, gw TEXT NOT NULL, requested INTEGER, minutes REAL,
  sent INTEGER, received INTEGER, result TEXT
);
"""

SOIL_COLUMNS = ("soil_temp_c", "soil1_kpa", "soil2_kpa")     # added 2026-12-05 for the soil node
WIND_COLUMNS = ("wind_turns", "wind_span_s", "gust_turns")   # added 2026-12-05 for the wind node (with nodes.wind_m_per_turn)
VIEW = """
CREATE VIEW v_readings AS
  SELECT r.id, r.ts, r.node, n.name, n.zone, r.sess_no, r.useq, r.flags,
         r.batt_mv / 1000.0 AS batt_v,
         CASE WHEN r.flags & 1 THEN r.temp_c + n.temp_offset_c END AS temp_c,
         CASE WHEN r.flags & 1 THEN MIN(100.0, MAX(0.0, r.rh + n.rh_offset)) END AS rh,
         CASE WHEN r.flags & 2 THEN r.lux_sensor * n.lux_factor END AS lux,
         r.rain_tips, r.rain_tips * n.ml_per_tip * 10.0 / n.funnel_cm2 AS rain_mm,
         r.rssi, r.snr, r.gw,
         r.soil_temp_c + n.temp_offset_c AS soil_temp_c, r.soil1_kpa, r.soil2_kpa,
         CASE WHEN r.wind_span_s > 0 THEN r.wind_turns * n.wind_m_per_turn / r.wind_span_s END AS wind_ms,
         r.gust_turns * n.wind_m_per_turn / 3.0 AS gust_ms
  FROM readings r JOIN nodes n ON n.node = r.node
"""


def open_db(path=None):
    path = path or DB_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    db = sqlite3.connect(path, timeout=10, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=8000")
    db.executescript(SCHEMA)
    upgrade_db(db)
    return db


def upgrade_db(db):
    """Bring a database made by an earlier version up to date: add the soil, wind and gateway health columns and renew the view."""
    have = {r[1] for r in db.execute("PRAGMA table_info(readings)")}
    for col in SOIL_COLUMNS:
        if col not in have:
            db.execute(f"ALTER TABLE readings ADD COLUMN {col} REAL")
    for col in WIND_COLUMNS:
        if col not in have:
            db.execute(f"ALTER TABLE readings ADD COLUMN {col} INTEGER")
    if "wind_m_per_turn" not in {r[1] for r in db.execute("PRAGMA table_info(nodes)")}:
        db.execute(f"ALTER TABLE nodes ADD COLUMN wind_m_per_turn REAL NOT NULL DEFAULT {WIND_M_PER_TURN}")
    have = {r[1] for r in db.execute("PRAGMA table_info(gateways)")}             # gateway health, added 2026-12-09
    for col, kind in (("wifi_drops", "INTEGER"), ("post_fails", "INTEGER"), ("queued", "INTEGER"),
                      ("wifi_weak", "INTEGER NOT NULL DEFAULT 0"), ("wifi_run", "INTEGER NOT NULL DEFAULT 0"), ("push_url", "TEXT")):
        if col not in have:
            db.execute(f"ALTER TABLE gateways ADD COLUMN {col} {kind}")
    row = db.execute("SELECT sql FROM sqlite_master WHERE type='view' AND name='v_readings'").fetchone()
    if row is None or "soil1_kpa" not in row[0] or "gust_ms" not in row[0]:
        db.executescript("BEGIN; DROP VIEW IF EXISTS v_readings; " + VIEW.strip() + "; COMMIT;")
    db.commit()


def ingest_packet(db, pkt: bytes, key: bytes, ts: int, gw: str = "", rssi=None, snr=None) -> str:
    """Store one packet. Returns stored / dup / late / reject:<reason>. Caller commits."""
    try:
        r = unpack(pkt, key)
    except ValueError as e:
        db.execute("INSERT INTO rejects (ts, gw, reason, hex) VALUES (?,?,?,?)", (ts, gw, str(e), pkt.hex()[:64]))
        db.execute("DELETE FROM rejects WHERE id <= (SELECT MAX(id) FROM rejects) - 500")
        return f"reject:{e}"
    node, s, q, t = r["node"], r["session"], r["seq"], r["tips"]
    n = db.execute("SELECT * FROM nodes WHERE node=?", (node,)).fetchone()
    if n is None:
        db.execute("INSERT INTO nodes (node, first_seen) VALUES (?,?)", (node, ts))
        n = db.execute("SELECT * FROM nodes WHERE node=?", (node,)).fetchone()
    sess_no, advance, delta = n["sess_no"], True, None
    if n["session"] is None:                       # first packet ever from this node: baseline only
        sess_no, useq, delta = 1, q, 0
    elif s == n["session"]:
        dq = (q - (n["last_useq"] & 0xFFFF)) & 0xFFFF
        if dq == 0:
            return "dup"
        if dq < 0x8000:                            # newer than the last one we stored
            useq = n["last_useq"] + dq
            dt = (t - n["last_tips"]) & 0xFFFF
            delta = dt if dt < 0x8000 else 0       # a tip counter never goes backwards
        elif (r["flags"] & F_BOOT) and q < 16 and n["last_useq"] >= 16:
            # a restart that happened to draw the same session byte (1 in 256): boot packets with the
            # sequence back near zero, long after this session's own boot packets
            sess_no, useq, delta = n["sess_no"] + 1, q, t
        else:                                      # an older packet arriving late (second gateway, retry)
            useq, advance = n["last_useq"] - (0x10000 - dq), False
            if useq < 0:
                return "dup"
    elif s == n["prev_session"]:                   # late packet from before the last power-up
        sess_no, useq, advance = n["sess_no"] - 1, q, False
    else:                                          # the node restarted: its tip count began again at zero
        sess_no, useq, delta = n["sess_no"] + 1, q, t
    wind = bool(r["flags"] & F_WIND) and r["als_cfg"] == WIND_FORMAT
    soil = bool(r["flags"] & F_SOIL) and not wind
    turns = span = gust = None
    if wind:                                       # the count field carries turns of the rotor, not tips of a bucket
        gust = r["als_raw"]
        # the wind since the last packet is known only when this packet follows another from the same power-up
        follows = advance and delta is not None and sess_no == n["sess_no"] and n["session"] is not None and n["last_seen"] is not None
        if follows and 0 < ts - n["last_seen"] <= WIND_MAX_SPAN_S:
            turns, span = delta, ts - n["last_seen"]
    if soil or wind or r["flags"] & F_NO_RAIN:    # no rain gauge on this node: its rain is unknown, not zero
        delta = None
    ok_sht, ok_als = r["flags"] & F_SHT_OK, r["flags"] & F_ALS_OK
    soil_t = k1 = k2 = None
    if wind:                                       # no air sensors on a wind node
        ok_sht = ok_als = 0
    if soil:                                       # the sensor fields carry soil readings, not air ones
        ok_sht = ok_als = 0
        soil_t = ntc_temp_c(r["t_raw"])
        k1 = watermark_kpa(watermark_ohms(r["rh_raw"]), soil_t)
        k2 = watermark_kpa(watermark_ohms(r["als_raw"]), soil_t)
    cur = db.execute(
        "INSERT OR IGNORE INTO readings (ts,node,sess_no,useq,flags,batt_mv,t_raw,rh_raw,als_raw,als_cfg,tips,"
        "rain_tips,temp_c,rh,lux_sensor,rssi,snr,gw,soil_temp_c,soil1_kpa,soil2_kpa,wind_turns,wind_span_s,gust_turns) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (ts, node, sess_no, useq, r["flags"], r["batt_mv"], r["t_raw"], r["rh_raw"], r["als_raw"], r["als_cfg"], t,
         delta, sht_temp_c(r["t_raw"]) if ok_sht else None, sht_rh(r["rh_raw"]) if ok_sht else None,
         als_lux(r["als_raw"], r["als_cfg"]) if ok_als else None, rssi, snr, gw, soil_t, k1, k2, turns, span, gust))
    if cur.rowcount == 0:
        return "dup"
    if not advance:
        return "late"
    if sess_no != n["sess_no"] and n["session"] is not None:
        db.execute("UPDATE nodes SET prev_session=session WHERE node=?", (node,))
    db.execute("UPDATE nodes SET session=?, sess_no=?, last_useq=?, last_tips=?, last_seen=?, "
               "rain_tips_total=rain_tips_total+? WHERE node=?", (s, sess_no, useq, t, ts, delta or 0, node))
    return "stored"


# ---------------------------------------------------------------- secrets ----
def load_secrets(path=None):
    with open(path or SECRETS_PATH) as f:
        d = json.load(f)
    key = bytes.fromhex(d["network_key"])
    if len(key) != 16 or len(d["gateway_token"]) < 20:
        raise ValueError("bad secrets file")
    return key, d["gateway_token"]


def init_secrets(path=None):
    path = path or SECRETS_PATH
    if os.path.exists(path):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"network_key": secrets.token_hex(16), "gateway_token": secrets.token_urlsafe(32)}, f)
    return True


# ---------------------------------------------------------- gateway health ----
def wifi_step(weak: bool, run: int, rssi):
    """One status post's worth of judging a gateway's WiFi: (weak?, posts so far that argue for changing that).

    The signal has to sit on the other side of the line for WIFI_RUN posts running before the word
    changes, and the two lines are 5 dB apart, so a signal hovering at one of them does not flap.
    """
    if not isinstance(rssi, (int, float)):
        return weak, 0
    against = rssi >= WIFI_OK_DBM if weak else rssi <= WIFI_WEAK_DBM
    run = run + 1 if against else 0
    return (not weak, 0) if run >= WIFI_RUN else (weak, run)


def gateway_line(body: dict, weak: bool) -> str:
    rssi, up = body.get("wifi"), body.get("up")
    text = f"WiFi {rssi} dBm" if isinstance(rssi, (int, float)) else "WiFi signal not reported"
    if weak:
        text += f" (weak: {WIFI_WEAK_DBM} or worse)"
    if isinstance(up, (int, float)):
        text += f", up {fmt_age(up)}"
    if body.get("drops") is not None:
        text += f", {body['drops']} WiFi drops and {body.get('fail', 0)} failed posts since power-up"
    return text


def status_push(url: str, up: bool, msg: str, rssi=None, timeout=4.0) -> bool:
    """Tell a monitor (an Uptime Kuma push URL) how a gateway is. The signal goes as the charted number: 78 for -78 dBm."""
    q = {"status": "up" if up else "down", "msg": msg}
    if isinstance(rssi, (int, float)):
        q["ping"] = int(round(-rssi))
    try:
        with urllib.request.urlopen(url.split("?")[0] + "?" + urllib.parse.urlencode(q), timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001  the monitor being away must never disturb the ingest
        return False


# ------------------------------------------------------------------ server ----
class Ingest:
    def __init__(self, db, key, token):
        self.db, self.key, self.token, self.lock = db, key, token, threading.Lock()
        self.db_path = db.execute("PRAGMA database_list").fetchone()[2]      # readers open their own connection to it

    def handle(self, body: dict, ip: str, now=None) -> dict:
        now = int(now or time.time())
        gw = str(body.get("gw", "?"))[:32]
        counts = {"stored": 0, "dup": 0, "late": 0, "rejected": 0}
        with self.lock:
            for item in (body.get("rx") or [])[:200]:
                try:
                    pkt = bytes.fromhex(item["p"])
                    age = max(0.0, min(float(item.get("age", 0)), 7 * 86400e3)) / 1000.0
                    res = ingest_packet(self.db, pkt, self.key, int(now - age), gw, item.get("rssi"), item.get("snr"))
                except (KeyError, TypeError, ValueError):
                    res = "reject:format"
                counts["rejected" if res.startswith("reject") else res] += 1
            self.db.execute(
                "INSERT INTO gateways (gw, first_seen, last_seen, ip, uptime_s, wifi_rssi, rx_total, posts, wifi_drops, post_fails, queued) "
                "VALUES (?,?,?,?,?,?,?,1,?,?,?) ON CONFLICT(gw) DO UPDATE SET last_seen=excluded.last_seen, ip=excluded.ip, "
                "uptime_s=excluded.uptime_s, wifi_rssi=excluded.wifi_rssi, rx_total=excluded.rx_total, posts=posts+1, "
                "wifi_drops=excluded.wifi_drops, post_fails=excluded.post_fails, queued=excluded.queued",
                (gw, now, now, ip, body.get("up"), body.get("wifi"), body.get("rxn"), body.get("drops"), body.get("fail"), body.get("q")))
            g = self.db.execute("SELECT wifi_weak, wifi_run, push_url FROM gateways WHERE gw=?", (gw,)).fetchone()
            weak, run = wifi_step(bool(g["wifi_weak"]), g["wifi_run"], body.get("wifi"))
            self.db.execute("UPDATE gateways SET wifi_weak=?, wifi_run=? WHERE gw=?", (int(weak), run, gw))
            if g["push_url"]:                 # tell the monitor, without making the gateway wait for it
                threading.Thread(target=status_push, args=(g["push_url"], not weak, gateway_line(body, weak), body.get("wifi")),
                                 daemon=True).start()
            # a band survey someone asked for in the last hour goes out with this answer, once
            ask = self.db.execute("SELECT id, minutes FROM surveys WHERE gw=? AND sent IS NULL AND requested > ? ORDER BY id LIMIT 1",
                                  (gw, now - SURVEY_ASK_S)).fetchone()
            if ask is not None:
                self.db.execute("UPDATE surveys SET sent=? WHERE id=?", (now, ask["id"]))
            self.db.commit()
        reply = {"ok": True, **counts}
        if ask is not None:
            reply["survey"] = ask["minutes"]
        return reply

    def survey_result(self, body: dict, now=None) -> dict:
        """Store what a gateway found. It lands on the request it answers, or on a new row if the survey was started at the gateway."""
        now = int(now or time.time())
        gw = str(body.get("gw", "?"))[:32]
        text = json.dumps(body, separators=(",", ":"))
        with self.lock:
            row = self.db.execute("SELECT id FROM surveys WHERE gw=? AND sent IS NOT NULL AND received IS NULL ORDER BY id DESC LIMIT 1",
                                  (gw,)).fetchone()
            if row is None:
                sid = self.db.execute("INSERT INTO surveys (gw, requested, minutes, sent, received, result) VALUES (?,?,?,?,?,?)",
                                      (gw, now, body.get("minutes"), now, now, text)).lastrowid
            else:
                sid = row["id"]
                self.db.execute("UPDATE surveys SET received=?, result=? WHERE id=?", (now, text, sid))
            self.db.commit()
        return {"ok": True, "id": sid}

    def name_node(self, node: int, name: str, zone: str):
        """Name a node that has reported, and say where it is. None if there is no such node. Empty text clears a field."""
        with self.lock:
            if self.db.execute("SELECT 1 FROM nodes WHERE node=?", (node,)).fetchone() is None:
                return None
            self.db.execute("UPDATE nodes SET name=?, zone=? WHERE node=?", (name or None, zone or None, node))
            self.db.commit()
        return {"ok": True, "id": f"{node:04X}", "name": name or f"node-{node:04X}", "zone": zone}

    def health(self, now=None) -> dict:
        now = int(now or time.time())
        with self.lock:
            n = self.db.execute("SELECT COUNT(*), MAX(last_seen) FROM nodes WHERE node < ?", (TEST_LO,)).fetchone()
            g = self.db.execute("SELECT MAX(last_seen) FROM gateways").fetchone()
        return {"ok": True, "nodes": n[0], "last_packet_age_s": None if n[1] is None else now - n[1],
                "last_gateway_age_s": None if g[0] is None else now - g[0]}


def make_handler(ing: Ingest):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            if url.path == "/health":
                return self._send(200, ing.health())
            if url.path == "/api/sensors":
                q = urllib.parse.parse_qs(url.query)
                try:
                    hours = float(q.get("hours", ["24"])[0])
                    if not hours == hours or hours <= 0:
                        raise ValueError
                except ValueError:
                    return self._send(400, {"ok": False, "error": "hours"})
                return self._send(200, api_sensors(ing.db_path, hours, include_test=q.get("test", ["0"])[0] == "1"))
            self._send(404, {"ok": False})

        def _name_node(self):
            if self.client_address[0] not in ADMIN_HOSTS:
                return self._send(403, {"ok": False, "error": "host"})
            tail = self.path[len("/api/nodes/"):]
            if len(tail) != 4 or any(c not in "0123456789abcdefABCDEF" for c in tail):
                return self._send(404, {"ok": False, "error": "node"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 4096:
                    return self._send(413, {"ok": False, "error": "size"})
                body = json.loads(self.rfile.read(n))
                if not isinstance(body, dict) or not all(isinstance(body.get(k, ""), str) or body.get(k) is None for k in ("name", "zone")):
                    raise ValueError
            except (ValueError, json.JSONDecodeError):
                return self._send(400, {"ok": False, "error": "json"})
            done = ing.name_node(int(tail, 16), clean_label(body.get("name"), NAME_MAX), clean_label(body.get("zone"), ZONE_MAX))
            if done is None:
                return self._send(404, {"ok": False, "error": "node"})
            self._send(200, done)

        def do_POST(self):
            if self.path.startswith("/api/nodes/"):
                return self._name_node()
            if self.path not in ("/ingest", "/survey"):
                return self._send(404, {"ok": False})
            auth = self.headers.get("Authorization", "")
            if not hmac.compare_digest(auth.encode(), f"Bearer {ing.token}".encode()):
                return self._send(401, {"ok": False, "error": "auth"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 65536:
                    return self._send(413, {"ok": False, "error": "size"})
                body = json.loads(self.rfile.read(n))
                if not isinstance(body, dict):
                    raise ValueError
            except (ValueError, json.JSONDecodeError):
                return self._send(400, {"ok": False, "error": "json"})
            if self.path == "/survey":
                return self._send(200, ing.survey_result(body))
            self._send(200, ing.handle(body, self.client_address[0]))

        def log_message(self, *a):
            pass

    return H


def clean_label(v, limit):
    """A name as it is stored: no control characters, single spaces, cut to the limit."""
    text = "".join(ch if ch.isprintable() else " " for ch in str(v or ""))
    return " ".join(text.split())[:limit].strip()


# ------------------------------------------------------------- read API ----
SERIES = ("temp_c", "rh", "batt_v", "rssi", "lux", "rain_mm", "soil_temp_c", "soil1_kpa", "soil2_kpa", "wind_ms", "gust_ms")
SERIES_SQL = ("AVG(temp_c)", "AVG(rh)", "AVG(batt_v)", "AVG(rssi)", "AVG(lux)", "SUM(rain_mm)", "AVG(soil_temp_c)", "AVG(soil1_kpa)",
              "AVG(soil2_kpa)", "AVG(wind_ms)", "MAX(gust_ms)")


def _columns(rows, names):
    """Rows of (t, value, ...) as lists by name, leaving out a name that never has a value."""
    out = {"t": [r[0] for r in rows]}
    for i, name in enumerate(names, 1):
        col = [None if r[i] is None else round(r[i], 3) for r in rows]
        if any(v is not None for v in col):
            out[name] = col
    return out


def reference_stations(path, since, step):
    """The farm's weather stations over the same hours, in this file's units, or [] if their database is not here."""
    if not path or not os.path.exists(path):
        return []
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        out = []
        for mac, name in c.execute("SELECT mac, name FROM stations WHERE retired=0 AND has_tempf=1 ORDER BY name").fetchall():
            rows = c.execute("SELECT (ts_utc / ?) * ?, (AVG(tempf) - 32.0) * 5.0 / 9.0, AVG(humidity), AVG(windspeedmph) / ?, MAX(windgustmph) / ? "
                             "FROM observations WHERE mac=? AND ts_utc>=? GROUP BY 1 ORDER BY 1", (step, step, MPH, MPH, mac, since)).fetchall()
            if rows:
                out.append({"name": name or mac, **_columns(rows, ("temp_c", "rh", "wind_ms", "gust_ms"))})
        c.close()
        return out
    except sqlite3.Error:
        return []


def api_sensors(db_path, hours=24.0, include_test=False, now=None, weather_db=None):
    """What a dashboard needs, as one JSON document. Opens the database read-only, so it never holds up a gateway.

    Values are in the units the rest of this file uses: degrees C, % RH, volts, dBm, lux, mm of water, kPa, m/s.
    Each node has its newest reading (as `status` shows it) and `series`: its readings over the last `hours`,
    averaged into steps of `step_s` seconds (rain is summed, gusts take the largest), as lists that line up with `t`.
    """
    now = int(now or time.time())
    hours = max(1.0, min(float(hours), API_MAX_HOURS))
    since = now - int(hours * 3600)
    step = max(300, int(math.ceil(hours * 3600 / API_POINTS / 300.0)) * 300)
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        nodes = []
        for d in latest_rows(db, include_test, now):
            n = db.execute("SELECT first_seen, last_seen, sess_no FROM nodes WHERE node=?", (d["node"],)).fetchone()
            rows = db.execute(f"SELECT (ts / ?) * ? AS t, {', '.join(SERIES_SQL)} FROM v_readings WHERE node=? AND ts>=? GROUP BY 1 ORDER BY 1",
                              (step, step, d["node"], since)).fetchall()
            heard = db.execute("SELECT COUNT(*) FROM readings WHERE node=? AND ts>=?", (d["node"], since)).fetchone()[0]
            d.update(first_seen=n["first_seen"], last_seen=n["last_seen"], power_ups=n["sess_no"], heard=heard,
                     dew_c=dew_point_c(d.get("temp_c"), d.get("rh")), series=_columns(rows, SERIES))
            nodes.append({k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()})
        gws = [{"gw": g["gw"], "age_s": None if g["last_seen"] is None else now - g["last_seen"], "wifi_rssi": g["wifi_rssi"],
                "uptime_s": g["uptime_s"], "rx_total": g["rx_total"], "wifi_drops": g["wifi_drops"], "post_fails": g["post_fails"],
                "queued": g["queued"], "wifi_weak": bool(g["wifi_weak"])}
               for g in db.execute("SELECT * FROM gateways WHERE gw NOT IN ('sim', 'selftest') ORDER BY gw")]
    finally:
        db.close()
    return {"ok": True, "generated": now, "hours": hours, "since": since, "step_s": step, "nodes": nodes, "gateways": gws,
            "reference": reference_stations(WEATHER_DB if weather_db is None else weather_db, since, step)}


def serve(port=None, db_path=None, secrets_path=None):
    key, token = load_secrets(secrets_path)
    ing = Ingest(open_db(db_path), key, token)
    srv = ThreadingHTTPServer(("0.0.0.0", port or PORT), make_handler(ing))
    srv.daemon_threads = True
    print(f"microclimate ingest listening on :{port or PORT}", flush=True)
    srv.serve_forever()


# ------------------------------------------------------------------ report ----
def node_id(text):
    return int(text, 16) if text.lower().startswith("0x") else int(text, 16 if any(c in "abcdefABCDEF" for c in text) else 10)


def fmt_age(sec):
    if sec is None:
        return "never"
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if sec >= n:
            return f"{sec / n:.0f}{unit}"
    return f"{sec:.0f}s"


def latest_rows(db, include_test=False, now=None):
    """One dict per node with its newest reading and rain since local midnight.

    rain_gauge is False for a node whose newest packet says it has no rain gauge; its two rain figures are then None.
    kind is "soil" for a soil node, which has soil_temp_c, soil1_kpa and soil2_kpa instead of air readings.
    kind is "wind" for a wind node, which has wind_ms (mean since its previous packet) and gust_ms, both in m/s.
    """
    now = int(now or time.time())
    lt = time.localtime(now)
    midnight = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))
    out = []
    for n in db.execute("SELECT * FROM nodes ORDER BY COALESCE(zone,''), COALESCE(name,''), node"):
        if n["node"] >= TEST_LO and not include_test:
            continue
        r = db.execute("SELECT * FROM v_readings WHERE node=? ORDER BY ts DESC, id DESC LIMIT 1", (n["node"],)).fetchone()
        rain = db.execute("SELECT COALESCE(SUM(rain_mm),0) FROM v_readings WHERE node=? AND ts>=?", (n["node"], midnight)).fetchone()[0]
        d = {"node": n["node"], "id": f"{n['node']:04X}", "name": n["name"] or f"node-{n['node']:04X}", "zone": n["zone"] or "",
             "lat": n["lat"], "lon": n["lon"], "age_s": None if n["last_seen"] is None else now - n["last_seen"],
             "rain_gauge": True, "kind": "air",
             "rain_today_mm": rain, "rain_total_mm": n["rain_tips_total"] * n["ml_per_tip"] * 10.0 / n["funnel_cm2"]}
        if r:
            if (r["flags"] or 0) & (F_NO_RAIN | F_SOIL):
                d.update(rain_gauge=False, rain_today_mm=None, rain_total_mm=None)
            if (r["flags"] or 0) & F_WIND and r["gust_ms"] is not None:
                d.update(kind="wind", wind_ms=r["wind_ms"], gust_ms=r["gust_ms"])
            elif (r["flags"] or 0) & F_SOIL:
                d.update(kind="soil", soil_temp_c=r["soil_temp_c"], soil1_kpa=r["soil1_kpa"], soil2_kpa=r["soil2_kpa"])
            d.update(temp_c=r["temp_c"], rh=r["rh"], lux=r["lux"], batt_v=r["batt_v"], rssi=r["rssi"], snr=r["snr"], gw=r["gw"])
        out.append(d)
    return out


def cmd_status(db, include_test=False):
    rows = latest_rows(db, include_test)
    gws = db.execute("SELECT gw, last_seen, wifi_rssi FROM gateways ORDER BY gw").fetchall()
    now = time.time()
    wifi = lambda g: "" if g["wifi_rssi"] is None else f", WiFi {g['wifi_rssi']} dBm"
    print("gateways: " + (", ".join(f"{g['gw']} seen {fmt_age(now - g['last_seen'])} ago{wifi(g)}" for g in gws) or "none yet"))
    if not rows:
        print("no nodes have reported yet")
        return
    print(f"{'id':4}  {'name':18} {'zone':12} {'seen':>5} {'F':>6} {'RH%':>4} {'lux':>7} {'rain in':>7} {'batt':>5} {'rssi':>5}"
          f" {'soil F':>6} {'cb 1':>5} {'cb 2':>5} {'mph':>5} {'gust':>5}")
    num = lambda v, f: "-" if v is None else format(v, f)
    inches = lambda mm: None if mm is None else mm / 25.4
    mph = lambda ms: None if ms is None else ms * MPH
    for d in rows:
        print(f"{d['id']:4}  {d['name'][:18]:18} {d['zone'][:12]:12} {fmt_age(d['age_s']):>5} {num(c_to_f(d.get('temp_c')), '.1f'):>6} "
              f"{num(d.get('rh'), '.0f'):>4} {num(d.get('lux'), '.0f'):>7} {num(inches(d['rain_today_mm']), '.2f'):>7} "
              f"{num(d.get('batt_v'), '.2f'):>5} {num(d.get('rssi'), '.0f'):>5}"
              f" {num(c_to_f(d.get('soil_temp_c')), '.1f'):>6} {num(d.get('soil1_kpa'), '.0f'):>5} {num(d.get('soil2_kpa'), '.0f'):>5}"
              f" {num(mph(d.get('wind_ms')), '.1f'):>5} {num(mph(d.get('gust_ms')), '.1f'):>5}")


def cmd_nodes(db):
    print(f"{'id':4}  {'name':18} {'zone':12} {'mL/tip':>6} {'lux x':>6} {'T off':>6} {'RH off':>6} {'m/turn':>6}  position")
    for n in db.execute("SELECT * FROM nodes ORDER BY node"):
        pos = "" if n["lat"] is None else f"{n['lat']:.5f},{n['lon']:.5f}"
        print(f"{n['node']:04X}  {(n['name'] or '')[:18]:18} {(n['zone'] or '')[:12]:12} {n['ml_per_tip']:>6.2f} "
              f"{n['lux_factor']:>6.2f} {n['temp_offset_c']:>6.2f} {n['rh_offset']:>6.1f} {n['wind_m_per_turn']:>6.3f}  {pos}")


def cmd_set(db, node, fields):
    if db.execute("SELECT 1 FROM nodes WHERE node=?", (node,)).fetchone() is None:
        db.execute("INSERT INTO nodes (node) VALUES (?)", (node,))
    for k, v in fields.items():
        if v is not None:
            db.execute(f"UPDATE nodes SET {k}=? WHERE node=?", (v, node))
    db.commit()


# ---------------------------------------------------------------- simulate ----
def simulate(url, token, key, nodes=3, count=5, rain=False, gw="sim", start_seq=0, th=False, soil=False, wind=False):
    """Post believable packets from test nodes. Returns the server's answers.

    th=True makes them temperature and humidity nodes: no rain gauge, no light sensor.
    soil=True makes them soil nodes: soil at about 12 C, a first sensor near 18 kPa, and a second one
    that is drier on the first node and missing on the others.
    wind=True makes them wind nodes: three more turns in each packet, and a gust of 12 turns in 3 seconds.
    """
    answers = []
    for i in range(count):
        rx = []
        for k in range(nodes):
            temp_c, rh = 8.0 + 3 * k + 0.2 * i, 70.0 + 5 * k
            r = {"node": TEST_LO + 1 + k, "seq": start_seq + i, "session": 0x40 + k,
                 "flags": (F_SHT_OK | F_NO_RAIN if th else F_SHT_OK | F_ALS_OK | (F_RAIN if rain and i else 0))
                 | (F_BOOT if start_seq + i < 3 else 0),
                 "batt_mv": 3100 - 10 * k, "t_raw": int((temp_c + 45) / 175 * 65535), "rh_raw": int((rh + 6) / 125 * 65535),
                 "als_raw": 0 if th else 2000 + 500 * k + 10 * i, "als_cfg": 0 if th else 0 | (2 << 2),
                 "tips": 0 if th else (start_seq + i) * (2 if rain else 0)}
            if soil:
                share = lambda ohms: int(round(65535.0 * ohms / (ohms + SOIL_RREF)))
                r.update(flags=F_SOIL | F_NO_RAIN | (F_BOOT if start_seq + i < 3 else 0), t_raw=share(18300 - 200 * k),
                         rh_raw=share(3000 + 400 * k + 20 * i), als_raw=share(9000) if k == 0 else 0xFFFF, als_cfg=1, tips=0)
            if wind:
                r.update(flags=F_WIND | F_NO_RAIN | (F_BOOT if start_seq + i < 3 else 0), t_raw=0, rh_raw=0, als_raw=12,
                         als_cfg=WIND_FORMAT, tips=(start_seq + i) * 3)
            rx.append({"p": pack(r, key).hex(), "rssi": -80.0 - 5 * k, "snr": 9.5 - k, "age": (count - 1 - i) * 1000})
        req = urllib.request.Request(url, data=json.dumps({"gw": gw, "up": 100 + i, "wifi": -55, "rxn": (i + 1) * nodes, "rx": rx}).encode(),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            answers.append(json.loads(resp.read()))
    return answers


def purge_test(db):
    n = db.execute("DELETE FROM readings WHERE node >= ?", (TEST_LO,)).rowcount
    db.execute("DELETE FROM nodes WHERE node >= ?", (TEST_LO,))
    db.execute("DELETE FROM gateways WHERE gw IN ('sim', 'selftest')")
    db.commit()
    return n


def cmd_gateways(db):
    now = time.time()
    num = lambda v: "-" if v is None else str(v)
    print(f"{'gateway':8} {'seen':>5} {'WiFi dBm':>8} {'':5} {'up':>5} {'drops':>5} {'failed':>6} {'queued':>6}  monitor")
    for g in db.execute("SELECT * FROM gateways ORDER BY gw"):
        print(f"{g['gw']:8} {fmt_age(now - g['last_seen']):>5} {num(g['wifi_rssi']):>8} {'weak' if g['wifi_weak'] else '':5} "
              f"{'-' if g['uptime_s'] is None else fmt_age(g['uptime_s']):>5} {num(g['wifi_drops']):>5} {num(g['post_fails']):>6} "
              f"{num(g['queued']):>6}  {'push URL set' if g['push_url'] else 'none'}")


def cmd_gateway(db, gw, push_url):
    if push_url is not None:
        if db.execute("UPDATE gateways SET push_url=? WHERE gw=?", (push_url or None, gw)).rowcount == 0:
            print(f"no gateway called {gw} has checked in yet")
            return
        db.commit()
    cmd_gateways(db)


# ------------------------------------------------------------------ survey ----
def survey_request(db, gw="gw1", minutes=3.0, now=None) -> int:
    minutes = max(0.5, min(float(minutes), 60.0))
    sid = db.execute("INSERT INTO surveys (gw, requested, minutes) VALUES (?,?,?)", (gw, int(now or time.time()), minutes)).lastrowid
    db.commit()
    return sid


def survey_verdict(busy_pct, loud_over, exact, channel, control):
    """A plain reading of the network's own channel. exact, channel and control are (detections, looks):
    LoRa detection with the network's exact settings, with any spreading factor on its channel, and on
    the control channels. The thresholds are rules of thumb."""
    rate = lambda hn: hn[0] / hn[1] if hn[1] else 0.0
    base = max(rate(control), 0.002)          # the detector's false-alarm rate, never taken as better than 1 in 500
    if exact[0] >= 5 and rate(exact) >= 0.03 and rate(exact) >= 5 * base:
        return "IN USE: something sends LoRa with these exact settings. Move this network to another channel."
    if channel[0] >= 4 and rate(channel) >= 4 * base:
        return (f"LORA-LIKE BURSTS: about 1 look in {round(1 / rate(channel))} here, and the control channels showed "
                f"{'none' if not control[0] else 'far fewer'}. Usable, but expect to lose the odd packet; a channel without them is better.")
    if busy_pct >= 5.0 or loud_over >= 25:
        return "BUSY: something transmits here often or strongly. Pick one of the quieter channels below."
    if busy_pct >= 0.5 or loud_over >= 14:
        return "MOSTLY QUIET: occasional signals, nothing steady. Usable."
    return "CLEAR: nothing stood out above the background."


def survey_report(row) -> str:
    if row["result"] is None:
        state = "waiting for the gateway's next check-in" if row["sent"] is None else "sent to the gateway, result not back yet"
        return f"Survey {row['id']} for {row['gw']}, asked {time.strftime('%a %d %b %H:%M', time.localtime(row['requested']))}: {state}."
    d = json.loads(row["result"])
    sw, own = d["sweep"], d.get("own") or {}
    usual, peak, busy = sw["usual"], sw["peak"], sw["busy"]
    n, f0, step, quiet = len(usual), sw["f0"], sw["step"], sw["quiet"]
    centre = lambda i: f0 + step * i
    lo = own.get("mhz", 0) - own.get("bw", 0) / 2000.0
    hi = own.get("mhz", 0) + own.get("bw", 0) / 2000.0
    mine = [i for i in range(n) if lo < centre(i) < hi]
    out = [f"Survey {row['id']} by {row['gw']}, {time.strftime('%a %d %b %H:%M', time.localtime(row['received']))}: "
           f"{d.get('took_s', 0) / 60:.1f} minutes, {sw['passes']} sweeps of 902 to 928 MHz, {sw['looks']} looks at each {step * 1000:.0f} kHz step.",
           f"Background level {quiet} dBm. Loudest = the strongest single look. Busy = share of looks {sw['busy_db']} dB or more above the background.",
           "",
           "  MHz      usual  loudest   busy"]
    for mhz in range(int(f0), int(f0 + step * n + 0.5)):
        idx = [i for i in range(n) if mhz <= centre(i) < mhz + 1]
        if not idx:
            continue
        loud = max(peak[i] for i in idx)
        bar = "#" * max(0, min(30, round((loud - quiet) / 2)))
        note = "  <- this network" if any(i in mine for i in idx) else ""
        out.append(f"  {mhz}-{mhz + 1}  {statistics.median(usual[i] for i in idx):5.0f}  {loud:7.0f}  {max(busy[i] for i in idx) / 10:5.1f}%  {bar}{note}")

    cad = d.get("cad") or []
    trusted = "cad_peak_add" in d            # earlier surveys used the detector's stock threshold, which false-alarms on empty channels
    same = lambda c: abs(c["mhz"] - own.get("mhz", 0)) < 0.001 and c["bw"] == own.get("bw")
    total = lambda cs: (sum(c["hits"] for c in cs), sum(c["tries"] for c in cs))
    count = lambda hn: f"{hn[0]} detections in {hn[1]} looks"
    exact = [c for c in cad if same(c) and c["sf"] == own.get("sf")]
    channel = [c for c in cad if same(c)]
    control = [c for c in cad if c["name"] == "control"]
    if mine:
        b_own = max(busy[i] for i in mine) / 10
        l_own = max(peak[i] for i in mine)
        out += ["", f"This network's channel: {own['mhz']:.3f} MHz, {own['bw']} kHz wide ({lo:.2f} to {hi:.2f}), SF{own['sf']}",
                f"  signal strength: usual {statistics.median(usual[i] for i in mine):.0f} dBm, loudest {l_own} dBm, busy {b_own:.1f}% of the time"]
        if trusted and channel:
            out.append(f"  LoRa detection: {count(total(exact))} with these exact settings, {count(total(channel))} over every spreading factor here; "
                       f"control channels: {count(total(control))}")
            out.append("  " + survey_verdict(b_own, l_own - quiet, total(exact), total(channel), total(control)))
        else:
            out.append("  LoRa detection: not usable in this survey (taken before the detector's threshold was raised on 9 Dec 2026).")
            out.append("  " + survey_verdict(b_own, l_own - quiet, (0, 0), (0, 0), (0, 0)))
        # every place a channel this wide could sit on the survey's grid, quietest first
        width = max(1, len(mine))
        spots = sorted((max(busy[i:i + width]), max(peak[i:i + width]), i) for i in range(n - width + 1))
        order = [i for _, _, i in spots]
        rank = order.index(mine[0]) + 1 if mine[0] in order else None
        best = ", ".join(f"{centre(i) + step * (width - 1) / 2:.3f} MHz (loudest {pk} dBm, busy {b / 10:.1f}%)" for b, pk, i in spots[:3])
        out.append(f"  Quietest places by signal strength for a channel this wide: {best}." + (f" This one ranks {rank} of {len(spots)}." if rank else ""))

    others = [c for c in cad if not same(c) and c["name"] != "control"]
    if trusted and others:
        out += ["", "Other LoRa systems (the detector trips by mistake now and then: compare with the control channels above):"]
        for c in others:
            out.append(f"  {c['name']:24s} {c['mhz']:8.3f} MHz {c['bw']:3d} kHz SF{c['sf']:<2d}: {count((c['hits'], c['tries']))}")
    ls = d.get("listen")
    if ls:
        who = ", ".join(f"!{f['id']} ({f['rssi']} dBm, {f['n']})" for f in ls.get("from", []))
        out += ["" if not (trusted and others) else None,
                f"  Listened on {ls['name']} ({ls['mhz']} MHz) for {ls['s']} s: {ls['ok']} packets" +
                (f" from {len(ls['from'])} senders: {who}" if who else "") + (f", {ls['crc']} damaged" if ls.get("crc") else "") + "."]
    return "\n".join(ln for ln in out if ln is not None)


def cmd_survey(db, action, gw, minutes, sid, wait):
    if action == "list":
        for r in db.execute("SELECT * FROM surveys ORDER BY id DESC LIMIT 20"):
            state = "done" if r["result"] else ("sent" if r["sent"] else "waiting")
            print(f"{r['id']:4d}  {r['gw']:8s} {time.strftime('%d %b %H:%M', time.localtime(r['requested']))}  {r['minutes'] or 0:4.1f} min  {state}")
        return
    if action == "request":
        sid = survey_request(db, gw, minutes)
        print(f"Asked {gw} for a {max(0.5, min(minutes, 60.0)):.1f} minute survey (number {sid}). It starts at the gateway's next check-in, "
              "within a minute, and the gateway hears no nodes until it is done.")
        if not wait:
            return
        deadline = time.time() + 90 + minutes * 60 + 120
        while time.time() < deadline:
            time.sleep(3)
            row = db.execute("SELECT * FROM surveys WHERE id=?", (sid,)).fetchone()
            if row["result"]:
                break
    row = (db.execute("SELECT * FROM surveys WHERE id=?", (sid,)) if sid else
           db.execute("SELECT * FROM surveys ORDER BY (result IS NULL), id DESC LIMIT 1")).fetchone()
    print(survey_report(row) if row else "no survey yet: `survey request` asks for one")


def selftest():
    key = bytes(range(16))
    assert siphash24(key, b"") == 0x726FDB47DD0E0E31
    assert siphash24(key, bytes(range(15))) == 0xA129CA6149BE45E5
    r = {"node": 0x1A2B, "seq": 7, "session": 0x5C, "flags": 3, "batt_mv": 3120, "t_raw": 26000, "rh_raw": 40000,
         "als_raw": 1234, "als_cfg": 8, "tips": 42}
    p = pack(r, key)
    assert len(p) == PACKET_LEN and unpack(p, key) == r
    assert abs(sht_temp_c(26000) - 24.43) < 0.01 and abs(sht_rh(40000) - 70.29) < 0.01
    assert abs(ntc_temp_c(32768) - 25.0) < 0.01 and ntc_temp_c(65535) is None
    assert watermark_kpa(550.0) == 0.0 and abs(watermark_kpa(3000.0) - 22.16) < 0.01 and abs(watermark_kpa(10000.0) - 67.53) < 0.01
    print("selftest ok")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    st = sub.add_parser("status"); st.add_argument("--include-test", action="store_true")
    sub.add_parser("nodes")
    nm = sub.add_parser("name"); nm.add_argument("id"); nm.add_argument("name")
    nm.add_argument("--zone"); nm.add_argument("--lat", type=float); nm.add_argument("--lon", type=float); nm.add_argument("--note")
    cl = sub.add_parser("cal"); cl.add_argument("id")
    cl.add_argument("--ml-per-tip", type=float); cl.add_argument("--lux-factor", type=float)
    cl.add_argument("--temp-offset", type=float); cl.add_argument("--rh-offset", type=float)
    cl.add_argument("--m-per-turn", type=float, help="wind node: metres of wind for one turn of its rotor")
    sub.add_parser("init")
    sub.add_parser("firmware-secrets")
    sm = sub.add_parser("simulate"); sm.add_argument("--url", default=f"http://127.0.0.1:{PORT}/ingest")
    sm.add_argument("--nodes", type=int, default=3); sm.add_argument("--count", type=int, default=5)
    sm.add_argument("--rain", action="store_true"); sm.add_argument("--start-seq", type=int, default=0)
    sm.add_argument("--th", action="store_true", help="temperature and humidity nodes: no rain gauge, no light")
    sm.add_argument("--soil", action="store_true", help="soil nodes: two Watermark sensors and a soil thermistor")
    sm.add_argument("--wind", action="store_true", help="wind nodes: a cup rotor and a reed switch")
    sub.add_parser("purge-test")
    sub.add_parser("gateways")
    gp = sub.add_parser("gateway"); gp.add_argument("gw")
    gp.add_argument("--push-url", help="an Uptime Kuma push URL to report this gateway's health to; an empty string turns it off")
    sv = sub.add_parser("survey"); sv.add_argument("action", nargs="?", default="show", choices=["show", "request", "list"])
    sv.add_argument("--gw", default="gw1"); sv.add_argument("--minutes", type=float, default=3.0)
    sv.add_argument("--id", type=int); sv.add_argument("--wait", action="store_true", help="with request: wait for the result and print it")
    sub.add_parser("selftest")
    a = ap.parse_args(argv)

    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "init":
        print("created" if init_secrets() else "already exists", SECRETS_PATH)
        return
    if a.cmd == "serve":
        return serve()
    if a.cmd == "firmware-secrets":
        key, token = load_secrets()
        print("// Written by `microclimate.py firmware-secrets`. Do not commit.")
        print("#define FN_NETWORK_KEY { " + ", ".join(f"0x{b:02X}" for b in key) + " }")
        print(f'#define GW_INGEST_TOKEN "{token}"')
        return
    if a.cmd == "simulate":
        key, token = load_secrets()
        for ans in simulate(a.url, token, key, a.nodes, a.count, a.rain, start_seq=a.start_seq, th=a.th, soil=a.soil, wind=a.wind):
            print(ans)
        return
    db = open_db()
    if a.cmd == "status":
        cmd_status(db, a.include_test)
    elif a.cmd == "nodes":
        cmd_nodes(db)
    elif a.cmd == "name":
        cmd_set(db, node_id(a.id), {"name": a.name, "zone": a.zone, "lat": a.lat, "lon": a.lon, "note": a.note})
        cmd_nodes(db)
    elif a.cmd == "cal":
        cmd_set(db, node_id(a.id), {"ml_per_tip": a.ml_per_tip, "lux_factor": a.lux_factor,
                                    "temp_offset_c": a.temp_offset, "rh_offset": a.rh_offset,
                                    "wind_m_per_turn": a.m_per_turn})
        cmd_nodes(db)
    elif a.cmd == "purge-test":
        print("deleted", purge_test(db), "test readings")
    elif a.cmd == "survey":
        cmd_survey(db, a.action, a.gw, a.minutes, a.id, a.wait)
    elif a.cmd == "gateways":
        cmd_gateways(db)
    elif a.cmd == "gateway":
        cmd_gateway(db, a.gw, a.push_url)


if __name__ == "__main__":
    main()
