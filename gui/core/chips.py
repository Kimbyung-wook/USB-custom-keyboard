"""Chips the firmware update knows (docs/BOARD_INFO.md 4).

Looked up by the chip ID the bootloader's Detect reports (also HELLO byte 18).
"""
from __future__ import annotations

from dataclasses import dataclass
from .i18n import N_, tr


@dataclass(frozen=True)
class Chip:
    chip_id: int
    name: str            # e.g. "CH552", also vnproch55x's -t value
    flash_size: int      # code flash usable by firmware (bootloader above)
    supported: bool      # this firmware is built and tested for it
    note: str = ""       # why it is not supported


CHIPS = {c.chip_id: c for c in (
    Chip(0x51, "CH551", 10240, False, N_("펌웨어 미지원 (USB 버퍼를 줄여야 함)")),
    Chip(0x52, "CH552", 14336, True),
    Chip(0x54, "CH554", 14336, False, N_("확인하지 않은 칩")),
    # CH32V203C8: flash 64 KB, RAM 20 KB. Our bootloader takes the first 8 KB,
    # the app info 256 B and the config the last 4 KB (boot_layout.h): the app
    # gets 52992 B. id 0x19 = the family byte of wchisp's CH32V203C8U6[0x3019] (chip 0x30; checked on SAYO_3X3). Flashed by gui/core/hidboot.py (.bin)
    Chip(0x19, "CH32V203", 52992, False, N_("vnproch55x로는 올리지 못합니다. 자체 부트로더(hidboot)로 올립니다 (docs/BOOTLOADER_CH32V203.md)")),
    # CH573: code flash 448 KB. Our bootloader takes the first 8 KB and the app
    # info the next 4 KB (firmware/bootloader_ch573/boot_layout.h): the app gets
    # 446464 B from 0x3000; the config lives in the separate data EEPROM.
    # id 0x73 = BOARD_CHIP_ID of SAYO_2B3 (src/hal/ch573/sayo_2b3.h, bootloader HELLO byte 45)
    Chip(0x73, "CH573", 446464, False, N_("vnproch55x로는 올리지 못합니다. 자체 부트로더(hidboot)로 올립니다 (docs/BOOTLOADER_CH573.md)")),
)}


def find(chip_id: int) -> Chip | None:
    return CHIPS.get(chip_id)


def name_of(chip_id: int) -> str:
    chip = find(chip_id)
    return chip.name if chip else f"CH5{chip_id & 0x7F:02X}" if chip_id else tr("알 수 없음")
