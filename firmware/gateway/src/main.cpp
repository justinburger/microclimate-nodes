// Gateway firmware: Heltec WiFi LoRa 32 V3 (ESP32-S3 + SX1262 + OLED).
//
// Listens on the field nodes' LoRa channel all the time and forwards every packet to the
// ingest service on Hermes over WiFi. Packets are queued, so a WiFi or server outage of up to
// about 40 minutes loses nothing. A status post goes out every minute even when no node has
// reported, so the server can tell "gateway down" from "nodes quiet".
//
// The gateway does not hold the network key. It forwards raw packets and Hermes checks them.
//
// It can also survey the band (see "band survey" below): Hermes asks for one in its answer to a
// status post, or type "survey" (or "survey 10" for ten minutes) on the USB serial port.
//
// Build:  ../.venv/bin/pio run            Flash:  ../.venv/bin/pio run -t upload
// First run on a board 2026-12-09: the radio starts, WiFi joins in about 5 s and Hermes takes the
// one-a-minute status post. Not yet seen: a real node's packet coming through.
// With USB plugged in it reports on the serial port (115200): its MAC, WiFi up or down with its
// address and signal, and the server's answer to every post (200 = taken).
#include <Arduino.h>
#include <HTTPClient.h>
#include <RadioLib.h>
#include <SPI.h>
#include <WiFi.h>
#include <Wire.h>

#include "SSD1306Wire.h"
#include "fieldnode_packet.h"
#if defined(FN_USE_EXAMPLE_SECRETS)
#include "secrets.example.h" // compile check only
#else
#include "secrets.h" // run firmware/get_secrets.sh, then add the WiFi name and password
#endif

// ---- board wiring (fixed on the Heltec V3) ------------------------------------
#define PIN_LORA_NSS 8
#define PIN_LORA_DIO1 14
#define PIN_LORA_RST 12
#define PIN_LORA_BUSY 13
#define PIN_LORA_SCK 9
#define PIN_LORA_MISO 11
#define PIN_LORA_MOSI 10
#define PIN_OLED_SDA 17
#define PIN_OLED_SCL 18
#define PIN_OLED_RST 21
#define PIN_VEXT 36 // low = OLED power on
#define PIN_LED 35

// ---- settings -----------------------------------------------------------------
#define FW_VERSION 1
#define QUEUE_LEN 256        // about 40 minutes of 30 nodes
#define BATCH 16             // packets per post
#define HEARTBEAT_MS 60000UL
#define RETRY_MS 5000UL
#define WIFI_GIVE_UP_MS 600000UL // restart if WiFi has been gone this long

struct RxItem {
  uint8_t data[FN_PACKET_LEN];
  float rssi;
  float snr;
  uint32_t ms; // millis() when it was heard
};

static SX1262 radio = new Module(PIN_LORA_NSS, PIN_LORA_DIO1, PIN_LORA_RST, PIN_LORA_BUSY);
static SSD1306Wire display(0x3c, PIN_OLED_SDA, PIN_OLED_SCL);
static QueueHandle_t rxQueue;
static volatile bool rxFlag = false;

// counters shown on the display and sent with every post
static volatile uint32_t rxTotal = 0, rxForeign = 0, rxCrcErrors = 0, postsOk = 0, postsFailed = 0, wifiDrops = 0;
static volatile uint32_t lastPostOkMs = 0, lastRxMs = 0;
static volatile uint16_t lastNode = 0;
static volatile float lastRssi = 0, lastSnr = 0;
static uint32_t wifiLostMs = 0, ledOffMs = 0, lastDrawMs = 0, lastKickMs = 0;
static volatile float surveyAskMin = 0; // minutes of band survey asked for; 0 = none
static volatile bool surveyRunning = false;

#if defined(ESP8266) || defined(ESP32)
ICACHE_RAM_ATTR
#endif
static void onPacket(void) { rxFlag = true; }

