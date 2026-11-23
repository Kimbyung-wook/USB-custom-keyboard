// clang-format off
#include "../hal/hal.h"
#include "protocol.h"
#include "storage.h"
#include "lock.h"
#include "macro.h"
#include "battery.h"
// clang-format on

#define U16(lo, hi) ((uint16_t)(lo) | ((uint16_t)(hi) << 8))

#define req HAL_REQ
#define res HAL_RES

// HELLO bytes 17-31 (docs/BOARD_INFO.md 2); the chip's unique ID follows
#define BOARD_INFO_SIZE 15
#ifdef BOARD_BATTERY
#define FEATURE_BATTERY BOARD_FEATURE_BATTERY
#else
#define FEATURE_BATTERY 0
#endif
#ifdef BOARD_BLE
#define FEATURE_BLE BOARD_FEATURE_BLE
#else
#define FEATURE_BLE 0
#endif
// Key nicknames (GUI labels) are stored in their own store area and carried by
// the NICK commands (READ_NICK/WRITE_NICK/COMMIT_NICK). Advertised on boards
// with room for that area (NICK_CAPACITY, not the 128-byte CH552).
#if NICK_CAPACITY
#define FEATURE_NICKNAME BOARD_FEATURE_NICKNAME
#else
#define FEATURE_NICKNAME 0
#endif
// HELLO's name field is a fixed 8 bytes, deliberately not NUL-terminated (an
// 8-character BOARD_NAME fills it exactly). Tell GCC so with the nonstring
// attribute; SDCC (CH552) has no __attribute__, so leave it empty there.
#if defined(__GNUC__)
#define MK_NONSTRING __attribute__((nonstring))
#else
#define MK_NONSTRING
#endif
__code struct {
  uint8_t head[7];
  char name[8] MK_NONSTRING;
} boardInfo = {{BOARD_INFO_VERSION, BOARD_CHIP_ID, BOARD_KEYS, BOARD_KNOBS,
                BOARD_ROWS,
                BOARD_FEATURES | FEATURE_BATTERY | FEATURE_BLE | FEATURE_NICKNAME |
                    ((BOARD_FEATURES & BOARD_FEATURE_LOCK) ? BOARD_FEATURE_AUTO_LOCK : 0),
                0},
               BOARD_NAME};

// Firmware ID that the GUI looks for in the .hex file before flashing it
// (docs/BOARD_INFO.md 4): "MKFW1:<board>:<chip>:<version>"
#define STR_(x) #x
#define STR(x) STR_(x)
__code char firmwareId[] = "MKFW1:" BOARD_NAME ":" BOARD_CHIP ":" STR(
    FW_MAJOR) "." STR(FW_MINOR) "." STR(FW_PATCH);

