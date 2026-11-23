#ifndef __MK_CONFIG_H__
#define __MK_CONFIG_H__

#include <stdint.h>

// Firmware version reported by HELLO and the USB device descriptor
#define FW_MAJOR 1
#define FW_MINOR 7
#define FW_PATCH 3

// Build date reported by HELLO, passed in by tools/build_fw.ps1
// (-DFW_BUILD_YEAR=2026 ...). It stays 0 ("no date") in other builds such
// as the Arduino IDE: __DATE__ would go stale there, because an unchanged
// sketch is not recompiled.
#ifndef FW_BUILD_YEAR
#define FW_BUILD_YEAR 0
#endif
#ifndef FW_BUILD_MONTH
#define FW_BUILD_MONTH 0
#endif
#ifndef FW_BUILD_DAY
#define FW_BUILD_DAY 0
#endif
#ifndef FW_BUILD_HOUR
#define FW_BUILD_HOUR 0
#endif
#ifndef FW_BUILD_MINUTE
#define FW_BUILD_MINUTE 0
#endif

// USB identity (docs/PROTOCOL.md)
#define USB_VID 0x1209
#define USB_PID 0xC55D

// Board file: chip, key/knob count, pins (docs/BOARD_INFO.md 6). Pick one
// with -DBOARD_xxx (tools/build_fw.ps1 -Board); a build without one, such as
// the Arduino IDE, gets the 6-key keyboard.
#define BOARD_INFO_VERSION 1 // HELLO byte 17
#define BOARD_FEATURE_RGB_LED 0x01
#define BOARD_FEATURE_LOCK 0x02
#define BOARD_FEATURE_BATTERY 0x04 // CMD_BATTERY answers (set from BOARD_BATTERY, 1.7)
#define BOARD_FEATURE_AUTO_LOCK 0x08 // settings slot: auto-lock minutes (1.4.0)
#define BOARD_FEATURE_BLE 0x10 // BLE board: CMD_CLEAR_BONDS clears pairing (set from BOARD_BLE)
#define BOARD_FEATURE_NICKNAME 0x20 // key nicknames in their own store area (CH32V203/CH573, 1.7.3)
// CH55xduino pin numbers are port * 10 + bit
#define PIN_PORT(p) ((p) / 10)
#define PIN_BIT(p) (1 << ((p) % 10))
#if defined(BOARD_HEADER)
// A board file outside src/boards, e.g. tests/host/boards (boards not yet in
// gui/core/boards.py): -DBOARD_HEADER="\"path\""
#include BOARD_HEADER
#elif defined(BOARD_MK6K1NL)
#include "boards/mk6k1nl.h"
#elif defined(BOARD_SAYO_3X3)
#include "boards/sayo_3x3.h"
#elif defined(BOARD_SAYO_2X4)
#include "boards/sayo_2x4.h"
#elif defined(BOARD_SAYO_2X6)
#include "boards/sayo_2x6.h"
#elif defined(BOARD_JUZH_3B4)
// Kept beside its HAL (not yet in gui/core/boards.py BOARDS): jl_build_ac6321a.sh
#include "hal/ac6321a/juzh_3b4.h"
#else
#include "boards/mk6k1nl.h"
#endif
// BOARD_NAME fills HELLO's 8-byte name field: at most 8 characters. A
// negative array size stops the build. Not under SDCC: there the typedef
// costs 72 bytes of code (the string is emitted); tests/host builds every
// board with gcc, so a CH552 board name is still checked
#ifndef __SDCC
typedef char board_name_fits[sizeof(BOARD_NAME) <= 9 ? 1 : -1];
#endif

// Slots (docs/BOARD_INFO.md 1): keys, then CW, CCW, PRESS of each knob
// (knob n at BOARD_KEYS + 3n). Two knobs at most: hal_encoder() packs the
// lines of knob n in bits 2n+1 (A) and 2n (B) of one byte, and input.c has
// one path for one knob (the CH552 code as it was) and one for two.
#if BOARD_KNOBS > 2
#error the sketch reads at most two knobs
#endif
#define SLOT_COUNT (BOARD_KEYS + 3 * BOARD_KNOBS)
#if BOARD_KNOBS
#define SLOT_KNOB_CW BOARD_KEYS
#define SLOT_KNOB_CCW (BOARD_KEYS + 1)
#define SLOT_KNOB_PRESS (BOARD_KEYS + 2)
#endif
#define SLOT_KNOB_N(n) (BOARD_KEYS + 3 * (n)) // knob n: + 0 CW, + 1 CCW, + 2 PRESS
#if SLOT_COUNT > 63
#error too many slots (docs/BOARD_INFO.md 1)
#endif

