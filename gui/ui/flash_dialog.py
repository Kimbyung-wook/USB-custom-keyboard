"""Firmware update dialog: pick a .hex, find the chip in the bootloader, then flash.

CH552 boards: WCH ROM bootloader, vnproch55x (.hex) in a QProcess. Boards with
our own HID bootloader (spec.hidboot, CH32V203): gui/core/hidboot.py (.bin).

What to flash with comes from the board list (gui/core/boards.py): the board
picked in the window gives the chip, the uploader options and how to reach
the bootloader. It starts at the keyboard that was connected last (its HELLO
board). A keyboard that could not be identified (factory firmware, firmware
without board info, nothing connected, a board not in the list) still gets
flashed: the user picks the board and confirms it.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QCoreApplication, QProcess, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..core import boards, bootloader, chips, flasher, hidboot, wchisp
from ..core import protocol as p
from ..core.i18n import tr

# Repo build output (tools/build_fw.ps1): the board's own file first, then
# the plain sketch output
BUILD_DIR = Path(__file__).resolve().parents[2] / "firmware/macro_keyboard/build"  # gui/ui/ -> repo root
DEFAULT_HEX = BUILD_DIR / "macro_keyboard.ino.hex"

Prepare = Callable[[], str]               # puts the keyboard in the bootloader; returns a hint
CommandFn = Callable[[Path], list[str]]   # hex path -> uploader command line
ScanFn = Callable[[], list[bootloader.ChipInfo]]
HidScanFn = Callable[[], list[hidboot.BootInfo]]
HidFlashFn = Callable[..., None]   # (image, progress, force=False): flash + run

SCAN_INTERVAL_MS = 1000

RED, GREEN, GREY, ORANGE = "#c62828", "#2e7d32", "#757575", "#e65100"


def default_hex(spec: boards.BoardSpec | None) -> Path | None:
    fallback = [] if spec and spec.hidboot else [DEFAULT_HEX]
    for path in ([BUILD_DIR / spec.firmware_file] if spec else []) + fallback:
        if path.is_file():
            return path
    return None


class FirmwareDialog(QDialog):
    def __init__(self, prepare: Prepare, command_fn: CommandFn | None = None,
                 parent: QWidget | None = None, hex_path: str | Path | None = None,
                 scan_fn: ScanFn | None = None, auto_scan: bool = True,
                 keyboard: p.Board = p.DEFAULT_BOARD, identified: bool = True,
                 hid_scan_fn: HidScanFn | None = None, hid_flash_fn: HidFlashFn | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("펌웨어 업데이트"))
        self.resize(640, 560)
        self._prepare = prepare
        self._command_fn = command_fn or self._default_command
        self._scan_fn = scan_fn or bootloader.scan
        self._hid_scan_fn = hid_scan_fn or hidboot.scan
        self._hid_flash_fn = hid_flash_fn or hidboot.flash_first
        self.hid_busy = False              # hidboot flashing (in this thread)
        self.boot_boards: list[str] = []   # board names our bootloaders reported
        self.progress = flasher.FlashProgress()
        self.process: QProcess | None = None
        self.succeeded = False
        self.hex: flasher.HexInfo | None = None
        self.chips: list[bootloader.ChipInfo] = []
        self.scan_error = ""
        # The keyboard connected last (HELLO's board) and whether it told us
        # which board it is; the board to flash is picked in board_combo
        self.keyboard = keyboard
        known = boards.find(keyboard.name)
        self.identified = identified and known is not None
        self.auto_hex = hex_path is None    # the file follows the board until one is chosen

        self.board_combo = QComboBox()
        for spec in boards.BOARDS:
            self.board_combo.addItem(f"{spec.name} · {spec.description_text}", spec.name)
        self.board_combo.setCurrentIndex(boards.BOARDS.index(known) if known else 0)
        self._pick_board()
        board_row = QHBoxLayout()
        board_row.addWidget(QLabel(tr("장입할 보드:")))
        board_row.addWidget(self.board_combo, 1)
        self.board_label = QLabel()
        self.board_label.setWordWrap(True)

        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.path_edit.setPlaceholderText(tr("펌웨어 파일(.hex / .bin)을 고르세요"))
        self.browse_btn = QPushButton(tr("파일 선택…"))
        self.browse_btn.clicked.connect(self.browse)
        row = QHBoxLayout()
        row.addWidget(self.path_edit, 1)
        row.addWidget(self.browse_btn)

        self.size_label = QLabel()
        self.size_label.setWordWrap(True)

        chips_title = QLabel(tr("인식된 칩 (업데이트 모드)"))
        chips_title.setStyleSheet("font-weight: bold;")
        self.chip_table = QTableWidget(0, 4)
        self.chip_table.setHorizontalHeaderLabels([tr("번호"), tr("파트 번호"), tr("시리얼 번호 (칩 ID)"), tr("부트로더")])
        self.chip_table.verticalHeader().setVisible(False)
        self.chip_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.chip_table.setSelectionMode(QAbstractItemView.NoSelection)
        header = self.chip_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)   # serial + "(방금 연결된 키보드)"
        self.chip_table.setMaximumHeight(130)
        self.chip_status = QLabel()
        self.chip_status.setWordWrap(True)
        self.boot_btn = QPushButton(tr("업데이트 모드로 전환"))
        self.boot_btn.setToolTip(tr("연결되어 잠금이 풀린 키보드를 업데이트 모드로 바꿉니다"))
        self.boot_btn.clicked.connect(self.enter_bootloader)
        self.scan_btn = QPushButton(tr("다시 검색"))
        self.scan_btn.clicked.connect(self.scan)
        chip_buttons = QHBoxLayout()
        chip_buttons.addWidget(self.chip_status, 1)
        chip_buttons.addWidget(self.boot_btn)
        chip_buttons.addWidget(self.scan_btn)

        self.hint = QLabel()
        self.hint.setWordWrap(True)

        self.stage_label = QLabel(tr("대기"))
        self.stage_label.setStyleSheet("font-weight: bold;")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)

        self.start_btn = QPushButton(tr("장입"))
        self.start_btn.clicked.connect(self.start)
        self.close_btn = QPushButton(tr("닫기"))
        self.close_btn.clicked.connect(self.cancel_or_close)
        # First install (no bootloader of ours yet): wchisp through the ROM bootloader
        self.install_btn = QPushButton(tr("처음 설치…"))
        self.install_btn.setToolTip(tr("부트로더가 아직 없는 키보드(공장 펌웨어 또는 처음)에 WCH ROM 부트로더로 부트로더와 앱을 설치합니다 (wchisp)"))
        self.install_btn.clicked.connect(self.first_install)
        buttons = QHBoxLayout()
        buttons.addWidget(self.install_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.close_btn)

        lay = QVBoxLayout(self)
        lay.addLayout(board_row)
        lay.addWidget(self.board_label)
        lay.addLayout(row)
        lay.addWidget(self.size_label)
        lay.addWidget(chips_title)
        lay.addWidget(self.chip_table)
        lay.addLayout(chip_buttons)
        lay.addWidget(self.hint)
        lay.addWidget(self.stage_label)
        lay.addWidget(self.bar)
        lay.addWidget(self.log, 1)
        lay.addLayout(buttons)

        # The list follows plugging and unplugging without pressing anything
        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(SCAN_INTERVAL_MS)
        self.scan_timer.timeout.connect(self.scan)

        self._show_board()
        start = hex_path or default_hex(self.spec)
        if start:
            self.set_hex(start)
        self.board_combo.currentIndexChanged.connect(self.board_changed)
        self.scan()
        if auto_scan:
            self.scan_timer.start()

    @property
    def hex_size(self) -> int:
        return self.hex.size if self.hex else 0

    # ------------------------------------------------------------ board
    def _pick_board(self) -> None:
        self.spec = boards.find(self.board_combo.currentData())
        self.chip = self.spec.chip
        self.boot_hint = self.spec.boot_hint

    @property
    def window_flash(self) -> bool:
        """This window can flash the picked board's chip."""
        return self.chip is not None and (self.chip.supported or self.spec.hidboot)

    @property
    def other_board(self) -> bool:
        """The picked board is not the one the keyboard said it is."""
        return self.identified and not boards.same(self.spec.name, self.keyboard.name)

    def _show_board(self) -> None:
        k = self.keyboard
        name = boards.display_name(k.name)
        if not self.identified:
            what = (tr("목록에 없는 보드({name})", name=k.name) if boards.find(k.name) is None
                    else tr("공장 펌웨어, 보드 정보가 없는 펌웨어(1.2.x 이하), 또는 연결 안 됨"))
            self.board_label.setText(
                tr("⚠ 연결된 키보드를 식별할 수 없습니다({what}). 장입할 보드를 직접 고르세요. 고른 보드가 맞는지 키보드를 확인하세요.", what=what))
            self.board_label.setStyleSheet(f"color: {ORANGE};")
        elif self.other_board:
            self.board_label.setText(tr("⚠ 연결되어 있던 키보드는 {name}입니다. 다른 보드를 골랐습니다.", name=name))
            self.board_label.setStyleSheet(f"color: {ORANGE};")
        else:
            self.board_label.setText(tr("연결되어 있던 키보드: {name} · 업데이트 모드: {enter_boot}", name=name, enter_boot=self.spec.enter_boot("기")))
            self.board_label.setStyleSheet("")
        if not self.window_flash:
            how = (tr("{power_off} <b>{enter_boot}</b>, PC에서 <code>{flash_text}</code>를 실행하세요 (wchisp). "
                      "장입 뒤 브리지를 떼고 다시 꽂습니다. ", power_off=self.spec.power_off, enter_boot=self.spec.enter_boot("고"), flash_text=self.spec.flash_text)
                   if self.spec.flash_text else "")
            self.hint.setText(tr("⚠ {name}({chip_name})는 이 창으로 장입할 수 없습니다. ", name=self.spec.name, chip_name=self.spec.chip_name)
                              + how + tr("저장된 설정이 지워질 수 있으니 먼저 백업하세요."))
            return
        hint = (tr("키보드가 연결되어 있고 잠금이 풀려 있으면 [업데이트 모드로 전환]을 누르세요. 잠겨 있거나 연결되어 있지 않으면 {power_off} "
                   "<b>{boot_hint}</b> 다시 {power_on}. ", power_off=self.spec.power_off, boot_hint=self.boot_hint, power_on=self.spec.power_on("세요")))
        if self.spec.hidboot:
            hint += tr("업데이트 모드에서는 {boot_led}. ", boot_led=self.spec.boot_led_text)
            if self.spec.factory_boot_text:
                hint += f"{self.spec.factory_boot_text}. "
        elif not self.identified and self.spec.factory_boot_text:
            hint += tr("처음 설치(공장 펌웨어)라면: {factory_boot}. ", factory_boot=self.spec.factory_boot_text)
        self.hint.setText(hint + tr("칩이 목록에 나타나면 [장입]을 누릅니다. 키별 문자열과 패턴 암호는 그대로 남습니다."))

    def board_changed(self) -> None:
        self._pick_board()
        self._show_board()
        start = default_hex(self.spec) if self.auto_hex else self.path_edit.text()
        if start:
            self.set_hex(start)
        self._refresh()

    # ------------------------------------------------------------ dialogs (overridable in tests)
    def choose_hex_path(self) -> str:
        start = self.path_edit.text() or str(BUILD_DIR if BUILD_DIR.is_dir() else "")
        kind = tr("펌웨어 (*.bin)") if self.spec.hidboot else "Intel HEX (*.hex)"
        path, _ = QFileDialog.getOpenFileName(self, tr("펌웨어 파일 선택"), start, kind)
        return path

    def confirm(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def confirm_force(self, text: str) -> bool:
        """Explicit consent to write a file our bootloader refuses; [취소] is the default."""
        box = QMessageBox(QMessageBox.Warning, tr("강제 장입"), text, parent=self)
        force_btn = box.addButton(tr("강제 장입"), QMessageBox.DestructiveRole)
        cancel_btn = box.addButton(tr("취소"), QMessageBox.RejectRole)
        box.setDefaultButton(cancel_btn)
        box.exec()
        return box.clickedButton() is force_btn

    # ------------------------------------------------------------ file
    def browse(self) -> None:
        path = self.choose_hex_path()
        if path:
            self.auto_hex = False
            self.set_hex(path)

    def set_hex(self, path: str | Path) -> bool:
        """Check the file only; flashing waits for [장입]."""
        self.path_edit.setText(str(path))
        self.hex = None
        try:
            if self.chip is None:
                raise flasher.FlashError(tr("{name}의 칩({chip_name})을 모릅니다", name=self.spec.name, chip_name=self.spec.chip_name))
            if self.spec.hidboot:
                info = flasher.check_bin(path, self.chip)
            elif not self.chip.supported:
                raise flasher.FlashError(f"{self.chip.name}: {tr(self.chip.note)}")
            else:
                info = flasher.check_hex(path, self.chip)
            fid = info.firmware_id
            if fid and fid.chip != self.chip.name:
                raise flasher.FlashError(
                    tr("{chip}용 펌웨어입니다 ({board} v{version}). {name}은 {name2}입니다", chip=fid.chip, board=fid.board, version=fid.version, name=self.spec.name, name2=self.chip.name))
        except flasher.FlashError as e:

            self.size_label.setText(f"✖ {e}")
            self.size_label.setStyleSheet(f"color: {RED};")
            self._refresh()
            return False
        self.hex = info
        pct = info.size * 100 // self.chip.flash_size
        text = tr("{size} / {flash_size}바이트 ({pct}%)", size=info.size, flash_size=self.chip.flash_size, pct=pct)
        warning = self.hex_warning
        if fid:
            text += tr(" · {display_name}용 ({chip}) v{version}", display_name=boards.display_name(fid.board), chip=fid.chip, version=fid.version)
        if warning and self.spec.hidboot:
            # Our bootloader refuses it (hidboot.board_mismatch) unless forced at [장입]
            self.size_label.setText(tr("⚠ {text_} · {warning} · [장입]에서 강제 동의가 필요합니다", text_=text, warning=warning))
            self.size_label.setStyleSheet(f"color: {RED};")
        elif warning:
            self.size_label.setText(f"⚠ {text} · {warning}")
            self.size_label.setStyleSheet(f"color: {ORANGE};")
        else:
            self.size_label.setText(f"✔ {text}")
            self.size_label.setStyleSheet(f"color: {GREEN};")
        self._refresh()
        return True

    @property
    def hex_warning(self) -> str:
        """Why the file may not be right for the picked board ("" when it is)."""
        if self.hex is None:
            return ""
        fid = self.hex.firmware_id
        if fid is None:
            return tr("식별 정보가 없는 펌웨어 (1.2.x 이하이거나 다른 펌웨어)")
        if not boards.same(fid.board, self.spec.name):
            return tr("다른 키보드({display_name})용 펌웨어", display_name=boards.display_name(fid.board))
        return ""

    # ------------------------------------------------------------ chips
    def enter_bootloader(self) -> None:
        self._append(self._prepare())
        self.scan()

    def scan(self) -> None:
        if self.running:
            return              # the uploader owns the device now
        try:
            chips_now = self._hid_scan() if self.spec.hidboot else self._scan_fn()
            self.scan_error = ""
        except flasher.FlashError as e:
            chips_now = []
            if str(e) != self.scan_error:
                self._append(f"✖ {e}")
            self.scan_error = str(e)
        if chips_now != self.chips or self.chip_table.rowCount() != len(chips_now):
            self.chips = chips_now
            self._show_chips()
        self._refresh()

    def _hid_scan(self) -> list[bootloader.ChipInfo]:
        """Our bootloaders as rows of the chip table (HELLO gives the 12-byte UID)."""
        try:
            infos = self._hid_scan_fn()
        except hidboot.TransportError as e:
            raise flasher.FlashError(str(e)) from e
        self.boot_boards = [i.board for i in infos]
        return [bootloader.ChipInfo(n, self.chip.chip_id, 0, tr("자체 {version}.{version2}", version=i.version[0], version2=i.version[1]), i.uid)
                for n, i in enumerate(infos)]

    def is_this_keyboard(self, chip: bootloader.ChipInfo) -> bool:
        """The chip's unique ID is the one the connected keyboard reported (the
        app reports only the first 4 bytes)."""
        return bool(self.keyboard.uid) and chip.uid.startswith(self.keyboard.uid)

    def _show_chips(self) -> None:
        self.chip_table.setRowCount(len(self.chips))
        for row, chip in enumerate(self.chips):
            serial = chip.serial + (tr(" (방금 연결된 키보드)") if self.is_this_keyboard(chip) else "")
            cells = [str(row + 1), chip.part, serial, chip.bootloader or "-"]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                self.chip_table.setItem(row, col, item)
        for chip in self.chips:
            self._append(tr("칩 인식: {part} · ID {serial} · 부트로더 {value}", part=chip.part, serial=chip.serial, value=chip.bootloader or '?'))

    @property
    def target(self) -> bootloader.ChipInfo | None:
        """The one chip [장입] will write, or None when that is not clear."""
        if self._chip_problem() is None:
            return self.chips[0]
        return None

    def _chip_problem(self) -> str | None:
        """Why [장입] cannot write the detected chip, None when it can."""
        if self.scan_error:
            return self.scan_error
        if not self.chips:
            return tr("업데이트 모드인 칩이 없습니다")
        if len(self.chips) > 1:
            return tr("칩이 {len}개 연결되어 있습니다. 장입할 키보드 하나만 남기세요", len=len(self.chips))
        found = self.chips[0]
        if self.chip is None or found.chip_id != self.chip.chip_id:
            return tr("{part}는 고른 보드({name}, {chip_name})의 칩이 아닙니다", part=found.part, name=self.spec.name, chip_name=self.spec.chip_name)
        if not self.window_flash:
            return f"{self.chip.name}: {tr(self.chip.note)}"
        if self.spec.hidboot and self.boot_boards and not boards.same(self.boot_boards[0], self.spec.name):
            return tr("부트로더가 {display_name} 보드라고 알립니다 (고른 보드: {name})", display_name=boards.display_name(self.boot_boards[0]), name=self.spec.name)
        return None

    def _chip_message(self) -> tuple[str, str]:
        problem = self._chip_problem()
        if problem is not None:
            return problem, GREY if not self.chips and not self.scan_error else RED
        if self.is_this_keyboard(self.chips[0]):
            return tr("장입할 준비가 되었습니다 (방금 연결되어 있던 키보드)"), GREEN
        return tr("장입할 준비가 되었습니다"), GREEN

    # ------------------------------------------------------------ state
    @property
    def running(self) -> bool:
        return self.hid_busy or (self.process is not None and self.process.state() != QProcess.NotRunning)

    def _refresh(self) -> None:
        text, color = self._chip_message()
        self.chip_status.setText(text)
        self.chip_status.setStyleSheet(f"color: {color};")
        busy = self.running
        self.start_btn.setEnabled(self.hex_size > 0 and self.target is not None and not busy)
        self.browse_btn.setEnabled(not busy)
        self.boot_btn.setEnabled(not busy and self.window_flash)
        self.scan_btn.setEnabled(not busy)
        # Changing the board mid-flash would swap the file and the target
        self.board_combo.setEnabled(not busy)
        self.close_btn.setText(tr("취소") if busy else tr("닫기"))
        self.install_btn.setVisible(wchisp.supports_first_install(self.spec))
        self.install_btn.setEnabled(not busy)

    # ------------------------------------------------------------ upload
    def _default_command(self, hex_path: Path) -> list[str]:
        return flasher.build_command(flasher.find_uploader(), hex_path,
                                     self.chip.name, self.spec.boot_config)

    def start(self) -> bool:
        if self.hex_size == 0 or self.target is None or self.running:
            return False
        reasons = []
        if not self.identified:
            reasons.append(tr("키보드를 식별하지 못했습니다. 고른 보드: {name} ({description})", name=self.spec.name, description=self.spec.description_text))
        elif self.other_board:
            reasons.append(tr("연결되어 있던 키보드는 {display_name}인데 {name}를 골랐습니다", display_name=boards.display_name(self.keyboard.name), name=self.spec.name))
        # Our bootloader path refuses a file for another board (or without an ID)
        # unless forced: a separate, explicit consent below instead of a reason here
        force_needed = bool(self.spec.hidboot and self.hex_warning)
        if self.hex_warning and not force_needed:
            reasons.append(tr("{hex_warning}입니다", hex_warning=self.hex_warning))
        if reasons and not self.confirm(
                tr("펌웨어 확인"),
                "\n".join(reasons) + tr("\n키보드에 맞지 않으면 키가 동작하지 않을 수 있습니다.\n그래도 장입할까요? (실패해도 {enter_boot} 다시 장입할 수 있습니다)", enter_boot=self.spec.enter_boot("면"))):
            return False
        if force_needed and not self.confirm_force(
                tr("{hex_warning}입니다. {name} 부트로더는 이 파일을 받지 않습니다.\n시험 펌웨어처럼 일부러 쓰는 경우에만 강제로 장입하세요. "
                   "맞지 않으면 키가 동작하지 않을 수 있습니다\n(그래도 {enter_boot} 다시 장입할 수 있습니다).", hex_warning=self.hex_warning, name=self.spec.name, enter_boot=self.spec.enter_boot("면"))):
            return False
        if self.spec.hidboot:
            return self._start_hidboot(force=force_needed)
        try:
            command = self._command_fn(Path(self.path_edit.text()))
        except flasher.FlashError as e:
            self._append(f"✖ {e}")
            self.stage_label.setText(tr("업로드 프로그램을 찾을 수 없습니다"))
            return False
        chip = self.target
        self.scan_timer.stop()
        self.progress = flasher.FlashProgress()
        self.succeeded = False
        self.bar.setValue(0)
        self.stage_label.setStyleSheet("font-weight: bold;")
        self._append(tr("장입 시작: {part} · ID {serial} ← {name}", part=chip.part, serial=chip.serial, name=Path(self.path_edit.text()).name))
        self.stage_label.setText(tr(flasher.STAGE_TEXT_KO[flasher.STAGE_WAITING]))

        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._on_output)
        self.process.finished.connect(self._on_finished)
        self.process.errorOccurred.connect(self._on_error)
        self.process.start(command[0], command[1:])
        self._refresh()
        return True

    def _start_hidboot(self, force: bool = False) -> bool:
        """Erase, write, check and RUN through our bootloader; blocks (a few seconds).
        ``force``: the user agreed to write a file the bootloader would refuse."""
        chip = self.target
        path = Path(self.path_edit.text())
        self.scan_timer.stop()
        self.succeeded = False
        self.hid_busy = True
        self.bar.setValue(0)
        self.stage_label.setStyleSheet("font-weight: bold;")
        self._append(tr("장입 시작: {part} · ID {serial} ← {name}", part=chip.part, serial=chip.serial, name=path.name))
        self.stage_label.setText(tr(flasher.STAGE_TEXT_KO[flasher.STAGE_WRITING]))
        self._refresh()

        def progress(done: int, total: int) -> None:
            self.bar.setValue(done * 100 // total)
            QCoreApplication.processEvents()

        try:
            image = path.read_bytes()
            self._hid_flash_fn(image, progress, force=force)
        except (hidboot.BootError, hidboot.TransportError, OSError) as e:
            self._append(f"✖ {e}")
            self.stage_label.setText(tr("✖ 실패: {e}. {power_off} {enter_boot} 다시 시도하세요 (앱이 지워졌어도 업데이트 모드로 들어갑니다)", e=e, power_off=self.spec.power_off, enter_boot=self.spec.enter_boot("고")))
            self.stage_label.setStyleSheet(f"font-weight: bold; color: {RED};")
        else:
            self.succeeded = True
            self.bar.setValue(100)
            self._append(tr("검증 완료 ({len}바이트), 새 펌웨어를 시작합니다", len=len(image)))
            self.stage_label.setText(tr("✔ 장입 완료 ({len}바이트). 키보드가 새 펌웨어로 다시 시작합니다", len=len(image)))
            self.stage_label.setStyleSheet(f"font-weight: bold; color: {GREEN};")
        finally:
            self.hid_busy = False
        self.scan()
        self.scan_timer.start()
        self._refresh()
        return self.succeeded

    def _append(self, line: str) -> None:
        self.log.appendPlainText(line)

    def _on_output(self) -> None:
        data = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        before = len(self.progress.lines)
        self.progress.feed(data)
        for line in self.progress.lines[before:]:
            self._append(line)
        self._show_progress()

    def _show_progress(self) -> None:
        prog = self.progress
        text = tr(flasher.STAGE_TEXT_KO[prog.stage])
        if prog.chip:
            text += f" · {prog.chip}"
        if prog.bootloader:
            text += tr(" (부트로더 {bootloader})", bootloader=prog.bootloader)
        self.stage_label.setText(text)
        self.bar.setValue(prog.percent)

    def _on_finished(self, code: int, _status=None) -> None:
        self.progress.finish()
        self._show_progress()
        self.succeeded = code == 0 and self.progress.succeeded
        if self.succeeded:
            self.stage_label.setText(tr("✔ 장입 완료 ({written}바이트). 키보드가 새 펌웨어로 다시 시작합니다", written=self.progress.written))
            self.stage_label.setStyleSheet(f"font-weight: bold; color: {GREEN};")
        else:
            if self.progress.stage == flasher.STAGE_WAITING:
                reason = (tr("{WAIT_SECONDS}초 안에 칩을 찾지 못했습니다. {boot_hint} 다시 {power_on}, 칩이 목록에 나타나면 [장입]을 "
                             "다시 누르세요", WAIT_SECONDS=flasher.WAIT_SECONDS, boot_hint=self.boot_hint, power_on=self.spec.power_on("고")))
            else:
                reason = (tr("장입이 끝나지 않았습니다. {power_off} {enter_boot} 다시 시도하세요 (업데이트 모드는 그대로 들어갈 수 있습니다)", power_off=self.spec.power_off, enter_boot=self.spec.enter_boot("고")))
            self.stage_label.setText(tr("✖ 실패 (종료 코드 {code}). {reason}", code=code, reason=reason))
            self.stage_label.setStyleSheet(f"font-weight: bold; color: {RED};")
        self.scan()
        self.scan_timer.start()
        self._refresh()

    def _on_error(self, error) -> None:
        if error == QProcess.FailedToStart:
            self.stage_label.setText(tr("✖ 업로드 프로그램을 실행할 수 없습니다"))
            self.stage_label.setStyleSheet(f"font-weight: bold; color: {RED};")
            self.scan_timer.start()
            self._refresh()

    # ------------------------------------------------------------ first install
    def make_install_dialog(self):
        from .install_dialog import FirstInstallDialog
        return FirstInstallDialog(self.spec, self)

    def first_install(self) -> bool:
        """[처음 설치…]: the board picked here, in its own window. The chip list
        is not scanned meanwhile (the app step opens our bootloader itself)."""
        if self.running or not wchisp.supports_first_install(self.spec):
            return False
        self.scan_timer.stop()
        dialog = self.make_install_dialog()
        try:
            dialog.exec()
        finally:
            self.scan()
            self.scan_timer.start()
        if dialog.succeeded:
            self._append(tr("처음 설치 완료: {message}", message=dialog.message))
        return dialog.succeeded

    # ------------------------------------------------------------ closing
    def cancel_or_close(self) -> None:
        if self.hid_busy:
            return              # a few seconds; [취소] waits for it
        if self.running:
            self.process.kill()
            self.process.waitForFinished(2000)
            self._append(tr("사용자가 취소했습니다"))
            return
        self.scan_timer.stop()
        self.accept() if self.succeeded else self.reject()

    def closeEvent(self, event) -> None:
        if self.running:
            event.ignore()        # use [취소] so the uploader is stopped first
            return
        self.scan_timer.stop()
        super().closeEvent(event)

    def reject(self) -> None:
        # hidboot flashing runs in this thread with processEvents: nothing may
        # close the window under it (the uploader process has [취소] instead)
        if self.running:
            return
        super().reject()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and self.running:
            return
        super().keyPressEvent(event)
