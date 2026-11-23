// clang-format off
#include "../hal/hal.h"
#include "protocol.h"
#include "storage.h"
// clang-format on

// RAM copy of the stored blob, and the staging area filled by WRITE. Every
// blob is checked in stage[] (also the one read from DataFlash at start-up)
// and copied to blob[] only when it is taken into use.
static __xdata uint8_t stage[STAGE_CAPACITY];
static __xdata blob_pos_t stageLen;
// Which blob stage[] holds: 0 = the macro config, 1 = the key-nickname area.
// A WRITE/WRITE_NICK at offset 0 sets it; a COMMIT of the other kind is refused,
// so a stray nick write cannot be committed as macros or the reverse. Always 0
// where there are no nicknames (CH552).
static __xdata uint8_t stageKind;
#if NICK_CAPACITY
// Length of the stored macro blob. An old (pre-1.7.3) CH32V203 blob can exceed
// BLOB_CAPACITY and reach into the nickname area; while it does, the names are
// read as empty and COMMIT_NICK is refused rather than corrupting the macros.
static __xdata blob_pos_t macroLen;
#endif
#if BOARD_STORE_ONE_BUFFER
// One buffer (CH573: the BLE stack needs the RAM): WRITE stages over the
// active copy. From the first chunk until a COMMIT the slots type nothing; a
// failed COMMIT reads the stored blob back. The lock pattern and auto-lock
// minutes are kept apart, so staging can never change them.
#define blob stage
static __xdata uint8_t staging;
static __xdata uint8_t lockSteps[LOCK_MAX_STEPS];
static __xdata uint8_t autolockMinutes;
#else
static __xdata uint8_t blob[STAGE_CAPACITY];
#endif

// Macro slots plus the lock pattern (SLOT_LOCK) and settings (SLOT_SETTINGS).
// Slots after these are accepted and ignored (newer GUIs).
#define STORED_SLOTS (SLOT_SETTINGS + 1)
static __xdata blob_pos_t slotOffset[STORED_SLOTS];
static __xdata blob_pos_t slotLength[STORED_SLOTS];

// uint16 lengths in the blob: payload at stage[4..5], each slot before its text.
// With 8-bit positions (CH552, 128 bytes) a high byte other than 0 is invalid.
#if BLOB_CAPACITY > 255
#define U16_AT(p) (stage[p] | ((uint16_t)stage[(p) + 1] << 8))
#define PAYLOAD_OK(total) (BLOB_HEADER_SIZE + U16_AT(4) == (total))
#define STORED_TOTAL() ((blob_pos_t)(BLOB_HEADER_SIZE + U16_AT(4)))
#else
#define PAYLOAD_OK(total) (stage[5] == 0 && BLOB_HEADER_SIZE + stage[4] == (total))
// A payload length over 255 is invalid anyway; 0xFF..0xFF (blank) fails too
#define STORED_TOTAL() (stage[5] ? 0 : BLOB_HEADER_SIZE + stage[4])
#endif

uint16_t crc16_ccitt(__xdata uint8_t *data, __data uint16_t len) {
  // CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no xorout
  __xdata uint8_t *__data p = data; // pointer kept in internal RAM
  __data uint16_t crc = 0xFFFF;
  while (len--) {
    crc ^= (uint16_t)(*p++) << 8;
    for (__data uint8_t bit = 0; bit < 8; bit++) {
      if (crc & 0x8000) {
        crc = (crc << 1) ^ 0x1021;
      } else {
        crc <<= 1;
      }
    }
  }
  return crc;
}

