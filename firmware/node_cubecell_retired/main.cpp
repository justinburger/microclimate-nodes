// Field node firmware: Heltec CubeCell HTCC-AB01 V2.
//
// Every five minutes: wake, read temperature/humidity and light, send one 22-byte LoRa
// packet, sleep. The Hall switch on the tipping bucket wakes the board on every tip, so tips
// are counted while asleep. While it is raining the node reports every minute.
//
// Wiring (see the build guide):
//   Vext  -> both sensor boards V+ (switched off between readings)
//   SDA/SCL -> SHT41 (0x44) and VEML7700 (0x10)
//   VDD   -> Hall switch VCC (always on)      GPIO3 <- Hall switch OUT
//   battery socket <- 2 x AA through a 1N5817 diode
//
// Build:  ../.venv/bin/pio run            Flash:  ../.venv/bin/pio run -t upload
#include "Arduino.h"
#include "LoRaWan_APP.h"
#include <Wire.h>

#include "fieldnode_packet.h"
#if defined(FN_USE_EXAMPLE_SECRETS)
#include "secrets.example.h" // compile check only: packets built with this key are rejected
#else
#include "secrets.h" // run firmware/get_secrets.sh to create it
#endif

// ---- settings ---------------------------------------------------------------
#define FW_VERSION 1
#define REPORT_S 300      // normal reporting interval
#define RAIN_REPORT_S 60  // interval while the bucket is tipping
#define JITTER_MS 8000    // random extra delay so nodes do not stay in step and collide
#define BOOT_PACKETS 3    // quick packets after power-up, 10 s apart, so a new node shows up fast
#define TX_DBM 14         // raise toward 20 if the range test needs it
#define HALL_PIN GPIO3
#define SHT_ADDR 0x44
#define ALS_ADDR 0x10
#define RH_WET_TICKS 54000 // about 97 %RH
#define WET_RUN 6          // this many wet readings in a row before a heater pulse...
#define HEAT_EVERY 12      // ...and at most one pulse per this many reports

#ifndef LoraWan_RGB
#define LoraWan_RGB 0
#endif

static const uint8_t NETWORK_KEY[16] = FN_NETWORK_KEY;

// ---- state ------------------------------------------------------------------
static volatile uint16_t g_tips;      // bucket tips since power-up
static volatile uint8_t g_hall_level; // last Hall output level seen
static volatile bool g_due;           // the report timer fired
static volatile bool g_tx_busy;
static uint32_t g_tx_started_ms;
static TimerEvent_t g_timer;
static RadioEvents_t g_radio_events;

static uint16_t g_node, g_seq, g_last_tips, g_last_heat_seq;
static uint8_t g_session, g_boot_left = BOOT_PACKETS, g_wet_run, g_als_gain;

// ---- bucket -----------------------------------------------------------------
// The Hall switch output changes level each time the bucket tips. Counting only real level
// changes makes this immune to a repeated or spurious interrupt.
static void onHall(void) {
  uint8_t level = digitalRead(HALL_PIN);
  if (level != g_hall_level) {
    g_hall_level = level;
    g_tips++;
  }
}

// ---- sensors ----------------------------------------------------------------
static uint8_t crc8(const uint8_t *d, uint8_t n) {
  uint8_t c = 0xFF;
  for (uint8_t i = 0; i < n; i++) {
    c ^= d[i];
    for (uint8_t b = 0; b < 8; b++) c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0x31) : (uint8_t)(c << 1);
  }
  return c;
}

// Send a one-byte SHT4x command, wait, read temperature and humidity ticks.
static bool sht_command(uint8_t cmd, uint16_t wait_ms, uint16_t *t, uint16_t *rh) {
  Wire.beginTransmission((uint8_t)SHT_ADDR);
  Wire.write(cmd);
  if (Wire.endTransmission() != 0) return false;
  delay(wait_ms);
  if (Wire.requestFrom((uint8_t)SHT_ADDR, (uint8_t)6) != 6) return false;
  uint8_t b[6];
  for (uint8_t i = 0; i < 6; i++) b[i] = Wire.read();
  if (crc8(b, 2) != b[2] || crc8(b + 3, 2) != b[5]) return false;
  *t = (uint16_t)((b[0] << 8) | b[1]);
  *rh = (uint16_t)((b[3] << 8) | b[4]);
  return true;
}

static bool als_write(uint8_t reg, uint16_t v) {
  Wire.beginTransmission((uint8_t)ALS_ADDR);
  Wire.write(reg);
  Wire.write((uint8_t)(v & 0xFF));
  Wire.write((uint8_t)(v >> 8));
  return Wire.endTransmission() == 0;
}

static bool als_read(uint8_t reg, uint16_t *v) {
  Wire.beginTransmission((uint8_t)ALS_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((uint8_t)ALS_ADDR, (uint8_t)2) != 2) return false;
  uint8_t lo = Wire.read(), hi = Wire.read();
  *v = (uint16_t)(lo | (hi << 8));
  return true;
}

// VEML7700 register codes for our gain index (x1/8, x1/4, x1, x2). Integration is fixed at 100 ms.
static const uint8_t ALS_GAIN_BITS[4] = {2, 3, 0, 1};
#define ALS_IT_INDEX 2 // 100 ms, register code 0
#define ALS_IT_MS 100

static bool als_measure(uint8_t gain_idx, uint16_t *raw) {
  uint16_t conf = (uint16_t)(ALS_GAIN_BITS[gain_idx] << 11); // IT code 0 = 100 ms, shutdown bit clear
  if (!als_write(0x00, conf)) return false;
  als_write(0x03, 0x0000); // power saving mode off
  delay(5 + ALS_IT_MS + ALS_IT_MS / 2);
  bool ok = als_read(0x04, raw);
  als_write(0x00, conf | 0x0001); // shut down
  return ok;
}

