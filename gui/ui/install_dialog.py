"""[처음 설치]: our bootloader (and app) through the WCH ROM bootloader with
wchisp, in the order and with the checks of tools/flash.ps1 -Full
(gui/core/wchisp.py has the files, the parsing and the checks).

CH32V203: board ready (BOOT bridge) -> wchisp info (chip, UID, protection) ->
a chip for another board is refused -> red warning + consent -> bootloader
-> app through our HID bootloader -> result.
CH573: consent first (the ROM bootloader leaves after 6-15 s), then PB22 to
GND + SW1 on -> [설치 시작]: wchisp info, then the full image at once, with
the time left shown.

wchisp runs as a separate process (Runner); its output goes to the log.
Checking can be cancelled, writing cannot (a half-written chip needs the
whole first install again).
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QCoreApplication, QProcess, QSettings, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from ..core import boards, hidboot, wchisp

RED, GREEN, GREY, ORANGE = "#c62828", "#2e7d32", "#757575", "#e65100"

Output = Callable[[str], None]
Finished = Callable[[int], None]
HidScanFn = Callable[[], list]
HidFlashFn = Callable[..., None]   # (image, progress, force=False)

# Stages
PREPARE, CHECKING, CONSENT, WRITING_ROM, APP, WRITING_APP, DONE, FAILED = (
    "prepare", "checking", "consent", "writing_rom", "app", "writing_app", "done", "failed")
WRITING = (WRITING_ROM, WRITING_APP)

WRITE_CANCEL_TEXT = ("쓰는 중에는 취소할 수 없습니다. 중간에 끊으면 칩이 비어 "
                     "처음 설치를 처음부터 다시 해야 합니다. 끝날 때까지 기다리세요")


class Runner:
    """wchisp in a QProcess; tests pass a fake with the same three members."""

    def __init__(self, parent: QWidget):
        self._parent = parent
        self.process: QProcess | None = None

    def start(self, args: list[str], on_output: Output, on_finished: Finished) -> None:
        proc = QProcess(self._parent)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.readyReadStandardOutput.connect(
            lambda: on_output(bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")))
        proc.finished.connect(lambda code, _status=None: on_finished(code))
        proc.errorOccurred.connect(
            lambda err: on_finished(-1) if err == QProcess.FailedToStart else None)
        self.process = proc
        proc.start(args[0], args[1:])

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.state() != QProcess.NotRunning

    def kill(self) -> None:
        if self.running:
            self.process.kill()
            self.process.waitForFinished(2000)


class FirstInstallDialog(QDialog):
    def __init__(self, spec: boards.BoardSpec, parent: QWidget | None = None, *,
                 runner=None, find_exe: Callable[[], Path] | None = None,
                 hid_scan_fn: HidScanFn | None = None, hid_flash_fn: HidFlashFn | None = None,
                 files: dict[str, Path] | None = None, clock: Callable[[], float] = time.monotonic,
                 settings: QSettings | None = None):
        super().__init__(parent)
        if settings is None:
            from .app import SETTINGS_APP, SETTINGS_ORG
            settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self.settings = settings
        self.spec = spec
        self.ch573 = wchisp.ch573(spec)
        self.setWindowTitle(f"처음 설치 — {spec.name}")
        self.resize(640, 600)
        self.runner = runner or Runner(self)
        self._find_exe = find_exe or (lambda: wchisp.find_wchisp(saved=self.saved_exe()))
        self._hid_scan_fn = hid_scan_fn or hidboot.scan
        self._hid_flash_fn = hid_flash_fn or hidboot.flash_first
        self._clock = clock
        self.files = dict(files or wchisp.default_files(spec))
        self.stage = PREPARE
        self.info: wchisp.ChipInfo | None = None
        self.output = ""
        self.succeeded = False
        self.deadline = 0.0
        self.message = ""          # the last result / problem, also in result_label

        self.step_label = QLabel()
        self.step_label.setStyleSheet("font-weight: bold;")
        self.steps = QLabel()
        self.steps.setWordWrap(True)

        # Files
        grid = QGridLayout()
        self.file_edits: dict[str, QLineEdit] = {}
        self.browse_btns: list[QPushButton] = []
        names = {"rom": "전체 이미지 (wchisp)" if self.ch573 else "부트로더 (wchisp)",
                 "app": "앱 (자체 부트로더)"}
        for row, key in enumerate(self.files):
            edit = QLineEdit(str(self.files[key]))
            edit.setReadOnly(True)
            btn = QPushButton("파일 선택…")
            btn.clicked.connect(lambda _=False, k=key: self.browse(k))
            grid.addWidget(QLabel(names[key] + ":"), row, 0)
            grid.addWidget(edit, row, 1)
            grid.addWidget(btn, row, 2)
            self.file_edits[key] = edit
            self.browse_btns.append(btn)
        self.file_status = QLabel()
        self.file_status.setWordWrap(True)

        # wchisp itself (installed separately, not shipped)
        self.exe_edit = QLineEdit()
        self.exe_edit.setReadOnly(True)
        self.exe_btn = QPushButton("wchisp 위치 지정…")
        self.exe_btn.setToolTip(f"wchisp는 따로 설치합니다: {wchisp.RELEASES_URL}")
        self.exe_btn.clicked.connect(self.browse_exe)
        row = len(self.files)
        grid.addWidget(QLabel("wchisp:"), row, 0)
        grid.addWidget(self.exe_edit, row, 1)
        grid.addWidget(self.exe_btn, row, 2)
        self.browse_btns.append(self.exe_btn)
        self.show_exe()

        # What wchisp info found
        self.chip_label = QLabel("칩: -")
        self.uid_label = QLabel("UID: -")
        self.btver_label = QLabel("ROM 부트로더: -")
        self.protect_label = QLabel("읽기 보호: -")
        self.uid_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        info_box = QGridLayout()
        info_box.addWidget(self.chip_label, 0, 0)
        info_box.addWidget(self.uid_label, 0, 1)
        info_box.addWidget(self.btver_label, 1, 0)
        info_box.addWidget(self.protect_label, 1, 1)

        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet(f"color: {RED}; font-weight: bold;")
        self.consent = QCheckBox("공장 펌웨어가 되돌릴 수 없게 지워질 수 있다는 것을 이해했고, 그래도 설치합니다")
        self.consent.toggled.connect(self._refresh)

        self.time_label = QLabel()
        self.time_label.setStyleSheet(f"color: {ORANGE}; font-weight: bold;")
        self.result_label = QLabel()
        self.result_label.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)

        self.action_btn = QPushButton()
        self.action_btn.clicked.connect(self.next_step)
        self.close_btn = QPushButton("닫기")
        self.close_btn.clicked.connect(self.cancel_or_close)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.action_btn)
        buttons.addWidget(self.close_btn)

        lay = QVBoxLayout(self)
        lay.addWidget(self.step_label)
        lay.addWidget(self.steps)
        lay.addLayout(grid)
        lay.addWidget(self.file_status)
        lay.addLayout(info_box)
        lay.addWidget(self.warning)
        lay.addWidget(self.consent)
        lay.addWidget(self.time_label)
        lay.addWidget(self.result_label)
        lay.addWidget(self.bar)
        lay.addWidget(self.log, 1)
        lay.addLayout(buttons)

        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._tick)
        self._set_stage(PREPARE)

    # ------------------------------------------------------------ texts
    def warning_text(self) -> str:
        text = ("⚠ 공장 펌웨어는 되돌릴 수 없게 지워집니다. 읽기 보호된 칩(공장 펌웨어)은 보호를 풀면서 "
                "칩 전체(공장 펌웨어와 설정)가 지워지고, 공장 펌웨어는 어디서도 다시 받을 수 없습니다. "
                "기준으로 둘 키보드에는 하지 마세요.")
        if self.info is not None and self.info.protected is False:
            text += (" 이 칩은 읽기 보호가 없습니다(이미 우리 펌웨어): "
                     + ("전체 이미지 영역만 다시 쓰고 설정(데이터 영역)은 남습니다." if self.ch573 else
                        "부트로더 영역(8 KB)만 지우고 설정은 남습니다."))
        elif self.info is not None and self.info.protected:
            text += " 이 칩은 읽기 보호되어 있습니다: 칩 전체가 지워집니다."
        return text

    def prepare_text(self) -> str:
        if self.ch573:
            return ("1. 아래 경고를 읽고 동의하세요.\n"
                    f"2. {self.spec.power_switch}을 끄고 USB를 꽂은 채, PB22를 GND에 대고 "
                    f"{self.spec.power_switch}을 켜세요 (ROM 부트로더 4348:55E0).\n"
                    f"3. 바로 [설치 시작]을 누르세요. ROM 부트로더는 통신이 없으면 "
                    f"{wchisp.ROM_MIN_S}~{wchisp.ROM_TIMEOUT_S}초 뒤 빠져나갑니다.\n"
                    "블루투스 페어링과 설정(데이터 영역)은 남습니다.")
        return ("1. 키보드를 뽑고 BOOT 브리지(BOOT1 아래 패드 2개)를 이으세요.\n"
                "2. 브리지를 이은 채 USB를 꽂으세요.\n"
                "3. [칩 확인]을 누르면 wchisp가 칩·UID·읽기 보호를 읽습니다 (아직 아무것도 쓰지 않음).")

    def app_text(self) -> str:
        return (f"부트로더를 썼습니다. 이제 BOOT 브리지를 떼고 키보드를 뽑았다가 "
                f"{self.spec.enter_boot('세요')} (앱이 아직 없으면 부트로더가 스스로 켜져 있습니다). "
                f"{self.spec.boot_led}. 그다음 [앱 장입]을 누르세요.")

    # ------------------------------------------------------------ state
    def _set_stage(self, stage: str) -> None:
        self.stage = stage
        title = {
            PREPARE: "1단계: 기판 준비",
            CHECKING: "칩 확인 중 (wchisp info)",
            CONSENT: "2단계: 확인과 동의",
            WRITING_ROM: "쓰는 중 (wchisp flash)",
            APP: "3단계: 앱 장입",
            WRITING_APP: "앱 쓰는 중 (자체 부트로더)",
            DONE: "완료",
            FAILED: "실패",
        }[stage]
        self.step_label.setText(title)
        if stage == PREPARE:
            self.steps.setText(self.prepare_text())
        elif stage == CONSENT:
            self.steps.setText("위 칩 정보가 맞는지 확인하세요. 경고를 읽고 동의하면 [부트로더 쓰기]를 누르세요.")
        elif stage == APP:
            self.steps.setText(self.app_text())
        self.warning.setText(self.warning_text())
        self._refresh()

    def _refresh(self) -> None:
        stage = self.stage
        problem = self.file_problem()
        self.file_status.setText(f"✖ {problem}" if problem else "")
        self.file_status.setStyleSheet(f"color: {RED};" if problem else "")
        consent_shown = stage in (CONSENT,) or (self.ch573 and stage in (PREPARE, FAILED))
        self.warning.setVisible(consent_shown or stage == CHECKING)
        self.consent.setVisible(consent_shown)
        busy = stage in (CHECKING, WRITING_ROM, WRITING_APP)
        for btn in self.browse_btns:
            btn.setEnabled(not busy and stage != DONE)
        if stage in (PREPARE, FAILED):
            self.action_btn.setText("설치 시작" if self.ch573 else ("칩 확인" if stage == PREPARE else "다시 확인"))
            ok = not problem and (self.consent.isChecked() or not self.ch573)
        elif stage == CONSENT:
            self.action_btn.setText("부트로더 쓰기")
            ok = not problem and self.consent.isChecked()
        elif stage == APP:
            self.action_btn.setText("앱 장입")
            ok = not problem
        else:
            self.action_btn.setText({DONE: "완료"}.get(stage, "기다리는 중…"))
            ok = False
        self.action_btn.setVisible(stage != DONE)
        self.action_btn.setEnabled(ok)
        if stage in WRITING:
            self.close_btn.setText("취소")
            self.close_btn.setEnabled(False)
            self.close_btn.setToolTip(WRITE_CANCEL_TEXT)
        else:
            self.close_btn.setEnabled(True)
            self.close_btn.setToolTip("")
            self.close_btn.setText("취소" if stage == CHECKING else "닫기")

    def file_problem(self) -> str:
        rom = wchisp.rom_file_problem(self.spec, self.files["rom"])
        if rom:
            return rom
        app = self.files.get("app")
        if app is not None and not app.is_file():
            return f"앱 파일이 없습니다: {app}"
        if app is not None:
            why = hidboot.board_mismatch(app.read_bytes(), self.spec.name)
            if why:
                return f"앱 파일: {why}"
        return ""

    def choose_file(self, key: str) -> str:
        path, _ = QFileDialog.getOpenFileName(self, "파일 선택", str(self.files[key].parent),
                                              "펌웨어 (*.bin);;모든 파일 (*)")
        return path

    def browse(self, key: str) -> None:
        path = self.choose_file(key)
        if path:
            self.set_file(key, path)

    def set_file(self, key: str, path: str | Path) -> None:
        self.files[key] = Path(path)
        self.file_edits[key].setText(str(path))
        self._refresh()

    # ------------------------------------------------------------ wchisp place
    def saved_exe(self) -> str:
        value = self.settings.value(wchisp.SETTINGS_KEY, "")
        return str(value) if value else ""

    def show_exe(self) -> Path | None:
        """The wchisp that will run, or the download hint when there is none."""
        try:
            exe = self._find_exe()
        except wchisp.WchispError as e:
            self.exe_edit.setText("")
            self.exe_edit.setPlaceholderText("없음")
            self.exe_edit.setToolTip(str(e))
            return None
        self.exe_edit.setText(str(exe))
        self.exe_edit.setToolTip("")
        return exe

    def choose_exe(self) -> str:
        start = self.saved_exe() or str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, "wchisp 위치 지정", start,
                                              "wchisp (wchisp*.exe wchisp);;모든 파일 (*)")
        return path

    def browse_exe(self) -> None:
        path = self.choose_exe()
        if path:
            self.set_exe(path)

    def set_exe(self, path: str | Path) -> bool:
        """Remember a picked wchisp (QSettings) once it looks like one."""
        problem = wchisp.exe_problem(path)
        if problem:
            self.result_label.setText(f"✖ {problem}")
            self.result_label.setStyleSheet(f"color: {RED}; font-weight: bold;")
            return False
        self.settings.setValue(wchisp.SETTINGS_KEY, str(Path(path)))
        self.settings.sync()
        self.result_label.setText("")
        self._append(f"wchisp 위치: {path}")
        self.show_exe()
        return True

    def _append(self, text: str) -> None:
        self.log.appendPlainText(text.rstrip("\n"))

    def _fail(self, message: str) -> None:
        self.timer.stop()
        self.time_label.setText("")
        self.message = message
        self.result_label.setText(f"✖ {message}")
        self.result_label.setStyleSheet(f"color: {RED}; font-weight: bold;")
        self._set_stage(FAILED)

    # ------------------------------------------------------------ steps
    def next_step(self) -> None:
        if not self.action_btn.isEnabled():
            return
        if self.stage in (PREPARE, FAILED):
            self.check_chip()
        elif self.stage == CONSENT:
            self.write_rom()
        elif self.stage == APP:
            self.write_app()

    def _exe(self) -> Path | None:
        try:
            return self._find_exe()
        except wchisp.WchispError as e:
            self._fail(str(e))
            return None

    def check_chip(self) -> None:
        exe = self._exe()
        if exe is None:
            return
        self.info = None
        self.output = ""
        self.result_label.setText("")
        if self.ch573:
            self.deadline = self._clock() + wchisp.ROM_TIMEOUT_S
            self._tick()
            self.timer.start()
        self._append("> wchisp info")
        self._set_stage(CHECKING)
        self.runner.start(wchisp.info_command(exe), self._on_output, self._info_done)

    def _on_output(self, text: str) -> None:
        self.output += text
        self._append(text)

    def _tick(self) -> None:
        if not self.ch573 or self.stage not in (CHECKING, PREPARE):
            self.time_label.setText("")
            self.timer.stop()
            return
        left = max(0, int(self.deadline - self._clock() + 0.999))
        self.time_label.setText(f"ROM 부트로더가 빠져나가기까지 남은 시간: 약 {left}초 (빠르면 "
                                f"{max(0, left - (wchisp.ROM_TIMEOUT_S - wchisp.ROM_MIN_S))}초)")

    def _info_done(self, code: int) -> None:
        if self.stage != CHECKING:       # cancelled
            return
        if code != 0:
            why = wchisp.classify_failure(self.output)
            if why == wchisp.FAIL_DRIVER:
                self._fail(wchisp.DRIVER_HELP)
            elif self.ch573:
                self._fail("ROM 부트로더를 찾지 못했습니다 (시간 초과, 또는 PB22를 GND에 대지 않았거나 WinUSB 드라이버 없음). "
                           f"{self.spec.power_switch}을 끄고 1단계 2번부터 다시 하세요")
            else:
                self._fail("ROM 부트로더를 찾지 못했습니다 (BOOT 브리지가 이어졌는지, 다시 꽂았는지, "
                           "WinUSB 드라이버가 있는지 확인하세요)")
            return
        info = wchisp.parse_info(self.output)
        if info is None:
            self._fail("wchisp 출력에서 칩 정보를 읽지 못했습니다. 아무것도 쓰지 않았습니다")
            return
        self.info = info
        self.chip_label.setText(f"칩: {info.chip}" + (f" [{info.chip_code}]" if info.chip_code else ""))
        self.uid_label.setText(f"UID: {info.uid or '알 수 없음'}")
        self.btver_label.setText(f"ROM 부트로더: {info.btver or '알 수 없음'}")
        self.protect_label.setText("읽기 보호: " + {True: "있음 (공장 펌웨어, 칩 전체가 지워짐)",
                                                 False: "없음", None: "알 수 없음"}[info.protected])
        self.protect_label.setStyleSheet(f"color: {RED};" if info.protected else "")
        problem = wchisp.chip_problem(info, self.spec)
        if problem:
            self._fail(problem + ". 아무것도 쓰지 않았습니다")
            return
        if self.ch573:
            self.write_rom()            # consent came first: the ROM bootloader does not wait
        else:
            self._set_stage(CONSENT)

    def write_rom(self) -> None:
        exe = self._exe()
        if exe is None:
            return
        self.timer.stop()
        self.time_label.setText("쓰는 중에는 ROM 부트로더가 빠져나가지 않습니다" if self.ch573 else "")
        self.output = ""
        image = self.files["rom"]
        self._append(f"> wchisp flash {image.name}")
        self._set_stage(WRITING_ROM)
        self.runner.start(wchisp.flash_command(exe, image), self._on_output, self._rom_done)

    def _rom_done(self, code: int) -> None:
        if code != 0:
            self._fail(f"wchisp가 실패했습니다 (종료 코드 {code}). 칩이 비었을 수 있습니다: "
                       "1단계부터 다시 하세요")
            return
        self._append("wchisp 종료 코드 0")
        if self.ch573:
            self._finish(f"설치했습니다. {self.spec.power_switch}을 껐다 켜면 새 펌웨어로 시작합니다. "
                         f"이후 업데이트는 {self.spec.enter_boot('고')} 업데이트 창에서 하세요")
        else:
            self._set_stage(APP)

    def write_app(self) -> bool:
        found = self._hid_scan_fn()
        if not found:
            self.result_label.setText(f"✖ 자체 부트로더가 보이지 않습니다. {self.app_text()}")
            self.result_label.setStyleSheet(f"color: {RED};")
            return False
        image = self.files["app"].read_bytes()
        self._set_stage(WRITING_APP)
        self.result_label.setText("")

        def progress(done: int, total: int) -> None:
            self.bar.setValue(done * 100 // max(total, 1))
            QCoreApplication.processEvents()

        try:
            self._hid_flash_fn(image, progress)
        except (hidboot.BootError, hidboot.TransportError, OSError) as e:
            self._append(f"✖ {e}")
            self.result_label.setText(f"✖ 앱 장입 실패: {e}. 부트로더는 들어가 있습니다: "
                                      f"{self.spec.enter_boot('고')} [앱 장입]을 다시 누르세요")
            self.result_label.setStyleSheet(f"color: {RED}; font-weight: bold;")
            self._set_stage(APP)
            return False
        self.bar.setValue(100)
        self._finish(f"설치했습니다 (앱 {len(image)}바이트). 키보드가 새 펌웨어로 시작합니다. "
                     f"이후 업데이트는 {self.spec.enter_boot('고')} 업데이트 창에서 하세요 (브리지 없이)")
        return True

    def _finish(self, message: str) -> None:
        self.succeeded = True
        self.message = message
        self.bar.setValue(100)
        self.result_label.setText(f"✔ {message}")
        self.result_label.setStyleSheet(f"color: {GREEN}; font-weight: bold;")
        self._set_stage(DONE)

    # ------------------------------------------------------------ closing
    @property
    def writing(self) -> bool:
        return self.stage in WRITING

    def cancel_or_close(self) -> None:
        if self.writing:
            self.result_label.setText(WRITE_CANCEL_TEXT)
            return
        if self.stage == CHECKING:
            self.stage = PREPARE          # _info_done ignores the killed process
            self.runner.kill()
            self.timer.stop()
            self.time_label.setText("")
            self._append("사용자가 취소했습니다 (아무것도 쓰지 않음)")
            self._set_stage(PREPARE)
            return
        self.accept() if self.succeeded else self.reject()

    def closeEvent(self, event) -> None:
        if self.writing or self.stage == CHECKING:
            event.ignore()
            self.cancel_or_close()
            return
        super().closeEvent(event)

    def reject(self) -> None:
        if self.writing or self.stage == CHECKING:
            self.cancel_or_close()
            return
        super().reject()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and (self.writing or self.stage == CHECKING):
            self.cancel_or_close()
            return
        super().keyPressEvent(event)