// ---- uplink task (core 0): WiFi posts never block the radio loop --------------
static String buildBody(const RxItem *items, int n) {
  String s;
  s.reserve(96 + n * 96);
  s += "{\"gw\":\"" GW_NAME "\",\"fw\":";
  s += FW_VERSION;
  s += ",\"up\":";
  s += (uint32_t)(millis() / 1000UL);
  s += ",\"wifi\":";
  s += (int)WiFi.RSSI(); // cast: an int8_t would be appended as a character
  s += ",\"rxn\":";
  s += (uint32_t)rxTotal;
  s += ",\"drops\":"; // times WiFi has been lost since power-up
  s += (uint32_t)wifiDrops;
  s += ",\"fail\":"; // posts that did not get through since power-up
  s += (uint32_t)postsFailed;
  s += ",\"q\":"; // packets waiting to be sent
  s += (uint32_t)uxQueueMessagesWaiting(rxQueue);
  s += ",\"rx\":[";
  uint32_t now = millis();
  char hex[2 * FN_PACKET_LEN + 1];
  for (int i = 0; i < n; i++) {
    for (int b = 0; b < FN_PACKET_LEN; b++) snprintf(hex + 2 * b, 3, "%02x", items[i].data[b]);
    if (i) s += ',';
    s += "{\"p\":\"";
    s += hex;
    s += "\",\"rssi\":";
    s += String(items[i].rssi, 1);
    s += ",\"snr\":";
    s += String(items[i].snr, 1);
    s += ",\"age\":";
    s += (uint32_t)(now - items[i].ms);
    s += '}';
  }
  s += "]}";
  return s;
}

static int postTo(const char *url, const String &body, String *reply) {
  WiFiClient client;
  HTTPClient http;
  http.setConnectTimeout(4000);
  http.setTimeout(6000);
  if (!http.begin(client, url)) return -1;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", "Bearer " GW_INGEST_TOKEN);
  int code = http.POST(body);
  if (reply && code == 200) *reply = http.getString();
  http.end();
  return code;
}

static void uplinkTask(void *) {
  static RxItem batch[BATCH];
  int n = 0;
  uint32_t lastTryMs = 0;
  for (;;) {
    if (WiFi.status() != WL_CONNECTED) {
      vTaskDelay(pdMS_TO_TICKS(500));
      continue;
    }
    while (n < BATCH && xQueueReceive(rxQueue, &batch[n], 0) == pdTRUE) n++;
    bool heartbeat = (millis() - lastTryMs) >= HEARTBEAT_MS || lastTryMs == 0;
    if (n == 0 && !heartbeat) {
      vTaskDelay(pdMS_TO_TICKS(200));
      continue;
    }
    lastTryMs = millis();
    String reply;
    int code = postTo(GW_INGEST_URL, buildBody(batch, n), &reply);
    Serial.printf("post %d packet(s) -> %d\n", n, code); // 200 = taken; below zero = could not reach the server
    if (code == 200) {
      n = 0; // delivered: drop the batch
      postsOk++;
      lastPostOkMs = millis();
      int at = reply.indexOf("\"survey\":"); // Hermes asks for a band survey in its answer
      if (at >= 0 && !surveyRunning) {
        float m = reply.substring(at + 9).toFloat();
        if (m > 0) surveyAskMin = m;
      }
    } else {
      postsFailed++; // keep the batch and try again
      vTaskDelay(pdMS_TO_TICKS(RETRY_MS));
    }
  }
}

