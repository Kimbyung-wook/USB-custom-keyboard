"""CH32V203 own bootloader over HID (docs/BOOTLOADER_CH32V203.md). No Qt.

CLI (from the repo root):
  uv run python -m gui.core.hidboot info
  uv run python -m gui.core.hidboot flash firmware/macro_keyboard/build/ch32v203/macro_keyboard-SAYO_3X3.bin
  uv run python -m gui.core.hidboot run
``--enter`` first sends BOOT (0x06) to a running keyboard app so it restarts
into the bootloader (no key needed).
``--force`` writes an image made for another board, or one without a firmware
ID (test firmware such as tests/hw/ch32v203/test_ch32v203); refused otherwise.
"""
from __future__ import annotations

import struct
import sys
import time
import zlib
from dataclasses import dataclass
from typing import Callable

from . import boards, flasher
from . import protocol as p
from .transport import HidTransport, Transport, TransportError
from .i18n import N_, tr

VID = 0x1209
PID = 0xC55E  # the app is 0xC55D

CMD_HELLO = 0x01
CMD_ERASE = 0x10
CMD_WRITE = 0x11
CMD_CHECK = 0x12
CMD_RUN = 0x13

ST_OK, ST_BAD_CMD, ST_BAD_ARG, ST_BAD_CRC, ST_FLASH_ERR = 0, 1, 2, 3, 5
STATUS_TEXT = {ST_BAD_CMD: N_("알 수 없는 명령"), ST_BAD_ARG: N_("인수 오류"),
               ST_BAD_CRC: N_("CRC 불일치"), ST_FLASH_ERR: N_("플래시 쓰기 실패")}

TIMEOUT_MS = 1000
ERASE_TIMEOUT_MS = 5000


def check_timeout_ms(length: int) -> int:
    """CHECK runs CRC32 over the whole app in the bootloader (CH573: nibble
    table from flash, up to 446,464 B), then writes the app info: 1 s plus
    10 ms per KB, e.g. 5.4 s for 446,464 B."""
    return TIMEOUT_MS + length // 100

# HELLO [3] major: the command set this module speaks. Another major is refused
# even with --force (that only skips the image's board check)
BOOT_MAJOR = 1
# Data bytes per WRITE: 64-byte report - 8 bytes of header. HELLO [44] says
# what the bootloader takes; 0 (not given) means this, and more never fits
WRITE_MAX = 56

# Flash layout (src/hal/ch32v203/boot_layout.h)
APP_ADDR = 0x08002000
INFO_ADDR = 0x0800EF00
APP_MAX = INFO_ADDR - APP_ADDR
PAGE_SIZE = 256
INFO_MAGIC = 0x31505041

def not_found_text() -> str:
    """No bootloader answered; with the boot key of every board that has one,
    e.g. "SAYO_3X3 7, SAYO_2X4 5"."""
    keys = ", ".join(f"{b.name} {b.boot_key}" for b in boards.BOARDS if b.hidboot)
    return tr("부트로더를 찾을 수 없습니다 (왼쪽 아래 키를 누른 채 USB를 꽂으세요: {keys})", keys=keys)


class BootError(Exception):
    pass


@dataclass
class BootInfo:
    version: tuple[int, int]
    board: str
    uid: bytes
    app_addr: int
    app_max: int
    page_size: int
    app_valid: bool
    write_max: int

    @classmethod
    def parse(cls, r: bytes) -> "BootInfo":
        board = r[5:21].split(b"\x00", 1)[0].decode("ascii", "replace")
        app_addr, app_max = struct.unpack_from("<II", r, 33)
        page = struct.unpack_from("<H", r, 41)[0]
        return cls((r[3], r[4]), board, bytes(r[21:33]), app_addr, app_max,
                   page, bool(r[43]), min(r[44] or WRITE_MAX, WRITE_MAX))


def find_paths() -> list[bytes]:
    from .transport import _hid
    return [d["path"] for d in _hid().enumerate(VID, PID)
            if d.get("usage_page") == p.USAGE_PAGE]


def chunks(data: bytes, start: int, size: int, page: int = PAGE_SIZE):
    """(address, bytes) pieces of at most ``size`` that never cross a page."""
    off = 0
    while off < len(data):
        addr = start + off
        n = min(size, page - addr % page, len(data) - off)
        yield addr, data[off:off + n]
        off += n


