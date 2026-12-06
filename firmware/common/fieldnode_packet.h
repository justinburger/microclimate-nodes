// Field node radio packet. Shared by the node firmware, the gateway firmware and the host tests.
// The same layout is decoded by server/microclimate.py on Hermes: change both together.
//
// 22 bytes, little-endian:
//   0      version (0xA1)
//   1-2    node id
//   3-4    sequence number, +1 per packet, wraps
//   5      session: a random byte chosen at power-up (tells the server the counters restarted)
//   6      flags
//   7-8    battery, millivolts
//   9-10   SHT4x temperature, raw ticks      (degC = -45 + 175 * ticks / 65535)
//   11-12  SHT4x humidity, raw ticks         (%RH  =  -6 + 125 * ticks / 65535)
//   13-14  VEML7700 ALS, raw counts
//   15     VEML7700 setting: bits 0-1 gain index, bits 2-4 integration-time index
//   16-17  bucket tips since power-up, wraps
//   18-21  message check: low 4 bytes of SipHash-2-4(network key, bytes 0-17)
//
// The node sends raw values. Calibration (mL per tip, window factor, offsets) lives on the server.
//
// A soil node (flag FN_F_SOIL) keeps the same 22 bytes and uses the sensor fields for its own readings.
// Each is the share of the supply voltage across the sensor when it is in series with a 10 kohm
// resistor, 0..65535, so resistance = 10 kohm * share / (65535 - share). 65535 = nothing connected.
//   9-10   soil thermistor (10 kohm NTC, B 3950)
//   11-12  Watermark sensor 1
//   13-14  Watermark sensor 2
//   15     FN_SOIL_FORMAT
//   16-17  0
#pragma once
#include <stddef.h>
#include <stdint.h>

#define FN_VERSION 0xA1
#define FN_PACKET_LEN 22
#define FN_BODY_LEN 18

// Radio settings, both ends. 918.0 MHz sits in the gap between the LoRaWAN US915 uplink and
// downlink channels. 500 kHz bandwidth is what makes a fixed (non-hopping) channel legal
// under FCC 15.247.
#define FN_FREQ_HZ 918000000UL
#define FN_BW_KHZ 500
#define FN_SF 9
#define FN_CR_DENOM 5 // coding rate 4/5
#define FN_PREAMBLE 8
#define FN_SYNC_WORD 0x12 // LoRa "private network" sync word

// flags
#define FN_F_SHT_OK 0x01  // temperature/humidity read succeeded
#define FN_F_ALS_OK 0x02  // light read succeeded
#define FN_F_HEATER 0x04  // the SHT4x heater was pulsed after this reading
#define FN_F_RAIN 0x08    // the bucket tipped since the previous packet
#define FN_F_BOOT 0x10    // one of the first packets after power-up
#define FN_F_HALL_HI 0x20 // Hall switch output level right now
#define FN_F_NO_RAIN 0x40 // this node has no rain gauge (temperature and humidity build): its tip count stays 0
#define FN_F_SOIL 0x80    // soil node: bytes 9-15 carry soil readings (see above), and FN_F_SHT_OK / FN_F_ALS_OK stay clear
//
// A wind node shares that flag bit, the last one there was, and is told apart by byte 15. It also sets
// FN_F_NO_RAIN, and FN_F_SHT_OK / FN_F_ALS_OK stay clear.
//   9-12   0
//   13-14  the most turns of the rotor in any FN_WIND_GUST_S seconds since the previous packet (the gust)
//   15     FN_WIND_FORMAT
//   16-17  turns of the rotor since power-up: a running count, like the bucket's tips, so a lost packet loses no wind
#define FN_F_WIND FN_F_SOIL // the same bit: byte 15 says which kind of node sent the packet

#define FN_SOIL_FORMAT 1    // byte 15 of a soil node's packet
#define FN_SOIL_OPEN 0xFFFF // a soil reading with nothing connected
#define FN_WIND_FORMAT 2    // byte 15 of a wind node's packet
#define FN_WIND_GUST_S 3    // length of the gust window, seconds