// ---- display ------------------------------------------------------------------
static void draw(void) {
  char line[40];
  display.clear();
  display.setFont(ArialMT_Plain_10);
  display.drawString(0, 0, "Field gateway " GW_NAME);
  if (WiFi.status() == WL_CONNECTED) {
    snprintf(line, sizeof(line), "WiFi %d dBm  %s", (int)WiFi.RSSI(), WiFi.localIP().toString().c_str());
  } else {
    snprintf(line, sizeof(line), "WiFi: connecting...");
  }
  display.drawString(0, 12, line);
  snprintf(line, sizeof(line), "heard %lu  queued %u", (unsigned long)rxTotal, (unsigned)uxQueueMessagesWaiting(rxQueue));
  display.drawString(0, 24, line);
  if (rxTotal) {
    snprintf(line, sizeof(line), "last %04X  %d dBm  snr %d", (unsigned)lastNode, (int)lastRssi, (int)lastSnr);
  } else {
    snprintf(line, sizeof(line), "no node heard yet");
  }
  display.drawString(0, 36, line);
  if (postsOk) {
    snprintf(line, sizeof(line), "sent ok %lus ago  fail %lu", (unsigned long)((millis() - lastPostOkMs) / 1000UL), (unsigned long)postsFailed);
  } else {
    snprintf(line, sizeof(line), "server: no answer yet (%lu)", (unsigned long)postsFailed);
  }
  display.drawString(0, 48, line);
  display.display();
}

// ---- radio --------------------------------------------------------------------
static bool radioStart(void) {
  int st = radio.begin(FN_FREQ_HZ / 1.0e6, (float)FN_BW_KHZ, FN_SF, FN_CR_DENOM, FN_SYNC_WORD, 10, FN_PREAMBLE, 1.8, false);
  if (st != RADIOLIB_ERR_NONE) {
    Serial.printf("radio.begin failed: %d\n", st);
    return false;
  }
  radio.setDio2AsRfSwitch(true);
  radio.setCRC(2);
  radio.setPacketReceivedAction(onPacket);
  return radio.startReceive() == RADIOLIB_ERR_NONE;
}

static void handlePacket(void) {
  uint8_t buf[64];
  size_t len = radio.getPacketLength();
  int st = (len > 0 && len <= sizeof(buf)) ? radio.readData(buf, len) : RADIOLIB_ERR_PACKET_TOO_LONG;
  if (st == RADIOLIB_ERR_NONE && len == FN_PACKET_LEN && buf[0] == FN_VERSION) {
    RxItem it;
    memcpy(it.data, buf, FN_PACKET_LEN);
    it.rssi = radio.getRSSI();
    it.snr = radio.getSNR();
    it.ms = millis();
    if (xQueueSend(rxQueue, &it, 0) != pdTRUE) { // full: drop the oldest, keep the newest
      RxItem old;
      xQueueReceive(rxQueue, &old, 0);
      xQueueSend(rxQueue, &it, 0);
    }
    rxTotal++;
    lastNode = (uint16_t)(buf[1] | (buf[2] << 8));
    lastRssi = it.rssi;
    lastSnr = it.snr;
    lastRxMs = it.ms;
    digitalWrite(PIN_LED, HIGH);
    ledOffMs = millis() + 40;
    Serial.printf("rx node %04X rssi %.1f snr %.1f\n", (unsigned)lastNode, it.rssi, it.snr);
  } else if (st == RADIOLIB_ERR_CRC_MISMATCH) {
    rxCrcErrors++;
  } else {
    rxForeign++; // someone else's LoRa traffic on this channel
  }
  radio.startReceive();
}

// ---- band survey --------------------------------------------------------------
// On request the gateway stops listening for nodes and looks at the whole 902 to 928 MHz band:
//   1. signal strength at every 250 kHz step, many looks at each: the usual level, the loudest,
//      and how often it stood well above the band's quiet level
//   2. LoRa detection on a short list of settings: this network's own channel at every spreading
//      factor, two other frequencies with the network's settings for comparison ("control"), and
//      the public defaults of other LoRa systems
//   3. a listen on Meshtastic's default US channel, counting packets and who sent them
// The result goes to Hermes (POST .../survey) and to the USB serial port, and the gateway goes
// back to listening. NODES ARE NOT HEARD WHILE IT RUNS: with nodes in the field, keep it short.
#define SV_F0_MHZ 902.0f
#define SV_STEP_MHZ 0.25f
#define SV_BINS 104
#define SV_DWELL_MS 90
#define SV_BUSY_DB 10        // a look this far above the band's quiet level counts as busy
#define SV_H_LO (-130)       // signal strength is tallied in 2 dB steps from here up
#define SV_H_N 40
#define SV_MAX_FROM 12
// The chip's LoRa detector has a threshold. At the library's default (spreading factor + 13) it
// tripped on 5 to 12 looks in 100 on empty channels at this bench (9 Dec 2026, 400 looks each at
// six frequencies). Three steps higher it tripped on none of 1,250 looks on an empty channel, so
// that is what the survey uses. Higher is deafer to weak signals: it has not been tried against
// a known LoRa sender.
#define SV_CAD_PEAK_ADD 3
#define SV_OWN_MHZ (FN_FREQ_HZ / 1.0e6f)