class Bootloader:
    def __init__(self, t: Transport):
        self.t = t
        self._seq = 0
        self.info: BootInfo | None = None

    def close(self) -> None:
        self.t.close()

    def request(self, cmd: int, args: bytes = b"", timeout_ms: int = TIMEOUT_MS) -> bytes:
        self._seq = (self._seq + 1) & 0xFF
        self.t.write(bytes([cmd, self._seq]) + args.ljust(p.REPORT_SIZE - 2, b"\x00"))
        end = time.monotonic() + timeout_ms / 1000
        while True:
            left = int((end - time.monotonic()) * 1000)
            if left <= 0:
                raise BootError(tr("응답 없음 (명령 0x{cmd:02X})", cmd=cmd))
            r = self.t.read(left)
            if r and r[0] == cmd | 0x80 and r[1] == self._seq:
                if r[2] != ST_OK:
                    raise BootError(tr("명령 0x{cmd:02X} 실패: {get}", cmd=cmd, get=tr(STATUS_TEXT[r[2]]) if r[2] in STATUS_TEXT else r[2]))
                return r

    def hello(self) -> BootInfo:
        self.info = BootInfo.parse(self.request(CMD_HELLO))
        return self.info

    def flash(self, image: bytes, progress: Callable[[int, int], None] | None = None,
              force: bool = False) -> None:
        """Erase, write and check ``image`` (an app .bin linked at 0x08002000).

        The image's firmware ID must name the board the bootloader reports;
        ``force`` skips that check (another board's or test firmware)."""
        info = self.info or self.hello()
        if info.version[0] != BOOT_MAJOR:
            raise BootError(tr("부트로더 {version}.{version2}은 지원하지 않습니다 (지원: {BOOT_MAJOR}.x). GUI를 새 버전으로 바꾸세요", version=info.version[0], version2=info.version[1], BOOT_MAJOR=BOOT_MAJOR))
        if not 8 <= len(image) <= info.app_max:
            raise BootError(tr("펌웨어 크기 {len} B (최대 {app_max} B)", len=len(image), app_max=info.app_max))
        if not force:
            problem = board_mismatch(image, info.board)
            if problem:
                raise BootError(tr("{problem}. 그래도 쓰려면 --force (tools\\flash.ps1 -Force)", problem=problem))
        self.request(CMD_ERASE, timeout_ms=ERASE_TIMEOUT_MS)
        done = 0
        for addr, part in chunks(image, info.app_addr, info.write_max, info.page_size):
            self.request(CMD_WRITE, struct.pack("<IBx", addr, len(part)) + part)
            done += len(part)
            if progress:
                progress(done, len(image))
        crc = zlib.crc32(image)
        self.request(CMD_CHECK, struct.pack("<II", len(image), crc),
                     timeout_ms=check_timeout_ms(len(image)))

    def run(self) -> None:
        self.request(CMD_RUN)


def board_mismatch(image: bytes, board: str) -> str:
    """Why ``image`` is not firmware for ``board`` ("" when it is): its firmware
    ID (MKFW1:<board>:<chip>:<version>) is missing or names another board."""
    fid = flasher.firmware_id(image)
    if fid is None:
        return tr("펌웨어 식별 정보(MKFW1)가 없습니다 (시험 펌웨어이거나 다른 펌웨어)")
    if not boards.same(fid.board, board):   # an earlier board name is the same board
        return tr("{board}용 펌웨어입니다 (부트로더의 보드: {board2})", board=fid.board, board2=board)
    return ""


def scan() -> list[BootInfo]:
    """HELLO from every bootloader that is plugged in (for the update window)."""
    found = []
    for path in find_paths():
        try:
            bl = Bootloader(HidTransport(path))
        except (TransportError, OSError):
            continue
        try:
            found.append(bl.hello())
        except (BootError, TransportError, OSError):
            pass
        finally:
            bl.close()
    return found


def flash_first(image: bytes, progress: Callable[[int, int], None] | None = None,
                force: bool = False) -> None:
    """Flash and start the app on the one bootloader that is plugged in."""
    bl = open_first()
    try:
        bl.flash(image, progress, force)
        bl.run()
    finally:
        bl.close()


def enter_from_app(wait_s: float = 5.0) -> None:
    """Send BOOT to the running keyboard app, then wait for the bootloader."""
    t = HidTransport.open_first()
    try:
        t.write(bytes([p.Cmd.BOOT, 1]).ljust(p.REPORT_SIZE, b"\x00"))
        t.read(TIMEOUT_MS)
    finally:
        t.close()
    wait_for_bootloader(wait_s)


def wait_for_bootloader(wait_s: float) -> bytes:
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        paths = find_paths()
        if paths:
            return paths[0]
        time.sleep(0.2)
    raise BootError(not_found_text())


