"""High-level client for the keyboard's configuration protocol."""
from __future__ import annotations

import time
from typing import Callable

from . import protocol as p
from .transport import Transport, TransportError
from .i18n import tr

Progress = Callable[[int, int], None]   # (bytes done, bytes total)


class DeviceError(Exception):
    """Base class; str(e) is a user-facing Korean message."""


class NotConnectedError(DeviceError):
    def __init__(self, msg: str = tr("장치가 연결되어 있지 않습니다")):
        super().__init__(msg)


class DeviceTimeoutError(DeviceError):
    pass


class DeviceStatusError(DeviceError):
    def __init__(self, cmd: int, status: int):
        self.cmd = cmd
        self.status = status
        name = p.Cmd(cmd).name if cmd in p.Cmd._value2member_map_ else f"0x{cmd:02X}"
        super().__init__(tr("{name} 실패: {status_message}", name=name, status_message=p.status_message(status)))


class IncompatibleDeviceError(DeviceError):
    pass


class ConfigTooBigError(DeviceError):
    def __init__(self, size: int, capacity: int):
        self.size = size
        self.capacity = capacity
        super().__init__(tr("설정 크기({size}바이트)가 장치 용량({capacity}바이트)을 넘습니다", size=size, capacity=capacity))


class DeviceClient:
    def __init__(self, transport: Transport, *, timeout_ms: int = p.TIMEOUT_MS,
                 commit_timeout_ms: int = p.COMMIT_TIMEOUT_MS,
                 busy_retries: int = 20, busy_delay_s: float = 0.1,
                 sleep: Callable[[float], None] = time.sleep):
        self.transport: Transport | None = transport
        self.timeout_ms = timeout_ms
        self.commit_timeout_ms = commit_timeout_ms
        self.busy_retries = busy_retries
        self.busy_delay_s = busy_delay_s
        self._sleep = sleep
        self._seq = 0
        self.info: p.HelloInfo | None = None

    # ---------------------------------------------------------- low level
    def _next_seq(self) -> int:
        self._seq = (self._seq + 1) & 0xFF
        return self._seq

    def _transact(self, cmd: int, args: bytes, timeout_ms: int) -> p.Response:
        if self.transport is None:
            raise NotConnectedError()
        seq = self._next_seq()
        try:
            self.transport.write(p.encode_request(cmd, seq, args))
            deadline = time.monotonic() + timeout_ms / 1000
            while True:
                remaining = int((deadline - time.monotonic()) * 1000)
                report = self.transport.read(max(remaining, 1))
                if report is None:
                    break
                try:
                    resp = p.decode_response(report)
                except p.PacketError:
                    continue
                if resp.cmd == cmd and resp.seq == seq:
                    return resp
                # Stale reply to an earlier (timed-out) request: skip it.
                if time.monotonic() >= deadline:
                    break
        except TransportError as e:
            raise NotConnectedError(tr("장치와의 연결이 끊겼습니다 ({e})", e=e)) from e
        raise DeviceTimeoutError(tr("장치가 응답하지 않습니다 ({name}, {timeout_ms}ms 초과)", name=p.Cmd(cmd).name, timeout_ms=timeout_ms))

    def _request(self, cmd: int, args: bytes = b"", timeout_ms: int | None = None,
                 retry_busy: bool = True) -> p.Response:
        timeout = self.timeout_ms if timeout_ms is None else timeout_ms
        attempts = self.busy_retries if retry_busy else 0
        while True:
            resp = self._transact(cmd, args, timeout)
            if resp.status == p.Status.BUSY and attempts > 0:
                attempts -= 1
                self._sleep(self.busy_delay_s)
                continue
            if resp.status != p.Status.OK:
                raise DeviceStatusError(cmd, resp.status)
            return resp

    def _require_info(self) -> p.HelloInfo:
        if self.info is None:
            self.hello()
        assert self.info is not None
        return self.info

    # ---------------------------------------------------------- commands
    def hello(self) -> p.HelloInfo:
        resp = self._request(p.Cmd.HELLO)
        try:
            info = p.parse_hello_result(resp.result)
        except p.BoardInfoError as e:
            raise IncompatibleDeviceError(tr("장치의 보드 정보가 올바르지 않습니다: {e}", e=e)) from e
        if info.protocol_version not in p.SUPPORTED_PROTOCOL_VERSIONS:
            raise IncompatibleDeviceError(
                tr("지원하지 않는 프로토콜 버전입니다 (장치 v{protocol_version}, 프로그램 v{PROTOCOL_VERSION}). 펌웨어 "
                   "또는 프로그램을 업데이트하세요", protocol_version=info.protocol_version, PROTOCOL_VERSION=p.PROTOCOL_VERSION))
        board = info.board
        if info.slot_count != board.slot_count:
            raise IncompatibleDeviceError(
                tr("슬롯 수가 맞지 않습니다 (장치 {slot_count}개, {summary} 배치라면 {slot_count2}개)", slot_count=info.slot_count, summary=board.summary, slot_count2=board.slot_count))
        self.info = info
        return info

    def read_range(self, offset: int, length: int, cmd: int = p.Cmd.READ) -> bytes:
        out = bytearray()
        while len(out) < length:
            n = min(p.MAX_CHUNK, length - len(out))
            pos = offset + len(out)
            resp = self._request(cmd, p.read_args(pos, n))
            got_off, data = p.parse_read_result(resp.result)
            if got_off != pos or not data:
                raise DeviceError(tr("{name} 응답이 올바르지 않습니다 (오프셋 {got_off}, 길이 {len})", name=p.Cmd(cmd).name, got_off=got_off, len=len(data)))
            out += data
        return bytes(out[:length])

    def read_blob(self, progress: Progress | None = None, cmd: int = p.Cmd.READ,
                  capacity: int | None = None) -> bytes:
        """Read the stored blob (config, or the nickname area with READ_NICK);
        for an invalid header only the first chunk."""
        info = self._require_info()
        if capacity is not None:
            cap = capacity
        elif info.supports_nicknames:
            # A config from older firmware may reach into the nickname area
            # (CH32V203 4096 -> 3584 B); READ goes that far (firmware 1.7.3)
            cap = info.capacity + p.NICK_CAPACITY
        else:
            cap = info.capacity
        first = self.read_range(0, min(p.MAX_CHUNK, cap), cmd)
        try:
            total = p.parse_blob_header(first).total_len
        except p.BlobError:
            return first
        if total > cap:
            return first      # header claims more than fits: treat as corrupt
        blob = bytearray(first)
        while len(blob) < total:
            if progress:
                progress(len(blob), total)
            blob += self.read_range(len(blob), min(p.MAX_CHUNK, total - len(blob)), cmd)
        if progress:
            progress(total, total)
        return bytes(blob[:total])

    def read_config(self, progress: Progress | None = None) -> p.Config:
        board = self._require_info().board
        return p.decode_blob(self.read_blob(progress), board)

    def write_config(self, slots: list[str], progress: Progress | None = None,
                     check_capacity: bool = True, lock: list[int] | tuple[int, ...] = (),
                     autolock: int = 0) -> int:
        """WRITE the encoded blob in chunks, then COMMIT. Returns blob size."""
        info = self._require_info()
        if autolock and not info.supports_autolock:
            raise DeviceError(tr("{autolock_problem}. 자동 잠금을 0분으로 두세요", autolock_problem=info.autolock_problem))
        try:
            blob = p.encode_blob(slots, lock, info.board, autolock)
        except p.BlobError as e:
            raise DeviceError(tr("설정을 만들 수 없습니다: {e}", e=e)) from e
        if lock and not info.supports_lock:
            raise DeviceError(tr("펌웨어 v{fw_version}은 패턴 암호를 지원하지 않습니다. 펌웨어를 업데이트하거나 패턴 암호를 지우세요", fw_version=info.fw_version))
        if lock and len(lock) < info.lock_min_steps:
            raise DeviceError(tr("펌웨어 v{fw_version}은 패턴 암호가 {lock_min_steps}단계 이상이어야 합니다. 펌웨어를 1.6.0 이상으로 "
                                 "업데이트하거나 패턴을 {lock_min_steps}단계 이상으로 만드세요", fw_version=info.fw_version, lock_min_steps=info.lock_min_steps))
        cap = info.capacity
        if check_capacity and len(blob) > cap:
            raise ConfigTooBigError(len(blob), cap)
        for offset in range(0, len(blob), p.MAX_CHUNK):
            if progress:
                progress(offset, len(blob))
            self._request(p.Cmd.WRITE, p.write_args(offset, blob[offset:offset + p.MAX_CHUNK]))
        crc = p.crc16_ccitt_false(blob[p.BLOB_HEADER_SIZE:])
        self._request(p.Cmd.COMMIT, p.commit_args(len(blob), crc),
                      timeout_ms=self.commit_timeout_ms)
        if progress:
            progress(len(blob), len(blob))
        return len(blob)

    # Nickname area (BOARD_FEATURE_NICKNAME): READ_NICK / WRITE_NICK / COMMIT_NICK,
    # the same chunks and CRC as the config. All three answer LOCKED while locked.
    def _require_nicknames(self) -> p.HelloInfo:
        info = self._require_info()
        if not info.supports_nicknames:
            raise DeviceError(tr("이 펌웨어는 키 별명을 지원하지 않습니다"))
        return info

    def read_nicknames(self) -> list[str]:
        """One nickname per slot ("" = none; blank or damaged area = none)."""
        info = self._require_nicknames()
        cap = p.nick_blob_max(info.board)
        return p.decode_nick_blob(self.read_blob(cmd=p.Cmd.READ_NICK, capacity=cap), info.board)

    def write_nicknames(self, names: list[str]) -> None:
        """WRITE_NICK the nickname area in chunks, then COMMIT_NICK."""
        info = self._require_nicknames()
        for i, name in enumerate(names):
            if p.nickname_bytes(name) > p.NICKNAME_MAX_BYTES:
                raise DeviceError(tr("{slot_label} 별명이 {NICKNAME_MAX_BYTES}바이트를 넘습니다", slot_label=info.board.slot_label(i), NICKNAME_MAX_BYTES=p.NICKNAME_MAX_BYTES))
        try:
            blob = p.encode_nick_blob(list(names), info.board)
        except p.BlobError as e:
            raise DeviceError(tr("별명을 만들 수 없습니다: {e}", e=e)) from e
        for offset in range(0, len(blob), p.MAX_CHUNK):
            self._request(p.Cmd.WRITE_NICK, p.write_args(offset, blob[offset:offset + p.MAX_CHUNK]))
        crc = p.crc16_ccitt_false(blob[p.BLOB_HEADER_SIZE:])
        self._request(p.Cmd.COMMIT_NICK, p.commit_args(len(blob), crc),
                      timeout_ms=self.commit_timeout_ms)

    def test(self, slot: int) -> None:
        if not 0 <= slot < self._require_info().board.slot_count:
            raise ValueError(f"slot out of range: {slot}")
        self._request(p.Cmd.TEST, p.test_args(slot), retry_busy=False)

    def battery(self) -> p.Battery | None:
        """BATTERY (answers while locked too). None when the board has no
        battery bit in HELLO or the firmware does not know the command."""
        if not self._require_info().supports_battery:
            return None
        try:
            resp = self._request(p.Cmd.BATTERY, retry_busy=False)
        except DeviceStatusError as e:
            if e.status == p.Status.BAD_CMD:
                return None
            raise
        try:
            return p.parse_battery_result(resp.result)
        except ValueError as e:
            raise DeviceError(tr("배터리 응답이 올바르지 않습니다: {e}", e=e)) from e

    def clear_bonds(self) -> None:
        """CLEAR_BONDS: erase every Bluetooth pairing (fine while locked). The
        keyboard resets after the reply, so the client is closed; connect again."""
        if not self._require_info().supports_ble:
            raise DeviceError(tr("이 보드(펌웨어)는 블루투스 페어링 지우기를 지원하지 않습니다"))
        try:
            self._request(p.Cmd.CLEAR_BONDS, retry_busy=False)
        except (DeviceTimeoutError, NotConnectedError):
            pass  # it may reset before the reply gets through
        self.close()

    def reboot_to_bootloader(self) -> None:
        """Send BOOT. The device disconnects afterwards; the client is closed."""
        try:
            self._request(p.Cmd.BOOT, retry_busy=False)
        except (DeviceTimeoutError, NotConnectedError):
            pass  # it may drop off the bus before the reply gets through
        self.close()

    def close(self) -> None:
        if self.transport is not None:
            self.transport.close()
        self.transport = None
        self.info = None

    @property
    def connected(self) -> bool:
        return self.transport is not None