struct SvWatch {
  const char *name;
  float mhz, bw;
  uint8_t sf;
  uint32_t tries, hits, sure;
};
static SvWatch svWatch[] = {
    {"this channel", SV_OWN_MHZ, (float)FN_BW_KHZ, 7, 0, 0, 0},
    {"this channel", SV_OWN_MHZ, (float)FN_BW_KHZ, 8, 0, 0, 0},
    {"this channel", SV_OWN_MHZ, (float)FN_BW_KHZ, 9, 0, 0, 0},
    {"this channel", SV_OWN_MHZ, (float)FN_BW_KHZ, 10, 0, 0, 0},
    {"this channel", SV_OWN_MHZ, (float)FN_BW_KHZ, 11, 0, 0, 0},
    {"this channel", SV_OWN_MHZ, (float)FN_BW_KHZ, 12, 0, 0, 0},
    {"control", SV_OWN_MHZ - 8.0f, (float)FN_BW_KHZ, FN_SF, 0, 0, 0}, // same settings, elsewhere in the band:
    {"control", SV_OWN_MHZ + 6.0f, (float)FN_BW_KHZ, FN_SF, 0, 0, 0}, // what the detector does where nobody is
    {"Meshtastic LongFast", 906.875f, 250.0f, 11, 0, 0, 0},   // US default: slot 20
    {"Meshtastic MediumFast", 913.125f, 250.0f, 9, 0, 0, 0},  // US default: slot 45
    {"LoRaWAN 500 kHz uplink", 904.6f, 500.0f, 8, 0, 0, 0},   // US915 channel 65, the one in sub-band 2
};
#define SV_WATCHES (sizeof(svWatch) / sizeof(svWatch[0]))

struct SvFrom {
  uint32_t id;
  uint16_t n;
  float best;
};
static float svPeak[SV_BINS];
static uint16_t svHist[SV_BINS][SV_H_N]; // looks at each step, by strength
static int16_t svMid[SV_BINS];
static SvFrom svFrom[SV_MAX_FROM];

static void svDraw(const char *what, uint32_t doneMs, uint32_t totalMs) {
  static uint32_t last = 0;
  if (millis() - last < 1500UL) return;
  last = millis();
  char line[40];
  display.clear();
  display.setFont(ArialMT_Plain_10);
  display.drawString(0, 0, "Field gateway " GW_NAME);
  display.drawString(0, 14, "BAND SURVEY");
  snprintf(line, sizeof(line), "%s  %lu%%", what, (unsigned long)(100UL * (doneMs > totalMs ? totalMs : doneMs) / totalMs));
  display.drawString(0, 28, line);
  display.drawString(0, 46, "not hearing nodes");
  display.display();
}

// one LoRa detection look with the radio's present settings: RADIOLIB_LORA_DETECTED or RADIOLIB_CHANNEL_FREE.
// peak is the chip's detection threshold (0 = the library's own: spreading factor + 13); higher = harder to trip.
static int16_t cadOnce(uint8_t peak = 0) {
  ChannelScanConfig_t cfg;
  memset(&cfg, 0, sizeof(cfg));
  cfg.cad.symNum = RADIOLIB_SX126X_CAD_PARAM_DEFAULT;
  cfg.cad.detPeak = peak ? peak : RADIOLIB_SX126X_CAD_PARAM_DEFAULT;
  cfg.cad.detMin = RADIOLIB_SX126X_CAD_PARAM_DEFAULT;
  cfg.cad.exitMode = RADIOLIB_SX126X_CAD_PARAM_DEFAULT;
  cfg.cad.irqFlags = RADIOLIB_IRQ_CAD_DEFAULT_FLAGS;
  cfg.cad.irqMask = RADIOLIB_IRQ_CAD_DEFAULT_MASK;
  int16_t st = radio.startChannelScan(cfg);
  if (st != RADIOLIB_ERR_NONE) return st;
  uint32_t t = millis();
  while (!digitalRead(PIN_LORA_DIO1)) {
    if (millis() - t > 700UL) return RADIOLIB_ERR_RX_TIMEOUT;
    delayMicroseconds(200);
  }
  return radio.getChannelScanResult();
}

