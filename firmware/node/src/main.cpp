// Field node firmware: Heltec Mesh Node T114 Rev. 2.0 (nRF52840 + SX1262).
//
// Every five minutes: wake, read temperature/humidity and light, send one 22-byte LoRa
// packet, sleep. The tipping bucket's Hall switch holds its level between tips, so the node
// looks at it four times a second and counts every change. While it is raining the node
// reports every minute.
//
// Wiring (see the build guide). Pin names are the ones printed on the back of the board:
//   Ve    -> both sensor boards V+ (switched off between readings)
//   0.16  -> SDA, 0.13 -> SCL of the SHT41 (0x44) and VEML7700 (0x10)
//   3V3   -> Hall switch VCC (always on)        1.01 <- Hall switch OUT
//   battery plug <- 2 x AA through a 1N5817 diode
//
// Build:  ../.venv/bin/pio run            Flash:  ../.venv/bin/python ../flash_node.py node
// (flash_node.py takes the environment name and explains why a Mac needs the RST button pressed)
//
// Temperature and humidity node (no rain gauge, no light sensor): build the node_th
// environment instead, ../.venv/bin/pio run -e node_th -t upload. It defines FN_TH_ONLY,
// which leaves the Hall pin and the light sensor alone and sets FN_F_NO_RAIN in every packet.
//
// Soil node (two Watermark 200SS sensors and a 10 kohm soil thermistor, no air sensors): build the
// node_soil environment, ../.venv/bin/pio run -e node_soil -t upload. It defines FN_SOIL. A pin
// header in holes 9 to 13 of row P2 carries three 10 kohm resistors:
//   hole 9  (1.13) --10k-- hole 10 (0.31) -> Watermark 2          its other wire -> 0.16
//   hole 11 (0.29) --10k-- hole 12 (0.30) --10k-- hole 13 (0.28)
//   hole 11 -> thermistor, its other wire -> 0.13     hole 13 -> Watermark 1, its other wire -> 0.08
// Nothing connects to ground: every sensor hangs between two pins, so each can be read with the
// current flowing one way and then the other, and left unconnected while the others are read.
//
// Wind node (a cup rotor and a reed switch, no other sensors): build the node_wind environment,
// ../.venv/bin/pio run -e node_wind -t upload. It defines FN_WIND. The reed switch goes between 1.01
// and GND, and a 1 Mohm resistor between 1.01 and 3V3. Every closing of the reed is one turn of the
// rotor. The packet carries the running count of turns and the most turns in any 3 seconds since
// the last packet (the gust); the server turns both into speeds.
//
// First run on a board on 2026-12-11 (the node_th build, no sensor wired): it starts, the radio
// answers, and the server accepts its packets through the gateway. The sensors, sleep current
// and radio range have not been measured on hardware, and the other builds have not run.
#include <Arduino.h>
#include <Adafruit_TinyUSB.h> // USB serial for the bench
#include <RadioLib.h>
#include <SPI.h>
#include <Wire.h>

#include "nrf_gpio.h"

#include "fieldnode_packet.h"
#if defined(FN_USE_EXAMPLE_SECRETS)
#include "secrets.example.h" // compile check only: packets built with this key are rejected
#else
#include "secrets.h" // run firmware/get_secrets.sh to create it
#endif

#if defined(FN_SOIL) && !defined(FN_TH_ONLY)
#define FN_TH_ONLY // a soil node has no rain gauge and no light sensor either
#endif
#if defined(FN_WIND) && !defined(FN_TH_ONLY)
#define FN_TH_ONLY // nor has a wind node
#endif

