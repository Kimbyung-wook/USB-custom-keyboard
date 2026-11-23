# 요구사항(docs/REQUIREMENTS.md): 없음 (여러 파일의 같은 수치)
"""Numbers and lists written in more than one place agree.

Read with regular expressions only (nothing is generated): the CH32V203 flash
layout (src/hal/ch32v203/boot_layout.h) against the Makefiles, mkfull.py, the
GUI and tools/flash.ps1; the board files (src/boards/*.h) against
gui/core/boards.py and the tools' board lists; the firmware version against
gui/core/version.py and pyproject.toml.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

from gui.core import boards, chips, hidboot, version

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from repo_facts import BL, FW, ROOT, SRC, board_files, defines, make_var, number, text  # noqa: E402


# ---- (a) CH32V203 flash layout --------------------------------------------

LAYOUT = {k: v for k, v in defines(SRC / "hal" / "ch32v203" / "boot_layout.h").items()
          if k.startswith("BOOT_") and re.fullmatch(r"(0x[0-9A-Fa-f]+|\d+)u?", v)}
BASE = number(LAYOUT["BOOT_FLASH_BASE"])
LOADER = number(LAYOUT["BOOT_LOADER_SIZE"])
APP = number(LAYOUT["BOOT_APP_ADDR"])
INFO = number(LAYOUT["BOOT_INFO_ADDR"])
STORE = number(LAYOUT["BOOT_STORE_ADDR"])
PAGE = number(LAYOUT["BOOT_PAGE_SIZE"])
MAGIC = number(LAYOUT["BOOT_INFO_MAGIC"])
MARK = number(LAYOUT["BOOT_MARK_ADDR"])
FLASH_SIZE = 0x10000  # CH32V203C8: 64 KB
RAM_BASE = 0x20000000


def test_layout_itself():
    assert APP == BASE + LOADER
    assert APP < INFO < STORE < BASE + FLASH_SIZE
    assert INFO + PAGE <= STORE


def test_app_makefile():
    mk = FW / "Makefile.ch32v203"
    assert int(make_var(mk, "IMAGE_MAX")) == INFO - APP
    assert int(make_var(mk, "STORE_SIZE")) == BASE + FLASH_SIZE - STORE
    origin, length = re.search(r"ORIGIN = (0x[0-9A-Fa-f]+), LENGTH = (\d+)/'", text(mk)).groups()
    assert (int(origin, 16), int(length)) == (APP - BASE, INFO - APP)
    ram = re.search(r"LENGTH = 20K/LENGTH = (0x[0-9A-Fa-f]+)/", text(mk)).group(1)
    assert RAM_BASE + int(ram, 16) == MARK


def test_bootloader_makefile():
    mk = BL / "Makefile"
    assert int(make_var(mk, "BL_MAX")) == LOADER
    flash = re.search(r"LENGTH = 64K/LENGTH = (\d+)K/", text(mk)).group(1)
    assert int(flash) * 1024 == LOADER
    ram = re.search(r"LENGTH = 20K/LENGTH = (0x[0-9A-Fa-f]+)/", text(mk)).group(1)
    assert RAM_BASE + int(ram, 16) == MARK


def test_mkfull():
    spec = importlib.util.spec_from_file_location("mkfull", BL / "mkfull.py")
    mkfull = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mkfull)
    assert (mkfull.LOADER_SIZE, mkfull.INFO_OFF, mkfull.MAGIC) == (LOADER, INFO - BASE, MAGIC)


def test_gui():
    assert (hidboot.APP_ADDR, hidboot.INFO_ADDR, hidboot.PAGE_SIZE, hidboot.INFO_MAGIC) == \
        (APP, INFO, PAGE, MAGIC)
    ch32 = [c for c in chips.CHIPS.values() if c.name == "CH32V203"]
    assert [c.flash_size for c in ch32] == [INFO - APP]


def test_flash_ps1():
    src = text(ROOT / "tools" / "flash.ps1")
    # the bootloader size limit, and the full image length named in the comments
    assert [int(v, 16) for v in re.findall(r"-gt (0x[0-9A-Fa-f]+)", src)] == [LOADER]
    for v in re.findall(r"0xEF10|0x[0-9A-Fa-f]{4}(?= B\b)", src):
        assert int(v, 16) == INFO - BASE + 16


def config_numbers() -> tuple[int, int]:
    """src/config.h: the CH32V203 macro blob (BLOB_CAPACITY, HELLO capacity)
    and the key-nickname area (NICK_CAPACITY)."""
    cfg = text(SRC / "config.h")
    blob = re.search(r"#if BOARD_HAL_CH32V20X\s*#define BLOB_CAPACITY (\d+)", cfg)
    nick = re.search(r"#define NICK_CAPACITY (\d+)", cfg)
    assert blob and nick
    assert re.search(r"#define STORE_CAPACITY \(BLOB_CAPACITY \+ NICK_CAPACITY\)", cfg)
    return int(blob.group(1)), int(nick.group(1))


def test_config_capacity():
    """CH32V203 store = macro blob + nicknames = the flash the bootloader keeps."""
    blob, nick = config_numbers()
    mk = FW / "Makefile.ch32v203"
    store_size, nick_size = number(make_var(mk, "STORE_SIZE")), number(make_var(mk, "NICK_SIZE"))
    assert blob + nick == store_size == BASE + FLASH_SIZE - STORE   # 3584 + 512 = 4096
    assert nick == nick_size
    assert "-DBLOB_CAPACITY=$(MACRO_SIZE)" in text(mk)
    assert make_var(mk, "MACRO_SIZE") == "$(shell expr $(STORE_SIZE) - $(NICK_SIZE))"


def test_nickname_area_fits_every_board():
    """The GUI's largest nickname area (every key at 24 B) fits NICK_CAPACITY."""
    from gui.core import protocol as p
    _, nick = config_numbers()
    for spec in boards.BOARDS:
        if spec.layout.features & p.BOARD_FEATURE_NICKNAME:
            assert p.nick_blob_max(spec.layout) <= nick, spec.name