static bool radioStart(void);

// Bench tool, from the USB serial port: "cad MHZ BW SF PEAK N" makes N detection looks on one setting and
// prints how many tripped. Used to find the threshold at which a quiet channel stops giving false alarms.
static void cadBench(const char *args) {
  float mhz = 0, bw = 0;
  int sf = 0, peak = 0, n = 0;
  if (sscanf(args, "%f %f %d %d %d", &mhz, &bw, &sf, &peak, &n) != 5 || n < 1 || n > 5000) {
    Serial.println("cad: want MHZ BW SF PEAK N");
    return;
  }
  radio.standby();
  radio.setFrequency(mhz);
  radio.setBandwidth(bw);
  radio.setSpreadingFactor(sf);
  radio.setCodingRate(5);
  int hits = 0, pairs = 0, errs = 0;
  uint32_t t0 = millis();
  for (int i = 0; i < n; i++) {
    int16_t st = cadOnce((uint8_t)peak);
    if (st == RADIOLIB_LORA_DETECTED) {
      hits++;
      if (cadOnce((uint8_t)peak) == RADIOLIB_LORA_DETECTED) pairs++;
    } else if (st != RADIOLIB_CHANNEL_FREE) {
      errs++;
    }
  }
  Serial.printf("cad %.3f %d sf%d peak %d: %d of %d, %d twice running, %d errors, %lu ms\n", mhz, (int)bw, sf, peak, hits, n, pairs, errs,
                (unsigned long)(millis() - t0));
  if (!radioStart()) ESP.restart();
  rxFlag = false;
}

