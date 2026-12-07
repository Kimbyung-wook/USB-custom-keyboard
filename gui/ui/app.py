"""PySide6 main window for the 6-key + knob macro keyboard configurator."""
from __future__ import annotations

import argparse
import html
import sys
import time
from typing import Callable

from PySide6.QtCore import QLocale, QSettings, Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..core import backup, boards, macro
from ..core.edit_state import EditState
from ..core import protocol as p
from ..core.device import DeviceClient, DeviceError, DeviceStatusError, NotConnectedError
from ..core.transport import HidTransport, MockDevice, Transport, TransportError
from ..core.version import VERSION, version_text
from .flash_dialog import FirmwareDialog
from .jl_flash_dialog import JlFlashDialog
from .widgets import DeviceView, LockPatternEditor, MacroEditor, WrapLabel
from ..core import i18n
from ..core.i18n import N_, tr

APP_TITLE = N_("매크로 키보드 설정")
DEFAULT_CAPACITY = 128  # firmware v1.0 stores the blob in the 128-byte DataFlash
POLL_INTERVAL_MS = 2000
BATTERY_INTERVAL_MS = 10000   # the firmware measures every 10 s
BATTERY_COLORS = {"critical": "#c62828", "low": "#e65100"}
TEST_COUNTDOWN_S = 3
RESET_OPTIONS = (N_("JSON으로 저장한 뒤 초기화"), N_("저장하지 않고 초기화"), N_("취소"))
RESET_LAST_TEXT = N_("정말로 공장 초기화할까요? 지운 설정은 되돌릴 수 없습니다.")
RESET_TIP = (N_("장치의 모든 설정(키·노브 문자열, 패턴 암호, 자동 잠금)과 블루투스 페어링을 지우고 "
             "공장 상태로 되돌립니다. 잠겨 있어도 됩니다 (기존 내용은 읽지 않고 지움)"))
# A Bluetooth board whose firmware has no CLEAR_BONDS (HELLO BLE bit off)
PAIRING_UNSUPPORTED_TEXT = (N_("이 펌웨어는 블루투스 페어링 지우기를 지원하지 않아 페어링은 남습니다 "
                            "(펌웨어를 업데이트하면 함께 지웁니다)."))
# After CLEAR_BONDS the keyboard resets; USB comes back in about a second
RESET_RECONNECT_TRIES = 20
RESET_RECONNECT_S = 0.25

# Fits in 128 bytes (125 with header and slot lengths)
SAMPLE_SLOTS = [
    "Hello{ENTER}", "{CTRL+C}", "{CTRL+V}",
    "{WIN+R}{DELAY:300}calc{ENTER}", "{ALT+TAB}", "{CTRL+SHIFT+ESC}",
    "{UP}", "{DOWN}", "{ENTER}",
]


def _state_attr(name: str) -> property:
    """A MainWindow attribute kept in its EditState (tests and tools use window.slots etc.)."""
    return property(lambda self: getattr(self.state, name),
                    lambda self, value: setattr(self.state, name, value))


