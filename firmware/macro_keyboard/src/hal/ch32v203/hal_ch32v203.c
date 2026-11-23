// RISC-V (CH32V20x) only: the Arduino (CH552, SDCC) build compiles every file under src/
#ifdef __riscv
// CH32V203C8U6 implementation of src/hal/hal.h (see hal_ch32v203.h).
#include <string.h>
#include "ch32v20x.h"
#include "ch32v20x_gpio.h"
#include "ch32v20x_rcc.h"
#include "ch32v20x_misc.h"
#include "ch32v20x_tim.h"
#include "ch32v20x_flash.h"
#include "boot_layout.h"
#include "debug.h"
#include "ch32v20x_usbfs_device.h"
#include "hal/hal.h"
#include "core/led.h"

#define NO_PORT 0xFF

static GPIO_TypeDef *portPtr(uint8_t port) {
  return port == 0 ? GPIOA : (port == 1 ? GPIOB : GPIOC);
}

static const uint8_t keyPins[BOARD_KEYS][2] = {BOARD_KEY_PINS};

static void pinMode(uint8_t port, uint8_t bit, GPIOMode_TypeDef mode) {
  GPIO_InitTypeDef init;
  init.GPIO_Pin = (uint16_t)(1u << bit);
  init.GPIO_Speed = GPIO_Speed_50MHz;
  init.GPIO_Mode = mode;
  GPIO_Init(portPtr(port), &init);
}

// ---- time: TIM2 counts milliseconds (SDK Delay_* reset SysTick) ----
// 16-bit counter at 1 kHz wraps at 65536 ms, same as hal_ms(): no call-rate
// limit (flash writes and long USB waits cannot lose time)
uint16_t hal_ms(void) { return (uint16_t)TIM2->CNT; }

// ---- keys ----
hal_sw_t hal_switches(void) {
  hal_sw_t sw = 0;
  for (uint8_t i = 0; i < BOARD_KEYS; i++) {
    if (!(portPtr(keyPins[i][0])->INDR & (1u << keyPins[i][1]))) {
      sw |= (hal_sw_t)(1u << i);
    }
  }
  return sw;
}

// ---- LEDs: software PWM on TIM3 ----
// A board file without BOARD_LED_PINS (LED pins not found yet, e.g. SAYO_2X6
// before its LED test) gets the empty functions after #else: keys only.
#ifdef BOARD_LED_PINS
static const uint8_t ledPins[BOARD_LED_ROWS][3][2] = {BOARD_LED_PINS};

// RGB LED per key. Each row has an R, G and B cathode line shared by its 3
// keys (low = lit); each key has its own anode pin (high = lit). The R, G and
// B of one LED share the anode current: lit together only red shows (lowest
// forward voltage). So the colors take turns: in a 16-tick phase one color's
// cathode line is low on every row and each key's anode carries that key's
// duty for the color. Only colors in use get a phase (one color: full time).
// PWM_STEPS x 1 kHz tick (TIM3), so about 1 kHz per phase. Full scale (palette
// value 40) differs per color because the green LED is much brighter.
// 64 steps (2026-11-07, was 16): smoother color wheel fades.
#ifndef PWM_STEPS
#define PWM_STEPS 64 // power of 2
#endif
#define PWM_TICK_US (1000u / PWM_STEPS) // TIM3 period at 1 MHz (15 us = 67 kHz for 64 steps)
#define DUTY16(x) ((x) * PWM_STEPS / 16) // duty given in 16ths
#define PALETTE_FULL 40
// R, G, B at palette value 40: the same top duty for every color (2026-11-07).
// Before: tuned for white with 16 steps R 10, G 7, B 14 (green LED is brighter).
#ifndef LED_FULL_DUTY
#define LED_FULL_DUTY DUTY16(14)
#endif
static const uint8_t fullDuty[3] = {LED_FULL_DUTY, LED_FULL_DUTY, LED_FULL_DUTY};
static const uint8_t anodePins[BOARD_KEYS][2] = {BOARD_KEY_LED_PINS};
static GPIO_TypeDef *anodePort[BOARD_KEYS];
static uint16_t anodeMask[BOARD_KEYS];
static volatile uint8_t keyDuty[BOARD_KEYS][3];
static volatile uint8_t colorsOn; // bit c: some key uses color c
static uint8_t tick;
static uint8_t phase; // color lit in this phase

static void anodesOff(void) {
  for (uint8_t i = 0; i < BOARD_KEYS; i++) {
    anodePort[i]->BCR = anodeMask[i];
  }
}