static void runSurvey(float minutes) {
  if (minutes < 0.5f) minutes = 0.5f;
  if (minutes > 60.0f) minutes = 60.0f;
  const uint32_t total = (uint32_t)(minutes * 60000.0f), t0 = millis();
  const uint32_t sweepMs = total / 100 * 45, cadMs = total / 100 * 20; // the rest is the listen
  surveyRunning = true;
  Serial.printf("survey start, %.1f min\n", minutes);
  memset(svHist, 0, sizeof(svHist));
  memset(svFrom, 0, sizeof(svFrom));
  for (int b = 0; b < SV_BINS; b++) svPeak[b] = -200.0f;
  for (unsigned i = 0; i < SV_WATCHES; i++) svWatch[i].tries = svWatch[i].hits = svWatch[i].sure = 0;

  // 1. signal strength across the band
  radio.standby();
  radio.setBandwidth(250.0);
  radio.setSpreadingFactor(7);
  radio.setFrequency(915.0); // the chip calibrates for this band once; the steps below skip that
  uint16_t passes = 0;
  while (millis() - t0 < sweepMs) {
    for (int b = 0; b < SV_BINS; b++) {
      radio.standby();
      radio.setFrequency(SV_F0_MHZ + SV_STEP_MHZ * (b + 0.5f), true);
      radio.startReceive();
      delay(3); // let the receiver settle before the first look
      uint32_t tb = millis();
      while (millis() - tb < SV_DWELL_MS) {
        float r = radio.getRSSI(false);
        int h = ((int)lroundf(r) - SV_H_LO) / 2;
        h = h < 0 ? 0 : (h >= SV_H_N ? SV_H_N - 1 : h);
        if (svHist[b][h] < 65535) svHist[b][h]++;
        if (r > svPeak[b]) svPeak[b] = r;
        delayMicroseconds(300);
      }
      svDraw("signal sweep", millis() - t0, total);
    }
    passes++;
  }

  // 2. LoRa detection on the watch list
  uint32_t c0 = millis();
  radio.setCodingRate(5);
  while (millis() - c0 < cadMs) {
    for (unsigned i = 0; i < SV_WATCHES; i++) {
      radio.standby();
      radio.setFrequency(svWatch[i].mhz, true);
      radio.setBandwidth(svWatch[i].bw);
      radio.setSpreadingFactor(svWatch[i].sf);
      const uint8_t peak = svWatch[i].sf + 13 + SV_CAD_PEAK_ADD;
      int16_t st = cadOnce(peak);
      if (st == RADIOLIB_LORA_DETECTED) {
        svWatch[i].tries++;
        svWatch[i].hits++;
        if (cadOnce(peak) == RADIOLIB_LORA_DETECTED) svWatch[i].sure++; // twice running: a burst still on the air
      } else if (st == RADIOLIB_CHANNEL_FREE) {
        svWatch[i].tries++;
      }
    }
    svDraw("LoRa detection", millis() - t0, total);
  }

  // 3. listen on Meshtastic's default US channel (LongFast: 906.875 MHz, 250 kHz, SF11, sync word 0x2B)
  radio.standby();
  radio.setFrequency(906.875, true);
  radio.setBandwidth(250.0);
  radio.setSpreadingFactor(11);
  radio.setCodingRate(5);
  radio.setSyncWord(0x2B);
  radio.setPreambleLength(16);
  radio.setCRC(2);
  rxFlag = false;
  radio.startReceive();
  uint32_t l0 = millis(), okPk = 0, crcPk = 0;
  while (millis() - t0 < total) {
    if (rxFlag) {
      rxFlag = false;
      static uint8_t buf[256];
      size_t len = radio.getPacketLength();
      int st = (len > 0 && len <= sizeof(buf)) ? radio.readData(buf, len) : RADIOLIB_ERR_PACKET_TOO_LONG;
      if (st == RADIOLIB_ERR_NONE) {
        okPk++;
        if (len >= 16) { // a Meshtastic header: bytes 4 to 7 are the sender's number
          uint32_t id = (uint32_t)buf[4] | ((uint32_t)buf[5] << 8) | ((uint32_t)buf[6] << 16) | ((uint32_t)buf[7] << 24);
          float rs = radio.getRSSI();
          for (int i = 0; i < SV_MAX_FROM; i++) {
            if (svFrom[i].n == 0 || svFrom[i].id == id) {
              if (svFrom[i].n == 0 || rs > svFrom[i].best) svFrom[i].best = rs;
              svFrom[i].id = id;
              svFrom[i].n++;
              break;
            }
          }
        }
      } else if (st == RADIOLIB_ERR_CRC_MISMATCH) {
        crcPk++;
      }
      radio.startReceive();
    }
    svDraw("listening", millis() - t0, total);
    delay(2);
  }
  uint32_t listenS = (millis() - l0) / 1000UL, tookS = (millis() - t0) / 1000UL;

  // back to the nodes' channel before anything else
  if (!radioStart()) ESP.restart();
  rxFlag = false;
  surveyRunning = false;

  // the usual level at each step (the middle look), the band's quiet level (the middle of those),
  // and how often each step stood SV_BUSY_DB or more above that
  uint32_t looks0 = 0;
  for (int b = 0; b < SV_BINS; b++) {
    uint32_t n = 0, run = 0;
    for (int h = 0; h < SV_H_N; h++) n += svHist[b][h];
    if (b == 0) looks0 = n;
    svMid[b] = SV_H_LO;
    for (int h = 0; h < SV_H_N; h++) {
      run += svHist[b][h];
      if (run * 2 >= n) {
        svMid[b] = SV_H_LO + 2 * h + 1;
        break;
      }
    }
  }
  static int16_t sorted[SV_BINS];
  memcpy(sorted, svMid, sizeof(sorted));
  for (int i = 1; i < SV_BINS; i++) { // insertion sort: 104 numbers
    int16_t v = sorted[i];
    int j = i - 1;
    while (j >= 0 && sorted[j] > v) {
      sorted[j + 1] = sorted[j];
      j--;
    }
    sorted[j + 1] = v;
  }
  const int quiet = sorted[SV_BINS / 2];
  int hBusy = (quiet + SV_BUSY_DB - SV_H_LO + 1) / 2; // first tally step that counts as busy
  if (hBusy < 0) hBusy = 0;

  String s;
  s.reserve(4600);
  s += "{\"gw\":\"" GW_NAME "\",\"minutes\":";
  s += String(minutes, 1);
  s += ",\"took_s\":";
  s += tookS;
  s += ",\"own\":{\"mhz\":";
  s += String(SV_OWN_MHZ, 3);
  s += ",\"bw\":";
  s += (int)FN_BW_KHZ;
  s += ",\"sf\":";
  s += (int)FN_SF;
  s += "},\"sweep\":{\"f0\":902.125,\"step\":0.25,\"bw\":250,\"quiet\":";
  s += quiet;
  s += ",\"busy_db\":";
  s += (int)SV_BUSY_DB;
  s += ",\"passes\":";
  s += passes;
  s += ",\"looks\":";
  s += looks0;
  s += ",\"usual\":[";
  for (int b = 0; b < SV_BINS; b++) {
    if (b) s += ',';
    s += (int)svMid[b];
  }
  s += "],\"peak\":[";
  for (int b = 0; b < SV_BINS; b++) {
    if (b) s += ',';
    s += (int)lroundf(svPeak[b]);
  }
  s += "],\"busy\":["; // parts per thousand of the looks that stood busy_db or more above the quiet level
  for (int b = 0; b < SV_BINS; b++) {
    uint32_t n = 0, over = 0;
    for (int h = 0; h < SV_H_N; h++) {
      n += svHist[b][h];
      if (h >= hBusy) over += svHist[b][h];
    }
    if (b) s += ',';
    s += (uint32_t)(n ? 1000UL * over / n : 0);
  }
  s += "]},\"cad_peak_add\":";
  s += (int)SV_CAD_PEAK_ADD;
  s += ",\"cad\":[";
  for (unsigned i = 0; i < SV_WATCHES; i++) {
    if (i) s += ',';
    s += "{\"name\":\"";
    s += svWatch[i].name;
    s += "\",\"mhz\":";
    s += String(svWatch[i].mhz, 3);
    s += ",\"bw\":";
    s += (int)svWatch[i].bw;
    s += ",\"sf\":";
    s += (int)svWatch[i].sf;
    s += ",\"tries\":";
    s += svWatch[i].tries;
    s += ",\"hits\":";
    s += svWatch[i].hits;
    s += ",\"sure\":";
    s += svWatch[i].sure;
    s += '}';
  }
  s += "],\"listen\":{\"name\":\"Meshtastic LongFast\",\"mhz\":906.875,\"bw\":250,\"sf\":11,\"s\":";
  s += listenS;
  s += ",\"ok\":";
  s += okPk;
  s += ",\"crc\":";
  s += crcPk;
  s += ",\"from\":[";
  bool first = true;
  for (int i = 0; i < SV_MAX_FROM; i++) {
    if (!svFrom[i].n) continue;
    char id[12];
    snprintf(id, sizeof(id), "%08lx", (unsigned long)svFrom[i].id);
    if (!first) s += ',';
    first = false;
    s += "{\"id\":\"";
    s += id;
    s += "\",\"n\":";
    s += svFrom[i].n;
    s += ",\"rssi\":";
    s += (int)lroundf(svFrom[i].best);
    s += '}';
  }
  s += "]}}";
  Serial.print("survey result ");
  Serial.println(s);

  String url = GW_INGEST_URL;
  url.replace("/ingest", "/survey");
  int code = -1;
  for (int tryNo = 0; tryNo < 4 && code != 200; tryNo++) {
    if (tryNo) delay(5000);
    code = (WiFi.status() == WL_CONNECTED) ? postTo(url.c_str(), s, NULL) : -1;
    Serial.printf("survey post -> %d\n", code);
  }
}

