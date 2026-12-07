"""First install through the WCH ROM bootloader with wchisp (no Qt here).

The same order and checks as tools/flash.ps1 -Full (that script is the
reference):

- CH32V203 boards (SAYO_3X3, SAYO_2X4, SAYO_2X6): BOOT bridge, ``wchisp info``
  (chip, UID, read protection), consent, ``wchisp flash bootloader-<BOARD>.bin``
  (at most 8 KB: wchisp then erases only the bootloader's sectors, the
  settings stay), then the app through our HID bootloader (hidboot).
- CH573 (SAYO_2B3): PB22 to GND while SW1 goes on, ``wchisp info`` then at
  once ``wchisp flash macro_keyboard-SAYO_2B3-full.bin`` (bootloader, app info
  and app); the ROM bootloader leaves after about 6-15 s without traffic.

A read-protected chip (factory firmware) is erased completely and for good.
wchisp is not shipped with the GUI (user 2026-11-23): the user downloads it,
and the GUI only finds it (MK_WCHISP, the developer path, the place picked with
[wchisp 위치 지정…]) and never downloads anything. wchisp needs the WinUSB
driver for the ROM bootloader on Windows (Zadig); the GUI only explains that,
it never changes drivers.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from . import boards
from .i18n import N_, tr

ENV = "MK_WCHISP"
SETTINGS_KEY = "install/wchisp"     # the path picked with [wchisp 위치 지정…] (QSettings)
RELEASES_URL = "https://github.com/ch32-rs/wchisp/releases"
NOT_FOUND_TEXT = N_("wchisp가 없습니다. {url} 에서 받아 압축을 풀고 "
                    "[wchisp 위치 지정…]으로 wchisp.exe를 고르세요")
# The developer's tool folder (CLAUDE.md "빌드 환경"), after the bundled copy and MK_WCHISP
DEFAULT_PATH = Path(r"C:\Users\user\tools\wchisp\wchisp-win-x64\wchisp.exe")
EXE_NAME = "wchisp.exe" if os.name == "nt" else "wchisp"

REPO = Path(__file__).resolve().parents[2]
BOOTLOADER_DIR = REPO / "firmware/bootloader_ch32v203/build"
APP_DIR = REPO / "firmware/macro_keyboard/build"

BOOTLOADER_MAX = 0x2000      # CH32V203: more would erase the app and the settings
ROM_TIMEOUT_S = 15           # CH573 ROM bootloader leaves after about 6-15 s
ROM_MIN_S = 6

DRIVER_HELP = (N_("ROM 부트로더 장치를 열지 못했습니다. wchisp는 WinUSB 드라이버가 필요합니다: "
               "Zadig(https://zadig.akeo.ie/)에서 'Options > List All Devices'로 "
               "USB 모듈(4348:55E0 또는 1A86:55E0)을 고르고 WinUSB를 설치한 뒤 다시 하세요. "
               "WCH 공식 드라이버(WCHISPTool용)와는 함께 쓰지 못합니다. "
               "이 프로그램은 드라이버를 바꾸지 않습니다"))


class WchispError(Exception):
    pass


def bundled_paths() -> list[Path]:
    """A wchisp folder beside the GUI exe or in its data (not shipped; harmless)."""
    out = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        out.append(Path(base) / "wchisp" / EXE_NAME)
    if getattr(sys, "frozen", False):
        out.append(Path(sys.executable).parent / "wchisp" / EXE_NAME)
    return out


def find_wchisp(env: dict[str, str] | None = None, saved: str | Path | None = None) -> Path:
    """A wchisp folder beside the GUI, MK_WCHISP, the developer's default path,
    then the path the user picked (``saved``)."""
    env = os.environ if env is None else env
    candidates = bundled_paths()
    if env.get(ENV):
        candidates.append(Path(env[ENV]))
    candidates.append(DEFAULT_PATH)
    if saved:
        candidates.append(Path(saved))
    for path in candidates:
        if path.is_file():
            return path
    raise WchispError(tr(NOT_FOUND_TEXT, url=RELEASES_URL))


def exe_problem(path: str | Path) -> str:
    """Why a picked file is not wchisp ("" when it looks fine)."""
    path = Path(path)
    if not path.is_file():
        return tr("파일이 없습니다: {path}", path=path)
    if not path.stem.lower().startswith("wchisp"):
        return tr("{name}은 wchisp가 아닌 것 같습니다 (wchisp.exe를 고르세요)", name=path.name)
    return ""


# ------------------------------------------------------------ wchisp info
@dataclass(frozen=True)
class ChipInfo:
    chip: str                  # e.g. "CH32V203C8U6"
    chip_code: str = ""        # e.g. "0x3119"
    uid: str = ""              # e.g. "CD-AB-EE-F7-7D-BC-38-60"
    btver: str = ""            # ROM bootloader version, e.g. "02.70"
    protected: bool | None = None   # code flash read protection (None: not reported)


_CHIP = re.compile(r"Chip:\s*([A-Za-z0-9]+)(?:\[(0x[0-9A-Fa-f]+)\])?")
_UID = re.compile(r"Chip UID:\s*([0-9A-Fa-f]{2}(?:-[0-9A-Fa-f]{2})+)")
_BTVER = re.compile(r"BTVER[^:]*:\s*([0-9.]+)")
_PROTECTED = re.compile(r"Code Flash protected:\s*(true|false)", re.IGNORECASE)
_RDPR = re.compile(r"RDPR\s+\S+\s+\((0x[0-9A-Fa-f]+)\)")


def parse_info(text: str) -> ChipInfo | None:
    """What ``wchisp info`` printed (None: no chip line)."""
    m = _CHIP.search(text)
    if not m:
        return None
    uid = _UID.search(text)
    btver = _BTVER.search(text)
    prot = _PROTECTED.search(text)
    protected = None
    if prot:
        protected = prot.group(1).lower() == "true"
    else:
        rdpr = _RDPR.search(text)
        if rdpr:
            protected = int(rdpr.group(1), 16) != 0xA5
    return ChipInfo(m.group(1), m.group(2) or "", uid.group(1).upper() if uid else "",
                    btver.group(1) if btver else "", protected)


def chip_problem(info: ChipInfo, spec: boards.BoardSpec) -> str:
    """Why this chip is not the board's ("" when it is)."""
    want = spec.chip_name.upper()
    if not info.chip.upper().startswith(want):
        return tr("칩이 {chip}입니다. {name}는 {want} 보드라 쓰지 않습니다", chip=info.chip, name=spec.name, want=want)
    return ""


