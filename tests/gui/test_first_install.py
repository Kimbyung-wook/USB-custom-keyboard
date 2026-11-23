# 요구사항(docs/REQUIREMENTS.md): REQ-GUI (처음 설치, 식별자 배정 대기)
"""[처음 설치]: wchisp through the WCH ROM bootloader, in the order and with the
checks of tools/flash.ps1 -Full. wchisp is a fake runner with scripted output;
nothing reaches a real device."""
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gui.core import boards, hidboot, wchisp  # noqa: E402
from gui.ui.install_dialog import (  # noqa: E402
    APP, CHECKING, CONSENT, DONE, FAILED, PREPARE, WRITING_ROM, FirstInstallDialog,
)

INFO_203 = """14:55:34 [INFO] Chip: CH32V203C8U6[0x3119] (Code Flash: 64KiB)
14:55:34 [INFO] Chip UID: CD-AB-EE-F7-7D-BC-38-60
14:55:34 [INFO] BTVER(bootloader ver): 02.70
14:55:34 [INFO] Code Flash protected: true
RDPR_USER: 0x9F605AFF
  [7:0] RDPR 0b11111111 (0xFF)
    `- Protected
"""
INFO_203_OPEN = INFO_203.replace("protected: true", "protected: false")
INFO_573 = """[INFO] Chip: CH573[0x7313] (Code Flash: 448KiB)
[INFO] Chip UID: 1A-73-38-72-AB-3C-FD-21
[INFO] BTVER(bootloader ver): 02.90
[INFO] Code Flash protected: false
"""
NO_DEVICE = "Error: No WCH ISP USB device found (4348:55e0 or 1a86:55e0 device)\n"
NO_DRIVER = "Error: LIBUSB_ERROR_NOT_SUPPORTED: Operation not supported or unimplemented on this platform\n"
FLASH_OK = "[INFO] Erased 8 code flash sectors\n[INFO] Code flash 4472 bytes written\n[INFO] Verify OK\n"

SAYO_3X3 = boards.find("SAYO_3X3")
SAYO_2B3 = boards.find("SAYO_2B3")
CH32_BOARDS = [boards.find(n) for n in ("SAYO_3X3", "SAYO_2X4", "SAYO_2X6")]


CREATED: list = []


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def cleanup():
    """Delete every dialog before the next test: a dialog left to the garbage
    collector after QApplication crashes the process at exit."""
    yield
    while CREATED:
        dlg = CREATED.pop()
        dlg.stage = "prepare"          # lets a held (fake) check close
        dlg.timer.stop()
        dlg.deleteLater()
    QApplication.processEvents()


class FakeRunner:
    """Answers each wchisp call from a script of (output, exit code); hold=True
    leaves the next call running (for cancelling)."""

    def __init__(self, script, hold=False):
        self.script = list(script)
        self.calls: list[list[str]] = []
        self.hold = hold
        self.killed = False
        self.pending = None
        self.running = False

    def start(self, args, on_output, on_finished):
        self.calls.append(args)
        output, code = self.script.pop(0)
        if self.hold:
            self.running = True
            self.pending = (on_output, on_finished, output, code)
            return
        on_output(output)
        on_finished(code)

    def kill(self):
        self.killed = True
        self.running = False


def files(tmp_path: Path, spec, rom_size=4472, app_board=None):
    rom = tmp_path / ("full.bin" if wchisp.ch573(spec) else "bootloader.bin")
    rom.write_bytes(b"\x01" * rom_size)
    out = {"rom": rom}
    if not wchisp.ch573(spec):
        app = tmp_path / "app.bin"
        app.write_bytes(b"\x00" * 64 + f"MKFW1:{app_board or spec.name}:CH32V203:1.7.3".encode() + b"\0")
        out["app"] = app
    return out


