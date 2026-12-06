/*
 * OOL RF sniffer — UNTESTED draft
 * Arduino-ESP32 + RF24 library + nRF24L01+
 *
 * Configured from static analysis of hub firmware 5.8.3 (ota_437).
 * Physical layer: GFSK @ 2420 / 2443 / 2465 MHz (FCC). App payload: 10 bytes.
 * Chip on hub is EC24RF30P (nRF24-compatible family) but ESP firmware never
 * issues nRF register writes — only 10-byte payload frames over bit-bang SPI.
 * An nRF24L01+ may still hear the on-air GFSK if rate/CRC/address width match.
 *
 * DO NOT run the TX helpers until a sniff confirms the format.
 *
 * Wiring (typical): CE=4, CSN=5, SCK=18, MOSI=23, MISO=19 (adjust to your board).
 * Hub short ID: set HUB_ADDR to your hub's 2-byte group id (TCP a5 list).
 * The values below are a clearly fake EXAMPLE only (0x12, 0x34).
 */

#include <SPI.h>
#include <RF24.h>
#include <nRF24L01.h>

// --- pins ---
#define PIN_CE   4
#define PIN_CSN  5

RF24 radio(PIN_CE, PIN_CSN);

// FCC channels → nRF RF_CH = MHz - 2400
static const uint8_t CHANNELS[] = { 20, 43, 65 };  // 2420, 2443, 2465
static const char* CH_MHZ[]     = { "2420", "2443", "2465" };

// Hub group / short address (big-endian group id on TCP a5 wire)
static const uint8_t HUB_ADDR[2] = { 0x12, 0x34 };  // EXAMPLE group 0x1234; replace with yours
static const uint8_t BCAST[2]    = { 0xFF, 0xFF };

// Try these until packets appear (UNKNOWN from firmware — must sniff)
static const rf24_datarate_e RATES[] = { RF24_1MBPS, RF24_250KBPS, RF24_2MBPS };
static const char* RATE_NAME[] = { "1Mbps", "250kbps", "2Mbps" };

uint8_t curCh = 0;
uint8_t curRate = 0;
uint8_t pipeAddr[5] = { 0x12, 0x34, 0x00, 0x00, 0x00 };  // EXAMPLE; SETUP_AW unknown, try 2-5

const char* opcodeName(uint8_t op) {
  switch (op) {
    case 0x01: return "MUSIC";
    case 0x02: return "THEME";
    case 0x03: return "COLOUR";
    case 0x11: return "MUSIC_ALT";
    case 0xDD: return "CLEAR/DD";
    case 0xEF: return "ACK_EF";
    case 0xF0: return "ID_ANNOUNCE";
    case 0xF1: return "PAIR_F1";     // a5 01 bind: key + slot byte
    case 0xF2: return "RESET_SEQ";
    case 0xF5: return "POWER/F5";
    case 0xF8: return "F8";
    case 0xF9: return "UNPAIR_F9";   // a5 02 unbind: key
    case 0xFB: return "BT_FLAG";
    case 0xFD: return "FD";
    case 0xFE: return "BCAST_FE";
    default:   return "?";
  }
}

void printPacket(const uint8_t* p, uint8_t chIdx) {
  Serial.printf("ch%s [%02X %02X|%02X|%02X %02X %02X %02X %02X %02X %02X] %s",
                CH_MHZ[chIdx],
                p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9],
                opcodeName(p[2]));
  if (p[2] == 0x02) Serial.printf(" theme=%u effect=%u", p[3], p[4]);
  if (p[2] == 0x03) Serial.printf(" RGB=%u,%u,%u", p[3], p[4], p[5]);
  if (p[2] == 0x01) Serial.printf(" music_sub=%u arg=%u", p[3], p[4]);
  if (p[2] == 0xF5) Serial.printf(" power_arg=%u", p[3]);
  Serial.println();
}

bool configureRadio(uint8_t chIdx, uint8_t rateIdx, uint8_t aw) {
  if (!radio.begin()) return false;
  radio.setChannel(CHANNELS[chIdx]);
  radio.setDataRate(RATES[rateIdx]);
  radio.setAutoAck(false);
  radio.setCRCLength(RF24_CRC_DISABLED);  // try DISABLED first; also try CRC_8 / CRC_16
  radio.setPayloadSize(10);
  radio.setPALevel(RF24_PA_MIN);
  // Address width 2..5 — firmware uses a 2-byte app address; on-air pipe may differ
  // RF24 lib often needs 3–5; for aw==2 we zero-pad into 3+
  uint8_t addr[5] = {0};
  memcpy(addr, HUB_ADDR, 2);
  radio.openReadingPipe(0, addr);
  // Also listen on broadcast-ish
  uint8_t bcast[5] = {0xFF, 0xFF, 0x00, 0x00, 0x00};
  radio.openReadingPipe(1, bcast);
  radio.startListening();
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println(F("\nOOL RF sniffer (UNTESTED draft)"));
  Serial.println(F("Cycling channels / rates. Toggle hub power or theme in the app."));
  if (!configureRadio(0, 0, 3)) {
    Serial.println(F("radio.begin() FAILED — check wiring"));
    while (1) delay(1000);
  }
  Serial.printf("Listening CH%s %s hub=%02X%02X\n",
                CH_MHZ[0], RATE_NAME[0], HUB_ADDR[0], HUB_ADDR[1]);
}

void loop() {
  uint8_t buf[10];
  if (radio.available()) {
    radio.read(buf, 10);
    printPacket(buf, curCh);
  }

  // Slow rotate channel every 3s if idle (comment out once locked)
  static uint32_t last = 0;
  if (millis() - last > 3000) {
    last = millis();
    curCh = (curCh + 1) % 3;
    if (curCh == 0) curRate = (curRate + 1) % 3;
    configureRadio(curCh, curRate, 3);
    Serial.printf("-- now CH%s %s --\n", CH_MHZ[curCh], RATE_NAME[curRate]);
  }
}

/* ========== UNTESTED TX helpers — do not call until sniff confirms ========== */

#if 0  // keep disabled
void oolSendRaw(const uint8_t pkt[10]) {
  radio.stopListening();
  radio.openWritingPipe(HUB_ADDR);  // may need 5-byte pipe
  radio.write(pkt, 10);
  radio.startListening();
}

void oolTheme(uint8_t theme, uint8_t effect) {
  uint8_t p[10] = { HUB_ADDR[0], HUB_ADDR[1], 0x02, theme, effect, 0,0,0,0,0 };
  oolSendRaw(p);
}

void oolColour(uint8_t r, uint8_t g, uint8_t b) {
  // App pre-scales RGB by brightness/100 before TCP; hub TX uses those bytes as-is
  uint8_t p[10] = { HUB_ADDR[0], HUB_ADDR[1], 0x03, r, g, b, 0,0,0,0 };
  oolSendRaw(p);
}

void oolPowerOff() {
  uint8_t p[10] = { HUB_ADDR[0], HUB_ADDR[1], 0xF5, 0x00, 0,0,0,0,0,0 };
  oolSendRaw(p);
}
// Power ON re-pushes current theme/colour via hub state machine — no lone "on" opcode found
#endif
