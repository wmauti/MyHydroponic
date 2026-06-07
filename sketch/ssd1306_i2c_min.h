/*******************************************************************************
 * ssd1306_i2c_min.h - Minimal SSD1306 128x64 I2C driver for Arduino UNO Q
 *
 * This avoids the Adafruit_SSD1306 fast-GPIO/SPI compile path that is currently
 * incompatible with the UNO Q Zephyr core. It implements only the subset used by
 * oled_display.h: buffer drawing, text printing, rectangles and display flush.
 ******************************************************************************/
#pragma once

#include <Arduino.h>
#include <Wire.h>
#include <string.h>

#ifndef SSD1306_BLACK
#define SSD1306_BLACK 0
#endif

#ifndef SSD1306_WHITE
#define SSD1306_WHITE 1
#endif

#ifndef SSD1306_SWITCHCAPVCC
#define SSD1306_SWITCHCAPVCC 0x02
#endif

class SSD1306I2CMin : public Print {
public:
  SSD1306I2CMin(int16_t w, int16_t h, TwoWire* wire, int8_t resetPin)
    : _width(w), _height(h), _wire(wire), _resetPin(resetPin) {}

  bool begin(uint8_t vccstate, uint8_t i2caddr, bool reset = true, bool periphBegin = true) {
    (void)vccstate;
    _addr = i2caddr;

    if (periphBegin) _wire->begin();

    if (reset && _resetPin >= 0) {
      pinMode(_resetPin, OUTPUT);
      digitalWrite(_resetPin, HIGH);
      delay(1);
      digitalWrite(_resetPin, LOW);
      delay(10);
      digitalWrite(_resetPin, HIGH);
    }

    if (!_ping()) return false;

    static const uint8_t initSeq[] = {
      0xAE,       // display off
      0xD5, 0x80, // clock divide
      0xA8, 0x3F, // multiplex 1/64
      0xD3, 0x00, // display offset
      0x40,       // start line
      0x8D, 0x14, // charge pump on
      0x20, 0x00, // horizontal addressing
      0xA1,       // segment remap
      0xC8,       // COM scan dec
      0xDA, 0x12, // COM pins
      0x81, 0xCF, // contrast
      0xD9, 0xF1, // pre-charge
      0xDB, 0x40, // VCOM detect
      0xA4,       // resume RAM display
      0xA6,       // normal display
      0x2E,       // deactivate scroll
      0xAF        // display on
    };

    for (uint8_t i = 0; i < sizeof(initSeq); i++) {
      if (!_command(initSeq[i])) return false;
    }

    clearDisplay();
    display();
    return true;
  }

  void clearDisplay() {
    memset(_buffer, 0, sizeof(_buffer));
    _cursorX = 0;
    _cursorY = 0;
  }

  void display() {
    if (!_command(0x21)) return; // column address
    if (!_command(0)) return;
    if (!_command((uint8_t)(_width - 1))) return;
    if (!_command(0x22)) return; // page address
    if (!_command(0)) return;
    if (!_command((uint8_t)((_height / 8) - 1))) return;

    const uint16_t total = (uint16_t)_width * (uint16_t)_height / 8;
    for (uint16_t offset = 0; offset < total; offset += 16) {
      uint8_t count = (total - offset >= 16) ? 16 : (uint8_t)(total - offset);
      _wire->beginTransmission(_addr);
      _wire->write(0x40); // data stream
      for (uint8_t i = 0; i < count; i++) {
        _wire->write(_buffer[offset + i]);
      }
      if (_wire->endTransmission() != 0) return;
    }
  }

  void drawPixel(int16_t x, int16_t y, uint16_t color) {
    if (x < 0 || y < 0 || x >= _width || y >= _height) return;
    uint16_t idx = (uint16_t)x + ((uint16_t)y / 8) * (uint16_t)_width;
    uint8_t mask = (uint8_t)(1 << (y & 7));
    if (color) {
      _buffer[idx] |= mask;
    } else {
      _buffer[idx] &= (uint8_t)~mask;
    }
  }

  void drawFastHLine(int16_t x, int16_t y, int16_t w, uint16_t color) {
    fillRect(x, y, w, 1, color);
  }