def open_first(wait_s: float = 0.0) -> Bootloader:
    paths = find_paths() if wait_s <= 0 else [wait_for_bootloader(wait_s)]
    if not paths:
        raise BootError(not_found_text())
    return Bootloader(HidTransport(paths[0]))


# ------------------------------------------------------------------ mock

class MockBootloader(Transport):
    """Simulates firmware/bootloader_ch32v203/main.c for tests (CH573:
    app_addr=0x3000, app_max=446464)."""

    def __init__(self, board: str = "SAYO_3X3", flash_error: bool = False,
                 version: tuple[int, int] = (1, 0), write_max: int = 56,
                 app_addr: int = APP_ADDR, app_max: int = APP_MAX):
        self.board = board
        self.app_addr, self.app_max = app_addr, app_max
        self.version = version
        self.write_max = write_max
        self.flash_error = flash_error
        self.flash = bytearray(b"\xff" * app_max)
        self.info: tuple[int, int] | None = None  # (length, crc)
        self.erased = False
        self.ran = False
        self.writes = 0
        self._out: list[bytes] = []

    def _reply(self, rq: bytes, status: int, body: bytes = b"") -> None:
        self._out.append((bytes([rq[0] | 0x80, rq[1], status]) + body).ljust(64, b"\x00"))

    def write(self, report: bytes) -> None:
        rq = bytes(report)
        cmd = rq[0]
        if cmd == CMD_HELLO:
            body = bytes(self.version) + self.board.encode().ljust(16, b"\x00") + bytes(range(12))
            body += struct.pack("<IIHBB", self.app_addr, self.app_max, PAGE_SIZE, self.info is not None,
                                self.write_max)
            self._reply(rq, ST_OK, body)
        elif cmd == CMD_ERASE:
            self.flash[:] = b"\xff" * self.app_max
            self.info, self.erased = None, not self.flash_error
            self._reply(rq, ST_OK if self.erased else ST_FLASH_ERR)
        elif cmd == CMD_WRITE:
            addr, n = struct.unpack_from("<IB", rq, 2)
            a = addr - self.app_addr
            ok = (self.erased and 0 < n <= 56 and a >= 0
                  and a + n <= self.app_max and addr % PAGE_SIZE + n <= PAGE_SIZE)
            if ok:
                self.flash[a:a + n] = rq[8:8 + n]
                self.writes += 1
            self._reply(rq, ST_OK if ok else ST_BAD_ARG)
        elif cmd == CMD_CHECK:
            length, crc = struct.unpack_from("<II", rq, 2)
            if not 8 <= length <= self.app_max:
                return self._reply(rq, ST_BAD_ARG)
            got = zlib.crc32(bytes(self.flash[:length]))
            if got != crc:
                return self._reply(rq, ST_BAD_CRC, struct.pack("<I", got))
            self.info, self.erased = (length, crc), False
            self._reply(rq, ST_OK, struct.pack("<I", got))
        elif cmd == CMD_RUN:
            self.ran = True
            self._reply(rq, ST_OK)
        else:
            self._reply(rq, ST_BAD_CMD)

    def read(self, timeout_ms: int) -> bytes | None:
        return self._out.pop(0) if self._out else None

    def close(self) -> None:
        pass

    @property
    def description(self) -> str:
        return "mock bootloader"


# ------------------------------------------------------------------ CLI

def main(argv: list[str]) -> int:
    args = [a for a in argv if a not in ("--enter", "--force")]
    if not args or args[0] not in ("info", "flash", "run") or (args[0] == "flash") != (len(args) == 2):
        print(__doc__)
        return 2
    try:
        if "--enter" in argv:
            enter_from_app()
        bl = open_first(wait_s=3.0)
        try:
            info = bl.hello()
            print(f"부트로더 {info.version[0]}.{info.version[1]}, 보드 {info.board}, "
                  f"UID {info.uid.hex('-').upper()}, 앱 {'있음' if info.app_valid else '없음'}")
            if args[0] == "flash":
                image = open(args[1], "rb").read()
                bl.flash(image, lambda d, n: print(f"\r쓰는 중 {d * 100 // n}%", end=""),
                         force="--force" in argv)
                print(f"\n확인 완료 ({len(image)} B, CRC32 {zlib.crc32(image):08X})")
            if args[0] in ("flash", "run"):
                bl.run()
                print("앱 실행")
        finally:
            bl.close()
    except (BootError, TransportError, OSError) as e:
        print(f"오류: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