def dialog(qapp, tmp_path, spec, script, *, hid_found=True, hid_error=None, **kw):
    flashed = []

    def hid_flash(image, progress, force=False):
        if hid_error:
            raise hid_error
        progress(len(image), len(image))
        flashed.append(image)

    runner = FakeRunner(script, hold=kw.pop("hold", False))
    clock = kw.pop("clock", lambda: 100.0)
    find_exe = kw.pop("find_exe", lambda: Path("wchisp.exe"))
    settings = QSettings(str(tmp_path / "gui.ini"), QSettings.IniFormat)
    dlg = FirstInstallDialog(spec, runner=runner, find_exe=find_exe,
                             hid_scan_fn=lambda: ["bl"] if hid_found else [], hid_flash_fn=hid_flash,
                             files=kw.pop("files", None) or files(tmp_path, spec, **kw), clock=clock,
                             settings=settings)
    dlg.runner_ = runner
    CREATED.append(dlg)
    dlg.flashed = flashed
    return dlg


# ------------------------------------------------------------ core
def test_parse_info():
    info = wchisp.parse_info(INFO_203)
    assert info == wchisp.ChipInfo("CH32V203C8U6", "0x3119", "CD-AB-EE-F7-7D-BC-38-60", "02.70", True)
    assert wchisp.parse_info(INFO_573).protected is False
    assert wchisp.parse_info(NO_DEVICE) is None
    only_rdpr = INFO_203.replace("[INFO] Code Flash protected: true\n", "")
    assert wchisp.parse_info(only_rdpr).protected is True
    assert wchisp.parse_info(only_rdpr.replace("(0xFF)", "(0xA5)")).protected is False


def test_classify_failure():
    assert wchisp.classify_failure(NO_DRIVER) == wchisp.FAIL_DRIVER
    assert wchisp.classify_failure(NO_DEVICE) == wchisp.FAIL_NOT_FOUND
    assert wchisp.classify_failure("panic") == wchisp.FAIL_OTHER


def test_find_wchisp_order(tmp_path, monkeypatch):
    exe = tmp_path / "w.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(wchisp, "DEFAULT_PATH", tmp_path / "missing.exe")
    assert wchisp.find_wchisp({wchisp.ENV: str(exe)}) == exe
    with pytest.raises(wchisp.WchispError):
        wchisp.find_wchisp({})
    bundled = tmp_path / "wchisp" / wchisp.EXE_NAME
    bundled.parent.mkdir()
    bundled.write_bytes(b"")
    monkeypatch.setattr(wchisp, "bundled_paths", lambda: [bundled])
    assert wchisp.find_wchisp({wchisp.ENV: str(exe)}) == bundled          # a copy beside the GUI first


def test_find_wchisp_saved_place_last(tmp_path, monkeypatch):
    env_exe, picked = tmp_path / "env" / "wchisp.exe", tmp_path / "picked" / "wchisp.exe"
    for f in (env_exe, picked):
        f.parent.mkdir()
        f.write_bytes(b"")
    monkeypatch.setattr(wchisp, "bundled_paths", lambda: [])
    monkeypatch.setattr(wchisp, "DEFAULT_PATH", tmp_path / "missing.exe")
    assert wchisp.find_wchisp({}, saved=picked) == picked
    assert wchisp.find_wchisp({wchisp.ENV: str(env_exe)}, saved=picked) == env_exe   # MK_WCHISP first
    with pytest.raises(wchisp.WchispError) as e:
        wchisp.find_wchisp({}, saved=tmp_path / "gone.exe")
    assert wchisp.RELEASES_URL in str(e.value) and "위치 지정" in str(e.value)
    assert wchisp.exe_problem(picked) == ""
    assert wchisp.exe_problem(tmp_path / "gone.exe")
    other = tmp_path / "notepad.exe"
    other.write_bytes(b"")
    assert "wchisp" in wchisp.exe_problem(other)