uint8_t protocol_poll(void) {
  __data uint8_t cmd;
  __data uint8_t status = ST_OK;
  __data uint8_t event = PROTO_EVT_NONE;

  // The response buffer is reused, so wait until the last one was collected
  if (!vendor_has_request() || vendor_in_busy()) {
    return PROTO_EVT_NONE;
  }
  cmd = req[0];

  for (__data uint8_t i = 0; i < 64; i++) {
    res[i] = 0;
  }
  res[0] = cmd | 0x80;
  res[1] = req[1]; // seq
  // GUI work keeps an open keyboard from auto-locking; the GUI's HELLO
  // (and BATTERY) polling does not, or a running GUI would keep it open forever
#ifdef BOARD_BATTERY
  if (cmd != CMD_HELLO && cmd != CMD_BATTERY) {
#else
  if (cmd != CMD_HELLO) {
#endif
    lock_activity();
  }

  switch (cmd) {
  case CMD_HELLO:
    res[3] = PROTO_VERSION;
    res[4] = FW_MAJOR;
    res[5] = FW_MINOR;
    res[6] = SLOT_COUNT;
    res[7] = BLOB_CAPACITY & 0xFF;
    res[8] = BLOB_CAPACITY >> 8;
    res[9] = lock_flags();
    res[10] = FW_PATCH;
    res[11] = FW_BUILD_YEAR & 0xFF;
    res[12] = FW_BUILD_YEAR >> 8;
    res[13] = FW_BUILD_MONTH;
    res[14] = FW_BUILD_DAY;
    res[15] = FW_BUILD_HOUR;
    res[16] = FW_BUILD_MINUTE;
    for (__data uint8_t i = 0; i < BOARD_INFO_SIZE; i++) {
      res[17 + i] = ((__code uint8_t *)&boardInfo)[i];
    }
    for (__data uint8_t i = 0; i < 4; i++) {
      res[32 + i] = hal_chip_uid(i);
    }
    break;

  case CMD_READ: {
    __data uint16_t offset = U16(req[2], req[3]);
    __data uint8_t len = req[4];
    if (lock_locked()) {
      status = ST_LOCKED;
      break;
    }
    // Up to STORE_CAPACITY, not BLOB_CAPACITY: lets the GUI read back an old
    // (pre-1.7.3) macro blob that reaches past BLOB_CAPACITY. A normal blob ends
    // within BLOB_CAPACITY, so this never exposes the nickname area on its own.
    if (len == 0 || len > PROTO_MAX_CHUNK || offset + len > STORE_CAPACITY) {
      status = ST_BAD_ARG;
      break;
    }
    res[3] = req[2];
    res[4] = req[3];
    res[5] = len;
    for (__data uint8_t i = 0; i < len; i++) {
      res[6 + i] = storage_read_byte(offset + i);
    }
    break;
  }

  // WRITE/COMMIT work while locked: a new config replaces everything
  // (the old one is blanked), so it gives nothing away and lets an owner
  // who forgot the pattern start over
  case CMD_WRITE:
    if (macro_busy()) {
      status = ST_BUSY;
    } else {
      status = storage_stage_write(U16(req[2], req[3]), req[4], req + 5);
    }
    break;

  case CMD_COMMIT:
    if (macro_busy()) {
      status = ST_BUSY;
    } else {
      status = storage_commit(U16(req[2], req[3]), U16(req[4], req[5]));
      if (status == ST_OK) {
#if NICK_CAPACITY
        // A macro overwrite while locked (someone replacing the config without
        // the pattern) also wipes the nicknames, so the old key names cannot be
        // read after the new owner sets their own pattern. An unlocked save (the
        // owner, or an old GUI that does not know nicknames) keeps them.
        if (lock_locked()) {
          storage_nick_wipe();
        }
#endif
        lock_config_changed();
        event = PROTO_EVT_SAVED;
      }
    }
    break;

  case CMD_TEST:
    if (lock_locked()) {
      status = ST_LOCKED;
    } else if (req[2] >= SLOT_COUNT) {
      status = ST_BAD_ARG;
    } else if (macro_busy()) {
      status = ST_BUSY;
    } else {
      macro_enqueue(req[2]); // an empty slot simply types nothing
    }
    break;

  case CMD_BOOT:
    if (lock_locked()) {
      status = ST_LOCKED;
    } else {
      event = PROTO_EVT_BOOT;
    }
    break;

#ifdef BOARD_BATTERY
  // Works while locked: the charge gives nothing away
  case CMD_BATTERY:
    battery_report(res + 3);
    break;
#endif

#ifdef BOARD_BLE
  // Clear BLE pairing (erase-only): fine while locked, like WRITE/COMMIT. The
  // reply carries no bond data; app.c flushes it, then clears and resets.
  case CMD_CLEAR_BONDS:
#if NICK_CAPACITY
    storage_nick_wipe(); // a factory reset clears the key names too
#endif
    event = PROTO_EVT_FACTORY;
    break;
#endif

#if NICK_CAPACITY
  // Key nicknames: like READ/WRITE/COMMIT but for the nickname area. All refused
  // while locked (the names are the owner's; a new device starts them empty).
  case CMD_READ_NICK: {
    __data uint16_t offset = U16(req[2], req[3]);
    __data uint8_t len = req[4];
    if (lock_locked()) {
      status = ST_LOCKED;
      break;
    }
    if (len == 0 || len > PROTO_MAX_CHUNK || offset + len > NICK_CAPACITY) {
      status = ST_BAD_ARG;
      break;
    }
    res[3] = req[2];
    res[4] = req[3];
    res[5] = len;
    for (__data uint8_t i = 0; i < len; i++) {
      res[6 + i] = storage_nick_read_byte(offset + i);
    }
    break;
  }

  case CMD_WRITE_NICK:
    if (lock_locked()) {
      status = ST_LOCKED;
    } else if (macro_busy()) {
      status = ST_BUSY;
    } else {
      status = storage_nick_stage_write(U16(req[2], req[3]), req[4], req + 5);
    }
    break;

  case CMD_COMMIT_NICK:
    if (lock_locked()) {
      status = ST_LOCKED;
    } else if (macro_busy()) {
      status = ST_BUSY;
    } else {
      status = storage_nick_commit(U16(req[2], req[3]), U16(req[4], req[5]));
    }
    break;
#endif

  default:
    status = ST_BAD_CMD;
    break;
  }

  res[2] = status;
  vendor_send();
  return event;
}