// Check the blob in stage[] and, with fill set, record the slot
// offsets/lengths. Returns 1 when valid. Always parsing the fixed stage[]
// with blob_pos_t positions (8-bit on CH552) keeps this short.
static uint8_t parseStage(__data blob_pos_t totalLen, __data uint8_t fill) {
  __data blob_pos_t pos;
  __data uint8_t count;

  // STAGE_CAPACITY, not BLOB_CAPACITY: an old CH32V203 blob can fill the whole
  // store. New writes are still capped at BLOB_CAPACITY (storage_stage_write).
  if (totalLen < BLOB_HEADER_SIZE || totalLen > STAGE_CAPACITY) {
    return 0;
  }
  if (stage[0] != 'M' || stage[1] != 'K' || stage[2] != 1) {
    return 0;
  }
  // Payload length (uint16) must make up exactly totalLen
  if (!PAYLOAD_OK(totalLen)) {
    return 0;
  }
  if (crc16_ccitt(stage + BLOB_HEADER_SIZE, totalLen - BLOB_HEADER_SIZE) !=
      (stage[6] | ((uint16_t)stage[7] << 8))) {
    return 0;
  }

  // Walk the slots: each is a uint16 length followed by its text
  count = stage[3];
  pos = BLOB_HEADER_SIZE;
  for (__data uint8_t i = 0; i < count; i++) {
    __data blob_pos_t len;
    if ((blob_pos_t)(pos + 2) > totalLen) {
      return 0;
    }
#if BLOB_CAPACITY > 255
    len = U16_AT(pos);
#else
    len = stage[pos];
    if (stage[pos + 1] != 0) {
      return 0; // longer than any blob
    }
#endif
    pos += 2;
    if (len > (blob_pos_t)(totalLen - pos)) {
      return 0;
    }
    if (i == SLOT_LOCK) {
      // Empty (no lock) or LOCK_MIN_STEPS..LOCK_MAX_STEPS input numbers
      if (len != 0 && (len < LOCK_MIN_STEPS || len > LOCK_MAX_STEPS)) {
        return 0;
      }
#if !(BOARD_FEATURES & BOARD_FEATURE_LOCK)
      // A board without pattern entry: a stored lock could never be opened
      if (len != 0) {
        return 0;
      }
#endif
      for (__data blob_pos_t j = 0; j < len; j++) {
        if (stage[pos + j] >= SLOT_COUNT) {
          return 0;
        }
      }
    }
    if (fill && i < STORED_SLOTS) {
      slotOffset[i] = pos;
      slotLength[i] = len;
    }
    pos += len;
  }
  return pos == totalLen;
}

// Take the valid blob in stage[] as the active config: copy it to blob[]
// and record its slots. An invalid one leaves every slot empty and no lock.
static void loadStage(__data blob_pos_t totalLen) {
  __data uint8_t ok;
  for (__data uint8_t i = 0; i < STORED_SLOTS; i++) {
    slotLength[i] = 0;
  }
  ok = parseStage(totalLen, 1);
  if (!ok) {
    // Parsing may have filled some slots before failing
    for (__data uint8_t i = 0; i < STORED_SLOTS; i++) {
      slotLength[i] = 0;
    }
  }
#if NICK_CAPACITY
  macroLen = ok ? totalLen : 0; // > BLOB_CAPACITY means it covers the nick area
#endif
#if BOARD_STORE_ONE_BUFFER
  for (__data uint8_t i = 0; i < slotLength[SLOT_LOCK]; i++) {
    lockSteps[i] = stage[slotOffset[SLOT_LOCK] + i];
  }
  autolockMinutes = slotLength[SLOT_SETTINGS] ? stage[slotOffset[SLOT_SETTINGS]] : 0;
  staging = 0;
#else
  for (__data blob_pos_t i = 0; i < STAGE_CAPACITY; i++) {
    blob[i] = stage[i];
  }
#endif
  stageLen = 0;
}

void storage_init(void) {
  // STAGE_CAPACITY (CH32V203: the full store) so an old macro blob that reaches
  // past BLOB_CAPACITY is read whole and still typed, not truncated or dropped.
  for (__data blob_pos_t i = 0; i < STAGE_CAPACITY; i++) {
    stage[i] = hal_store_read(i);
  }
  loadStage(STORED_TOTAL());
  stageKind = 0;
}

uint8_t storage_read_byte(__data blob_pos_t addr) { return hal_store_read(addr); }

__xdata uint8_t *storage_slot_text(__data uint8_t slot) {
  return blob + slotOffset[slot];
}