def test_only_wch_hidboot_boards_offer_first_install():
    offered = {s.name for s in boards.BOARDS if wchisp.supports_first_install(s)}
    assert offered == {"SAYO_3X3", "SAYO_2X4", "SAYO_2X6", "SAYO_2B3"}


def test_default_files_follow_flash_ps1():
    f = wchisp.default_files(SAYO_3X3)
    assert f["rom"].name == "bootloader-SAYO_3X3.bin" and f["app"].name == "macro_keyboard-SAYO_3X3.bin"
    assert wchisp.default_files(SAYO_2B3) == {"rom": wchisp.APP_DIR / "ch573/macro_keyboard-SAYO_2B3-full.bin"}


# ------------------------------------------------------------ CH32V203
@pytest.mark.parametrize("spec", CH32_BOARDS, ids=lambda s: s.name)
def test_ch32v203_full_install(qapp, tmp_path, spec):
    dlg = dialog(qapp, tmp_path, spec, [(INFO_203, 0), (FLASH_OK, 0)])
    assert dlg.stage == PREPARE and "BOOT 브리지" in dlg.steps.text()
    assert dlg.action_btn.text() == "칩 확인" and dlg.action_btn.isEnabled()
    dlg.next_step()                                     # wchisp info
    assert dlg.runner_.calls == [["wchisp.exe", "info"]]
    assert dlg.stage == CONSENT
    assert "CH32V203C8U6" in dlg.chip_label.text() and "CD-AB-EE-F7-7D-BC-38-60" in dlg.uid_label.text()
    assert "있음" in dlg.protect_label.text()
    assert "되돌릴 수 없게 지워" in dlg.warning.text() and "칩 전체" in dlg.warning.text()
    assert not dlg.action_btn.isEnabled()               # consent first
    dlg.next_step()
    assert len(dlg.runner_.calls) == 1                  # nothing written without consent
    dlg.consent.setChecked(True)
    assert dlg.action_btn.text() == "부트로더 쓰기" and dlg.action_btn.isEnabled()
    dlg.next_step()
    assert dlg.runner_.calls[1] == ["wchisp.exe", "flash", str(dlg.files["rom"])]
    assert dlg.stage == APP and "BOOT 브리지를 떼고" in dlg.steps.text()
    assert f"키 {spec.boot_key}" in dlg.steps.text()
    dlg.next_step()                                     # the app through our bootloader
    assert dlg.stage == DONE and dlg.succeeded
    assert dlg.flashed == [dlg.files["app"].read_bytes()]
    assert "설치했습니다" in dlg.result_label.text()


def test_unprotected_chip_keeps_settings(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(INFO_203_OPEN, 0)])
    dlg.next_step()
    assert dlg.stage == CONSENT and "설정은 남습니다" in dlg.warning.text()


def test_chip_of_another_board_is_refused(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(INFO_573, 0)])
    dlg.next_step()
    assert dlg.stage == FAILED and "CH573" in dlg.result_label.text()
    assert "아무것도 쓰지 않았습니다" in dlg.result_label.text()
    assert len(dlg.runner_.calls) == 1


def test_ch573_chip_refused_on_a_ch32v203_board_and_vice_versa(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_2B3, [(INFO_203, 0)])
    dlg.consent.setChecked(True)
    dlg.next_step()
    assert dlg.stage == FAILED and len(dlg.runner_.calls) == 1


def test_driver_missing_explains_zadig(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(NO_DRIVER, 1)])
    dlg.next_step()
    assert dlg.stage == FAILED
    assert "Zadig" in dlg.result_label.text() and "WinUSB" in dlg.result_label.text()
    assert "드라이버를 바꾸지 않습니다" in dlg.result_label.text()
    assert dlg.action_btn.text() == "다시 확인" and dlg.action_btn.isEnabled()


def test_no_rom_bootloader(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(NO_DEVICE, 1)])
    dlg.next_step()
    assert dlg.stage == FAILED and "BOOT 브리지" in dlg.result_label.text()