class MainWindow(QMainWindow):
    # The edit state (gui/core/edit_state.py), reachable under the old names
    board = _state_attr("board")          # layout of the connected (or last) keyboard
    slots = _state_attr("slots")
    baseline = _state_attr("baseline")    # what the device holds
    nicknames = _state_attr("nicknames")
    nickname_baseline = _state_attr("nickname_baseline")
    lock = _state_attr("lock")
    lock_baseline = _state_attr("lock_baseline")
    autolock = _state_attr("autolock")    # auto-lock minutes, 0 = never
    autolock_baseline = _state_attr("autolock_baseline")

    def __init__(self, connect_fn: Callable[[], Transport], *, auto_reconnect: bool = True,
                 mock_label: str = "", settings: QSettings | None = None):
        super().__init__()
        # GUI settings (the portrait view per board); tests pass an .ini of their own
        self.settings = settings if settings is not None else QSettings(SETTINGS_ORG, SETTINGS_APP)
        self._mock_label = mock_label
        self.setWindowTitle(f"{tr(APP_TITLE)} v{VERSION}")
        self.resize(900, 780)

        self._connect_fn = connect_fn
        self.client: DeviceClient | None = None
        # Slots, nicknames, pattern, auto-lock and their baselines (no Qt)
        self.state = EditState(p.DEFAULT_BOARD)
        self.board_identified = False    # that keyboard sent its board info (HELLO)
        self.current = 0
        self._countdown = 0
        self._flashing = False
        self._mock = bool(mock_label)
        self.flash_command_fn = None   # uploader command override (tests)

        self._build_ui()
        self._refresh_all()

        self._poll = QTimer(self)
        self._poll.setInterval(POLL_INTERVAL_MS)
        self._poll.timeout.connect(self._poll_device)
        if auto_reconnect:
            self._poll.start()

        # Battery boards (HELLO battery bit): BATTERY every 10 s, also while locked
        self.battery: p.Battery | None = None
        self._battery_timer = QTimer(self)
        self._battery_timer.setInterval(BATTERY_INTERVAL_MS)
        self._battery_timer.timeout.connect(self._battery_tick)

        self._test_timer = QTimer(self)
        self._test_timer.setInterval(1000)
        self._test_timer.timeout.connect(self._test_tick)

    # ------------------------------------------------------------ layout
    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)

        # Connection bar
        conn = QHBoxLayout()
        self.conn_label = WrapLabel()
        self.conn_label.setTextFormat(Qt.RichText)
        self.connect_btn = QPushButton()
        self.connect_btn.clicked.connect(self.toggle_connection)
        self.refresh_btn = QPushButton()
        self.refresh_btn.clicked.connect(self.refresh_status)
        self.flash_btn = QPushButton()
        self.flash_btn.clicked.connect(self.update_firmware)
        # Board list: picks the picture while no keyboard is connected; a
        # connected keyboard sets it by itself (HELLO board info)
        self.board_combo = QComboBox()
        # Short names keep the status text beside it wide; the description is the item tooltip
        for spec in boards.ALL_BOARDS:   # boards still being prepared last
            self._add_board_item(spec.name, "", label=spec.name)
        self.board_combo.activated.connect(self._on_board_picked)
        conn.addWidget(self.conn_label, 1)
        conn.addWidget(self.board_combo)
        conn.addWidget(self.connect_btn)
        conn.addWidget(self.refresh_btn)
        conn.addWidget(self.flash_btn)
        # Language (user 2026-12-07): beside [펌웨어 업데이트]; each language in its
        # own name and a globe with "Language", so anyone finds it
        self.language_label = QLabel("🌐")
        self.language_label.setToolTip("Language")
        self.language_combo = QComboBox()
        self.language_combo.setToolTip("Language")
        for code, name in i18n.languages().items():
            self.language_combo.addItem(name, code)
        self.language_combo.activated.connect(self._on_language_picked)
        conn.addWidget(self.language_label)
        conn.addWidget(self.language_combo)
        root.addLayout(conn)

        # Device picture
        self.dev_box = dev_box = QGroupBox()
        dev_lay = QVBoxLayout(dev_box)
        self.device_view = DeviceView()
        self.device_view.slotSelected.connect(self.select_slot)
        # Boards also used turned 90 degrees (spec.rotatable): the same slots, drawn turned
        self.portrait_btn = QPushButton()
        self.portrait_btn.setCheckable(True)
        self.portrait_btn.toggled.connect(self.set_portrait)
        self.portrait_btn.setVisible(False)
        view_row = QHBoxLayout()
        view_row.addStretch(1)
        view_row.addWidget(self.portrait_btn)
        dev_lay.addLayout(view_row)
        dev_lay.addWidget(self.device_view)
        # Keep the key picture at full height; the macro editor takes the spare space
        dev_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        root.addWidget(dev_box)

        # Lock pattern
        self.lock_editor = LockPatternEditor()
        self.lock_editor.patternChanged.connect(self.set_lock)
        self.lock_editor.autolockChanged.connect(self.set_autolock)
        root.addWidget(self.lock_editor)

        # Editor
        self.editor = MacroEditor()
        self.editor.textEdited.connect(self._on_text_edited)
        self.editor.nicknameEdited.connect(self._on_nickname_edited)
        root.addWidget(self.editor, 1)

        # Capacity meter
        cap = QHBoxLayout()
        self.capacity_title = QLabel()
        cap.addWidget(self.capacity_title)
        self.capacity_bar = QProgressBar()
        self.capacity_bar.setTextVisible(True)
        cap.addWidget(self.capacity_bar, 1)
        root.addLayout(cap)

        # Actions
        actions = QHBoxLayout()
        self.read_btn = QPushButton()
        self.read_btn.clicked.connect(self.read_from_device)
        self.save_btn = QPushButton()
        self.save_btn.clicked.connect(self.save_to_device)
        self.test_btn = QPushButton()
        self.test_btn.clicked.connect(self.start_test)
        self.reset_btn = QPushButton()
        self.reset_btn.clicked.connect(self.factory_reset)
        self.export_btn = QPushButton()
        self.export_btn.clicked.connect(self.export_json)
        self.import_btn = QPushButton()
        self.import_btn.clicked.connect(self.import_json)
        for b in (self.read_btn, self.save_btn, self.test_btn, self.reset_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        actions.addWidget(self.export_btn)
        actions.addWidget(self.import_btn)
        root.addLayout(actions)

        self.setCentralWidget(central)
        # Version and build date stay at the right end of the status bar
        self.version_label = QLabel(version_text())
        self.version_label.setStyleSheet("color: palette(mid);")
        self.statusBar().addPermanentWidget(self.version_label)
        self.editor.set_slot(0, self.slots[0])

        self.retranslate()
        self._stop_i18n = i18n.on_change(self._language_changed)

    def retranslate(self) -> None:
        """Put every fixed text in again in the current language (also called
        when the language changes); the changing texts come from the refreshes."""
        i = self.language_combo.findData(i18n.language())   # packs are read once, at start
        if i >= 0:
            self.language_combo.setCurrentIndex(i)
        self.refresh_btn.setText(tr("새로고침"))
        self.refresh_btn.setToolTip(tr("장치 상태를 다시 확인합니다"))
        self.flash_btn.setText(tr("펌웨어 업데이트"))
        self.flash_btn.setToolTip(tr("새 펌웨어(.hex)를 키보드에 올립니다"))
        for i in range(self.board_combo.count()):
            spec = boards.find(self.board_combo.itemData(i))
            if spec is None:
                continue
            self.board_combo.setItemText(i, tr("{name} (보류)", name=spec.name) if spec.on_hold else spec.name)
            self.board_combo.setItemData(i, spec.description_text + (f"\n{spec.led_help}" if spec.leds else ""),
                                         Qt.ToolTipRole)
        self.board_combo.setToolTip(tr(BOARD_COMBO_HINT))
        self.dev_box.setTitle(tr("키 / 노브 선택"))
        self.portrait_btn.setToolTip(tr("보드를 반시계 방향으로 90도 돌려 쓸 때의 그림으로 바꿉니다. "
                                        "키·노브 번호와 설정은 그대로입니다"))
        self.capacity_title.setText(tr("저장 용량:"))
        self.read_btn.setText(tr("장치에서 읽기"))
        self.save_btn.setText(tr("장치에 저장"))
        self.test_btn.setText(tr("테스트 입력"))
        self.reset_btn.setText(tr("공장 초기화"))
        self.reset_btn.setToolTip(tr(RESET_TIP))
        self.export_btn.setText(tr("JSON 내보내기"))
        self.import_btn.setText(tr("JSON 불러오기"))
        self.version_label.setText(version_text())
        self.lock_editor.retranslate()
        self.editor.retranslate()
        self.device_view.retranslate()

    def set_language(self, lang: str) -> None:
        """Language combo box: switch now and remember it for the next start."""
        self.settings.setValue(i18n.SETTINGS_KEY, lang)
        self.settings.sync()
        i18n.set_language(lang)

    def _on_language_picked(self, index: int) -> None:
        self.set_language(self.language_combo.itemData(index))

    def _language_changed(self, _lang: str) -> None:
        self.retranslate()
        if hasattr(self, "_poll"):          # after __init__: the changing texts too
            self._apply_view()
            self._refresh_all()
            self._update_title()

    # ------------------------------------------------------------ dialogs (overridable in tests)
    def ask(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def choose(self, title: str, text: str, options: list[str]) -> int | None:
        """A question with its own buttons; the index picked, None when closed.
        The last option is the cancel button."""
        box = QMessageBox(QMessageBox.Warning, title, text, parent=self)
        buttons = [box.addButton(o, QMessageBox.RejectRole if i == len(options) - 1 else QMessageBox.AcceptRole)
                   for i, o in enumerate(options)]
        box.setDefaultButton(buttons[-1])
        box.exec()
        picked = box.clickedButton()
        return buttons.index(picked) if picked in buttons else None

    def inform(self, title: str, text: str) -> None:
        QMessageBox.information(self, title, text)

    def error(self, title: str, text: str) -> None:
        QMessageBox.warning(self, title, text)

    def choose_save_path(self) -> str:
        path, _ = QFileDialog.getSaveFileName(self, tr("JSON 내보내기"), "macro-keyboard.json",
                                              tr("JSON 파일 (*.json)"))
        return path

    def choose_open_path(self) -> str:
        path, _ = QFileDialog.getOpenFileName(self, tr("JSON 불러오기"), "", tr("JSON 파일 (*.json)"))
        return path

    # ------------------------------------------------------------ state helpers
    @property
    def connected(self) -> bool:
        return self.client is not None and self.client.info is not None

    @property
    def device_locked(self) -> bool:
        return self.connected and self.client.info.locked

    @property
    def capacity(self) -> int:
        return self.client.info.capacity if self.connected else DEFAULT_CAPACITY

    @property
    def nicknames_shown(self) -> bool:
        """Nicknames are read and shown only from an open keyboard whose
        firmware keeps them (like the strings: not while locked)."""
        return self.connected and self.client.info.supports_nicknames and not self.device_locked

    def is_modified(self, slot: int) -> bool:
        return self.state.is_modified(slot)

    def lock_modified(self) -> bool:
        return self.state.lock_modified()

    def has_unsaved(self) -> bool:
        return self.state.has_unsaved()

    def blob_size(self) -> int:
        return self.state.blob_size()

    def invalid_slots(self) -> list[int]:
        return self.state.invalid_slots()

    def _refresh_all(self) -> None:
        for i in range(len(self.slots)):
            self._refresh_slot(i)
        self.lock_editor.set_pattern(self.lock)
        self.lock_editor.set_autolock(self.autolock)
        self.lock_editor.set_modified(self.lock_modified())
        self._refresh_capacity()
        self._refresh_connection()

    def _refresh_slot(self, slot: int) -> None:
        self.device_view.update_slot(slot, self.slots[slot], self.is_modified(slot),
                                     not macro.parse(self.slots[slot]).ok,
                                     self.nicknames[slot] if self.nicknames_shown else "")

    def _refresh_capacity(self) -> None:
        used, cap = self.blob_size(), self.capacity
        # Every stored character costs one byte (macro text like {ENTER} counts as typed);
        # the rest of the blob is the fixed header and slot lengths.
        fixed = p.blob_size([""] * len(self.slots))
        chars = p.blob_size(self.slots) - fixed
        self.capacity_bar.setMaximum(cap)
        self.capacity_bar.setValue(min(used, cap))
        suffix = "" if self.connected else tr(" (장치 미연결, 기본값 기준)")
        if used > cap:
            self.capacity_bar.setFormat(
                tr("{chars}자 입력 · {value}자 초과! ({used} / {cap} 바이트){suffix}", chars=chars, value=used - cap, used=used, cap=cap, suffix=suffix))
            self.capacity_bar.setStyleSheet("QProgressBar::chunk { background: #c62828; }")
        else:
            self.capacity_bar.setFormat(
                tr("{chars}자 입력 · {value}자 더 입력 가능 ({used} / {cap} 바이트){suffix}", chars=chars, value=cap - used, used=used, cap=cap, suffix=suffix))
            self.capacity_bar.setStyleSheet("")
        self.capacity_bar.setToolTip(
            tr("{len}개 슬롯 전체의 글자 수입니다. {{ENTER}} 같은 매크로 표기도 쓴 글자 수만큼 차지합니다.\n헤더와 슬롯 길이 정보로 "
               "{fixed}바이트가 고정으로 쓰입니다.", len=len(self.slots), fixed=fixed)
            + (tr("\n패턴 암호가 {value}바이트를 씁니다.", value=used - chars - fixed)
               if self.lock else ""))
        self._refresh_buttons()

    def _refresh_connection(self) -> None:
        # Three short lines instead of one long one: state - what to do,
        # board / capacity, firmware
        if self.connected:
            info = self.client.info
            if info.blocked:
                state, color = tr("🔒 잠김 - 5번 틀려서 입력을 막았습니다. 키보드를 다시 꽂으세요"), "#c62828"
            elif info.locked:
                state, color = (tr("🔒 잠김 - 키보드에서 {hold_name}를 2초 누른 뒤 패턴 암호를 입력하세요", hold_name=info.board.hold_name), "#e65100")
            elif info.lock_flags & p.LOCK_FLAG_SET:
                state, color = tr("● 연결됨 - 잠금 풀림"), "#2e7d32"
            else:
                state, color = tr("● 연결됨 - 잠금 안 씀"), "#2e7d32"
            board = f"{boards.display_name(info.board.name)} ({info.board.summary})"
            if info.board_info is None:
                board += tr(" · 보드 정보 없음")
            lines = [state, tr("{board} / 용량 {capacity}바이트", board=board, capacity=info.capacity), info.fw_text]
            tip = self.client.transport.description if self.client.transport else ""
            if self.battery:
                tip = "\n".join(t for t in (self.battery.detail, tip) if t)
            spec = boards.find(info.board.name)
            if spec and spec.leds:
                tip = "\n".join(t for t in (tip, spec.led_help) if t)
            self.conn_label.setToolTip(tip)
            self.connect_btn.setText(tr("연결 끊기"))
        else:
            lines, color = [tr("○ 연결 안 됨")], "#757575"
            self.conn_label.setToolTip("")
            self.connect_btn.setText(tr("연결"))
        head, *rest = (html.escape(line) for line in lines)
        if self.connected and self.battery:
            text = html.escape(self.battery.text)
            level = BATTERY_COLORS.get(self.battery.level)
            rest.append(f'<b style="color: {level};">{text}</b>' if level else text)
        self.conn_label.setText("<br>".join([f'<b style="color: {color};">{head}</b>'] + rest))
        self._refresh_buttons()

    def _on_board_picked(self, index: int) -> None:
        if self.connected:
            return
        spec = boards.find(self.board_combo.itemData(index))
        if spec:
            self.set_board(spec.layout)

    def _add_board_item(self, name: str, description: str, label: str = "") -> None:
        self.board_combo.addItem(label or name, name)
        self.board_combo.setItemData(self.board_combo.count() - 1, description, Qt.ToolTipRole)

    def _sync_board_combo(self) -> None:
        """Show the current board in the list (a board we do not list is added)."""
        # A keyboard reporting an earlier board name (boards.py aliases) is that board
        i = self.board_combo.findData(boards.current_name(self.board.name))
        if i < 0:
            self._add_board_item(self.board.name, self.board.summary)
            i = self.board_combo.count() - 1
        self.board_combo.setCurrentIndex(i)
        self.board_combo.setToolTip(f"{self.board_combo.itemData(i, Qt.ToolTipRole) or ''}\n{tr(BOARD_COMBO_HINT)}")
        self.board_combo.setEnabled(not self.connected)

    def _refresh_buttons(self) -> None:
        on = self.connected
        self._sync_board_combo()
        unlocked = on and not self.device_locked
        self.read_btn.setEnabled(unlocked)
        self.save_btn.setEnabled(on and self.blob_size() <= self.capacity
                                 and p.lock_error(self.lock, self.board) is None)
        self.test_btn.setEnabled(unlocked and self._countdown == 0)
        self.reset_btn.setEnabled(on and self._countdown == 0)   # also while locked
        self.refresh_btn.setEnabled(True)
        # Nothing to show or edit without a keyboard (see clear_config)
        for w in (self.device_view, self.editor, self.export_btn, self.import_btn):
            w.setEnabled(on)
        self._show_nickname()
        supported = not on or self.client.info.supports_lock
        # A board whose firmware has no lock would refuse a pattern (storage.c)
        board_lock = bool(self.board.features & p.BOARD_FEATURE_LOCK)
        # Hidden on boards that cannot lock, unless a stored pattern must be cleared
        self.lock_editor.setVisible(board_lock or bool(self.lock))
        self.lock_editor.setEnabled(on and ((supported and board_lock) or bool(self.lock)))  # still lets a pattern be cleared
        self.lock_editor.setToolTip(
            "" if supported and board_lock else
            tr("이 보드(펌웨어)는 잠금을 쓸 수 없습니다") if supported else
            tr("이 펌웨어는 잠금을 지원하지 않습니다 (펌웨어 v1.1 이상 필요)"))
        self.lock_editor.set_autolock_supported(not on or self.client.info.supports_autolock,
                                                self.client.info.autolock_problem if on else "")

    def _update_title(self) -> None:
        # The keyboard being edited (connected, or picked in the board list)
        parts = [f"{tr(APP_TITLE)} v{VERSION}", f"{boards.current_name(self.board.name)} ({self.board.summary})"]
        if self._mock_label:
            parts.append(tr(self._mock_label))
        self.setWindowTitle(("* " if self.has_unsaved() else "") + " — ".join(parts))

    # ------------------------------------------------------------ slot editing
    def select_slot(self, slot: int) -> None:
        self.current = slot
        self.device_view.select(slot)
        self.editor.set_slot(slot, self.slots[slot])
        self._show_nickname()

    def _on_text_edited(self, text: str) -> None:
        self.set_slot_text(self.current, text, update_editor=False)

    def set_slot_text(self, slot: int, text: str, update_editor: bool = True) -> None:
        self.state.set_slot(slot, text)
        if update_editor and slot == self.current:
            self.editor.set_slot(slot, self.slots[slot])
        self._refresh_slot(slot)
        self._refresh_capacity()
        self._update_title()

    def _on_nickname_edited(self, text: str) -> None:
        self.set_nickname(self.current, text, update_editor=False)

    def _is_key(self, slot: int) -> bool:
        return self.state.is_key(slot)

    def _show_nickname(self) -> None:
        """The nickname field for the current slot: keys only, the key name
        grey while it is empty (the default nickname)."""
        slot = self.current
        key = self._is_key(slot)
        self.editor.set_nickname(self.nicknames[slot], self.board.key_name(slot) if key else "")
        self.editor.set_nickname_visible(self.nicknames_shown and key)

    def stored_nicknames(self) -> list[str]:
        """What goes to the keyboard and the JSON file (EditState.stored_nicknames)."""
        return self.state.stored_nicknames()

    def set_nickname(self, slot: int, text: str, update_editor: bool = True) -> None:
        """The nickname of one key, cut to the byte limit (knobs have none)."""
        if not self.state.set_nickname(slot, text):
            return
        if update_editor and slot == self.current:
            self._show_nickname()
        self._refresh_slot(slot)
        self._update_title()

    def set_lock(self, steps: list[int]) -> None:
        self.state.set_lock(steps)
        if not self.lock:
            self.lock_editor.set_autolock(0)
        self.lock_editor.set_pattern(self.lock)
        self.lock_editor.set_modified(self.lock_modified())
        self._refresh_capacity()
        self._update_title()

    def set_autolock(self, minutes: int) -> None:
        self.state.set_autolock(minutes)
        self.lock_editor.set_autolock(minutes)
        self.lock_editor.set_modified(self.lock_modified())
        self._refresh_capacity()
        self._update_title()

    # ------------------------------------------------------------ portrait view
    def _view_key(self, board: p.Board) -> str:
        return f"view/{boards.current_name(board.name)}/portrait"

    def _apply_view(self) -> None:
        """Draw self.board in the view remembered for it (portrait only on rotatable boards)."""
        spec = boards.find(self.board.name)
        rotatable = bool(spec and spec.rotatable)
        portrait = rotatable and str(self.settings.value(self._view_key(self.board), "false")).lower() == "true"
        self.portrait_btn.blockSignals(True)
        self.portrait_btn.setChecked(portrait)
        self.portrait_btn.blockSignals(False)
        self.portrait_btn.setVisible(rotatable)
        self.portrait_btn.setText(tr("가로 보기") if portrait else tr("세로 보기"))
        self.device_view.set_board(self.board, portrait=portrait)
        self.device_view.select(self.current if self.current < len(self.device_view.buttons) else 0)

    def set_portrait(self, on: bool) -> None:
        """[세로 보기]: redraw turned (or back) and remember it for this board."""
        self.settings.setValue(self._view_key(self.board), "true" if on else "false")
        self.settings.sync()
        self._apply_view()
        self._refresh_all()     # the new buttons get their text, the current slot stays selected

    def set_board(self, board: p.Board) -> None:
        """Rebuild the key/knob picture and the pattern buttons for another
        keyboard; the slots on screen are emptied (they belong to the old one)."""
        if board == self.board:
            return
        self.state.clear(board)
        self._apply_view()
        self.lock_editor.set_board(board)
        self.editor.board = board
        self.current = 0
        self.editor.set_slot(0, "")
        self._show_nickname()
        self._refresh_all()
        self._update_title()

    def _load_slots(self, slots: list[str], lock: list[int] | None = None, *,
                    from_device: bool, autolock: int | None = None,
                    nicknames: list[str] | None = None) -> None:
        """Load slot texts; lock/autolock None keep the current ones (JSON has none).
        nicknames None: keep the ones on screen (a file without nicknames)."""
        self.state.load(slots, lock, from_device=from_device, autolock=autolock,
                        nicknames=nicknames)
        self.editor.set_slot(self.current, self.slots[self.current])
        self._show_nickname()
        self._refresh_all()
        self._update_title()

    # ------------------------------------------------------------ connection
    def toggle_connection(self) -> None:
        if self.connected:
            self.disconnect_device()
        else:
            self.connect_device()

    def connect_device(self, quiet: bool = False) -> bool:
        try:
            transport = self._connect_fn()
        except TransportError as e:
            if not quiet:
                self.error(tr("연결 실패"), str(e))
            return False
        client = DeviceClient(transport)
        try:
            client.hello()
        except DeviceError as e:
            client.close()
            if not quiet:
                self.error(tr("연결 실패"), str(e))
            return False
        if client.info.board != self.board and self.has_unsaved() and not self.ask(
                tr("다른 키보드"), tr("배치가 다른 키보드({summary})가 연결되었습니다.\n화면의 저장하지 않은 편집 내용을 지우고 이 키보드로 바꿀까요?", summary=client.info.board.summary)):
            client.close()
            return False
        self.client = client
        self.read_battery(refresh=False)
        if client.info.supports_battery:
            self._battery_timer.start()
        self.board_identified = client.info.board_info is not None
        self.set_board(client.info.board)
        self._refresh_all()
        self.statusBar().showMessage(tr("장치에 연결했습니다"), 3000)
        if client.info.locked:
            self.statusBar().showMessage(
                tr("장치가 잠겨 있습니다. 키보드에서 {hold_name}를 2초 누른 뒤 패턴 암호를 입력하면 설정을 읽어옵니다", hold_name=client.info.board.hold_name), 8000)
        elif not self.has_unsaved():
            self.read_from_device(confirm=False)
        else:
            self.statusBar().showMessage(tr("편집 중인 내용이 있어 자동으로 읽지 않았습니다"), 5000)
        return True

    def disconnect_device(self) -> None:
        if self.client:
            self.client.close()
        self.client = None
        self.battery = None
        self._battery_timer.stop()
        self.clear_config()

    def clear_config(self) -> None:
        """Forget the slot texts and the lock pattern on screen.

        They are only shown while a keyboard is connected and open: they are
        cleared when it is disconnected or locks again, and read from the
        device again afterwards.
        """
        self.state.clear()
        self.editor.set_slot(self.current, "")
        self._show_nickname()
        self._refresh_all()
        self._update_title()

    def refresh_status(self) -> None:
        if not self.connected:
            self.connect_device()
            return
        try:
            self.check_lock()
            self.read_battery()
            self.statusBar().showMessage(tr("장치 상태를 확인했습니다"), 3000)
        except DeviceError as e:
            self._handle_device_error(tr("새로고침 실패"), e)
        self._refresh_all()

    def check_lock(self) -> None:
        """HELLO again; when the keyboard was just unlocked, read its config."""
        was_locked = self.device_locked
        self.client.hello()
        self._refresh_connection()
        if not was_locked and self.device_locked:
            self.clear_config()
            self.statusBar().showMessage(tr("키보드가 다시 잠겨서 화면의 설정을 지웠습니다"), 5000)
        elif was_locked and not self.device_locked:
            self.statusBar().showMessage(tr("잠금이 풀렸습니다"), 3000)
            if not self.has_unsaved():
                self.read_from_device(confirm=False)

    def read_battery(self, refresh: bool = True) -> None:
        """BATTERY into self.battery (None: no battery or no answer)."""
        try:
            self.battery = self.client.battery() if self.connected else None
        except NotConnectedError:
            self.battery = None
            self.disconnect_device()
        except DeviceError:
            self.battery = None   # shown again on the next tick
        if refresh:
            self._refresh_connection()

    def _battery_tick(self) -> None:
        if self._countdown or self._flashing:
            return
        if not self.connected:
            self._battery_timer.stop()
            return
        self.read_battery()

    def _poll_device(self) -> None:
        """Auto-reconnect when a keyboard appears; notice when it is unplugged,
        unlocked or locked again (holding the knob on the keyboard)."""
        if self._countdown or self._flashing:
            return
        if not self.connected:
            self.connect_device(quiet=True)
            return
        if isinstance(self.client.transport, HidTransport):
            try:
                present = bool(HidTransport.find_paths())
            except TransportError:
                present = True
            if not present:
                self.disconnect_device()
                self.statusBar().showMessage(tr("장치 연결이 끊겼습니다"), 5000)
                return
        if self.client.info.supports_lock:
            try:
                self.check_lock()
            except DeviceError:
                self.disconnect_device()

    def nickname_refused(self, e: DeviceStatusError) -> bool:
        """COMMIT_NICK refused because the stored macros use the nickname
        area (older firmware allowed up to 4096 B, now 3584 B + 512 B)."""
        return e.cmd == p.Cmd.COMMIT_NICK and e.status in NICK_REFUSED_STATUSES

    def nickname_refused_text(self) -> str:
        return (tr("매크로를 줄여야 별명을 저장할 수 있습니다 (지금 {blob_size}/{capacity}바이트)", blob_size=self.blob_size(), capacity=self.capacity))

    def _handle_device_error(self, title: str, e: Exception) -> None:
        if isinstance(e, NotConnectedError):
            self.disconnect_device()
        elif isinstance(e, DeviceStatusError) and e.status == p.Status.LOCKED:
            try:
                self.check_lock()     # show the lock, clear the screen
            except DeviceError:
                pass
        self.error(title, str(e))

    # ------------------------------------------------------------ device actions
    def read_from_device(self, confirm: bool = True) -> bool:
        if not self.connected:
            self.error(tr("읽기"), tr("장치가 연결되어 있지 않습니다"))
            return False
        if confirm and self.has_unsaved() and not self.ask(
                tr("장치에서 읽기"), tr("저장하지 않은 편집 내용이 있습니다.\n장치의 내용으로 덮어쓸까요?")):
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            cfg = self.client.read_config()
            nicknames = self._read_nicknames()
        except DeviceError as e:
            QApplication.restoreOverrideCursor()
            self._handle_device_error(tr("읽기 실패"), e)
            return False
        QApplication.restoreOverrideCursor()
        self._load_slots(cfg.slots, cfg.lock, from_device=True, autolock=cfg.autolock,
                         nicknames=nicknames)
        if cfg.valid:
            self.statusBar().showMessage(tr("장치에서 설정을 읽었습니다"), 3000)
        else:
            self.statusBar().showMessage(tr("장치에 저장된 설정 없음 — 빈 슬롯으로 시작합니다 ({reason})", reason=cfg.reason), 8000)
        return True

    def _read_nicknames(self) -> list[str]:
        """The keyboard's nicknames, or empty ones when it keeps none (or is locked)."""
        if not self.nicknames_shown:
            return [""] * self.board.slot_count
        return self.client.read_nicknames()

    def save_to_device(self, confirm: bool = True) -> bool:
        if not self.connected:
            self.error(tr("저장"), tr("장치가 연결되어 있지 않습니다"))
            return False
        problem = self.state.save_problem(self.capacity, self.client.info.supports_nicknames)
        if problem:
            self.error(tr("저장할 수 없음"), problem.message)
            if problem.slot is not None:
                self.select_slot(problem.slot)
            return False
        size = self.blob_size()
        was_locked = self.device_locked
        if was_locked:
            question = (tr("장치가 잠겨 있어 저장된 설정을 읽지 못했습니다.\n저장하면 장치의 기존 문자열과 패턴 암호를 모두 지우고 지금 화면의 내용으로 바꿉니다.\n"
                           "\n{len}개 슬롯 전체({size}바이트)를 저장할까요?", len=len(self.slots), size=size))
        else:
            question = tr("{len}개 슬롯 전체({size}바이트)를 장치에 저장할까요?", len=len(self.slots), size=size)
        lock_note = (tr("\n패턴 암호: {lock_text}", lock_text=p.lock_text(self.lock, self.board)) if self.lock
                     else tr("\n패턴 암호: 없음"))
        if self.lock:
            minutes = tr("{autolock}분", autolock=self.autolock) if self.autolock else tr("끔")
            lock_note += tr("\n자동 잠금: {minutes}", minutes=minutes)
        if confirm and not self.ask(tr("장치에 저장"), question + lock_note):
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.client.write_config(self.slots, lock=self.lock, autolock=self.autolock)
            self.nicknames = self.stored_nicknames()
            # Locked: the firmware refuses nickname commands and erases the old
            # nicknames itself when the overwrite is committed
            nick_refused = False
            if self.client.info.supports_nicknames and not was_locked:
                try:
                    self.client.write_nicknames(self.nicknames)
                except DeviceStatusError as e:
                    if not self.nickname_refused(e):
                        raise
                    nick_refused = True
            self.client.hello()   # lock flags may have changed
        except DeviceError as e:
            QApplication.restoreOverrideCursor()
            self._handle_device_error(tr("저장 실패"), e)
            return False
        QApplication.restoreOverrideCursor()
        # nick_refused: the strings and pattern are stored; the nicknames stay unsaved ("*")
        self.state.mark_saved(nicknames=not nick_refused)
        if nick_refused:
            self._refresh_all()
            self._update_title()
            self.error(tr("별명 저장 실패"), tr("문자열은 저장했습니다. {nickname_refused_text}", nickname_refused_text=self.nickname_refused_text()))
            return False
        self._show_nickname()
        self._refresh_all()
        self._update_title()
        self.statusBar().showMessage(tr("장치에 저장했습니다 ({size}바이트)", size=size), 5000)
        if confirm:
            msg = tr("장치에 저장했습니다 ({size}바이트).", size=size)
            if self.lock and not self.device_locked:
                msg += tr("\n패턴 암호는 키보드를 다시 꽂을 때부터 적용됩니다.")
            self.inform(tr("저장 완료"), msg)
        return True

    def _sleep(self, seconds: float) -> None:   # tests: no waiting
        time.sleep(seconds)

    def _reconnect_after_reset(self) -> bool:
        """The keyboard resets after CLEAR_BONDS: wait for USB to come back."""
        self.disconnect_device()
        for _ in range(RESET_RECONNECT_TRIES):
            self._sleep(RESET_RECONNECT_S)
            QApplication.processEvents()
            if self.connect_device(quiet=True):
                return True
        return False

    def factory_reset(self, confirm: bool = True) -> bool:
        """Everything back to the factory state: an empty blob (no strings, no
        lock pattern, auto-lock off) through WRITE/COMMIT, allowed while locked
        like any save (the old strings and pattern are gone, nothing is shown).
        Then, on Bluetooth boards (HELLO BLE bit), CLEAR_BONDS: the keyboard
        clears every pairing and resets, and the window connects again.

        Unlocked: offers to export the device's strings to JSON first. Locked:
        nothing is read (READ answers LOCKED), so no export is offered."""
        if not self.connected:
            self.error(tr("공장 초기화"), tr("장치가 연결되어 있지 않습니다"))
            return False
        spec = boards.find(self.board.name)
        ble = self.client.info.supports_ble
        old_firmware = bool(spec and spec.bluetooth) and not ble   # a BT board without the command
        locked = self.device_locked
        cfg = None
        if not locked:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                cfg = self.client.read_config()
                old_nicknames = self._read_nicknames()
            except DeviceError as e:
                QApplication.restoreOverrideCursor()
                self._handle_device_error(tr("공장 초기화 실패"), e)
                return False
            QApplication.restoreOverrideCursor()
        if confirm:
            what = (tr("장치의 모든 설정(키·노브 문자열, 키 별명, 패턴 암호, 자동 잠금)")
                    if self.client.info.supports_nicknames else
                    tr("장치의 모든 설정(키·노브 문자열, 패턴 암호, 자동 잠금)"))
            text = (tr("{what}과 블루투스 페어링을 지우고 공장 상태로 되돌립니다. 되돌릴 수 없습니다.", what=what)
                    if ble else tr("{what}을 지우고 공장 상태로 되돌립니다. 되돌릴 수 없습니다.", what=what))
            if ble:
                text += tr("\n블루투스 기기와는 다시 페어링해야 합니다. 키보드가 다시 시작합니다.")
            elif old_firmware:
                text += "\n" + tr(PAIRING_UNSUPPORTED_TEXT)
            if locked:
                text += (tr("\n\n장치가 잠겨 있어 저장된 설정을 읽지 않습니다. 기존 문자열과 패턴 암호는 되찾을 수 없습니다."))
                if not self.ask(tr("공장 초기화"), text + tr("\n\n계속할까요?")):
                    return False
            else:
                used = sum(1 for s_ in cfg.slots if s_) if cfg.valid else 0
                text += tr("\n지금 장치의 키 매핑: {used}개", used=used)
                if cfg.lock:
                    text += tr(", 패턴 암호 있음")
                if self.has_unsaved():
                    text += tr("\n저장하지 않은 화면의 편집 내용도 함께 사라집니다.")
                text += tr("\n\n초기화하기 전에 지금 장치의 설정을 JSON 파일로 저장해 두기를 권합니다.")
                pick = self.choose(tr("공장 초기화"), text, [tr(o) for o in RESET_OPTIONS])
                if pick == 0:
                    path = self.choose_save_path()
                    if not path:
                        return False
                    try:
                        backup.save(path, cfg.slots, self.board,
                                    old_nicknames if self.nicknames_shown else None)
                    except OSError as e:
                        self.error(tr("내보내기 실패"), tr("{e}\n초기화하지 않았습니다.", e=e))
                        return False
                    self.statusBar().showMessage(tr("내보냈습니다: {path}", path=path), 5000)
                elif pick != 1:
                    return False
            if not self.ask(tr("공장 초기화 (마지막 확인)"), tr(RESET_LAST_TEXT)):
                return False
        blank = [""] * self.board.slot_count
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.client.write_config(blank, lock=[], autolock=0)
            # The firmware erases the nicknames with the reset; writing empty
            # ones too is harmless while open (refused while locked)
            if self.client.info.supports_nicknames and not locked:
                self.client.write_nicknames(list(blank))
            self.client.hello()     # no pattern any more: open
        except DeviceError as e:
            QApplication.restoreOverrideCursor()
            self._handle_device_error(tr("공장 초기화 실패"), e)
            return False
        self._refresh_connection()
        self._load_slots(blank, [], from_device=True, autolock=0, nicknames=list(blank))
        done = tr("공장 상태로 되돌렸습니다")
        if ble:
            try:
                self.client.clear_bonds()        # closes the client: the keyboard resets
            except DeviceError as e:
                QApplication.restoreOverrideCursor()
                self._handle_device_error(tr("공장 초기화 실패"),
                                          DeviceError(tr("설정은 지웠지만 블루투스 페어링을 지우지 못했습니다: {e}", e=e)))
                return False
            back = self._reconnect_after_reset()
            done += tr(", 블루투스 페어링도 지웠습니다")
            if not back:
                done += tr(". 키보드가 다시 연결되지 않았습니다. [연결]을 누르세요")
        elif old_firmware:
            done += tr(" (이 펌웨어는 블루투스 페어링을 지우지 못해 페어링은 남아 있습니다)")
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(done, 5000)
        if confirm:
            self.inform(tr("공장 초기화 완료"), done + ".")
        return True

    def start_test(self, confirm: bool = True) -> bool:
        if not self.connected:
            self.error(tr("테스트 입력"), tr("장치가 연결되어 있지 않습니다"))
            return False
        slot = self.current
        msg = (tr("{slot_label}의 문자열을 장치가 실제로 타이핑합니다.\n{TEST_COUNTDOWN_S}초 안에 입력받을 창(예: 메모장)을 "
                  "클릭해 포커스를 옮기세요.", slot_label=self.board.slot_label(slot), TEST_COUNTDOWN_S=TEST_COUNTDOWN_S))
        if self.is_modified(slot):
            msg += tr("\n\n주의: 이 슬롯은 아직 저장하지 않았습니다. 장치에 저장된 내용이 입력됩니다.")
        if confirm and not self.ask(tr("테스트 입력"), msg + tr("\n\n계속할까요?")):
            return False
        self._test_slot = slot
        self._countdown = TEST_COUNTDOWN_S
        self._show_countdown()
        self._test_timer.start()
        self._refresh_buttons()
        return True

    def _show_countdown(self) -> None:
        self.test_btn.setText(tr("{countdown}초 후 입력…", countdown=self._countdown))
        self.statusBar().showMessage(tr("{countdown}초 후 입력을 시작합니다. 입력받을 창을 클릭하세요.", countdown=self._countdown))

    def _test_tick(self) -> None:
        self._countdown -= 1
        if self._countdown > 0:
            self._show_countdown()
            return
        self._test_timer.stop()
        self.test_btn.setText(tr("테스트 입력"))
        self.send_test(self._test_slot)
        self._refresh_buttons()

    def send_test(self, slot: int) -> bool:
        if not self.connected:
            self.error(tr("테스트 입력 실패"), tr("장치 연결이 끊겼습니다"))
            return False
        try:
            self.client.test(slot)
        except DeviceError as e:
            self._handle_device_error(tr("테스트 입력 실패"), e)
            return False
        self.statusBar().showMessage(tr("{slot_label} 테스트 입력을 보냈습니다", slot_label=self.board.slot_label(slot)), 4000)
        return True

    # ------------------------------------------------------------ JSON backup
    def export_json(self, path: str | None = None) -> bool:
        if not self.connected:
            self.error(tr("내보내기"), tr("장치를 연결한 뒤에 내보낼 수 있습니다"))
            return False
        path = path or self.choose_save_path()
        if not path:
            return False
        try:
            backup.save(path, self.slots, self.board,
                        self.stored_nicknames() if self.nicknames_shown else None)
        except OSError as e:
            self.error(tr("내보내기 실패"), str(e))
            return False
        self.statusBar().showMessage(tr("내보냈습니다: {path}", path=path), 5000)
        return True

    def import_json(self, path: str | None = None) -> bool:
        if not self.connected:
            self.error(tr("불러오기"), tr("장치를 연결한 뒤에 불러올 수 있습니다"))
            return False
        path = path or self.choose_open_path()
        if not path:
            return False
        try:
            data = backup.load_backup(path, self.board)
        except backup.BackupError as e:
            self.error(tr("불러오기 실패"), str(e))
            return False
        slots, skipped = data.slots, data.skipped
        # A file without nicknames (older backups) keeps the ones on screen;
        # a board without nicknames ignores them.
        nicknames = data.nicknames if self.nicknames_shown else None
        cut = [self.board.slot_label(i) for i, n in enumerate(nicknames or [])
               if p.fit_nickname(n) != n]
        self._load_slots(slots, from_device=False, nicknames=nicknames)
        notes = []
        if skipped:
            notes.append(tr("이 키보드에 없는 슬롯은 건너뛰었습니다: ") + ", ".join(skipped))
        if cut:
            notes.append(tr("별명이 {NICKNAME_MAX_BYTES}바이트를 넘어 뒷부분을 잘랐습니다: ", NICKNAME_MAX_BYTES=p.NICKNAME_MAX_BYTES) + ", ".join(cut))
        if notes:
            self.inform(tr("불러오기"), "\n".join(notes))
        self.statusBar().showMessage(tr("불러왔습니다. 장치에 반영하려면 [장치에 저장]을 누르세요"), 6000)
        return True

    # ------------------------------------------------------------ firmware update
    def prepare_bootloader(self) -> str:
        """Put the keyboard in the bootloader if the GUI can; return what to tell the user."""
        if self.connected and not self.device_locked:
            try:
                self.client.reboot_to_bootloader()   # closes the client
            except DeviceError as e:
                self.disconnect_device()
                return (tr("업데이트 모드로 바꾸지 못했습니다 ({e}). {reenter_boot}", e=e, reenter_boot=self.reenter_boot))
            self.client = None
            self.battery = None
            self._battery_timer.stop()
            self.clear_config()
            spec = boards.find(self.board.name)
            led = spec.boot_led_text if spec and spec.hidboot else tr("LED가 보라색입니다")
            return tr("키보드를 업데이트 모드로 바꿨습니다. 잠시 기다리세요 ({led})", led=led)
        reason = tr("잠겨 있어서") if self.connected else tr("연결되어 있지 않아서")
        if self.connected:
            self.disconnect_device()
        return (tr("키보드가 {reason} 자동으로 업데이트 모드로 바꿀 수 없습니다. {reenter_boot}", reason=reason, reenter_boot=self.reenter_boot))

    @property
    def boot_hint(self) -> str:
        """How to plug this keyboard in to reach the bootloader (board list)."""
        spec = boards.find(self.board.name)
        return spec.boot_hint if spec else tr("업데이트 모드 진입 방법대로")

    @property
    def reenter_boot(self) -> str:
        """e.g. "키보드를 뽑았다가 키 7을 누른 채 다시 꽂으세요" (SW1 boards: switch off and on)."""
        spec = boards.find(self.board.name)
        return (spec.reenter_boot("세요") if spec
                else tr("키보드를 뽑았다가 {boot_hint} 다시 꽂으세요", boot_hint=self.boot_hint))

    def make_firmware_dialog(self) -> FirmwareDialog:
        return FirmwareDialog(self.prepare_bootloader, self.flash_command_fn, self,
                              keyboard=self.board, identified=self.board_identified)

    def make_jl_dialog(self, spec: boards.BoardSpec, **kw) -> JlFlashDialog:
        """JieLi boards (JUZH_3B4): UBOOT over the same USB cable. Our firmware
        connected: BOOT through prepare_bootloader; otherwise the factory entry."""
        ours = self.connected and not self.device_locked
        return JlFlashDialog(spec, enter_app=self.prepare_bootloader if ours else None,
                             our_firmware=ours, parent=self, **kw)

    def update_firmware(self) -> bool:
        if self._mock:
            self.inform(tr("펌웨어 업데이트"), tr("모의 장치에서는 펌웨어를 올릴 수 없습니다."))
            return False
        if self.has_unsaved() and not self.ask(
                tr("펌웨어 업데이트"),
                tr("저장하지 않은 편집 내용이 있습니다. 펌웨어를 올리면 화면의 편집 내용이 지워집니다.\n계속할까요?")):
            return False
        self._flashing = True
        try:
            spec = boards.find(self.board.name)
            dlg = self.make_jl_dialog(spec) if spec and spec.jieli else self.make_firmware_dialog()
            dlg.exec()
            ok = dlg.succeeded
        finally:
            self._flashing = False
        if ok:
            self.statusBar().showMessage(tr("펌웨어를 올렸습니다. 키보드에 다시 연결합니다"), 5000)
            QTimer.singleShot(2000, lambda: self.connect_device(quiet=True))
        elif not self.connected:
            self._refresh_all()
        return ok

    # ------------------------------------------------------------ closing
    def closeEvent(self, event: QCloseEvent) -> None:
        if self.has_unsaved() and not self.ask(
                tr("종료"), tr("장치에 저장하지 않은 편집 내용이 있습니다.\n저장하지 않고 종료할까요?")):
            event.ignore()
            return
        self._poll.stop()
        self._test_timer.stop()
        if self.client:
            self.client.close()
        event.accept()


def make_mock_connector(mock: MockDevice) -> Callable[[], Transport]:
    def connect() -> Transport:
        if mock.in_bootloader:
            raise TransportError(tr("모의 장치가 부트로더 모드입니다"))
        mock.reconnect()
        return mock
    return connect


def parse_board(text: str) -> p.Board:
    """'12x2' (keys x knobs), '12x2x3' (… x rows) or a board name (JUZH_3B4) for --mock-board."""
    spec = boards.find(text.upper())
    if spec:
        return spec.layout
    parts =[int(x) for x in text.lower().split("x")]
    keys, knobs = parts[0], parts[1] if len(parts) > 1 else 1
    rows = parts[2] if len(parts) > 2 else (1 if keys <= 4 else 2 if keys <= 8 else 3)
    return p.Board(keys=keys, knobs=knobs, rows=rows, name=f"MOCK{keys}K{knobs}N",
                   features=MOCK_FEATURES)


# COMMIT_NICK answers meaning "the macros are too big for the nickname area"
# (firmware: TOO_BIG, also for an area past 512 B)
NICK_REFUSED_STATUSES = (p.Status.TOO_BIG,)
SETTINGS_ORG, SETTINGS_APP = "MacroKeyboard", "MacroKeyboardGUI"

# The mock acts like the newest firmware
BOARD_COMBO_HINT = N_("연결 전에 보드를 골라 화면 구성을 미리 볼 수 있습니다. 연결되면 자동으로 맞춰집니다")
MOCK_FEATURES = p.BOARD_FEATURE_RGB_LED | p.BOARD_FEATURE_LOCK | p.BOARD_FEATURE_AUTO_LOCK
MOCK_FW = p.SHORT_LOCK_FIRMWARE      # takes 2-step patterns


def startup_language(settings: QSettings, system: str | None = None) -> str:
    """The language picked last time; the first time the system's (ko, zh, else en)."""
    saved = str(settings.value(i18n.SETTINGS_KEY, "") or "")
    if saved in i18n.PACKS:
        return saved
    return i18n.from_locale(system if system is not None else QLocale.system().name())


def build_window(use_mock: bool, mock_board: p.Board | None = None) -> MainWindow:
    if use_mock:
        if mock_board is None:
            mock = MockDevice(capacity=DEFAULT_CAPACITY, fw=MOCK_FW, storage=p.encode_blob(SAMPLE_SLOTS),
                              board=p.Board(features=MOCK_FEATURES))
        else:
            mock = MockDevice(capacity=DEFAULT_CAPACITY, fw=MOCK_FW, board=mock_board)
        return MainWindow(make_mock_connector(mock), auto_reconnect=False, mock_label=N_("모의 장치"))
    return MainWindow(HidTransport.open_first, auto_reconnect=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--mock", action="store_true", help="실제 장치 대신 모의 장치 사용")
    parser.add_argument("--mock-board", metavar="KxN[xR]", type=parse_board,
                        help="모의 장치의 배치: 키 K개, 노브 N개, R행 (예: 12x2). --mock과 함께")
    args, qt_args = parser.parse_known_args(argv)
    app = QApplication([sys.argv[0], *qt_args])
    i18n.set_language(startup_language(QSettings(SETTINGS_ORG, SETTINGS_APP)))
    win = build_window(args.mock or args.mock_board is not None, args.mock_board)
    win.show()
    if args.mock:
        QTimer.singleShot(0, win.connect_device)
    else:
        QTimer.singleShot(0, lambda: win.connect_device(quiet=True))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