// Lock pattern (docs/PROTOCOL.md "패턴 암호"): optional last slot of the
// blob, one byte per step holding the slot number of the input
#define SLOT_LOCK SLOT_COUNT
#define LOCK_MIN_STEPS 2          // 4 before 1.6.0
#define LOCK_MAX_STEPS 8
#define LOCK_MAX_FAILS 5          // then inputs are ignored until replugged
#define LOCK_HOLD_MS 2000          // knob (or key, no knob) hold that starts a pattern entry (3000 before 1.3.1)
// A pause this long cancels a pattern entry (unlock / re-lock)
#define LOCK_UNLOCK_TIMEOUT_MS 10000
#define LOCK_RELOCK_TIMEOUT_MS 10000

// Settings (docs/PROTOCOL.md "설정 슬롯"): optional slot after the lock slot.
// Byte 0 = auto-lock minutes: an open keyboard with a lock pattern locks
// after that long without input (0 or no settings slot = never).
#define SLOT_SETTINGS (SLOT_LOCK + 1)

// Config blob size (HELLO bytes 7-8), per chip:
// - CH552: the 128-byte DataFlash
// - CH32V203C8 (flash 64 KB, RAM 20 KB): the last 4 KB of code flash
//   (16 pages of 256 B at 0x0800F000). RAM holds 3 copies (storage blob/stage,
//   HAL shadow) = 12 KB. Makefile.ch32v203 passes the same STORE_SIZE.
// BLOB_CAPACITY is the macro blob's size (HELLO bytes 7-8). The flash store the
// HAL keeps is STORE_CAPACITY = BLOB_CAPACITY + NICK_CAPACITY: the macro blob
// first, then the key-nickname area (1.7.3) on boards with room (not the 128 B
// CH552). CH32V203's store is the last STORE_CAPACITY bytes of flash (4096: the
// 3584 B macro blob was reduced from 4096 to fit the 512 B nickname area; the
// bootloader keeps this whole region). The Makefiles pass BLOB_CAPACITY.
#ifndef BLOB_CAPACITY
#if BOARD_HAL_CH32V20X
#define BLOB_CAPACITY 3584
#else
#define BLOB_CAPACITY 128
#endif
#endif
// Key nicknames live in their own store area, read/written by the NICK commands
// (docs/PROTOCOL.md). Only the HALs that keep that area: CH32V203 and CH573.
// Not the 128 B CH552, and not AC6321A (JUZH_3B4), whose HAL has no store area.
// The GUI (gui/core/boards.py, hello_features) matches this exact condition.
#if BOARD_HAL_CH32V20X || BOARD_HAL_CH573
#define NICK_CAPACITY 512 // SLOT_COUNT * (2 + NICKNAME_MAX) <= 512 (12 keys, 24 B)
#else
#define NICK_CAPACITY 0
#endif
#define STORE_CAPACITY (BLOB_CAPACITY + NICK_CAPACITY) // the whole flash store
#define BLOB_HEADER_SIZE 8

// The staging / working buffer holds the macro blob being read or written. It
// must be big enough to read an old (pre-1.7.3) macro blob that filled the
// whole store before the nickname area was carved out of it: on CH32V203 that
// is the full 4 KB store. Elsewhere the macro blob never exceeds BLOB_CAPACITY
// (CH573's blob was always 2048; CH552's store is 128). The nickname area is
// reached through the HAL store, not this buffer, so it adds nothing here.
#if BOARD_HAL_CH32V20X
#define STAGE_CAPACITY STORE_CAPACITY
#else
#define STAGE_CAPACITY BLOB_CAPACITY
#endif

// Position/length inside the store: 8-bit keeps the CH552 code short
#if STORE_CAPACITY > 255
typedef uint16_t blob_pos_t;
#else
typedef uint8_t blob_pos_t;
#endif

#endif
