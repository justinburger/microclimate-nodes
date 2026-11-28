// Gateway firmware: Heltec WiFi LoRa 32 V3 (ESP32-S3 + SX1262 + OLED).
//
// Listens on the field nodes' LoRa channel all the time and forwards every packet to the
// ingest service on Hermes over WiFi. Packets are queued, so a WiFi or server outage of up to
// about 40 minutes loses nothing. A status post goes out every minute even when no node has
// reported, so the server can tell "gateway down" from "nodes quiet".
//
// The gateway does not hold the network key. It forwards raw packets and Hermes checks them.
//
// Build:  ../.venv/bin/pio run            Flash:  ../.venv/bin/pio run -t upload
// Compiles (2026-11-27, 956 KB). NOT YET RUN ON A BOARD: WiFi, display and uplink are untested.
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
static volatile uint32_t rxTotal = 0, rxForeign = 0, rxCrcErrors = 0, postsOk = 0, postsFailed = 0;
static volatile uint32_t lastPostOkMs = 0, lastRxMs = 0;
static volatile uint16_t lastNode = 0;
static volatile float lastRssi = 0, lastSnr = 0;
static uint32_t wifiLostMs = 0, ledOffMs = 0, lastDrawMs = 0, lastKickMs = 0;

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

static int postBody(const String &body) {
  WiFiClient client;
  HTTPClient http;
  http.setConnectTimeout(4000);
  http.setTimeout(6000);
  if (!http.begin(client, GW_INGEST_URL)) return -1;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", "Bearer " GW_INGEST_TOKEN);
  int code = http.POST(body);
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
    if (postBody(buildBody(batch, n)) == 200) {
      n = 0; // delivered: drop the batch
      postsOk++;
      lastPostOkMs = millis();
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
  xTaskCreatePinnedToCore(uplinkTask, "uplink", 8192, NULL, 1, NULL, 0);
  Serial.printf("FIELDGW fw %d  %s  %.3f MHz bw %d sf %d\n", FW_VERSION, GW_NAME, FN_FREQ_HZ / 1.0e6, FN_BW_KHZ, FN_SF);
}

void loop() {
  if (rxFlag) {
    rxFlag = false;
    handlePacket();
  }
  uint32_t now = millis();
  if (ledOffMs && (int32_t)(now - ledOffMs) >= 0) {
    digitalWrite(PIN_LED, LOW);
    ledOffMs = 0;
  }
  if (WiFi.status() == WL_CONNECTED) {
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