// ---- settings ---------------------------------------------------------------
#define FW_VERSION 2
#define REPORT_S 300      // normal reporting interval
#define RAIN_REPORT_S 60  // interval while the bucket is tipping
#define JITTER_MS 8000    // random extra delay so nodes do not stay in step and collide
#define BOOT_PACKETS 3    // quick packets after power-up, 10 s apart, so a new node shows up fast
#define TX_DBM 14         // raise toward 20 if the range test needs it
#if defined(FN_WIND)
#define POLL_MS 1000      // the gust is built from one-second counts of the rotor's turns
#define WIND_OPEN_TICKS 2 // a closing of the reed counts only if it had been open this long (1/1024 s each)...
#define WIND_LOCK_TICKS 8 // ...and the last counted closing is this old: no rotor reaches 128 turns a second
#elif defined(FN_TH_ONLY)
#define POLL_MS 5000      // nothing to watch between reports: wake only to feed the watchdog
#else
#define POLL_MS 250       // how often the bucket's Hall switch is looked at
#endif
#define WATCHDOG_S 60     // restart the node if the program ever stops for this long
#define SHT_ADDR 0x44
#define ALS_ADDR 0x10
#define RH_WET_TICKS 54000 // about 97 %RH
#define WET_RUN 6          // this many wet readings in a row before a heater pulse...
#define HEAT_EVERY 12      // ...and at most one pulse per this many reports
#define SENSOR_RETRY 144   // after a sensor lock-up, try the sensors again after this many reports

// ---- board wiring (fixed on the T114) -----------------------------------------
#define PIN_VEXT 21       // P0.21, HIGH = switched 3.3 V rail "Ve" on
#define PIN_ADC_CTRL 6    // P0.06, HIGH = battery divider connected
#define PIN_BATT PIN_A0   // P0.04, battery through 390k / 100k
#define PIN_HALL (32 + 1) // P1.01, header row P1
#define PIN_RGB 14        // data line of the two RGB LEDs on the Ve rail, held LOW so they stay dark
#if defined(FN_SOIL)
#define PIN_WM2_A (32 + 13) // P1.13, row P2 hole 9: drives Watermark 2 through its resistor
#define PIN_WM2_N 31        // P0.31, hole 10: junction of that resistor and Watermark 2 (analog input 7)
#define PIN_NTC_N 29        // P0.29, hole 11: junction of the thermistor and its resistor (analog input 5)
#define PIN_WM1_A 30        // P0.30, hole 12: drives Watermark 1 and the thermistor, each through its own resistor
#define PIN_WM1_N 28        // P0.28, hole 13: junction of that resistor and Watermark 1 (analog input 4)
#define PIN_WM1_B 8         // P0.08, row P2 hole 3: the other wire of Watermark 1
#define PIN_NTC_B 13        // P0.13, row P1 hole 5: the other wire of the thermistor
#define PIN_WM2_B 16        // P0.16, row P1 hole 6: the other wire of Watermark 2
#define SOIL_SETTLE_US 90   // Irrometer: read within 100 us of applying the voltage
#define SOIL_CYCLES 4       // pairs of opposite pulses averaged per reading
#endif
#define PIN_LORA_CS 24
#define PIN_LORA_DIO1 20
#define PIN_LORA_RST 25
#define PIN_LORA_BUSY 17

static const uint8_t NETWORK_KEY[16] = FN_NETWORK_KEY;

// ---- state ------------------------------------------------------------------
static SX1262 radio = new Module(PIN_LORA_CS, PIN_LORA_DIO1, PIN_LORA_RST, PIN_LORA_BUSY);
static TickType_t g_next_tick;  // when the next report is due
static uint16_t g_tips;         // bucket tips since power-up
static uint8_t g_hall_level;    // last Hall output level seen
static uint16_t g_node, g_seq, g_last_tips, g_last_heat_seq, g_sensor_rest;
static uint8_t g_session, g_boot_left = BOOT_PACKETS, g_wet_run, g_als_gain, g_lockups;
#if defined(FN_WIND)
static volatile uint32_t g_turns;                    // turns of the rotor since power-up
static volatile uint32_t g_rise_tick, g_count_tick;  // when the reed last opened, and when a turn was last counted
static volatile bool g_wind_mute;                    // true while the radio transmits
static uint32_t g_turns_seen;                        // turns at the last one-second look
static uint16_t g_sec[FN_WIND_GUST_S];               // turns in each of the last few seconds
static uint8_t g_sec_i;
static uint16_t g_gust;                              // most turns in any FN_WIND_GUST_S seconds since the last packet
static TickType_t g_poll_tick;                       // keeps the one-second looks evenly spaced
#endif