blob_pos_t storage_slot_len(__data uint8_t slot) {
  if (slot >= SLOT_COUNT) {
    return 0;
  }
#if BOARD_STORE_ONE_BUFFER
  if (staging) {
    return 0;
  }
#endif
  return slotLength[slot];
}

uint8_t storage_lock_len(void) { return (uint8_t)slotLength[SLOT_LOCK]; } // at most LOCK_MAX_STEPS

#if BOARD_STORE_ONE_BUFFER
__xdata uint8_t *storage_lock_steps(void) { return lockSteps; }

uint8_t storage_autolock_minutes(void) { return autolockMinutes; }
#else
__xdata uint8_t *storage_lock_steps(void) { return blob + slotOffset[SLOT_LOCK]; }

uint8_t storage_autolock_minutes(void) {
  return slotLength[SLOT_SETTINGS] ? blob[slotOffset[SLOT_SETTINGS]] : 0;
}
#endif

uint8_t storage_stage_write(__data uint16_t offset, __data uint8_t len,
                            __xdata uint8_t *data) {
  if (len == 0 || len > PROTO_MAX_CHUNK) {
    return ST_BAD_ARG;
  }
  if (offset + len > BLOB_CAPACITY) {
    return ST_TOO_BIG;
  }
  // A transfer starts at offset 0 and continues without gaps; a nickname write
  // in between (stageKind 1) invalidates it
  if (offset == 0) {
    stageLen = 0;
    stageKind = 0;
  } else if (offset != stageLen || stageKind != 0) {
    return ST_BAD_ARG;
  }
#if BOARD_STORE_ONE_BUFFER
  staging = 1;
#endif
  for (__data uint8_t i = 0; i < len; i++) {
    stage[offset + i] = data[i];
  }
  stageLen = offset + len;
  return ST_OK;
}

static uint8_t commitStage(__data uint16_t totalLen, __data uint16_t crc) {
  if (stageKind != 0) { // a nickname blob is staged, not a macro one
    return ST_BAD_ARG;
  }
  if (totalLen > BLOB_CAPACITY) {
    return ST_TOO_BIG;
  }
  if (totalLen < BLOB_HEADER_SIZE || totalLen != stageLen) {
    return ST_BAD_ARG;
  }
  if (!PAYLOAD_OK(totalLen)) {
    return ST_BAD_ARG;
  }
  if ((stage[6] | ((uint16_t)stage[7] << 8)) != crc ||
      crc16_ccitt(stage + BLOB_HEADER_SIZE, totalLen - BLOB_HEADER_SIZE) != crc) {
    return ST_BAD_CRC;
  }
  if (!parseStage((blob_pos_t)totalLen, 0)) {
    return ST_BAD_ARG;
  }

  // The rest is blanked so an old config can never be read back (READ
  // accepts any offset up to the capacity)
  for (__data blob_pos_t i = (blob_pos_t)totalLen; i < BLOB_CAPACITY; i++) {
    stage[i] = 0xFF;
  }
  // Program only the bytes that differ, to spare DataFlash write cycles
  for (__data blob_pos_t i = 0; i < BLOB_CAPACITY; i++) {
    if (hal_store_read(i) != stage[i]) {
      hal_store_write(i, stage[i]);
      if (hal_store_read(i) != stage[i]) {
        storage_init(); // keep using whatever is really stored
        return ST_FLASH_ERR;
      }
    }
  }

  if (!hal_store_flush()) {
    storage_init();
    return ST_FLASH_ERR;
  }
  loadStage((blob_pos_t)totalLen);
  return ST_OK;
}

uint8_t storage_commit(__data uint16_t totalLen, __data uint16_t crc) {
  __data uint8_t st = commitStage(totalLen, crc);
#if BOARD_STORE_ONE_BUFFER
  if (staging) {
    storage_init(); // refused: back to the stored blob
  }
#endif
  return st;
}