// VEML7700 setting indexes used in byte 15
//   gain index: 0 = x1/8, 1 = x1/4, 2 = x1, 3 = x2
//   time index: 0 = 25 ms, 1 = 50, 2 = 100, 3 = 200, 4 = 400, 5 = 800
#define FN_ALS_CFG(gain_idx, it_idx) ((uint8_t)(((gain_idx)&0x03) | (((it_idx)&0x07) << 2)))

typedef struct {
  uint16_t node;
  uint16_t seq;
  uint8_t session;
  uint8_t flags;
  uint16_t batt_mv;
  uint16_t t_raw;
  uint16_t rh_raw;
  uint16_t als_raw;
  uint8_t als_cfg;
  uint16_t tips;
} fn_reading_t;

static inline void fn_put16(uint8_t *p, uint16_t v) {
  p[0] = (uint8_t)(v & 0xFF);
  p[1] = (uint8_t)(v >> 8);
}

static inline uint64_t fn_rotl64(uint64_t x, int b) { return (x << b) | (x >> (64 - b)); }

static inline uint64_t fn_le64(const uint8_t *p) {
  uint64_t v = 0;
  for (int i = 7; i >= 0; i--) v = (v << 8) | p[i];
  return v;
}

#define FN_SIPROUND                                                                                \
  do {                                                                                             \
    v0 += v1; v1 = fn_rotl64(v1, 13); v1 ^= v0; v0 = fn_rotl64(v0, 32);                            \
    v2 += v3; v3 = fn_rotl64(v3, 16); v3 ^= v2;                                                    \
    v0 += v3; v3 = fn_rotl64(v3, 21); v3 ^= v0;                                                    \
    v2 += v1; v1 = fn_rotl64(v1, 17); v1 ^= v2; v2 = fn_rotl64(v2, 32);                            \
  } while (0)

// SipHash-2-4, 128-bit key, 64-bit result (Aumasson and Bernstein).
static inline uint64_t fn_siphash24(const uint8_t *in, size_t len, const uint8_t key[16]) {
  uint64_t k0 = fn_le64(key), k1 = fn_le64(key + 8);
  uint64_t v0 = 0x736f6d6570736575ULL ^ k0, v1 = 0x646f72616e646f6dULL ^ k1;
  uint64_t v2 = 0x6c7967656e657261ULL ^ k0, v3 = 0x7465646279746573ULL ^ k1;
  const uint8_t *end = in + (len - (len % 8));
  uint64_t b = ((uint64_t)len) << 56;
  for (; in != end; in += 8) {
    uint64_t m = fn_le64(in);
    v3 ^= m;
    FN_SIPROUND;
    FN_SIPROUND;
    v0 ^= m;
  }
  for (size_t i = 0; i < (len % 8); i++) b |= ((uint64_t)in[i]) << (8 * i);
  v3 ^= b;
  FN_SIPROUND;
  FN_SIPROUND;
  v0 ^= b;
  v2 ^= 0xff;
  FN_SIPROUND;
  FN_SIPROUND;
  FN_SIPROUND;
  FN_SIPROUND;
  return v0 ^ v1 ^ v2 ^ v3;
}

// Build the 22-byte packet.
static inline void fn_pack(const fn_reading_t *r, const uint8_t key[16], uint8_t out[FN_PACKET_LEN]) {
  out[0] = FN_VERSION;
  fn_put16(out + 1, r->node);
  fn_put16(out + 3, r->seq);
  out[5] = r->session;
  out[6] = r->flags;
  fn_put16(out + 7, r->batt_mv);
  fn_put16(out + 9, r->t_raw);
  fn_put16(out + 11, r->rh_raw);
  fn_put16(out + 13, r->als_raw);
  out[15] = r->als_cfg;
  fn_put16(out + 16, r->tips);
  uint64_t mac = fn_siphash24(out, FN_BODY_LEN, key);
  for (int i = 0; i < 4; i++) out[FN_BODY_LEN + i] = (uint8_t)(mac >> (8 * i));
}