// ---- small helpers ------------------------------------------------------------
// The core starts every output latch HIGH, so set the level before making the pin an output.
static void out_low(uint8_t pin) {
  digitalWrite(pin, LOW);
  pinMode(pin, OUTPUT);
}

static void out_high(uint8_t pin) {
  digitalWrite(pin, HIGH);
  pinMode(pin, OUTPUT);
}

// Disconnected input: draws nothing whatever is on the other end of the trace.
static void pin_release(uint8_t pin) { nrf_gpio_cfg_default(g_ADigitalPinMap[pin]); }

static void watchdog_start(void) {
  NRF_WDT->CONFIG = (WDT_CONFIG_SLEEP_Run << WDT_CONFIG_SLEEP_Pos) | (WDT_CONFIG_HALT_Pause << WDT_CONFIG_HALT_Pos);
  NRF_WDT->CRV = 32768UL * WATCHDOG_S - 1;
  NRF_WDT->RREN = WDT_RREN_RR0_Msk;
  NRF_WDT->TASKS_START = 1;
}

static inline void watchdog_feed(void) { NRF_WDT->RR[0] = WDT_RR_RR_Reload; }

static uint32_t hw_random32(void) {
  uint32_t v = 0;
  NRF_RNG->CONFIG = RNG_CONFIG_DERCEN_Enabled << RNG_CONFIG_DERCEN_Pos;
  NRF_RNG->TASKS_START = 1;
  for (uint8_t i = 0; i < 4; i++) {
    NRF_RNG->EVENTS_VALRDY = 0;
    while (!NRF_RNG->EVENTS_VALRDY) {
    }
    v = (v << 8) | (NRF_RNG->VALUE & 0xFF);
  }
  NRF_RNG->TASKS_STOP = 1;
  return v;
}

static void schedule(uint32_t ms) { g_next_tick = xTaskGetTickCount() + ms2tick(ms); }

// The board's flash chip is not used. Deep power-down takes it from a few uA to almost nothing.
static void flash_sleep(void) {
  out_high(PIN_QSPI_CS);
  out_low(PIN_QSPI_SCK);
  out_low(PIN_QSPI_IO0);
  delayMicroseconds(100);
  digitalWrite(PIN_QSPI_CS, LOW);
  for (int8_t b = 7; b >= 0; b--) { // command 0xB9, most significant bit first
    digitalWrite(PIN_QSPI_IO0, (0xB9 >> b) & 1);
    digitalWrite(PIN_QSPI_SCK, HIGH);
    digitalWrite(PIN_QSPI_SCK, LOW);
  }
  digitalWrite(PIN_QSPI_CS, HIGH);
}

// ---- bucket -----------------------------------------------------------------
// The Hall switch output changes level each time the bucket tips and then stays there until
// the next tip, several seconds later at the very least. Counting level changes at four looks
// a second cannot miss one and cannot count one twice.
static void hall_poll(void) {
#if defined(FN_TH_ONLY)
  return; // no bucket fitted
#endif
  uint8_t level = digitalRead(PIN_HALL);
  if (level != g_hall_level) {
    g_hall_level = level;
    g_tips++;
  }
}

