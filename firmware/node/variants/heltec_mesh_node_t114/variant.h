// Pin definitions for the Heltec Mesh Node T114 Rev. 2.0 (nRF52840 + SX1262), as used by the
// field node. Arduino pin numbers are the chip's own: P0.n is n, P1.n is 32 + n.
// Source: Heltec's Rev. 2.0 schematic and pin map.
#ifndef _VARIANT_HELTEC_MESH_NODE_T114_
#define _VARIANT_HELTEC_MESH_NODE_T114_

#define VARIANT_MCK (64000000ul)
#define USE_LFXO // 32.768 kHz crystal on the board

#include "WVariant.h"

#ifdef __cplusplus
extern "C" {
#endif

#define PINS_COUNT (48)
#define NUM_DIGITAL_PINS (48)
#define NUM_ANALOG_INPUTS (1)
#define NUM_ANALOG_OUTPUTS (0)

// Green LED, lit when the pin is LOW
#define PIN_LED1 (32 + 3)
#define LED_BUILTIN PIN_LED1
#define LED_GREEN PIN_LED1
#define LED_BLUE PIN_LED1
#define LED_RED PIN_LED1
#define LED_STATE_ON 0

#define PIN_BUTTON1 (32 + 10)

// Battery divider tap (P0.04 = AIN2). The divider is connected only while ADC_CTRL is HIGH.
#define PIN_A0 (4)
static const uint8_t A0 = PIN_A0;
#define ADC_RESOLUTION 14

// Serial1 is never started by the field node; these are the board's GNSS socket pins.
#define PIN_SERIAL1_RX (32 + 5)
#define PIN_SERIAL1_TX (32 + 7)

// SPI: the LoRa radio
#define SPI_INTERFACES_COUNT 1
#define PIN_SPI_MISO (0 + 23)
#define PIN_SPI_MOSI (0 + 22)
#define PIN_SPI_SCK (0 + 19)
static const uint8_t SS = (0 + 24);
static const uint8_t MOSI = PIN_SPI_MOSI;
static const uint8_t MISO = PIN_SPI_MISO;
static const uint8_t SCK = PIN_SPI_SCK;

// I2C on the header: P0.16 (SDA) and P0.13 (SCL), side by side on row P1
#define WIRE_INTERFACES_COUNT 1
#define PIN_WIRE_SDA (0 + 16)
#define PIN_WIRE_SCL (0 + 13)
static const uint8_t SDA = PIN_WIRE_SDA;
static const uint8_t SCL = PIN_WIRE_SCL;

// On-board flash (MX25R1635F). The field node only puts it into deep power-down.
#define PIN_QSPI_SCK (32 + 14)
#define PIN_QSPI_CS (32 + 15)
#define PIN_QSPI_IO0 (32 + 12)
#define PIN_QSPI_IO1 (32 + 13)
#define PIN_QSPI_IO2 (0 + 7)
#define PIN_QSPI_IO3 (0 + 5)

#ifdef __cplusplus
}
#endif

#endif