// Cathode line c of every row low (c > 2: all high)
static void cathodes(uint8_t lit) {
  for (uint8_t row = 0; row < BOARD_LED_ROWS; row++) {
    for (uint8_t c = 0; c < 3; c++) {
      uint8_t port = ledPins[row][c][0];
      uint32_t m;
      if (port == NO_PORT) {
        continue;
      }
      m = 1u << ledPins[row][c][1];
      if (c == lit) {
        portPtr(port)->BCR = m;
      } else {
        portPtr(port)->BSHR = m;
      }
    }
  }
}

void TIM3_IRQHandler(void) __attribute__((interrupt("machine")));
void TIM3_IRQHandler(void) {
  uint8_t t = tick;
  uint8_t p = phase;

  TIM3->INTFR = (uint16_t)~TIM_IT_Update;
  if (t == 0) {
    // Next color in use; anodes off first so no key flashes the old color
    uint8_t on = colorsOn;
    anodesOff();
    if (on) {
      do {
        p = p >= 2 ? 0 : (uint8_t)(p + 1);
      } while (!((on >> p) & 1));
      cathodes(p);
    } else {
      cathodes(3);
    }
    phase = p;
  }
  for (uint8_t i = 0; i < BOARD_KEYS; i++) {
    if (t < keyDuty[i][p]) {
      anodePort[i]->BSHR = anodeMask[i];
    } else {
      anodePort[i]->BCR = anodeMask[i];
    }
  }
  tick = (uint8_t)((t + 1) & (PWM_STEPS - 1));
}

void hal_leds(uint8_t color, hal_sw_t mask, uint8_t maskColor) {
  uint8_t on = 0;
  for (uint8_t i = 0; i < BOARD_KEYS; i++) {
    uint8_t k = (mask >> i) & 1 ? maskColor : color;
    for (uint8_t c = 0; c < 3; c++) {
      uint8_t d = (uint8_t)((hal_palette[k][c] * fullDuty[c] + PALETTE_FULL / 2) / PALETTE_FULL);
      keyDuty[i][c] = d;
      if (d) {
        on |= (uint8_t)(1u << c);
      }
    }
  }
  colorsOn = on;
}

// Every LED in one R, G, B (palette units 0..PALETTE_FULL): the power-up color
// wheel. Same top duty for every color (more steps for a smoother fade than the
// white-balanced fullDuty), 2026-11-07
#ifndef WHEEL_FULL_DUTY
#define WHEEL_FULL_DUTY LED_FULL_DUTY
#endif
#ifndef WHEEL_MIN_DUTY
#define WHEEL_MIN_DUTY 1
#endif
static uint8_t wheelDuty(uint8_t v) {
  uint8_t d = (uint8_t)((v * WHEEL_FULL_DUTY + PALETTE_FULL / 2) / PALETTE_FULL);
  // At least duty 1: every color keeps its phase, so the time share does not
  // jump when a color fades in or out (2026-11-07)
  return d < WHEEL_MIN_DUTY ? WHEEL_MIN_DUTY : d;
}

void hal_leds_rgb(uint8_t r, uint8_t g, uint8_t b) {
  const uint8_t rgb[3] = {r, g, b};
  uint8_t on = 0;
  for (uint8_t c = 0; c < 3; c++) {
    uint8_t d = wheelDuty(rgb[c]);
    for (uint8_t i = 0; i < BOARD_KEYS; i++) {
      keyDuty[i][c] = d;
    }
    if (d) {
      on |= (uint8_t)(1u << c);
    }
  }
  colorsOn = on;
}

// One LED in one R, G, B (the color wheel turning around the keys). Every key
// has its own duty in each color phase, so no phase changes. colorsOn only
// gains colors here; the next hal_leds sets it from scratch.
// BOARD_LED_RING_CHASE dims LEDs to 0: no minimum duty, or a faded LED would
// turn white and an off one glow. All three phases stay on instead (hence no
// jump in time share), until the next hal_leds.
void hal_led_key_rgb(uint8_t key, uint8_t r, uint8_t g, uint8_t b) {
  const uint8_t rgb[3] = {r, g, b};
#if BOARD_LED_RING_CHASE
  for (uint8_t c = 0; c < 3; c++) {
    keyDuty[key][c] = (uint8_t)((rgb[c] * WHEEL_FULL_DUTY + PALETTE_FULL / 2) / PALETTE_FULL);
  }
  colorsOn = 7;
#else
  uint8_t on = colorsOn;
  for (uint8_t c = 0; c < 3; c++) {
    uint8_t d = wheelDuty(rgb[c]);
    keyDuty[key][c] = d;
    if (d) {
      on |= (uint8_t)(1u << c);
    }
  }
  colorsOn = on;
#endif
}