#if NICK_CAPACITY
// ---- key nicknames: their own store area, [BLOB_CAPACITY, STORE_CAPACITY) ----
// Same blob format as the macro config, but the firmware never reads the names;
// it only keeps the bytes for the GUI (READ_NICK/WRITE_NICK/COMMIT_NICK). An
// invalid area (erased, or a bad CRC) reads back as all-empty on the GUI side.
uint8_t storage_nick_read_byte(__data blob_pos_t addr) {
  // An old macro blob still covering the nickname area: no names to read yet.
  if (macroLen > BLOB_CAPACITY) {
    return 0xFF;
  }
  return hal_store_read((blob_pos_t)(BLOB_CAPACITY + addr));
}

uint8_t storage_nick_stage_write(__data uint16_t offset, __data uint8_t len,
                                 __xdata uint8_t *data) {
  if (len == 0 || len > PROTO_MAX_CHUNK) {
    return ST_BAD_ARG;
  }
  if (offset + len > NICK_CAPACITY) {
    return ST_TOO_BIG;
  }
  // Starts a nickname staging (stageKind 1); a macro write in between cancels it
  if (offset == 0) {
    stageLen = 0;
    stageKind = 1;
  } else if (offset != stageLen || stageKind != 1) {
    return ST_BAD_ARG;
  }
#if BOARD_STORE_ONE_BUFFER
  staging = 1; // the shared buffer holds nicknames now: slots type nothing
#endif
  for (__data uint8_t i = 0; i < len; i++) {
    stage[offset + i] = data[i];
  }
  stageLen = offset + len;
  return ST_OK;
}

uint8_t storage_nick_commit(__data uint16_t totalLen, __data uint16_t crc) {
  __data uint8_t st = ST_OK;
  if (stageKind != 1) { // a macro blob is staged, not a nickname one
    return ST_BAD_ARG;
  }
  // An old macro blob covers the nickname area: writing names would corrupt the
  // macros. Refuse with ST_TOO_BIG (the GUI reads it as "shrink the macros").
  if (macroLen > BLOB_CAPACITY) {
    return ST_TOO_BIG;
  }
  if (totalLen > NICK_CAPACITY) {
    return ST_TOO_BIG;
  }
  if (totalLen < BLOB_HEADER_SIZE || totalLen != stageLen) {
    return ST_BAD_ARG;
  }
  if (stage[0] != 'M' || stage[1] != 'K' || stage[2] != 1 || !PAYLOAD_OK(totalLen)) {
    return ST_BAD_ARG;
  }
  if ((stage[6] | ((uint16_t)stage[7] << 8)) != crc ||
      crc16_ccitt(stage + BLOB_HEADER_SIZE, totalLen - BLOB_HEADER_SIZE) != crc) {
    return ST_BAD_CRC;
  }
  // Blank the rest so an old name can never be read back
  for (__data blob_pos_t i = (blob_pos_t)totalLen; i < NICK_CAPACITY; i++) {
    stage[i] = 0xFF;
  }
  for (__data blob_pos_t i = 0; i < NICK_CAPACITY; i++) {
    __data blob_pos_t a = (blob_pos_t)(BLOB_CAPACITY + i);
    if (hal_store_read(a) != stage[i]) {
      hal_store_write(a, stage[i]);
    }
  }
  if (!hal_store_flush()) {
    st = ST_FLASH_ERR;
  }
  storage_init(); // reload the macro blob into stage[] (it was clobbered)
  return st;
}

// Erase the nickname area to all-empty. The firmware does this itself on a
// locked macro overwrite and on CLEAR_BONDS so a new owner cannot read the old
// owner's key names after taking the slot.
void storage_nick_wipe(void) {
  __data uint8_t any = 0;
  for (__data blob_pos_t i = 0; i < NICK_CAPACITY; i++) {
    __data blob_pos_t a = (blob_pos_t)(BLOB_CAPACITY + i);
    if (hal_store_read(a) != 0xFF) {
      hal_store_write(a, 0xFF);
      any = 1;
    }
  }
  if (any) {
    (void)hal_store_flush(); // best effort: the macro commit already reported its status
  }
}
#endif