// ---- Arduino entry points -----------------------------------------------------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_VEXT, OUTPUT);
  digitalWrite(PIN_VEXT, LOW);
  pinMode(PIN_OLED_RST, OUTPUT);
  digitalWrite(PIN_OLED_RST, LOW);
  delay(20);
  digitalWrite(PIN_OLED_RST, HIGH);
  display.init();
  display.setFont(ArialMT_Plain_10);
  display.drawString(0, 0, "Field gateway starting");
  display.display();

  rxQueue = xQueueCreate(QUEUE_LEN, sizeof(RxItem));
  SPI.begin(PIN_LORA_SCK, PIN_LORA_MISO, PIN_LORA_MOSI, PIN_LORA_NSS);
  if (!radioStart()) {
    display.drawString(0, 14, "RADIO FAILED");
    display.display();
    delay(10000);
    ESP.restart();
  }

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setHostname("field-gateway-" GW_NAME);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  wifiLostMs = millis();
  Serial.printf("mac %s\n", WiFi.macAddress().c_str());
  xTaskCreatePinnedToCore(uplinkTask, "uplink", 8192, NULL, 1, NULL, 0);
  Serial.printf("FIELDGW fw %d  %s  %.3f MHz bw %d sf %d\n", FW_VERSION, GW_NAME, FN_FREQ_HZ / 1.0e6, FN_BW_KHZ, FN_SF);
}