static void ledInit(void) {
  TIM_TimeBaseInitTypeDef tb;
  NVIC_InitTypeDef nv;

  for (uint8_t i = 0; i < BOARD_KEYS; i++) {
    anodePort[i] = portPtr(anodePins[i][0]);
    anodeMask[i] = (uint16_t)(1u << anodePins[i][1]);
    anodePort[i]->BCR = anodeMask[i]; // dark
    pinMode(anodePins[i][0], anodePins[i][1], GPIO_Mode_Out_PP);
  }
  for (uint8_t row = 0; row < BOARD_LED_ROWS; row++) {
    for (uint8_t c = 0; c < 3; c++) {
      if (ledPins[row][c][0] != NO_PORT) {
        GPIO_WriteBit(portPtr(ledPins[row][c][0]), (uint16_t)(1u << ledPins[row][c][1]), Bit_SET);
        pinMode(ledPins[row][c][0], ledPins[row][c][1], GPIO_Mode_Out_PP);
      }
    }
  }
  RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3, ENABLE);
  tb.TIM_Period = PWM_TICK_US - 1; // 1 MHz / 15 = 67 kHz (64 steps)
  tb.TIM_Prescaler = 48 - 1;
  tb.TIM_ClockDivision = TIM_CKD_DIV1;
  tb.TIM_CounterMode = TIM_CounterMode_Up;
  tb.TIM_RepetitionCounter = 0;
  TIM_TimeBaseInit(TIM3, &tb);
  TIM_ITConfig(TIM3, TIM_IT_Update, ENABLE);
  nv.NVIC_IRQChannel = TIM3_IRQn;
  nv.NVIC_IRQChannelPreemptionPriority = 1;
  nv.NVIC_IRQChannelSubPriority = 1;
  nv.NVIC_IRQChannelCmd = ENABLE;
  NVIC_Init(&nv);
  TIM_Cmd(TIM3, ENABLE);
}
#else // no LED pins: nothing to drive
void hal_leds(uint8_t color, hal_sw_t mask, uint8_t maskColor) {
  (void)color;
  (void)mask;
  (void)maskColor;
}
void hal_leds_rgb(uint8_t r, uint8_t g, uint8_t b) {
  (void)r;
  (void)g;
  (void)b;
}
void hal_led_key_rgb(uint8_t key, uint8_t r, uint8_t g, uint8_t b) {
  (void)key;
  (void)r;
  (void)g;
  (void)b;
}
static void ledInit(void) {}
#endif // BOARD_LED_PINS

// ---- config storage: last STORE_CAPACITY bytes of flash, RAM shadow ----
// Erased flash reads 0xE339E339 (not 0xFF): storage.c sees an invalid blob and
// uses the defaults. The Makefile keeps the image below STORE_BASE.
#define FLASH_END 0x08010000u // CH32V203C8: 64 KB code flash
#define PAGE_SIZE 256u        // fast erase/program page
#define STORE_BASE BOOT_STORE_ADDR // boot_layout.h, shared with the bootloader
#if BOOT_STORE_ADDR + STORE_CAPACITY != FLASH_END
#error the config store must fill the flash end (STORE_CAPACITY, boot_layout.h)
#endif
#if STORE_CAPACITY % 256
#error STORE_CAPACITY must be whole 256-byte pages
#endif
static uint32_t shadow32[STORE_CAPACITY / 4]; // word aligned for page programming
#define shadow ((uint8_t *)shadow32)

uint8_t hal_store_read(blob_pos_t addr) { return shadow[addr]; }
void hal_store_write(blob_pos_t addr, uint8_t value) { shadow[addr] = value; }

uint8_t hal_store_flush(void) {
  // Rewrite only the pages that changed (fewer erase cycles, shorter pause)
  for (uint32_t off = 0; off < STORE_CAPACITY; off += PAGE_SIZE) {
    uint32_t addr = STORE_BASE + off;
    if (memcmp(shadow + off, (const void *)addr, PAGE_SIZE) == 0) {
      continue;
    }
    // No interrupt may run (and fetch from flash) mid erase/program, as in the
    // SDK FLASH example. A few ms per page: LED PWM pauses, USB NAKs meanwhile.
    __disable_irq();
    FLASH_Unlock_Fast();
    FLASH_ErasePage_Fast(addr);
    FLASH_ProgramPage_Fast(addr, shadow32 + off / 4);
    FLASH_Lock_Fast();
    __enable_irq();
  }
  if (memcmp(shadow, (const void *)STORE_BASE, STORE_CAPACITY) == 0) {
    return 1;
  }
  // Failed: make the shadow match what the next boot will read
  memcpy(shadow, (const void *)STORE_BASE, STORE_CAPACITY);
  return 0;
}

// ---- USB ----
uint8_t hal_res[64];

