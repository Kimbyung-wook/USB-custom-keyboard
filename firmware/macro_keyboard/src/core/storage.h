#ifndef __MK_STORAGE_H__
#define __MK_STORAGE_H__

#include <stdint.h>

#include "../config.h"

// Config blob (docs/PROTOCOL.md "설정 블롭 형식") of BLOB_CAPACITY bytes kept by the
// HAL (CH552 DataFlash, CH32V203 code flash), with a RAM copy used for typing.

void storage_init(void);

// Read raw blob bytes straight from DataFlash (for the READ command)
uint8_t storage_read_byte(__data blob_pos_t addr);

// Text of one slot in the RAM copy; length 0 when empty or the blob is invalid
__xdata uint8_t *storage_slot_text(__data uint8_t slot);
blob_pos_t storage_slot_len(__data uint8_t slot);

// Lock pattern: number of steps (0 = no lock) and the input numbers
uint8_t storage_lock_len(void);
__xdata uint8_t *storage_lock_steps(void);

// Settings slot: auto-lock minutes (0 = never)
uint8_t storage_autolock_minutes(void);

// Staging for WRITE/COMMIT. Return a protocol status code.
uint8_t storage_stage_write(__data uint16_t offset, __data uint8_t len,
                            __xdata uint8_t *data);
uint8_t storage_commit(__data uint16_t totalLen, __data uint16_t crc);

#if NICK_CAPACITY
// Key nicknames: their own store area (GUI labels; the firmware only keeps the
// bytes). READ_NICK/WRITE_NICK/COMMIT_NICK, same shape as READ/WRITE/COMMIT.
uint8_t storage_nick_read_byte(__data blob_pos_t addr); // addr 0 .. NICK_CAPACITY-1
uint8_t storage_nick_stage_write(__data uint16_t offset, __data uint8_t len,
                                 __xdata uint8_t *data);
uint8_t storage_nick_commit(__data uint16_t totalLen, __data uint16_t crc);
void storage_nick_wipe(void); // erase to all-empty (locked macro overwrite, CLEAR_BONDS)
#endif

uint16_t crc16_ccitt(__xdata uint8_t *data, __data uint16_t len);

#endif
