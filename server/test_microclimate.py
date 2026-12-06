#!/usr/bin/env python3
"""Tests for the ingest service. Run: python3 test_microclimate.py

Covers the packet codec (including agreement with the C header the firmware uses), the rain
bookkeeping across lost, duplicated, late and post-restart packets, and the HTTP endpoint.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import microclimate as mc

KEY = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
HERE = os.path.dirname(os.path.abspath(__file__))
HEADER_DIR = os.path.join(HERE, "..", "firmware", "common")


def pkt(node=0x1234, seq=0, session=7, tips=0, flags=3, t_raw=26000, rh_raw=40000, als_raw=1000, als_cfg=8, batt=3100, key=KEY):
    return mc.pack({"node": node, "seq": seq, "session": session, "flags": flags, "batt_mv": batt, "t_raw": t_raw,
                    "rh_raw": rh_raw, "als_raw": als_raw, "als_cfg": als_cfg, "tips": tips}, key)


class Codec(unittest.TestCase):
    def test_siphash_reference_vectors(self):
        # from the SipHash paper: key 00..0f, message 00..(n-1)
        self.assertEqual(mc.siphash24(KEY, b""), 0x726FDB47DD0E0E31)
        self.assertEqual(mc.siphash24(KEY, bytes([0])), 0x74F839C593DC67FD)
        self.assertEqual(mc.siphash24(KEY, bytes(range(8))), 0x93F5F5799A932462)
        self.assertEqual(mc.siphash24(KEY, bytes(range(15))), 0xA129CA6149BE45E5)

    def test_round_trip_and_tamper(self):
        p = pkt(seq=65535, tips=65535)
        r = mc.unpack(p, KEY)
        self.assertEqual((r["node"], r["seq"], r["tips"], r["session"]), (0x1234, 65535, 65535, 7))
        for i in range(mc.PACKET_LEN):
            bad = bytearray(p); bad[i] ^= 0x01
            with self.assertRaises(ValueError):
                mc.unpack(bytes(bad), KEY)
        with self.assertRaises(ValueError):
            mc.unpack(p, bytes(16))                 # wrong network key
        with self.assertRaises(ValueError):
            mc.unpack(p[:-1], KEY)

    def test_conversions(self):
        self.assertAlmostEqual(mc.sht_temp_c(0), -45.0)
        self.assertAlmostEqual(mc.sht_temp_c(65535), 130.0)
        self.assertEqual(mc.sht_rh(0), 0.0)
        self.assertEqual(mc.sht_rh(65535), 100.0)
        # gain x2, 800 ms is the most sensitive setting: 0.0042 lx per count
        self.assertAlmostEqual(mc.als_lux(1000, 3 | (5 << 2)), 4.2)
        # gain x1/8, 100 ms: 0.5376 lx per count before the high-light correction
        self.assertAlmostEqual(mc.als_lux(100, 0 | (2 << 2)), 54.12, delta=0.2)
        self.assertAlmostEqual(mc.dew_point_c(20.0, 50.0), 9.26, delta=0.1)

    @unittest.skipUnless(shutil.which("cc"), "no C compiler")
    def test_soil_conversions(self):
        share = lambda ohms: 65535.0 * ohms / (ohms + 10000.0)
        self.assertAlmostEqual(mc.soil_ohms(share(4700.0)), 4700.0, places=3)
        self.assertIsNone(mc.soil_ohms(65535))
        # thermistor: 10 kohm is 25 C; 32.65 kohm is 0 C with B = 3950
        self.assertAlmostEqual(mc.ntc_temp_c(share(10000.0)), 25.0, places=2)
        self.assertAlmostEqual(mc.ntc_temp_c(share(10000.0 * 2.718281828 ** (3950 * (1 / 273.15 - 1 / 298.15)))), 0.0, places=2)
        self.assertIsNone(mc.ntc_temp_c(65535))                 # not connected
        self.assertIsNone(mc.ntc_temp_c(0))                     # shorted
        # Watermark: the figures Irrometer's own conversion gives (WM_Read_Uno.ino, cFactor 1.1, before it rounds to whole numbers)
        self.assertEqual(mc.watermark_kpa(400.0), 0.0)          # new or saturated sensor
        self.assertEqual(mc.watermark_kpa(550.0), 0.0)
        self.assertAlmostEqual(mc.watermark_kpa(800.0), 0.8 * 23.156 - 12.736, places=6)
        self.assertAlmostEqual(mc.watermark_kpa(3000.0), 1.1 * (3.213 * 3 + 4.093) / (1 - 0.009733 * 3 - 0.01205 * 24), places=6)
        self.assertAlmostEqual(mc.watermark_kpa(3000.0), 22.16, places=2)
        self.assertAlmostEqual(mc.watermark_kpa(10000.0), 1.1 * (2.246 + 52.39 + 6.756), places=6)
        self.assertAlmostEqual(mc.watermark_kpa(3000.0, 10.0), 17.76, places=2)    # the same resistance in cold soil is wetter
        self.assertLess(mc.watermark_kpa(7999.0), mc.watermark_kpa(8001.0))        # the pieces join in order
        self.assertIsNone(mc.watermark_kpa(None))
        # what the node's pins add is taken off, and open or shorted leads give no figure
        self.assertAlmostEqual(mc.watermark_ohms(share((3000.0 + 40.0) / (1 + 40.0 / 10000.0))), 3000.0, places=2)
        self.assertIsNone(mc.watermark_ohms(share(36000.0)))
        self.assertIsNone(mc.watermark_ohms(share(100.0)))
        self.assertIsNone(mc.watermark_ohms(65535))

    def test_c_header_builds_the_same_bytes(self):
        src = r'''
#include <stdio.h>
#include "fieldnode_packet.h"
int main(void) {
  const uint8_t key[16] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
  fn_reading_t r = {0xBEEF, 4660, 0x5C, FN_F_SHT_OK | FN_F_ALS_OK | FN_F_RAIN, 3087, 26000, 40000, 51234, FN_ALS_CFG(0, 2), 777};
  uint8_t out[FN_PACKET_LEN];
  fn_pack(&r, key, out);
  for (int i = 0; i < FN_PACKET_LEN; i++) printf("%02x", out[i]);
  uint8_t m[15]; for (int i = 0; i < 15; i++) m[i] = (uint8_t)i;
  printf(" %016llx\n", (unsigned long long)fn_siphash24(m, 15, key));
  return 0;
}'''
        d = tempfile.mkdtemp()
        try:
            c, exe = os.path.join(d, "t.c"), os.path.join(d, "t")
            with open(c, "w") as f:
                f.write(src)
            subprocess.run(["cc", "-std=c99", "-Wall", "-Werror", "-I", HEADER_DIR, c, "-o", exe], check=True)
            hexpkt, sip = subprocess.run([exe], check=True, capture_output=True, text=True).stdout.split()
        finally:
            shutil.rmtree(d)
        self.assertEqual(sip, "a129ca6149be45e5")
        want = mc.pack({"node": 0xBEEF, "seq": 4660, "session": 0x5C, "flags": 0x0B, "batt_mv": 3087, "t_raw": 26000,
                        "rh_raw": 40000, "als_raw": 51234, "als_cfg": 8, "tips": 777}, KEY)
        self.assertEqual(hexpkt, want.hex())
        self.assertEqual(mc.unpack(bytes.fromhex(hexpkt), KEY)["tips"], 777)


class Rain(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = mc.open_db(os.path.join(self.dir, "t.db"))

    def tearDown(self):
        self.db.close()
        shutil.rmtree(self.dir)

    def feed(self, ts=1000, **kw):
        res = mc.ingest_packet(self.db, pkt(**kw), KEY, ts, "gw1", -90.0, 8.0)
        self.db.commit()
        return res

    def total(self, node=0x1234):
        return self.db.execute("SELECT rain_tips_total FROM nodes WHERE node=?", (node,)).fetchone()[0]

    def test_first_packet_is_a_baseline(self):
        self.assertEqual(self.feed(seq=500, tips=40), "stored")
        self.assertEqual(self.total(), 0)           # tips before we were listening are not rain "now"

    def test_counts_tips_and_survives_lost_packets(self):
        self.feed(seq=0, tips=0)
        self.feed(seq=1, tips=2)
        self.feed(seq=5, tips=9)                    # packets 2 to 4 never arrived
        self.assertEqual(self.total(), 9)
        rows = [r[0] for r in self.db.execute("SELECT rain_tips FROM readings ORDER BY useq")]
        self.assertEqual(rows, [0, 2, 7])

    def test_duplicate_from_second_gateway(self):
        self.feed(seq=0, tips=0)
        self.assertEqual(self.feed(seq=1, tips=3), "stored")
        self.assertEqual(self.feed(seq=1, tips=3), "dup")
        self.assertEqual(self.total(), 3)

    def test_late_packet_does_not_double_count(self):
        self.feed(seq=0, tips=0)
        self.feed(seq=3, tips=6)
        self.assertEqual(self.feed(seq=2, tips=4), "late")
        self.assertEqual(self.feed(seq=2, tips=4), "dup")
        self.assertEqual(self.total(), 6)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 3)

    def test_counters_wrap(self):
        self.feed(seq=65534, tips=65530)
        self.feed(seq=65535, tips=65534)
        self.assertEqual(self.feed(seq=0, tips=3), "stored")       # both counters wrapped
        self.assertEqual(self.total(), 4 + 5)
        self.assertEqual([r[0] for r in self.db.execute("SELECT useq FROM readings ORDER BY useq")], [65534, 65535, 65536])

    def test_restart_starts_a_new_session(self):
        self.feed(seq=100, tips=50, session=7)
        self.feed(seq=101, tips=52, session=7)
        self.assertEqual(self.feed(seq=0, tips=0, session=9, flags=0x13), "stored")
        self.feed(seq=1, tips=3, session=9)
        self.assertEqual(self.total(), 2 + 0 + 3)
        # a straggler from before the restart is kept but changes nothing
        self.assertEqual(self.feed(seq=99, tips=49, session=7), "late")
        self.assertEqual(self.total(), 5)
        self.assertEqual(self.feed(seq=2, tips=4, session=9), "stored")
        self.assertEqual(self.total(), 6)

    def test_restart_that_draws_the_same_session_byte(self):
        self.feed(seq=0, tips=0, session=7, flags=0x13)
        self.feed(seq=1, tips=0, session=7, flags=0x13)
        # boot packets arriving out of order in the same boot are just late, not a restart
        self.assertEqual(self.feed(seq=0, tips=0, session=7, flags=0x13), "dup")
        for q in range(2, 40):
            self.feed(seq=q, tips=q, session=7)
        self.assertEqual(self.total(), 39)
        # power-cycle, same session byte by chance: boot flag and the sequence back at zero
        self.assertEqual(self.feed(seq=0, tips=0, session=7, flags=0x13), "stored")
        self.assertEqual(self.feed(seq=1, tips=2, session=7, flags=0x13), "stored")
        self.assertEqual(self.total(), 41)
        self.assertEqual(self.db.execute("SELECT sess_no FROM nodes").fetchone()[0], 2)

    def test_restart_seen_late_still_counts_rain_since_boot(self):
        self.feed(seq=10, tips=5, session=7)
        self.feed(seq=40, tips=12, session=9)       # gateway was down across the restart
        self.assertEqual(self.total(), 12)

    def test_bad_packets_are_rejected_and_logged(self):
        self.assertEqual(self.feed(key=bytes(16)), "reject:check")
        res = mc.ingest_packet(self.db, b"\x00" * 5, KEY, 1, "gw1")
        self.assertEqual(res, "reject:length")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM rejects").fetchone()[0], 2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM nodes").fetchone()[0], 0)

    def test_calibration_applies_on_read(self):
        self.feed(seq=0, tips=0)
        self.feed(seq=1, tips=10, ts=2000)
        mc.cmd_set(self.db, 0x1234, {"ml_per_tip": 3.2, "temp_offset_c": -0.5, "lux_factor": 8.0, "name": "Hoop 1"})
        r = self.db.execute("SELECT * FROM v_readings WHERE useq=1").fetchone()
        self.assertAlmostEqual(r["rain_mm"], 10 * 3.2 * 10 / 100)                      # 3.2 mm
        self.assertAlmostEqual(r["temp_c"], mc.sht_temp_c(26000) - 0.5)
        self.assertAlmostEqual(r["lux"], mc.als_lux(1000, 8) * 8.0)
        self.assertEqual(r["name"], "Hoop 1")

    def test_failed_sensor_reads_are_null(self):
        self.feed(seq=0, flags=0)
        r = self.db.execute("SELECT temp_c, rh, lux FROM v_readings").fetchone()
        self.assertEqual(tuple(r), (None, None, None))

    def test_node_without_a_rain_gauge_has_no_rain(self):
        th = mc.F_SHT_OK | mc.F_NO_RAIN                                    # the temperature and humidity build
        self.feed(seq=0, flags=th, node=0x2222)
        self.feed(seq=1, flags=th, node=0x2222, ts=1300)
        self.feed(seq=0)                                                    # a full node beside it
        self.feed(seq=1, tips=4, ts=1300)
        rows = self.db.execute("SELECT rain_tips, rain_mm, lux, temp_c FROM v_readings WHERE node=? ORDER BY useq", (0x2222,)).fetchall()
        self.assertEqual([(r["rain_tips"], r["rain_mm"], r["lux"]) for r in rows], [(None, None, None)] * 2)
        self.assertIsNotNone(rows[0]["temp_c"])
        self.assertEqual(self.total(0x2222), 0)
        by_id = {d["id"]: d for d in mc.latest_rows(self.db, now=1500)}
        self.assertEqual((by_id["2222"]["rain_gauge"], by_id["2222"]["rain_today_mm"], by_id["2222"]["rain_total_mm"]), (False, None, None))
        self.assertTrue(by_id["1234"]["rain_gauge"])
        self.assertAlmostEqual(by_id["1234"]["rain_total_mm"], 4 * 2.95 * 10 / 100)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mc.cmd_status(self.db)
        line = {ln.split()[0]: ln.split() for ln in buf.getvalue().splitlines()[2:]}
        # counting back from the end of a line: gust, mph, cb 2, cb 1, soil F, rssi, batt, rain, lux
        self.assertEqual(line["2222"][-8], "-")                             # rain column: no gauge, so no figure
        self.assertEqual(line["2222"][-9], "-")                             # light column: no sensor
        self.assertEqual(line["1234"][-8], "0.00")                          # the 4 tips were at ts 1300, long before today
        self.assertEqual(line["1234"][-5:], ["-"] * 5)                      # and an air node has no soil or wind figures

    def test_stray_tips_from_a_node_without_a_gauge_are_ignored(self):
        th = mc.F_SHT_OK | mc.F_NO_RAIN
        self.feed(seq=0, flags=th, tips=0)
        self.feed(seq=1, flags=th, tips=7)                                  # must never happen; if it does it is not rain
        self.assertEqual(self.total(), 0)
        self.feed(seq=2, flags=3, tips=9)                                   # reflashed as a full node: counts from here
        self.assertEqual(self.total(), 2)

    def test_soil_node(self):
        share = lambda ohms: int(round(65535.0 * ohms / (ohms + 10000.0)))
        soil = mc.F_SOIL | mc.F_NO_RAIN
        t12 = share(10000.0 * 2.718281828 ** (3950 * (1 / 285.15 - 1 / 298.15)))      # the thermistor at 12 C
        self.feed(seq=0, flags=soil, node=0x5011, t_raw=t12, rh_raw=share(3000), als_raw=0xFFFF, als_cfg=1)
        self.feed(seq=1, flags=soil, node=0x5011, t_raw=t12, rh_raw=share(3200), als_raw=share(9000), als_cfg=1, ts=1300)
        self.feed(seq=0)                                                    # an air node beside it
        rows = self.db.execute("SELECT * FROM v_readings WHERE node=? ORDER BY useq", (0x5011,)).fetchall()
        self.assertEqual([(r["temp_c"], r["rh"], r["lux"], r["rain_mm"]) for r in rows], [(None, None, None, None)] * 2)
        self.assertAlmostEqual(rows[0]["soil_temp_c"], 12.0, places=1)
        self.assertAlmostEqual(rows[0]["soil1_kpa"], mc.watermark_kpa(mc.watermark_ohms(share(3000)), rows[0]["soil_temp_c"]), places=6)
        self.assertTrue(17.0 < rows[0]["soil1_kpa"] < 19.5)                 # about 3 kohm in 12 C soil
        self.assertIsNone(rows[0]["soil2_kpa"])                             # second sensor not connected
        self.assertAlmostEqual(rows[1]["soil2_kpa"], 46.8, delta=0.6)       # 9 kohm in 12 C soil: 1.1 x (2.246 + 36.97 + 3.36)
        air = self.db.execute("SELECT soil_temp_c, soil1_kpa, soil2_kpa, temp_c FROM v_readings WHERE node=?", (0x1234,)).fetchone()
        self.assertEqual(tuple(air)[:3], (None, None, None))
        self.assertIsNotNone(air["temp_c"])
        mc.cmd_set(self.db, 0x5011, {"temp_offset_c": -0.5})                # the node's temperature offset applies to soil temperature
        self.assertAlmostEqual(self.db.execute("SELECT soil_temp_c FROM v_readings WHERE node=? AND useq=0", (0x5011,)).fetchone()[0],
                               rows[0]["soil_temp_c"] - 0.5, places=6)
        by_id = {d["id"]: d for d in mc.latest_rows(self.db, now=1500)}
        self.assertEqual((by_id["5011"]["kind"], by_id["5011"]["rain_gauge"], by_id["5011"]["rain_today_mm"]), ("soil", False, None))
        self.assertAlmostEqual(by_id["5011"]["soil2_kpa"], rows[1]["soil2_kpa"])
        self.assertEqual(by_id["1234"]["kind"], "air")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mc.cmd_status(self.db)
        line = {ln.split()[0]: ln.split() for ln in buf.getvalue().splitlines()[2:]}
        self.assertEqual(line["5011"][-5], f"{rows[0]['soil_temp_c'] * 9 / 5 + 32 - 0.9:.1f}")
        self.assertEqual(line["5011"][-4:-2], [f"{rows[1]['soil1_kpa']:.0f}", f"{rows[1]['soil2_kpa']:.0f}"])
        self.assertEqual(line["5011"][-9:-7], ["-", "-"])                   # no light, no rain
        self.assertEqual(line["5011"][-2:], ["-", "-"])                     # no wind

    def test_wind_node(self):
        w = mc.F_WIND | mc.F_NO_RAIN

        def feed(seq, turns, gust, ts, **kw):
            return self.feed(seq=seq, flags=w | kw.pop("more", 0), node=0x7001, tips=turns, als_raw=gust, als_cfg=mc.WIND_FORMAT,
                             t_raw=0, rh_raw=0, ts=ts, **kw)

        feed(0, 500, 4, 1000)                                               # first packet: a baseline, no wind figure yet
        feed(1, 1400, 21, 1300)                                             # 900 turns in 300 s, and 21 turns in the best 3 s
        feed(3, 2000, 9, 1900)                                              # packet 2 was lost: 600 turns over 600 s
        rows = self.db.execute("SELECT * FROM v_readings WHERE node=? ORDER BY useq", (0x7001,)).fetchall()
        raw = self.db.execute("SELECT wind_turns, wind_span_s, gust_turns, rain_tips FROM readings WHERE node=? ORDER BY useq", (0x7001,)).fetchall()
        self.assertEqual([tuple(r) for r in raw], [(None, None, 4, None), (900, 300, 21, None), (600, 600, 9, None)])
        self.assertIsNone(rows[0]["wind_ms"])
        self.assertAlmostEqual(rows[1]["wind_ms"], 900 * 0.94 / 300)        # 2.82 m/s
        self.assertAlmostEqual(rows[1]["gust_ms"], 21 * 0.94 / 3)           # 6.58 m/s
        self.assertAlmostEqual(rows[2]["wind_ms"], 600 * 0.94 / 600)
        self.assertEqual([(r["temp_c"], r["rh"], r["lux"], r["rain_mm"], r["soil1_kpa"]) for r in rows], [(None,) * 5] * 3)
        self.assertEqual(self.total(0x7001), 0)                             # turns are never rain
        mc.cmd_set(self.db, 0x7001, {"wind_m_per_turn": 1.0})               # calibration re-scales the whole history
        self.assertAlmostEqual(self.db.execute("SELECT wind_ms FROM v_readings WHERE node=? AND useq=1", (0x7001,)).fetchone()[0], 3.0)
        feed(0, 12, 6, 2000, session=8, more=mc.F_BOOT)                     # the node restarted: its count began again
        feed(1, 62, 8, 2010, session=8, more=mc.F_BOOT)                     # 50 turns in the next 10 s
        raw = self.db.execute("SELECT wind_turns, wind_span_s FROM readings WHERE node=? ORDER BY id DESC LIMIT 2", (0x7001,)).fetchall()
        self.assertEqual([tuple(r) for r in raw], [(50, 10), (None, None)])
        feed(2, 100, 0, 2010 + 4000, session=8)                             # heard again after more than half an hour: no figure
        self.assertEqual(tuple(self.db.execute("SELECT wind_turns, gust_turns FROM readings ORDER BY id DESC LIMIT 1").fetchone()), (None, 0))
        self.feed(seq=0)                                                    # an air node beside it
        self.feed(seq=0, flags=mc.F_SOIL | mc.F_NO_RAIN, node=0x5011, als_cfg=mc.SOIL_FORMAT)   # and a soil node: the same flag bit
        by_id = {d["id"]: d for d in mc.latest_rows(self.db, now=7000)}
        self.assertEqual([by_id[k]["kind"] for k in ("7001", "1234", "5011")], ["wind", "air", "soil"])
        self.assertEqual((by_id["7001"]["rain_gauge"], by_id["7001"]["wind_ms"], by_id["7001"]["gust_ms"]), (False, None, 0.0))
        feed(3, 400, 30, 6310, session=8)                                   # 300 turns in 300 s at 1.0 m a turn: 1 m/s, gust 10 m/s
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mc.cmd_status(self.db)
        line = {ln.split()[0]: ln.split() for ln in buf.getvalue().splitlines()[2:]}
        self.assertEqual(line["7001"][-2:], [f"{1.0 * mc.MPH:.1f}", f"{10.0 * mc.MPH:.1f}"])       # 2.2 and 22.4 mph
        self.assertEqual(line["7001"][-5:-2], ["-", "-", "-"])              # no soil figures
        self.assertEqual(line["7001"][-9:-7], ["-", "-"])                   # no light, no rain

    def test_soil_node_with_no_thermistor_assumes_24_degrees(self):
        share = lambda ohms: int(round(65535.0 * ohms / (ohms + 10000.0)))
        self.feed(seq=0, flags=mc.F_SOIL | mc.F_NO_RAIN, t_raw=0xFFFF, rh_raw=share(3000), als_raw=0xFFFF, als_cfg=1)
        r = self.db.execute("SELECT soil_temp_c, soil1_kpa FROM v_readings").fetchone()
        self.assertIsNone(r["soil_temp_c"])
        self.assertAlmostEqual(r["soil1_kpa"], mc.watermark_kpa(mc.watermark_ohms(share(3000)), 24.0), places=6)

    def test_an_older_database_is_brought_up_to_date(self):
        old = os.path.join(self.dir, "old.db")
        db = mc.sqlite3.connect(old)
        db.executescript("""
            CREATE TABLE nodes (node INTEGER PRIMARY KEY, name TEXT, zone TEXT, lat REAL, lon REAL, note TEXT,
              ml_per_tip REAL NOT NULL DEFAULT 2.95, funnel_cm2 REAL NOT NULL DEFAULT 100.0, lux_factor REAL NOT NULL DEFAULT 10.0,
              temp_offset_c REAL NOT NULL DEFAULT 0.0, rh_offset REAL NOT NULL DEFAULT 0.0, first_seen INTEGER, last_seen INTEGER,
              session INTEGER, prev_session INTEGER, sess_no INTEGER NOT NULL DEFAULT 0, last_useq INTEGER, last_tips INTEGER,
              rain_tips_total INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE readings (id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, node INTEGER NOT NULL, sess_no INTEGER NOT NULL,
              useq INTEGER NOT NULL, flags INTEGER, batt_mv INTEGER, t_raw INTEGER, rh_raw INTEGER, als_raw INTEGER, als_cfg INTEGER,
              tips INTEGER, rain_tips INTEGER, temp_c REAL, rh REAL, lux_sensor REAL, rssi REAL, snr REAL, gw TEXT,
              UNIQUE (node, sess_no, useq));
            CREATE VIEW v_readings AS SELECT r.id, r.ts, r.node, r.temp_c FROM readings r JOIN nodes n ON n.node = r.node;
            INSERT INTO nodes (node, first_seen, last_seen, session, sess_no, last_useq, last_tips) VALUES (4660, 900, 900, 7, 1, 0, 0);
            INSERT INTO readings (ts, node, sess_no, useq, flags, batt_mv, temp_c, rh) VALUES (900, 4660, 1, 0, 3, 3100, 21.5, 60.0);
        """)
        db.commit()
        db.close()
        db = mc.open_db(old)
        try:
            r = db.execute("SELECT temp_c, rh, soil_temp_c, soil1_kpa, soil2_kpa, batt_v FROM v_readings").fetchone()
            self.assertEqual(tuple(r), (21.5, 60.0, None, None, None, 3.1))        # the old reading is intact, the view is the new one
            self.assertEqual(mc.ingest_packet(db, pkt(seq=1, flags=mc.F_SOIL, node=0x5011, als_cfg=1), KEY, 1000, "gw1"), "stored")
            wind = dict(flags=mc.F_WIND | mc.F_NO_RAIN, node=0x7001, als_cfg=mc.WIND_FORMAT, als_raw=6)
            mc.ingest_packet(db, pkt(seq=0, tips=0, **wind), KEY, 1000, "gw1")
            mc.ingest_packet(db, pkt(seq=1, tips=300, **wind), KEY, 1300, "gw1")
            r = db.execute("SELECT wind_ms, gust_ms FROM v_readings WHERE node=? ORDER BY id DESC", (0x7001,)).fetchone()
            self.assertAlmostEqual(r["wind_ms"], 0.94)                             # the wind columns and the node's default arrived too
            self.assertAlmostEqual(r["gust_ms"], 6 * 0.94 / 3)
            db.commit()
        finally:
            db.close()
        mc.open_db(old).close()                                             # and opening it again changes nothing

    def test_latest_rows_hides_test_nodes(self):
        self.feed(seq=0)
        self.feed(seq=0, node=mc.TEST_LO + 1)
        self.assertEqual([d["id"] for d in mc.latest_rows(self.db, now=1500)], ["1234"])
        self.assertEqual(len(mc.latest_rows(self.db, include_test=True, now=1500)), 2)
        self.assertEqual(mc.purge_test(self.db), 1)


class Http(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ing = mc.Ingest(mc.open_db(os.path.join(self.dir, "t.db")), KEY, "tok-0123456789abcdefghij")
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), mc.make_handler(self.ing))
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.ing.db.close()
        shutil.rmtree(self.dir)

    def post(self, body, token="tok-0123456789abcdefghij", raw=None):
        req = urllib.request.Request(self.url + "/ingest", data=raw if raw is not None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_ingest_and_health(self):
        body = {"gw": "gw1", "up": 60, "wifi": -61, "rxn": 2,
                "rx": [{"p": pkt(seq=0).hex(), "rssi": -97.5, "snr": 8.25, "age": 4000},
                       {"p": pkt(seq=1, tips=2).hex(), "rssi": -96.0, "snr": 9.0, "age": 0},
                       {"p": "zz"}, {"p": pkt(key=bytes(16)).hex()}]}
        code, ans = self.post(body)
        self.assertEqual((code, ans["stored"], ans["rejected"]), (200, 2, 2))
        code, ans = self.post(body)
        self.assertEqual((ans["stored"], ans["dup"]), (0, 2))
        with urllib.request.urlopen(self.url + "/health", timeout=5) as r:
            h = json.loads(r.read())
        self.assertEqual(h["nodes"], 1)
        row = self.ing.db.execute("SELECT rssi, gw FROM readings WHERE useq=0").fetchone()
        self.assertEqual(tuple(row), (-97.5, "gw1"))
        ts = [r[0] for r in self.ing.db.execute("SELECT ts FROM readings ORDER BY useq")]
        self.assertEqual(ts[1] - ts[0], 4)          # the gateway's "age" back-dates a queued packet
        self.assertEqual(self.ing.db.execute("SELECT posts FROM gateways").fetchone()[0], 2)

    def test_heartbeat_with_no_packets(self):
        code, ans = self.post({"gw": "gw1", "up": 5, "wifi": -70, "rxn": 0, "rx": []})
        self.assertEqual((code, ans["stored"]), (200, 0))

    def test_auth_and_bad_bodies(self):
        self.assertEqual(self.post({"rx": []}, token="wrong")[0], 401)
        self.assertEqual(self.post(None, raw=b"not json")[0], 400)
        self.assertEqual(self.post(None, raw=b"[1,2]")[0], 400)
        self.assertEqual(self.ing.db.execute("SELECT COUNT(*) FROM gateways").fetchone()[0], 0)

    def test_simulate_helper(self):
        ans = mc.simulate(self.url + "/ingest", "tok-0123456789abcdefghij", KEY, nodes=2, count=3, rain=True)
        self.assertEqual(sum(a["stored"] for a in ans), 6)
        rows = mc.latest_rows(self.ing.db, include_test=True)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["rain_total_mm"] > 0 for r in rows))

    def test_simulate_soil_nodes(self):
        mc.simulate(self.url + "/ingest", "tok-0123456789abcdefghij", KEY, nodes=2, count=3, soil=True)
        rows = mc.latest_rows(self.ing.db, include_test=True)
        self.assertEqual([r["kind"] for r in rows], ["soil", "soil"])
        self.assertTrue(all(10.0 < r["soil_temp_c"] < 14.0 and 15.0 < r["soil1_kpa"] < 25.0 for r in rows))
        self.assertEqual([r["soil2_kpa"] is None for r in rows], [False, True])
        self.assertTrue(all(r.get("temp_c") is None and r["rain_total_mm"] is None for r in rows))

    def test_simulate_wind_nodes(self):
        mc.simulate(self.url + "/ingest", "tok-0123456789abcdefghij", KEY, nodes=2, count=4, wind=True)
        rows = mc.latest_rows(self.ing.db, include_test=True)
        self.assertEqual([r["kind"] for r in rows], ["wind", "wind"])
        self.assertTrue(all(1.0 < r["wind_ms"] < 6.0 for r in rows))        # three turns in about a second
        self.assertTrue(all(abs(r["gust_ms"] - 12 * 0.94 / 3) < 1e-9 for r in rows))
        self.assertTrue(all(r.get("temp_c") is None and r["rain_total_mm"] is None for r in rows))

    def test_simulate_temperature_and_humidity_nodes(self):
        mc.simulate(self.url + "/ingest", "tok-0123456789abcdefghij", KEY, nodes=2, count=3, th=True)
        rows = mc.latest_rows(self.ing.db, include_test=True)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["rain_gauge"] is False and r["rain_total_mm"] is None and r["lux"] is None for r in rows))
        self.assertTrue(all(r["temp_c"] is not None for r in rows))


if __name__ == "__main__":
    unittest.main(verbosity=1)