#if defined(FN_WIND)
// ---- rotor ------------------------------------------------------------------
// The reed switch closes once a turn as the rotor's magnet passes it, and pulls the pin to ground.
// Its contacts chatter for a fraction of a millisecond as they close and as they open, so a closing
// is counted only if the reed had been open for a millisecond or two and the last count is several
// milliseconds old. The time comes from the system clock's counter, which runs while the processor sleeps.
static void wind_isr(void) {
  uint32_t now = NRF_RTC1->COUNTER;
  if (digitalRead(PIN_HALL)) { // the reed has opened
    g_rise_tick = now;
    return;
  }
  if (g_wind_mute) return;
  if (((now - g_rise_tick) & 0xFFFFFF) >= WIND_OPEN_TICKS && ((now - g_count_tick) & 0xFFFFFF) >= WIND_LOCK_TICKS) {
    g_turns++;
    g_count_tick = now;
  }
}

// Once a second: note the turns in that second and keep the best run of seconds as the gust.
static void wind_poll(void) {
  uint32_t t = g_turns;
  uint16_t d = (uint16_t)(t - g_turns_seen);
  g_turns_seen = t;
  g_sec[g_sec_i] = d;
  g_sec_i = (uint8_t)((g_sec_i + 1) % FN_WIND_GUST_S);
  uint16_t sum = 0;
  for (uint8_t i = 0; i < FN_WIND_GUST_S; i++) sum += g_sec[i];
  if (sum > g_gust) g_gust = sum;
  // On the bench: turn the rotor by hand and watch the count go up by one for each turn.
  if (d && (NRF_POWER->USBREGSTATUS & POWER_USBREGSTATUS_VBUSDETECT_Msk)) Serial.printf("turns %lu (+%u)\r\n", (unsigned long)t, d);
}
#endif

// ---- battery ------------------------------------------------------------------
// Reads the voltage at the battery plug, which is the two cells less the diode drop.
static uint16_t read_battery_mv(void) {
  out_high(PIN_ADC_CTRL);
  delay(8);
  analogReference(AR_INTERNAL_3_0); // full scale 3.0 V
  analogReadResolution(12);
  analogSampleTime(40); // the divider is about 80 kohm, so give the converter time
  (void)analogRead(PIN_BATT);
  uint32_t sum = 0;
  for (uint8_t i = 0; i < 4; i++) sum += analogRead(PIN_BATT);
  out_low(PIN_ADC_CTRL);
  return (uint16_t)((sum * 3000UL * 49UL) / (4UL * 4096UL * 10UL)); // divider 390k / 100k = x 4.9
}