uint8_t kb_ready(void) { return USBFS_DevEnumStatus; }
uint8_t kb_busy(void) { return USBFS_Endp_Busy[DEF_UEP1]; }

uint8_t kb_send(uint8_t modifiers, uint8_t keycode) {
  uint8_t report[8] = {modifiers, 0, keycode, 0, 0, 0, 0, 0};
  return USBFS_Endp_DataUp(DEF_UEP1, report, 8, DEF_UEP_CPY_LOAD) == 0;
}

void kb_cancel(void) {
  USBFSD->UEP1_TX_CTRL = (USBFSD->UEP1_TX_CTRL & ~USBFS_UEP_T_RES_MASK) | USBFS_UEP_T_RES_NAK;
  USBFS_Endp_Busy[DEF_UEP1] = 0;
}

// Send the response, then accept the next request (EP2 OUT is NAKed while a
// request is being handled)
void vendor_send(void) {
  USBFS_Endp_DataUp(DEF_UEP2, hal_res, 64, DEF_UEP_CPY_LOAD);
  USBFS_Vendor_Req = 0;
  USBFSD->UEP2_RX_CTRL = (USBFSD->UEP2_RX_CTRL & ~USBFS_UEP_R_RES_MASK) | USBFS_UEP_R_RES_ACK;
}

// ---- system ----
void hal_init(void) {
  TIM_TimeBaseInitTypeDef tb;

  RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO | RCC_APB2Periph_GPIOA |
                             RCC_APB2Periph_GPIOB | RCC_APB2Periph_GPIOC,
                         ENABLE);
  // Frees PA13/PA14 (SWD) and PA15 (JTAG) for keys and LEDs
  GPIO_PinRemapConfig(GPIO_Remap_SWJ_Disable, ENABLE);
  NVIC_PriorityGroupConfig(NVIC_PriorityGroup_1);

  RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM2, ENABLE);
  tb.TIM_Period = 0xFFFF;
  tb.TIM_Prescaler = 48000 - 1; // 48 MHz / 48000 = 1 kHz
  tb.TIM_ClockDivision = TIM_CKD_DIV1;
  tb.TIM_CounterMode = TIM_CounterMode_Up;
  tb.TIM_RepetitionCounter = 0;
  TIM_TimeBaseInit(TIM2, &tb);
  TIM_Cmd(TIM2, ENABLE);

  Delay_Init(); // the USB driver uses Delay_Us/Delay_Ms

  // Every free pin pulled up (unused pins not left floating). PB6/PB7 are USB.
  // The LED anode pins among them are driven by ledInit.
  for (uint8_t bit = 0; bit < 16; bit++) {
    pinMode(0, bit, GPIO_Mode_IPU);
    if (bit != 6 && bit != 7) { // PB6/PB7: USBFS D-/D+
      pinMode(1, bit, GPIO_Mode_IPU);
    }
    if (bit >= 13) {
      pinMode(2, bit, GPIO_Mode_IPU);
    }
  }
  for (uint8_t i = 0; i < BOARD_KEYS; i++) {
    pinMode(keyPins[i][0], keyPins[i][1], GPIO_Mode_IPU);
  }
  memcpy(shadow, (const void *)STORE_BASE, STORE_CAPACITY);
  ledInit();
}

void hal_usb_start(void) {
  USBFS_RCC_Init();
  USBFS_Device_Init(ENABLE);
}

// BOOT command: with our bootloader (BOOTLOADER=1) leave the RAM mark so it
// stays after the reset (docs/BOOTLOADER_CH32V203.md). Without it only resets:
// the WCH ROM bootloader needs the BOOT bridge.
void hal_enter_bootloader(void) {
  uint16_t t0 = hal_ms();
  while ((uint16_t)(hal_ms() - t0) < 300) { // let the reply go out
  }
  // Detach (pull-up off) long enough for the host to see the device leave:
  // a bare reset is too short, the host keeps the old device and the
  // bootloader never gets enumerated (2026-11-07)
  NVIC_DisableIRQ(USBFS_IRQn);
  USBFSD->BASE_CTRL = USBFS_UC_RESET_SIE | USBFS_UC_CLR_ALL;
  USBFSD->UDEV_CTRL = 0;
  t0 = hal_ms();
  while ((uint16_t)(hal_ms() - t0) < 200) {
  }
#if BOOTLOADER
  *(volatile uint32_t *)BOOT_MARK_ADDR = BOOT_MARK_ENTER;
#endif
  *(volatile uint32_t *)0xE000E048u = 0xBEEF0080u; // PFIC CFGR: key + SYSRESET
  while (1) {
  }
}

uint8_t hal_chip_uid(uint8_t i) { return ((volatile uint8_t *)0x1FFFF7E8u)[i]; }

#endif // __riscv