  void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) {
    if (w <= 0 || h <= 0) return;

    int16_t x0 = (x < 0) ? 0 : x;
    int16_t y0 = (y < 0) ? 0 : y;
    int16_t x1 = x + w - 1;
    int16_t y1 = y + h - 1;
    if (x1 >= _width) x1 = _width - 1;
    if (y1 >= _height) y1 = _height - 1;
    if (x0 > x1 || y0 > y1) return;

    for (int16_t yy = y0; yy <= y1; yy++) {
      for (int16_t xx = x0; xx <= x1; xx++) {
        drawPixel(xx, yy, color);
      }
    }
  }

  void setCursor(int16_t x, int16_t y) {
    _cursorX = x;
    _cursorY = y;
  }

  void setTextColor(uint16_t color) {
    _textColor = color;
  }

  void setTextSize(uint8_t size) {
    _textSize = (size == 0) ? 1 : size;
  }

  using Print::write;
  size_t write(uint8_t c) override {
    if (c == '\r') return 1;
    if (c == '\n') {
      _cursorX = 0;
      _cursorY += (int16_t)(8 * _textSize);
      return 1;
    }

    const int16_t cellW = (int16_t)(6 * _textSize);
    const int16_t cellH = (int16_t)(8 * _textSize);
    if (_cursorX + cellW > _width) {
      _cursorX = 0;
      _cursorY += cellH;
    }
    if (_cursorY >= _height) return 1;

    _drawChar(_cursorX, _cursorY, c);
    _cursorX += cellW;
    return 1;
  }