void loop() {
  if (surveyAskMin > 0) { // asked for by Hermes or over USB
    float m = surveyAskMin;
    surveyAskMin = 0;
    runSurvey(m);
    lastDrawMs = 0;
  }
  static char cmd[48];
  static uint8_t cmdLen = 0;
  while (Serial.available()) { // "survey" or "survey 10" typed on the USB serial port
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      cmd[cmdLen] = 0;
      if (strncmp(cmd, "survey", 6) == 0) {
        float m = atof(cmd + 6);
        surveyAskMin = m > 0 ? m : 3.0f;
      } else if (strncmp(cmd, "cad ", 4) == 0) {
        cadBench(cmd + 4);
      }
      cmdLen = 0;
    } else if (cmdLen < sizeof(cmd) - 1) {
      cmd[cmdLen++] = c;
    }
  }
  if (rxFlag) {
    rxFlag = false;
    handlePacket();
  }
  uint32_t now = millis();
  if (ledOffMs && (int32_t)(now - ledOffMs) >= 0) {
    digitalWrite(PIN_LED, LOW);
    ledOffMs = 0;
  }
  static bool wifiWasUp = false;
  static uint32_t lastWifiNoteMs = 0;
  bool wifiUp = WiFi.status() == WL_CONNECTED;
  if (wifiUp != wifiWasUp) { // say so on the USB port, for setting up at the bench
    wifiWasUp = wifiUp;
    if (wifiUp) {
      Serial.printf("wifi up  ip %s  rssi %d dBm\n", WiFi.localIP().toString().c_str(), (int)WiFi.RSSI());
    } else {
      wifiDrops++;
      Serial.println("wifi down");
    }
  } else if (!wifiUp && now - lastWifiNoteMs > 10000UL) {
    lastWifiNoteMs = now;
    Serial.printf("wifi waiting, status %d\n", (int)WiFi.status()); // 1 = name not found, 4 = refused, 6 = not joined yet
  }
  if (wifiUp) {
    wifiLostMs = now;
  } else if (now - wifiLostMs > WIFI_GIVE_UP_MS) {
    ESP.restart();
  }
  if (now - lastKickMs > 600000UL) { // every ten minutes, make sure the radio is still listening
    lastKickMs = now;
    if (!rxFlag) radio.startReceive();
  }
  if (now - lastDrawMs > 2000UL) {
    lastDrawMs = now;
    draw();
  }
  delay(2);
}