def test_cancel_while_checking_writes_nothing(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(INFO_203, 0)], hold=True)
    dlg.next_step()
    assert dlg.stage == CHECKING and dlg.close_btn.text() == "취소" and dlg.close_btn.isEnabled()
    dlg.cancel_or_close()
    assert dlg.runner_.killed and dlg.stage == PREPARE
    on_output, on_finished, out, code = dlg.runner_.pending
    on_output(out)
    on_finished(code)                                   # the killed process ends late: ignored
    assert dlg.stage == PREPARE


def test_cannot_cancel_while_writing(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(INFO_203, 0)])
    dlg.next_step()
    dlg.consent.setChecked(True)
    dlg.runner_.hold = True
    dlg.runner_.script.append((FLASH_OK, 0))
    dlg.next_step()
    assert dlg.stage == WRITING_ROM
    assert not dlg.close_btn.isEnabled() and "취소할 수 없습니다" in dlg.close_btn.toolTip()
    dlg.cancel_or_close()
    dlg.reject()
    assert dlg.stage == WRITING_ROM and not dlg.runner_.killed
    assert "취소할 수 없습니다" in dlg.result_label.text()
    _, on_finished, _, code = dlg.runner_.pending
    on_finished(code)
    assert dlg.stage == APP


def test_failed_write(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(INFO_203, 0), ("Error: verify failed\n", 1)])
    dlg.next_step()
    dlg.consent.setChecked(True)
    dlg.next_step()
    assert dlg.stage == FAILED and "1단계부터 다시" in dlg.result_label.text()


def test_app_step_waits_for_our_bootloader_and_can_retry(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(INFO_203, 0), (FLASH_OK, 0)], hid_found=False)
    dlg.next_step()
    dlg.consent.setChecked(True)
    dlg.next_step()
    assert dlg.stage == APP
    assert not dlg.write_app() and dlg.stage == APP and "보이지 않습니다" in dlg.result_label.text()
    dlg._hid_scan_fn = lambda: ["bl"]
    dlg._hid_flash_fn = lambda image, progress, force=False: (_ for _ in ()).throw(hidboot.BootError("CRC"))
    assert not dlg.write_app() and dlg.stage == APP and "앱 장입 실패" in dlg.result_label.text()


def test_bootloader_file_over_8k_is_refused(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [], rom_size=0x2001)
    assert "8192바이트 이하" in dlg.file_status.text() and not dlg.action_btn.isEnabled()


def test_app_file_for_another_board_is_refused(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [], app_board="SAYO_2X4")
    assert "SAYO_2X4" in dlg.file_status.text() and not dlg.action_btn.isEnabled()


def test_missing_wchisp(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [])

    def missing():
        raise wchisp.WchispError("wchisp를 찾을 수 없습니다")
    dlg._find_exe = missing
    dlg.next_step()
    assert dlg.stage == FAILED and "찾을 수 없습니다" in dlg.result_label.text()


def test_no_wchisp_shows_the_download_hint_then_remembers_the_picked_one(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(wchisp, "bundled_paths", lambda: [])
    monkeypatch.setattr(wchisp, "DEFAULT_PATH", tmp_path / "missing.exe")
    monkeypatch.delenv(wchisp.ENV, raising=False)
    picked = tmp_path / "tools" / "wchisp.exe"
    picked.parent.mkdir()
    picked.write_bytes(b"")
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [(INFO_203, 0)], find_exe=None)
    assert dlg.exe_edit.text() == "" and wchisp.RELEASES_URL in dlg.exe_edit.toolTip()
    assert dlg.exe_btn.isVisibleTo(dlg) and dlg.exe_btn.isEnabled()
    dlg.next_step()
    assert dlg.stage == FAILED and wchisp.RELEASES_URL in dlg.result_label.text()
    assert dlg.runner_.calls == []                       # nothing ran, nothing downloaded
    dlg.choose_exe = lambda: str(picked)
    dlg.browse_exe()
    assert dlg.settings.value(wchisp.SETTINGS_KEY) == str(picked)
    assert dlg.exe_edit.text() == str(picked)
    dlg.next_step()
    assert dlg.runner_.calls == [[str(picked), "info"]]
    # remembered for the next window
    again = dialog(qapp, tmp_path, SAYO_3X3, [], find_exe=None)
    assert again.exe_edit.text() == str(picked)


