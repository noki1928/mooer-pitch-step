#include <Arduino.h>
#include <SPI.h>

#define PIN_CS   10
#define PIN_MOSI 11
#define PIN_CLK  12
#define PIN_MISO 13

SPIClass spi(FSPI);
uint32_t flashSize = 524288;

void writeEnable() {
  digitalWrite(PIN_CS, LOW);
  spi.transfer(0x06);
  digitalWrite(PIN_CS, HIGH);
}

void waitBusy() {
  while (true) {
    digitalWrite(PIN_CS, LOW);
    spi.transfer(0x05);
    uint8_t st = spi.transfer(0x00);
    digitalWrite(PIN_CS, HIGH);
    if ((st & 0x01) == 0) break;
    delay(1);
  }
}

void eraseSector4K(uint32_t addr) {
  writeEnable();
  digitalWrite(PIN_CS, LOW);
  spi.transfer(0x20);
  spi.transfer((addr >> 16) & 0xFF);
  spi.transfer((addr >> 8) & 0xFF);
  spi.transfer(addr & 0xFF);
  digitalWrite(PIN_CS, HIGH);
  waitBusy();
}

void pageProgram256(uint32_t addr, const uint8_t* data) {
  writeEnable();
  digitalWrite(PIN_CS, LOW);
  spi.transfer(0x02);
  spi.transfer((addr >> 16) & 0xFF);
  spi.transfer((addr >> 8) & 0xFF);
  spi.transfer(addr & 0xFF);
  for (int i = 0; i < 256; i++) spi.transfer(data[i]);
  digitalWrite(PIN_CS, HIGH);
  waitBusy();
}

bool readExact(uint8_t* dst, size_t len, uint32_t timeoutMs = 5000) {
  size_t got = 0;
  uint32_t t0 = millis();
  while (got < len) {
    if (Serial.available()) {
      dst[got++] = Serial.read();
      t0 = millis();
    } else if (millis() - t0 > timeoutMs) {
      return false;
    }
  }
  return true;
}

void readJedec() {
  digitalWrite(PIN_CS, LOW);
  spi.transfer(0x9F);
  uint8_t mfr = spi.transfer(0x00);
  uint8_t mem = spi.transfer(0x00);
  uint8_t cap = spi.transfer(0x00);
  digitalWrite(PIN_CS, HIGH);
  Serial.printf("JEDEC ID: %02X %02X %02X\n", mfr, mem, cap);
  if (cap >= 0x10 && cap <= 0x20) flashSize = 1UL << cap;
}

void dumpRawBinary() {
  Serial.write("DUMP", 4);
  Serial.write((uint8_t*)&flashSize, 4);
  uint8_t buf[256];
  digitalWrite(PIN_CS, LOW);
  spi.transfer(0x03);
  spi.transfer(0x00);
  spi.transfer(0x00);
  spi.transfer(0x00);
  for (uint32_t addr = 0; addr < flashSize; addr += sizeof(buf)) {
    for (size_t i = 0; i < sizeof(buf); i++) buf[i] = spi.transfer(0x00);
    Serial.write(buf, sizeof(buf));
  }
  digitalWrite(PIN_CS, HIGH);
}

void writeSectorCmd() {
  uint8_t hdr[4];
  if (!readExact(hdr, 4)) { Serial.println("ERR_HDR"); return; }
  uint32_t addr = (uint32_t)hdr[0] | ((uint32_t)hdr[1] << 8) | ((uint32_t)hdr[2] << 16) | ((uint32_t)hdr[3] << 24);
  if ((addr & 0xFFF) != 0 || addr >= flashSize) { Serial.println("ERR_ADDR"); return; }

  static uint8_t sbuf[4096];
  if (!readExact(sbuf, 4096)) { Serial.println("ERR_DATA"); return; }

  // Clear any block protection bits in Status Register (if set)
  writeEnable();
  digitalWrite(PIN_CS, LOW);
  spi.transfer(0x01);
  spi.transfer(0x00);
  digitalWrite(PIN_CS, HIGH);
  waitBusy();

  eraseSector4K(addr);
  for (uint32_t p = 0; p < 4096; p += 256) {
    pageProgram256(addr + p, sbuf + p);
  }

  // Immediate read-back verify
  digitalWrite(PIN_CS, LOW);
  spi.transfer(0x03);
  spi.transfer((addr >> 16) & 0xFF);
  spi.transfer((addr >> 8) & 0xFF);
  spi.transfer(addr & 0xFF);
  int mismatches = 0;
  for (int i = 0; i < 4096; i++) {
    uint8_t v = spi.transfer(0x00);
    if (v != sbuf[i]) mismatches++;
  }
  digitalWrite(PIN_CS, HIGH);

  if (mismatches == 0) {
    Serial.printf("OK_SECTOR 0x%06X\n", addr);
  } else {
    Serial.printf("ERR_VERIFY 0x%06X mismatches=%d\n", addr, mismatches);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_CS, OUTPUT);
  digitalWrite(PIN_CS, HIGH);
  spi.begin(PIN_CLK, PIN_MISO, PIN_MOSI, PIN_CS);
  spi.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  delay(1000);
  Serial.println("READY_SPI_FLASHER");
}

void loop() {
  if (Serial.available()) {
    char c = Serial.read();
    if (c == 'i') {
      readJedec();
    } else if (c == 'd') {
      dumpRawBinary();
    } else if (c == 'S') {
      writeSectorCmd();
    }
  }
}