// Light: stay on the low gain in daylight and switch to the high gain when it gets dim.
static bool read_light(uint16_t *raw, uint8_t *cfg) {
  bool ok = als_measure(g_als_gain, raw);
  if (ok && g_als_gain == 0 && *raw < 600) {
    g_als_gain = 3;
    ok = als_measure(g_als_gain, raw);
  } else if (ok && g_als_gain == 3 && *raw > 30000) {
    g_als_gain = 0;
    ok = als_measure(g_als_gain, raw);
  }
  *cfg = FN_ALS_CFG(g_als_gain, ALS_IT_INDEX);
  return ok;
}

// ---- radio ------------------------------------------------------------------
static void onTxDone(void) {
  Radio.Sleep();
  g_tx_busy = false;
}

static void onTxTimeout(void) {
  Radio.Sleep();
  g_tx_busy = false;
}

static void radio_config(void) {
  Radio.SetChannel(FN_FREQ_HZ);
  Radio.SetTxConfig(MODEM_LORA, TX_DBM, 0, (FN_BW_KHZ == 500) ? 2 : (FN_BW_KHZ == 250) ? 1 : 0, FN_SF,
                    FN_CR_DENOM - 4, FN_PREAMBLE, false, true, 0, 0, false, 3000);
}

static void onTimer(void) { g_due = true; }

static void schedule(uint32_t ms) {
  TimerSetValue(&g_timer, ms);
  TimerStart(&g_timer);
}

// ---- one report -------------------------------------------------------------
static void report(void) {
  fn_reading_t r;
  memset(&r, 0, sizeof(r));
  r.node = g_node;
  r.seq = g_seq;
  r.session = g_session;
  r.tips = g_tips;
  r.batt_mv = getBatteryVoltage();

  bool rained = (r.tips != g_last_tips);
  g_last_tips = r.tips;
  if (rained) r.flags |= FN_F_RAIN;
  if (g_hall_level) r.flags |= FN_F_HALL_HI;
  if (g_boot_left) r.flags |= FN_F_BOOT;

  digitalWrite(Vext, LOW); // sensor power on
  delay(15);
  Wire.begin();
  if (sht_command(0xFD, 10, &r.t_raw, &r.rh_raw)) { // high-precision measurement
    r.flags |= FN_F_SHT_OK;
    g_wet_run = (r.rh_raw > RH_WET_TICKS) ? (uint8_t)(g_wet_run + 1) : 0;
  }
  if (read_light(&r.als_raw, &r.als_cfg)) r.flags |= FN_F_ALS_OK;
  // After a long run of saturated readings, pulse the sensor's heater (110 mW, 0.1 s) to drive
  // condensation off. It runs after the measurement, so this reading is not affected.
  if (g_wet_run >= WET_RUN && (uint16_t)(g_seq - g_last_heat_seq) >= HEAT_EVERY) {
    uint16_t t, rh;
    sht_command(0x24, 130, &t, &rh);
    r.flags |= FN_F_HEATER;
    g_last_heat_seq = g_seq;
    g_wet_run = 0;
  }
  Wire.end();
  digitalWrite(Vext, HIGH); // sensor power off

  uint8_t pkt[FN_PACKET_LEN];
  fn_pack(&r, NETWORK_KEY, pkt);
  radio_config();
  g_tx_busy = true;
  g_tx_started_ms = millis();
  Radio.Send(pkt, FN_PACKET_LEN);
  g_seq++;

  uint32_t next_ms;
  if (g_boot_left) {
    g_boot_left--;
    next_ms = 10000;
  } else {
    next_ms = (uint32_t)(rained ? RAIN_REPORT_S : REPORT_S) * 1000UL;
  }
  schedule(next_ms + (uint32_t)random(0, JITTER_MS));
}

// ---- Arduino entry points ---------------------------------------------------
void setup() {
  Serial.begin(115200);
  pinMode(Vext, OUTPUT);
  digitalWrite(Vext, HIGH);

  uint64_t chip = getID();
#ifdef FN_NODE_ID
  g_node = (uint16_t)(FN_NODE_ID);
#else
  g_node = (uint16_t)(chip ^ (chip >> 16) ^ (chip >> 32) ^ (chip >> 48));
#endif
  if (g_node == 0 || g_node >= 0xFF00) g_node ^= 0x5A5A; // 0 and 0xFF00+ are reserved (test nodes)

  g_radio_events.TxDone = onTxDone;
  g_radio_events.TxTimeout = onTxTimeout;
  Radio.Init(&g_radio_events);
  radio_config();
  // The session byte must differ from one power-up to the next, so take it from radio noise.
  uint32_t noise = Radio.Random();
  Radio.Sleep();
  randomSeed(noise ^ (uint32_t)chip ^ getBatteryVoltage());
  g_session = (uint8_t)random(0, 256);

  pinMode(HALL_PIN, INPUT);
  g_hall_level = digitalRead(HALL_PIN);
  attachInterrupt(HALL_PIN, onHall, BOTH);

  Serial.printf("FIELDNODE fw %d  node %04X  chip %04X%08X  session %02X\r\n", FW_VERSION, g_node,
                (uint32_t)(chip >> 32), (uint32_t)chip, g_session);
  delay(20);

  TimerInit(&g_timer, onTimer);
  schedule(2000);
}

void loop() {
  if (g_tx_busy) {
    Radio.IrqProcess();
    if (millis() - g_tx_started_ms > 5000) { // never wait on the radio for ever
      Radio.Sleep();
      g_tx_busy = false;
    }
    return;
  }
  if (g_due) {
    g_due = false;
    report();
    return;
  }
  lowPowerHandler(); // deep sleep until the timer or the Hall switch wakes us
}