FAIL_DRIVER, FAIL_NOT_FOUND, FAIL_OTHER = "driver", "not_found", "other"


def classify_failure(text: str) -> str:
    """Why wchisp failed: the driver (device seen, not opened), no ROM
    bootloader at all (bridge, PB22, timed out), or something else."""
    low = text.lower()
    if any(k in low for k in ("not_supported", "not supported", "libusb_error_access",
                              "access denied", "libusb_error_io")):
        return FAIL_DRIVER
    if any(k in low for k in ("no wch isp", "no device", "not found", "found 0")):
        return FAIL_NOT_FOUND
    return FAIL_OTHER


# ------------------------------------------------------------ files and steps
def ch573(spec: boards.BoardSpec) -> bool:
    return spec.chip_name.upper() == "CH573"


def supports_first_install(spec: boards.BoardSpec) -> bool:
    """Boards with our HID bootloader on a WCH chip wchisp knows."""
    return spec.hidboot and spec.chip_name.upper() in ("CH32V203", "CH573")


def default_files(spec: boards.BoardSpec) -> dict[str, Path]:
    """The build outputs to write: "rom" through wchisp, "app" through hidboot
    afterwards (CH32V203 only; the CH573 full image holds the app)."""
    if ch573(spec):
        return {"rom": APP_DIR / f"ch573/macro_keyboard-{spec.name}-full.bin"}
    return {"rom": BOOTLOADER_DIR / f"bootloader-{spec.name}.bin",
            "app": APP_DIR / spec.firmware_file}


def rom_file_problem(spec: boards.BoardSpec, path: Path) -> str:
    """Why this file is not for wchisp ("" when it is fine)."""
    if not path.is_file():
        return tr("파일이 없습니다: {path}", path=path)
    size = path.stat().st_size
    if size == 0:
        return tr("빈 파일입니다: {name}", name=path.name)
    if not ch573(spec) and size > BOOTLOADER_MAX:
        return (tr("{name}은 {size}바이트입니다. 부트로더 이미지는 {BOOTLOADER_MAX}바이트 이하여야 합니다 (전체 이미지는 설정까지 "
                   "지웁니다)", name=path.name, size=size, BOOTLOADER_MAX=BOOTLOADER_MAX))
    return ""


def info_command(exe: Path) -> list[str]:
    return [str(exe), "info"]


def flash_command(exe: Path, image: Path) -> list[str]:
    return [str(exe), "flash", str(image)]