private:
  int16_t _width;
  int16_t _height;
  TwoWire* _wire;
  int8_t _resetPin;
  uint8_t _addr = 0x3C;
  int16_t _cursorX = 0;
  int16_t _cursorY = 0;
  uint16_t _textColor = SSD1306_WHITE;
  uint8_t _textSize = 1;
  uint8_t _buffer[128 * 64 / 8] = {};

  bool _ping() {
    _wire->beginTransmission(_addr);
    return _wire->endTransmission() == 0;
  }

  bool _command(uint8_t cmd) {
    _wire->beginTransmission(_addr);
    _wire->write(0x00); // command
    _wire->write(cmd);
    return _wire->endTransmission() == 0;
  }

  static const uint8_t* _glyphRows(uint8_t c) {
    static const uint8_t space[7] = {0, 0, 0, 0, 0, 0, 0};
    static const uint8_t digits[10][7] = {
      {0b01110, 0b10001, 0b10011, 0b10101, 0b11001, 0b10001, 0b01110},
      {0b00100, 0b01100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110},
      {0b01110, 0b10001, 0b00001, 0b00010, 0b00100, 0b01000, 0b11111},
      {0b11110, 0b00001, 0b00001, 0b01110, 0b00001, 0b00001, 0b11110},
      {0b00010, 0b00110, 0b01010, 0b10010, 0b11111, 0b00010, 0b00010},
      {0b11111, 0b10000, 0b10000, 0b11110, 0b00001, 0b00001, 0b11110},
      {0b00110, 0b01000, 0b10000, 0b11110, 0b10001, 0b10001, 0b01110},
      {0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000},
      {0b01110, 0b10001, 0b10001, 0b01110, 0b10001, 0b10001, 0b01110},
      {0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00010, 0b11100}
    };
    static const uint8_t letters[26][7] = {
      {0b01110, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}, // A
      {0b11110, 0b10001, 0b10001, 0b11110, 0b10001, 0b10001, 0b11110}, // B
      {0b01111, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b01111}, // C
      {0b11110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b11110}, // D
      {0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111}, // E
      {0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b10000}, // F
      {0b01111, 0b10000, 0b10000, 0b10011, 0b10001, 0b10001, 0b01111}, // G
      {0b10001, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}, // H
      {0b01110, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110}, // I
      {0b00001, 0b00001, 0b00001, 0b00001, 0b10001, 0b10001, 0b01110}, // J
      {0b10001, 0b10010, 0b10100, 0b11000, 0b10100, 0b10010, 0b10001}, // K
      {0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b11111}, // L
      {0b10001, 0b11011, 0b10101, 0b10101, 0b10001, 0b10001, 0b10001}, // M
      {0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0b10001, 0b10001}, // N
      {0b01110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110}, // O
      {0b11110, 0b10001, 0b10001, 0b11110, 0b10000, 0b10000, 0b10000}, // P
      {0b01110, 0b10001, 0b10001, 0b10001, 0b10101, 0b10010, 0b01101}, // Q
      {0b11110, 0b10001, 0b10001, 0b11110, 0b10100, 0b10010, 0b10001}, // R
      {0b01111, 0b10000, 0b10000, 0b01110, 0b00001, 0b00001, 0b11110}, // S
      {0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100}, // T
      {0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110}, // U
      {0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01010, 0b00100}, // V
      {0b10001, 0b10001, 0b10001, 0b10101, 0b10101, 0b10101, 0b01010}, // W
      {0b10001, 0b10001, 0b01010, 0b00100, 0b01010, 0b10001, 0b10001}, // X
      {0b10001, 0b10001, 0b01010, 0b00100, 0b00100, 0b00100, 0b00100}, // Y
      {0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b11111}  // Z
    };
    static const uint8_t colon[7]      = {0, 0b00100, 0b00100, 0, 0b00100, 0b00100, 0};
    static const uint8_t dot[7]        = {0, 0, 0, 0, 0, 0b00100, 0b00100};
    static const uint8_t comma[7]      = {0, 0, 0, 0, 0, 0b00100, 0b01000};
    static const uint8_t minus[7]      = {0, 0, 0, 0b11111, 0, 0, 0};
    static const uint8_t plus[7]       = {0, 0b00100, 0b00100, 0b11111, 0b00100, 0b00100, 0};
    static const uint8_t slash[7]      = {0b00001, 0b00010, 0b00010, 0b00100, 0b01000, 0b01000, 0b10000};
    static const uint8_t apost[7]      = {0b00100, 0b00100, 0b01000, 0, 0, 0, 0};
    static const uint8_t bang[7]       = {0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0, 0b00100};
    static const uint8_t question[7]   = {0b01110, 0b10001, 0b00001, 0b00010, 0b00100, 0, 0b00100};
    static const uint8_t bullet[7]     = {0, 0, 0b01110, 0b01110, 0b01110, 0, 0};
    static const uint8_t degree[7]     = {0b01100, 0b10010, 0b10010, 0b01100, 0, 0, 0};
    static const uint8_t equals[7]     = {0, 0, 0b11111, 0, 0b11111, 0, 0};
    static const uint8_t tilde[7]      = {0, 0, 0b01000, 0b10101, 0b00010, 0, 0};
    static const uint8_t underscore[7] = {0, 0, 0, 0, 0, 0, 0b11111};

    if (c >= 'a' && c <= 'z') c = (uint8_t)(c - 'a' + 'A');
    if (c >= '0' && c <= '9') return digits[c - '0'];
    if (c >= 'A' && c <= 'Z') return letters[c - 'A'];

    switch (c) {
      case ' ': return space;
      case ':': return colon;
      case '.': return dot;
      case ',': return comma;
      case '-': return minus;
      case '+': return plus;
      case '/': return slash;
      case '\'': return apost;
      case '!': return bang;
      case '?': return question;
      case '_': return underscore;
      case '=': return equals;
      case '~': return tilde;
      case 0x04: return plus;
      case 0x05: return tilde;
      case 0x06: return equals;
      case 0x07: return bullet;
      case 0xB0: return degree;
      default: return question;
    }
  }

  void _drawChar(int16_t x, int16_t y, uint8_t c) {
    const uint8_t* rows = _glyphRows(c);
    for (uint8_t yy = 0; yy < 7; yy++) {
      for (uint8_t xx = 0; xx < 5; xx++) {
        if (rows[yy] & (uint8_t)(1 << (4 - xx))) {
          int16_t px = x + (int16_t)(xx * _textSize);
          int16_t py = y + (int16_t)(yy * _textSize);
          if (_textSize == 1) {
            drawPixel(px, py, _textColor);
          } else {
            fillRect(px, py, _textSize, _textSize, _textColor);
          }
        }
      }
    }
  }
};