def test_nickname_area_placement():
    """CH32V203: app end <= store < nickname area < flash end. CH573: macros
    then nicknames in Data-Flash below the BLE slot store (0x7000)."""
    blob, nick = config_numbers()
    app_end = APP + (INFO - APP)                       # BOOT_APP_MAX ends at the app info
    nick_start = STORE + blob
    assert app_end <= STORE < nick_start < BASE + FLASH_SIZE
    assert nick_start + nick == BASE + FLASH_SIZE
    assert nick_start % PAGE == 0 and nick % PAGE == 0
    ch573_blob = number(make_var(FW / "Makefile.ch573", "STORE_SIZE"))
    assert "-DBLOB_CAPACITY=$(STORE_SIZE)" in text(FW / "Makefile.ch573")
    slot = re.search(r"#define SLOT_STORE_ADDR (0x[0-9A-Fa-f]+)", text(SRC / "hal" / "ch573" / "ble_ch573.c"))
    store_addr = re.search(r"#define STORE_ADDR (\w+)", text(SRC / "hal" / "ch573" / "hal_ch573.c"))
    assert slot and store_addr
    assert number(store_addr.group(1)) + ch573_blob + nick <= number(slot.group(1))
    assert (ch573_blob + nick) % 256 == 0


# ---- (b) board files against gui/core/boards.py -----------------------------

BOARD_FILES = board_files()


def test_same_board_list():
    assert sorted(BOARD_FILES) == sorted(b.name for b in boards.BOARDS)
    for name, path in BOARD_FILES.items():
        assert path.stem == name.lower()


@pytest.mark.parametrize("name", sorted(BOARD_FILES))
def test_board_file_matches_gui(name):
    d = defines(BOARD_FILES[name])
    spec = boards.find(name)
    got = (int(d["BOARD_KEYS"]), int(d["BOARD_KNOBS"]), int(d["BOARD_ROWS"]),
           number(d["BOARD_CHIP_ID"]))
    assert got == (spec.layout.keys, spec.layout.knobs, spec.layout.rows, spec.layout.chip_id)
    assert len(name) <= 8
    hid = d.get("BOARD_HAL_CH32V20X") == "1" or d.get("BOARD_HAL_CH573") == "1"
    assert spec.hidboot == hid
    if "BOARD_BOOT_KEY" in d:
        assert spec.boot_key == str(int(d["BOARD_BOOT_KEY"]) + 1)
    else:
        assert not hid, "a board with our bootloader needs BOARD_BOOT_KEY"