def test_picking_something_else_is_refused(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_3X3, [])
    other = tmp_path / "notepad.exe"
    other.write_bytes(b"")
    assert not dlg.set_exe(other)
    assert dlg.settings.value(wchisp.SETTINGS_KEY, "") == "" and "wchisp" in dlg.result_label.text()


# ------------------------------------------------------------ CH573
def test_ch573_consent_first_then_info_and_flash_at_once(qapp, tmp_path):
    now = [100.0]
    dlg = dialog(qapp, tmp_path, SAYO_2B3, [(INFO_573, 0), (FLASH_OK, 0)], clock=lambda: now[0])
    assert dlg.stage == PREPARE and "PB22" in dlg.steps.text() and "6~15초" in dlg.steps.text()
    assert dlg.consent.isVisibleTo(dlg) and not dlg.action_btn.isEnabled()
    dlg.consent.setChecked(True)
    assert dlg.action_btn.text() == "설치 시작"
    dlg.next_step()
    assert [c[1] for c in dlg.runner_.calls] == ["info", "flash"]
    assert dlg.runner_.calls[1][2] == str(dlg.files["rom"])
    assert dlg.stage == DONE and "SW1" in dlg.result_label.text()


def test_ch573_shows_time_left(qapp, tmp_path):
    now = [100.0]
    dlg = dialog(qapp, tmp_path, SAYO_2B3, [(INFO_573, 0)], hold=True, clock=lambda: now[0])
    dlg.consent.setChecked(True)
    dlg.next_step()
    assert dlg.stage == CHECKING and "약 15초" in dlg.time_label.text()
    now[0] += 4
    dlg._tick()
    assert "약 11초" in dlg.time_label.text()
    dlg.cancel_or_close()


def test_ch573_timed_out(qapp, tmp_path):
    dlg = dialog(qapp, tmp_path, SAYO_2B3, [(NO_DEVICE, 1)])
    dlg.consent.setChecked(True)
    dlg.next_step()
    assert dlg.stage == FAILED and "시간 초과" in dlg.result_label.text()
    assert dlg.time_label.text() == "" and len(dlg.runner_.calls) == 1
    assert dlg.consent.isVisibleTo(dlg) and dlg.action_btn.isEnabled()     # try again


# ------------------------------------------------------------ update window
def test_update_window_offers_first_install(qapp, tmp_path):
    from gui.ui.flash_dialog import FirmwareDialog
    for name, shown in (("SAYO_3X3", True), ("SAYO_2B3", True), ("MK6K1NL", False)):
        dlg = FirmwareDialog(lambda: "", scan_fn=lambda: [], hid_scan_fn=lambda: [], auto_scan=False,
                             keyboard=boards.find(name).layout)
        assert dlg.install_btn.isVisibleTo(dlg) is shown, name
        if shown:
            opened = []

            class Fake:
                succeeded = True
                message = "ok"

                def exec(self):
                    opened.append(True)
            dlg.make_install_dialog = lambda: Fake()
            assert dlg.first_install() and opened
            assert "처음 설치 완료" in dlg.log.toPlainText()
        dlg.scan_timer.stop()
        dlg.close()
        dlg.deleteLater()
    QApplication.processEvents()


def test_board_hint_points_to_the_button():
    for spec in CH32_BOARDS + [SAYO_2B3]:
        assert "[처음 설치…]" in spec.factory_boot