#if defined(FN_SOIL)
// ---- soil sensors ---------------------------------------------------------------
// A Watermark sensor is a resistor that corrodes if direct current flows through it, and a wet
// field joins every sensor in it to every other. So each sensor hangs between two pins of its own
// and is read with two short, equal pulses in opposite directions; while one is read, the pins of
// the others are disconnected. The thermistor is sealed, so it may share its drive pin with
// Watermark 1, and it is read the same way.
static void drive(uint8_t pin, uint8_t level) { // strong output, about 50 ohm: the 10 kohm resistor sets the current
  uint32_t p = g_ADigitalPinMap[pin];
  if (level) {
    nrf_gpio_pin_set(p);
  } else {
    nrf_gpio_pin_clear(p);
  }
  nrf_gpio_cfg(p, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
}

// The resistor runs from pin A to the junction N, the sensor from N to pin B. Returns the sensor's
// share of the voltage, 0..65535 (65535 = nothing connected, 0 = shorted). Taking the share from
// the two directions together cancels the converter's own gain error.
static uint16_t read_share(uint8_t pin_a, uint8_t pin_n, uint8_t pin_b) {
  uint32_t fwd = 0, rev = 0;
  analogReference(AR_VDD4); // full scale = the supply, whatever the cells are at
  analogReadResolution(12);
  analogSampleTime(10);
  drive(pin_a, 0);
  drive(pin_b, 0);
  for (uint8_t i = 0; i < SOIL_CYCLES; i++) {
    drive(pin_a, 1); // current A -> resistor -> sensor -> B
    delayMicroseconds(SOIL_SETTLE_US);
    fwd += analogRead(pin_n);
    drive(pin_a, 0);
    drive(pin_b, 1); // and the other way for the same time
    delayMicroseconds(SOIL_SETTLE_US);
    rev += analogRead(pin_n);
    drive(pin_b, 0); // both ends low: no voltage across the sensor
    delay(2);
  }
  pin_release(pin_a);
  pin_release(pin_b);
  if (fwd + rev == 0) return FN_SOIL_OPEN;
  return (uint16_t)((fwd * 65535UL) / (fwd + rev));
}

static void read_soil(fn_reading_t *r) {
  r->t_raw = read_share(PIN_WM1_A, PIN_NTC_N, PIN_NTC_B);
  r->rh_raw = read_share(PIN_WM1_A, PIN_WM1_N, PIN_WM1_B);
  r->als_raw = read_share(PIN_WM2_A, PIN_WM2_N, PIN_WM2_B);
  r->als_cfg = FN_SOIL_FORMAT;
}
#endif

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
  if (Wire.requestFrom((uint8_t)SHT_ADDR, (size_t)6) != 6) return false;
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
  if (Wire.requestFrom((uint8_t)ALS_ADDR, (size_t)2) != 2) return false;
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

// Power the sensors, read them, power them off again. A shorted or waterlogged sensor cable
// can hold the bus and stop the program. Two guards: the bus is only used if both lines idle
// high, and a marker in a register that survives a restart records that the program was
// inside this function. If the watchdog has to restart the node here three times running,
// the node carries on without its sensors (battery and rain still report) and tries them
// again every SENSOR_RETRY reports.
static void read_sensors(fn_reading_t *r) {
  if (g_lockups >= 3) {
    if (++g_sensor_rest < SENSOR_RETRY) return;
    g_sensor_rest = 0;
    g_lockups = 2; // one more lock-up puts the sensors back to rest
  }
  NRF_POWER->GPREGRET2 = 0x80 | g_lockups;

  out_low(PIN_RGB);
  out_high(PIN_VEXT); // sensor power on
  delay(15);
  pinMode(PIN_WIRE_SDA, INPUT);
  pinMode(PIN_WIRE_SCL, INPUT);
  delay(1);
  if (digitalRead(PIN_WIRE_SDA) && digitalRead(PIN_WIRE_SCL)) {
    Wire.begin();
    Wire.setClock(100000);
    if (sht_command(0xFD, 10, &r->t_raw, &r->rh_raw)) { // high-precision measurement
      r->flags |= FN_F_SHT_OK;
      g_wet_run = (r->rh_raw > RH_WET_TICKS) ? (uint8_t)(g_wet_run + 1) : 0;
    }
#if defined(FN_TH_ONLY)
    (void)read_light; // no light sensor fitted
#else
    if (read_light(&r->als_raw, &r->als_cfg)) r->flags |= FN_F_ALS_OK;
#endif
    // After a long run of saturated readings, pulse the sensor's heater (110 mW, 0.1 s) to drive
    // condensation off. It runs after the measurement, so this reading is not affected.
    if (g_wet_run >= WET_RUN && (uint16_t)(g_seq - g_last_heat_seq) >= HEAT_EVERY) {
      uint16_t t, rh;
      sht_command(0x24, 130, &t, &rh);
      r->flags |= FN_F_HEATER;
      g_last_heat_seq = g_seq;
      g_wet_run = 0;
    }
    Wire.end();
  }
  // With the sensor rail off, the bus lines must not be pulled up from this side.
  pin_release(PIN_WIRE_SDA);
  pin_release(PIN_WIRE_SCL);
  out_low(PIN_VEXT); // sensor power off

  g_lockups = 0;
  NRF_POWER->GPREGRET2 = 0;
}

// ---- radio ------------------------------------------------------------------
// The radio is set up from scratch for every packet and put fully to sleep afterwards. That
// costs a few hundredths of a second and means it can never be left in a bad state.
static int16_t radio_begin(void) {
  int16_t st = radio.begin(FN_FREQ_HZ / 1.0e6, (float)FN_BW_KHZ, FN_SF, FN_CR_DENOM, FN_SYNC_WORD, TX_DBM, FN_PREAMBLE, 1.8, false);
  if (st == RADIOLIB_ERR_NONE) st = radio.setDio2AsRfSwitch(true);
  if (st == RADIOLIB_ERR_NONE) st = radio.setCRC(2);
  if (st == RADIOLIB_ERR_NONE) st = radio.setCurrentLimit(140.0);
  return st;
}

static void radio_off(void) {
  radio.sleep(false);
  SPI.end();
  out_low(PIN_SPI_SCK); // definite levels on the radio's inputs while it sleeps
  out_low(PIN_SPI_MOSI);
  pinMode(PIN_SPI_MISO, INPUT_PULLDOWN);
}

static int16_t radio_send(const uint8_t *pkt) {
  int16_t st = radio_begin();
  if (st == RADIOLIB_ERR_NONE) st = radio.transmit(pkt, FN_PACKET_LEN);
  radio_off();
  return st;
}

// ---- one report -------------------------------------------------------------
static void report(void) {
  fn_reading_t r;
  memset(&r, 0, sizeof(r));
  r.node = g_node;
  r.seq = g_seq;
  r.session = g_session;
  r.batt_mv = read_battery_mv();

  hall_poll();
  r.tips = g_tips;
  bool rained = (r.tips != g_last_tips);
  g_last_tips = r.tips;
  if (rained) r.flags |= FN_F_RAIN;
  if (g_hall_level) r.flags |= FN_F_HALL_HI;
#if defined(FN_TH_ONLY)
  r.flags |= FN_F_NO_RAIN;
#endif
  if (g_boot_left) r.flags |= FN_F_BOOT;

#if defined(FN_SOIL)
  (void)read_sensors; // no air sensors fitted
  r.flags |= FN_F_SOIL;
  read_soil(&r);
#elif defined(FN_WIND)
  (void)read_sensors; // no air sensors fitted
  r.flags |= FN_F_WIND;
  r.tips = (uint16_t)g_turns; // the running count of turns goes where a rain node puts its tips
  r.als_raw = g_gust;
  r.als_cfg = FN_WIND_FORMAT;
  g_gust = 0;
#else
  read_sensors(&r);
#endif
  watchdog_feed();

  uint8_t pkt[FN_PACKET_LEN];
  fn_pack(&r, NETWORK_KEY, pkt);
#if defined(FN_WIND)
  g_wind_mute = true; // the transmitter is a few centimetres from the reed's wires
#endif
  int16_t st = radio_send(pkt);
#if defined(FN_WIND)
  g_wind_mute = false;
#endif
  g_seq++;

#if defined(FN_WIND)
  Serial.printf("seq %u  batt %u mV  turns %u  gust %u turns in %u s  flags %02X  radio %d\r\n", r.seq, r.batt_mv, r.tips,
                r.als_raw, FN_WIND_GUST_S, r.flags, (int)st);
#elif defined(FN_SOIL)
  Serial.printf("seq %u  batt %u mV  thermistor %u  watermark1 %u  watermark2 %u  (of 65535; 65535 = not connected)  flags %02X  radio %d\r\n",
                r.seq, r.batt_mv, r.t_raw, r.rh_raw, r.als_raw, r.flags, (int)st);
#else
  Serial.printf("seq %u  batt %u mV  t %u  rh %u  light %u cfg %02X  tips %u  flags %02X  radio %d\r\n", r.seq, r.batt_mv,
                r.t_raw, r.rh_raw, r.als_raw, r.als_cfg, r.tips, r.flags, (int)st);
#endif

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
  NRF_POWER->DCDCEN = 1; // the board has the coil for the chip's efficient regulator
  watchdog_start();

  // Did the last run die inside the sensor code? Count it (see read_sensors).
  uint8_t mark = (uint8_t)NRF_POWER->GPREGRET2;
  g_lockups = (mark & 0x80) ? (uint8_t)((mark & 0x0F) + 1) : 0;
  if (g_lockups > 15) g_lockups = 15;
  NRF_POWER->GPREGRET2 = g_lockups;
  NRF_POWER->RESETREAS = NRF_POWER->RESETREAS; // clear the reset reason flags

  out_low(PIN_VEXT);
  out_low(PIN_ADC_CTRL);
  out_low(PIN_RGB);
  pin_release(PIN_WIRE_SDA);
  pin_release(PIN_WIRE_SCL);
  flash_sleep();

  Serial.begin(115200);

  uint64_t chip = ((uint64_t)NRF_FICR->DEVICEID[1] << 32) | NRF_FICR->DEVICEID[0];
#ifdef FN_NODE_ID
  g_node = (uint16_t)(FN_NODE_ID);
#else
  g_node = (uint16_t)(chip ^ (chip >> 16) ^ (chip >> 32) ^ (chip >> 48));
#endif
  if (g_node == 0 || g_node >= 0xFF00) g_node ^= 0x5A5A; // 0 and 0xFF00+ are reserved (test nodes)

  // The session byte must differ from one power-up to the next: use the chip's noise source.
  uint32_t noise = hw_random32();
  randomSeed(noise);
  g_session = (uint8_t)(noise >> 24);

  int16_t st = radio_begin(); // proves the radio answers, then puts it to sleep
  radio_off();

#if defined(FN_WIND)
  pinMode(PIN_HALL, INPUT); // reed switch to ground, 1 Mohm from this pin to 3V3
  g_hall_level = 0;
  g_rise_tick = g_count_tick = NRF_RTC1->COUNTER;
  attachInterrupt(PIN_HALL, wind_isr, CHANGE);
#elif defined(FN_TH_ONLY)
  pin_release(PIN_HALL); // nothing is wired to it: a floating input would count phantom rain
  g_hall_level = 0;
#if defined(FN_SOIL)
  static const uint8_t soil_pins[] = {PIN_WM1_A, PIN_WM1_B, PIN_WM2_A, PIN_WM2_B, PIN_NTC_B};
  for (uint8_t i = 0; i < sizeof(soil_pins); i++) pin_release(soil_pins[i]);
#endif
#else
  pinMode(PIN_HALL, INPUT);
  g_hall_level = digitalRead(PIN_HALL);
#endif

  // Three short flashes: the program is running. A long one as well: the radio did not answer.
  for (uint8_t i = 0; i < 3; i++) {
    ledOn(PIN_LED1);
    delay(30);
    ledOff(PIN_LED1);
    delay(150);
  }
  if (st != RADIOLIB_ERR_NONE) {
    ledOn(PIN_LED1);
    delay(1500);
    ledOff(PIN_LED1);
  }

  // On the bench, give the USB serial port a moment so the first line is not lost.
  if (NRF_POWER->USBREGSTATUS & POWER_USBREGSTATUS_VBUSDETECT_Msk) {
    for (uint8_t i = 0; i < 20 && !Serial; i++) delay(100);
  }
  Serial.printf("FIELDNODE fw %d  node %04X  chip %08lX%08lX  session %02X  radio %d  lockups %u\r\n", FW_VERSION, g_node,
                (unsigned long)(chip >> 32), (unsigned long)chip, g_session, (int)st, g_lockups);

#if defined(FN_WIND)
  g_poll_tick = xTaskGetTickCount();
#endif
  schedule(2000);
}

void loop() {
  watchdog_feed();
  hall_poll();
#if defined(FN_WIND)
  wind_poll();
#endif
  if ((int32_t)(xTaskGetTickCount() - g_next_tick) >= 0) report();
#if defined(FN_WIND)
  vTaskDelayUntil(&g_poll_tick, ms2tick(POLL_MS)); // the processor sleeps here, and wakes on the second
#else
  delay(POLL_MS); // the processor sleeps here
#endif
}