def has_nickname_area(path) -> bool:
    """Boards with a nickname flash area (user 2026-11-23): CH32V203 (config
    3584 B + nicknames 512 B) and CH573. Not CH552 (128 B) and not AC6321A
    (JUZH_3B4, on hold): src/config.h ``#if BOARD_HAL_CH32V20X || BOARD_HAL_CH573``
    gives NICK_CAPACITY, protocol.c sends the bit when it is not 0."""
    cfg = text(SRC / "config.h")
    assert re.search(r"#if BOARD_HAL_CH32V20X \|\| BOARD_HAL_CH573\s*#define NICK_CAPACITY 512", cfg)
    d = defines(path)
    return d.get("BOARD_HAL_CH32V20X") == "1" or d.get("BOARD_HAL_CH573") == "1"


def hello_features(path) -> int:
    """HELLO byte 5 as firmware/macro_keyboard/src/core/protocol.c builds it:
    BOARD_FEATURES, AUTO_LOCK on lock boards, BATTERY and BLE from BOARD_BATTERY
    and BOARD_BLE, NICKNAME on boards with a nickname area (CH32V203, CH573)."""
    d = defines(path)
    bits = {k: number(v) for k, v in defines(SRC / "config.h").items() if k.startswith("BOARD_FEATURE_")}

    def value(expr: str) -> int:
        expr = expr.strip()
        if expr in d and expr != d[expr]:
            return value(d[expr])
        if expr in bits:
            return bits[expr]
        return number(expr)

    def ored(expr: str) -> int:
        out = 0
        for part in expr.strip().strip("()").split("|"):
            out |= value(part)
        return out

    f = ored(d["BOARD_FEATURES"])
    if f & bits["BOARD_FEATURE_LOCK"]:
        f |= bits["BOARD_FEATURE_AUTO_LOCK"]
    if "BOARD_BATTERY" in d:
        f |= bits["BOARD_FEATURE_BATTERY"]
    if "BOARD_BLE" in d and value(d["BOARD_BLE"]):
        f |= bits["BOARD_FEATURE_BLE"]
    if has_nickname_area(path):
        f |= bits["BOARD_FEATURE_NICKNAME"]
    return f


JUZH_FILE = SRC / "hal" / "ac6321a" / "juzh_3b4.h"


@pytest.mark.parametrize("name", sorted(BOARD_FILES) + ["JUZH_3B4"])
def test_board_features_match_hello(name):
    """boards.py features = what the firmware's HELLO sends (offline preview, mock devices)."""
    path = JUZH_FILE if name == "JUZH_3B4" else BOARD_FILES[name]
    assert boards.find(name).layout.features == hello_features(path)


def test_config_h_selects_every_board():
    cfg = text(SRC / "config.h")
    picked = dict(re.findall(r'defined\(BOARD_(\w+)\)\s*#include "boards/(\w+)\.h"', cfg))
    assert picked == {name: name.lower() for name, path in BOARD_FILES.items()
                      if path.parent.name == "boards"}


# ---- (c) the tools' board lists -------------------------------------------

def validate_set(src: str, param: str) -> list[str]:
    m = re.search(rf"\[ValidateSet\(([^)]*)\)\]\s*(?:\[string\])?\s*\${param}\b", src)
    assert m, f"no ValidateSet for ${param}"
    return re.findall(r"'([^']*)'", m.group(1))


def test_build_fw_boards():
    src = text(ROOT / "tools" / "build_fw.ps1")
    assert sorted(validate_set(src, "Board")) == sorted(n.lower() for n in BOARD_FILES)
    chips_of = dict(re.findall(r"^\s*'?(\w+)'?\s*=\s*'(ch552|ch32v203|ch573)'", src, re.M))
    for name, path in BOARD_FILES.items():
        d = defines(path)
        chip = ("ch32v203" if d.get("BOARD_HAL_CH32V20X") == "1"
                else "ch573" if d.get("BOARD_HAL_CH573") == "1" else "ch552")
        assert chips_of[name.lower()] == chip


def test_flash_ps1_boards():
    src = text(ROOT / "tools" / "flash.ps1")
    hid = sorted(b.name.lower() for b in boards.BOARDS if b.hidboot)
    assert sorted(v for v in validate_set(src, "Board") if v) == hid
    uids = re.search(r"\$knownUid = @\{([^}]*)\}", src).group(1)
    assert sorted(re.findall(r'"(\w+)"\s*=', uids)) == hid
    # the boot key comes from the board file, not a table
    assert "BOARD_BOOT_KEY" in src


# ---- earlier board names ------------------------------------------------------

def test_board_aliases_only_in_boards_py():
    """An earlier board name (BoardSpec.aliases) is written in gui/core/boards.py
    only (tests and Markdown may name it); nothing else may depend on it."""
    aliases = [a for b in boards.BOARDS for a in b.aliases]
    current = [b.name for b in boards.BOARDS]
    assert len(set(aliases)) == len(aliases) and not set(aliases) & set(current)
    for b in boards.BOARDS:
        assert all(len(a) <= 8 for a in b.aliases)
    code = [path for path in ROOT.rglob("*")
            if path.is_file() and (path.suffix in (".py", ".c", ".h", ".ps1", ".S", ".inc")
                                   or path.name.startswith("Makefile"))
            and not {".git", ".venv", "build", "dist", "__pycache__"} & set(path.relative_to(ROOT).parts)
            and path.relative_to(ROOT).parts[0] != "tests"
            and path != ROOT / "gui" / "core" / "boards.py"]
    # Whole names only: MK6K1N is a prefix of MK6K1NL (no letter or digit
    # around it; "_" may touch it, so BOARD_MK6K1N and mk6k1n.h still count)
    found = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(form)}(?![A-Za-z0-9])")
             for alias in aliases for form in (alias, alias.lower())]
    for path in code:
        src = text(path)
        for pattern in found:
            assert not pattern.search(src), f"{pattern.pattern} in {path.relative_to(ROOT)}"


def test_alias_check_takes_whole_names():
    found = re.compile(r"(?<![A-Za-z0-9])MK6K1N(?![A-Za-z0-9])")
    assert not found.search('BOARD_NAME "MK6K1NL"') and not found.search("xMK6K1N")
    assert found.search('"MK6K1N"') and found.search("BOARD_MK6K1N") and found.search("-MK6K1N.hex")


# ---- tool paths -------------------------------------------------------------

TOOL_FILES = [FW / "Makefile.ch32v203", BL / "Makefile",
              ROOT / "tests" / "hw" / "ch32v203" / "test_ch32v203" / "Makefile",
              ROOT / "tests" / "hw" / "ch32v203" / "test_ch32v203" / "diag" / "Makefile",
              ROOT / "tools" / "build_fw.ps1", ROOT / "tools" / "flash.ps1"]
TOOL_PATH = re.compile(r"C:[/\\]Users[/\\]user[/\\]tools[/\\][^'\"\s)]+")


def test_tool_default_paths_agree():
    """Every default under C:/Users/user/tools names the same folder per tool,
    and each file lets the environment (MK_EVT_SDK, MK_RISCV_BIN, MK_WCHISP) win."""
    seen: dict[str, set[str]] = {}
    for path in TOOL_FILES:
        src = text(path)
        for found in TOOL_PATH.findall(src):
            p_ = found.replace("\\", "/")
            tool = p_.split("/")[4]                 # sdk, gcc, wchisp
            seen.setdefault(tool, set()).add(p_)
        if path.suffix == ".ps1":
            for var in re.findall(r"\$env:(MK_\w+)", src):
                assert var in ("MK_EVT_SDK", "MK_RISCV_BIN", "MK_WCHISP")
        else:
            assert "MK_EVT_SDK ?=" in src and "SDK ?= $(MK_EVT_SDK)" in src and "MK_RISCV_BIN" in src
    assert set(seen) == {"sdk", "gcc", "wchisp"}
    assert all(len(v) == 1 for v in seen.values()), seen
    ps = text(ROOT / "tools" / "build_fw.ps1") + text(ROOT / "tools" / "flash.ps1")
    assert all(f"$env:{v}" in ps for v in ("MK_EVT_SDK", "MK_RISCV_BIN", "MK_WCHISP"))


# ---- (d) version ------------------------------------------------------------

def test_firmware_version_is_gui_version():
    d = defines(SRC / "config.h")
    fw = f"{d['FW_MAJOR']}.{d['FW_MINOR']}.{d['FW_PATCH']}"
    assert fw == version.VERSION
    py = re.search(r'^version = "([^"]+)"', text(ROOT / "pyproject.toml"), re.M).group(1)
    assert py == version.VERSION
