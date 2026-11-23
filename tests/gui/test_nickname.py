# 요구사항(docs/REQUIREMENTS.md): REQ-GUI-06 (키 별명, 식별자 배정 대기)
"""Per-key nicknames: a GUI-only label kept on the keyboard (boards whose HELLO
has the nickname bit). Hidden on other boards and while locked, limited in
UTF-8 bytes, carried by the JSON backup. Stored through READ_NICK /
WRITE_NICK / COMMIT_NICK (0x09~0x0B) in an area laid out like the config blob.
Mock devices only."""
import dataclasses
import json

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from gui.core import backup, boards, protocol as p  # noqa: E402
from gui.core.transport import MockDevice  # noqa: E402
from gui.ui.app import MOCK_FW, MainWindow, make_mock_connector  # noqa: E402

LOCK = [1, 0, 1, 0]
LIMIT = p.NICKNAME_MAX_BYTES


def with_nicknames(name: str) -> p.Board:
    board = boards.find(name).layout
    return dataclasses.replace(board, features=board.features | p.BOARD_FEATURE_NICKNAME)


def without_nicknames(name: str) -> p.Board:
    """The board as old firmware (1.7.x) reports it: HELLO without 0x20."""
    board = boards.find(name).layout
    return dataclasses.replace(board, features=board.features & ~p.BOARD_FEATURE_NICKNAME)


NICK_BOARDS = [with_nicknames(n) for n in ("SAYO_3X3", "SAYO_2X4", "SAYO_2X6")]


@pytest.mark.parametrize("name", ["SAYO_3X3", "SAYO_2X4", "SAYO_2X6", "SAYO_2B3"])
def test_boards_with_a_nickname_area_report_the_bit(name):
    """boards.py follows the firmware: 0x20 on CH32V203 and CH573 boards."""
    assert boards.find(name).layout.features & p.BOARD_FEATURE_NICKNAME


@pytest.mark.parametrize("name", ["MK6K1NL", "JUZH_3B4"])
def test_ch552_and_ac6321a_boards_have_no_nickname_bit(name):
    assert not boards.find(name).layout.features & p.BOARD_FEATURE_NICKNAME


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def window(qapp, board: p.Board, slots=None, lock=(), nicknames=None, save_path="", open_path=""):
    slots = slots if slots is not None else ["text"] + [""] * (board.slot_count - 1)
    mock = MockDevice(board=board, fw=MOCK_FW, storage=p.encode_blob(slots, list(lock), board))
    if nicknames is not None:
        mock.nicknames[:] = nicknames
    w = MainWindow(make_mock_connector(mock), auto_reconnect=False)
    w.mock = mock
    w.ask = lambda t, m: True
    w.choose = lambda t, m, o: 0
    w.messages = []
    w.inform = w.error = lambda t, m: w.messages.append(m)
    w.choose_save_path = lambda: save_path
    w.choose_open_path = lambda: open_path
    w._sleep = lambda s: None
    w.connect_device()
    return w


def close(w):
    w.baseline = list(w.slots)
    w.nickname_baseline = list(w.nicknames)
    w.close()


def type_into(edit, text: str) -> None:
    """Typing one character at a time (QTest.keyClicks crashes on Hangul)."""
    for c in text:
        edit.insert(c)
        edit.textEdited.emit(edit.text())


def names(board: p.Board, first: str = "메일") -> list[str]:
    return [first] + [""] * (board.slot_count - 1)


# ------------------------------------------------------------ byte limit
def test_fit_nickname_counts_utf8_bytes():
    assert p.nickname_bytes("메일") == 6
    assert LIMIT == 24
    assert p.fit_nickname("가" * 10, 16) == "가" * 5          # 15 bytes, never half a character
    assert p.fit_nickname("abc\ndef\t", 16) == "abcdef"
    assert p.fit_nickname("a" * 20, 16) == "a" * 16
    assert p.clean_nickname("  메일  ") == "메일"


# ------------------------------------------------------------ backup
def test_backup_round_trip_with_nicknames():
    board = NICK_BOARDS[0]
    slots = ["a{ENTER}"] + [""] * (board.slot_count - 1)
    text = backup.to_json(slots, board, names(board))
    entry = json.loads(text)["slots"][0]
    assert entry["nickname"] == "메일" and entry["macro"] == "a{ENTER}"
    b = backup.read_backup(text, board)
    assert b.slots == slots and b.nicknames == names(board) and b.skipped == []


def test_backup_without_nicknames_has_no_key_and_old_files_load():
    board = NICK_BOARDS[0]
    slots = ["x"] + [""] * (board.slot_count - 1)
    text = backup.to_json(slots, board)
    assert "nickname" not in text
    b = backup.read_backup(text, board)
    assert b.slots == slots and b.nicknames is None
    assert backup.read_json(text, board) == (slots, [])     # old API unchanged


def test_backup_nickname_must_be_a_string():
    board = NICK_BOARDS[0]
    data = json.loads(backup.to_json([""] * board.slot_count, board, [""] * board.slot_count))
    data["slots"][0]["nickname"] = 5
    with pytest.raises(backup.BackupError):
        backup.read_backup(json.dumps(data), board)


# ------------------------------------------------------------ screen
@pytest.mark.parametrize("board", NICK_BOARDS, ids=lambda b: b.name)
def test_supported_board_reads_and_shows_nicknames(qapp, board):
    w = window(qapp, board, nicknames=names(board))
    assert w.nicknames_shown and w.editor.nickname_row.isVisibleTo(w)
    assert w.nicknames[0] == "메일" and w.editor.nickname() == "메일"
    btn = w.device_view.buttons[0]
    assert btn.text().split(chr(10))[0] == "메일 · 4자"              # nickname in place of "A"
    assert btn.toolTip().startswith(board.slot_label(0)) and "메일" in btn.toolTip()
    assert w.device_view.buttons[1].text().startswith("B · ")      # no nickname: the key name
    close(w)


@pytest.mark.parametrize("name", ["MK6K1NL", "SAYO_3X3", "SAYO_2B3"])
def test_board_without_the_bit_hides_the_field(qapp, name):
    board = without_nicknames(name)
    w = window(qapp, board)
    assert not w.nicknames_shown
    assert not w.editor.nickname_row.isVisibleTo(w)
    close(w)


def test_locked_keyboard_neither_reads_nor_shows_nicknames(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board, lock=LOCK, nicknames=names(board))
    assert w.device_locked and not w.nicknames_shown
    assert not w.editor.nickname_row.isVisibleTo(w)
    assert w.nicknames == [""] * board.slot_count
    assert "메일" not in w.device_view.buttons[0].text()
    with pytest.raises(Exception):
        w.client.read_nicknames()                     # refused while locked, like READ
    w.mock.enter_pattern(LOCK)
    w.check_lock()                                    # unlocked: read now
    assert w.nicknames_shown and w.nicknames[0] == "메일"
    assert w.device_view.buttons[0].text().startswith("메일 · ")
    close(w)


def test_relock_and_disconnect_clear_nicknames(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board, nicknames=names(board))
    w.disconnect_device()
    assert w.nicknames == [""] * board.slot_count and w.editor.nickname() == ""
    close(w)


def test_edit_and_save_keeps_key_output(qapp):
    board = NICK_BOARDS[1]
    w = window(qapp, board)
    blob_before = bytes(w.mock.storage[:p.blob_size(w.slots)])
    w.select_slot(1)
    type_into(w.editor.nickname_edit, "복사")
    assert w.nicknames[1] == "복사" and w.is_modified(1) and w.has_unsaved()
    assert w.save_to_device(confirm=False)
    assert w.mock.nicknames[1] == "복사" and not w.has_unsaved()
    assert bytes(w.mock.storage[:len(blob_before)]) == blob_before    # strings unchanged
    close(w)


def test_typing_stops_at_the_byte_limit(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board)
    type_into(w.editor.nickname_edit, "가나다라마바사아자")    # 27 bytes
    assert w.editor.nickname() == "가나다라마바사아"                # 24 bytes = 8 syllables
    assert p.nickname_bytes(w.nicknames[0]) <= LIMIT
    assert w.editor.nickname_count.text() == f"24/{LIMIT}바이트"
    w.set_nickname(0, "x" * 40)
    assert w.nicknames[0] == "x" * LIMIT
    close(w)


def test_save_trims_spaces(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board)
    w.set_nickname(0, " 메일 ")
    assert w.save_to_device(confirm=False)
    assert w.mock.nicknames[0] == "메일" and w.editor.nickname() == "메일"
    close(w)


def test_modified_mark_comes_first(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board)
    w.set_nickname(0, "사내메일")
    assert w.device_view.buttons[0].text().startswith("* 사내메일 · ")
    w.set_slot_text(1, "abc")
    assert w.device_view.buttons[1].text().startswith("* B · 3자")
    knob = board.keys                                # first knob slot (SAYO boards have none)
    if knob < board.slot_count:
        w.set_slot_text(knob, "x")
        assert w.device_view.buttons[knob].text().startswith("* ")
    close(w)


def test_long_nickname_is_shortened_on_the_button(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board)
    w.set_nickname(0, "abcdefghijklmnopqrst")
    line = w.device_view.buttons[0].text().split(chr(10))[0]
    assert line.startswith("* abcdefghi… · ")
    assert "abcdefghijklmnopqrst" in w.device_view.buttons[0].toolTip()
    close(w)


def test_empty_field_shows_the_key_name_and_stores_nothing(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board, nicknames=names(board))
    w.select_slot(1)
    assert w.editor.nickname() == "" and w.editor.nickname_edit.placeholderText() == "B"
    w.select_slot(0)
    assert w.editor.nickname_edit.placeholderText() == "A"
    w.set_nickname(0, "")                            # cleared: back to the default "A"
    w.set_nickname(1, "   ")                         # spaces only
    w.set_nickname(2, "C")                           # the key name itself
    assert w.device_view.buttons[0].text().startswith("* A · ")
    assert w.save_to_device(confirm=False)
    assert w.mock.nicknames[:3] == ["", "", ""]
    close(w)


def test_knobs_have_no_nickname(qapp):
    board = dataclasses.replace(boards.find("JUZH_3B4").layout,
                                features=boards.find("JUZH_3B4").layout.features | p.BOARD_FEATURE_NICKNAME)
    w = window(qapp, board)
    knob = board.keys
    assert board.knob_of(knob) is not None
    w.select_slot(0)
    assert w.editor.nickname_row.isVisibleTo(w)
    w.select_slot(knob)
    assert not w.editor.nickname_row.isVisibleTo(w)
    w.set_nickname(knob, "노브")
    assert w.nicknames[knob] == ""
    close(w)


# ------------------------------------------------------------ JSON
def test_export_and_import_carry_nicknames(qapp, tmp_path):
    board = NICK_BOARDS[2]
    path = tmp_path / "b.json"
    w = window(qapp, board, nicknames=names(board, "회사"))
    assert w.export_json(str(path))
    assert json.loads(path.read_text(encoding="utf-8"))["slots"][0]["nickname"] == "회사"
    w.set_nickname(0, "")
    assert w.import_json(str(path))
    assert w.nicknames[0] == "회사" and w.is_modified(0) is False
    close(w)


def test_import_old_file_keeps_nicknames_on_screen(qapp, tmp_path):
    board = NICK_BOARDS[0]
    path = tmp_path / "old.json"
    backup.save(path, ["new"] + [""] * (board.slot_count - 1), board)    # no nickname keys
    w = window(qapp, board, nicknames=names(board))
    assert w.import_json(str(path))
    assert w.slots[0] == "new" and w.nicknames[0] == "메일"
    close(w)


def test_import_cuts_a_too_long_nickname(qapp, tmp_path):
    board = NICK_BOARDS[0]
    path = tmp_path / "long.json"
    backup.save(path, [""] * board.slot_count, board, ["가" * 10] + [""] * (board.slot_count - 1))
    w = window(qapp, board)
    assert w.import_json(str(path))
    assert w.nicknames[0] == "가" * 8
    assert any("잘랐습니다" in m for m in w.messages)
    close(w)


def test_board_without_the_bit_exports_no_nicknames_and_ignores_them(qapp, tmp_path):
    board = without_nicknames("SAYO_3X3")
    path = tmp_path / "plain.json"
    w = window(qapp, board)
    assert w.export_json(str(path))
    assert "nickname" not in path.read_text(encoding="utf-8")
    backup.save(path, [""] * board.slot_count, board, names(board))
    assert w.import_json(str(path))
    assert w.nicknames == [""] * board.slot_count
    close(w)


def test_factory_reset_exports_then_clears_nicknames(qapp, tmp_path):
    board = NICK_BOARDS[0]
    path = tmp_path / "before_reset.json"
    w = window(qapp, board, nicknames=names(board), save_path=str(path))
    assert w.factory_reset()
    assert json.loads(path.read_text(encoding="utf-8"))["slots"][0]["nickname"] == "메일"
    assert w.mock.nicknames == [""] * board.slot_count
    assert w.nicknames == [""] * board.slot_count
    close(w)


# ------------------------------------------------------------ old firmware
OLD_FW = (1, 7, 0)      # released firmware: HELLO without the nickname bit
OLD_BOARDS = ["SAYO_3X3", "SAYO_2X4", "SAYO_2X6"]


@pytest.fixture
def no_nickname_commands(monkeypatch):
    """Any nickname command on an old-firmware keyboard fails the test."""
    from gui.core.device import DeviceClient

    def refuse(*a, **k):
        raise AssertionError("별명 명령을 보냄")
    monkeypatch.setattr(DeviceClient, "read_nicknames", refuse)
    monkeypatch.setattr(DeviceClient, "write_nicknames", refuse)


@pytest.mark.parametrize("name", OLD_BOARDS)
def test_old_firmware_works_without_nicknames(qapp, tmp_path, no_nickname_commands, name):
    board = without_nicknames(name)
    assert not board.features & p.BOARD_FEATURE_NICKNAME
    slots = ["a{ENTER}"] + [""] * (board.slot_count - 1)
    mock = MockDevice(board=board, fw=OLD_FW, storage=p.encode_blob(slots, LOCK, board))
    w = MainWindow(make_mock_connector(mock), auto_reconnect=False)
    w.ask = lambda t, m: True
    w.choose = lambda t, m, o: 0
    w.inform = w.error = lambda t, m: None
    w._sleep = lambda s: None
    w.connect_device()
    assert w.client.info.fw_version.startswith("1.7")
    assert not w.client.info.supports_nicknames
    assert w.device_locked and not w.editor.nickname_row.isVisibleTo(w)
    mock.enter_pattern(LOCK)
    w.check_lock()                                     # unlocked: strings read, no nicknames
    assert not w.device_locked and w.slots == slots
    assert not w.nicknames_shown and not w.editor.nickname_row.isVisibleTo(w)
    assert "[" not in w.device_view.buttons[0].text()
    # edit, save, read back, test input
    w.set_slot_text(1, "b")
    assert w.save_to_device(confirm=False)
    assert w.read_from_device(confirm=False) and w.slots[1] == "b"
    # JSON: no nickname keys out, nicknames in a file ignored
    path = tmp_path / "old_fw.json"
    assert w.export_json(str(path))
    assert "nickname" not in path.read_text(encoding="utf-8")
    backup.save(path, ["c"] + [""] * (board.slot_count - 1), board, names(board))
    assert w.import_json(str(path)) and w.slots[0] == "c"
    assert w.nicknames == [""] * board.slot_count
    assert w.save_to_device(confirm=False)
    # factory reset
    w.save_path = str(tmp_path / "reset.json")
    w.choose_save_path = lambda: w.save_path
    assert w.factory_reset()
    assert w.slots == [""] * board.slot_count
    # only commands old firmware knows went out
    assert {r.cmd for r in mock.requests} <= {int(c) for c in p.Cmd}
    close(w)


# ------------------------------------------------------------ locked writes
def test_locked_save_sends_no_nickname_command(qapp, monkeypatch):
    """Locked: the firmware refuses nickname commands and erases the old
    nicknames itself when the overwrite is committed (PM 2026-11-23)."""
    from gui.core.device import DeviceClient
    board = NICK_BOARDS[0]
    w = window(qapp, board, lock=LOCK, nicknames=names(board))
    sent = []
    monkeypatch.setattr(DeviceClient, "write_nicknames", lambda self, n: sent.append(n))
    monkeypatch.setattr(DeviceClient, "read_nicknames", lambda self: sent.append("read"))
    assert w.device_locked
    assert w.save_to_device(confirm=False)
    assert sent == []
    assert w.mock.nicknames == [""] * board.slot_count     # the mock erased them like the firmware
    close(w)


def test_locked_factory_reset_sends_no_nickname_command(qapp, monkeypatch):
    from gui.core.device import DeviceClient
    board = NICK_BOARDS[0]
    w = window(qapp, board, lock=LOCK, nicknames=names(board))
    sent = []
    monkeypatch.setattr(DeviceClient, "write_nicknames", lambda self, n: sent.append(n))
    monkeypatch.setattr(DeviceClient, "read_nicknames", lambda self: sent.append("read"))
    assert w.factory_reset()
    assert sent == [] and w.mock.nicknames == [""] * board.slot_count
    close(w)


def test_write_nicknames_refused_while_locked(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board, lock=LOCK)
    with pytest.raises(Exception):
        w.client.write_nicknames(names(board))
    close(w)


# ------------------------------------------------------------ nickname area bytes
def test_nick_blob_layout_is_a_config_style_blob():
    board = NICK_BOARDS[0]
    blob = p.encode_nick_blob(names(board), board)
    assert blob[:2] == b"MK" and blob[2] == 1 and blob[3] == board.slot_count
    payload = blob[p.BLOB_HEADER_SIZE:]
    assert int.from_bytes(blob[4:6], "little") == len(payload)
    assert int.from_bytes(blob[6:8], "little") == p.crc16_ccitt_false(payload)
    assert payload[:2 + 6] == b"\x06\x00" + "메일".encode("utf-8")      # slot 0 = key 1
    assert payload[8:] == b"\x00\x00" * (board.slot_count - 1)
    assert p.decode_nick_blob(blob, board) == names(board)
    assert len(blob) <= p.nick_blob_max(board)


def test_nick_blob_refuses_a_long_name_and_a_wrong_count():
    board = NICK_BOARDS[0]
    with pytest.raises(p.BlobError):
        p.encode_nick_blob(["가" * 9] + [""] * (board.slot_count - 1), board)
    with pytest.raises(p.BlobError):
        p.encode_nick_blob([""], board)


def test_blank_or_damaged_area_means_no_nicknames():
    board = NICK_BOARDS[0]
    blank = [""] * board.slot_count
    assert p.decode_nick_blob(b"\xFF" * 64, board) == blank
    blob = bytearray(p.encode_nick_blob(names(board), board))
    blob[-1 - (board.slot_count - 1) * 2] ^= 0x01               # a byte of "메일"
    assert p.decode_nick_blob(bytes(blob), board) == blank      # CRC no longer matches
    small = dataclasses.replace(board, keys=2, rows=1)
    short = p.encode_nick_blob(names(small), small)
    assert p.decode_nick_blob(short, board) == names(board)     # missing slots are blank


def test_client_uses_the_nickname_commands(qapp):
    board = NICK_BOARDS[2]                                      # 12 keys: more than one chunk
    full = ["가" * 8] * board.slot_count
    w = window(qapp, board)
    w.mock.requests.clear()
    w.client.write_nicknames(full)
    cmds = [r.cmd for r in w.mock.requests]
    assert cmds.count(p.Cmd.WRITE_NICK) > 1 and cmds[-1] == p.Cmd.COMMIT_NICK
    assert p.Cmd.WRITE not in cmds and p.Cmd.COMMIT not in cmds  # the macros stay as they are
    assert w.mock.nicknames == full
    w.mock.requests.clear()
    assert w.client.read_nicknames() == full
    assert {r.cmd for r in w.mock.requests} == {p.Cmd.READ_NICK}
    close(w)


def test_new_keyboard_reads_blank_nickname_area(qapp):
    board = NICK_BOARDS[0]
    w = window(qapp, board)
    assert w.mock.nick_commits == 0 and w.client.read_nicknames() == [""] * board.slot_count
    w.mock.nick_raw = b"MK\x01garbage"
    assert w.client.read_nicknames() == [""] * board.slot_count
    close(w)


def test_mock_answers_nickname_commands_like_the_firmware(qapp):
    from gui.core.device import DeviceStatusError
    board = NICK_BOARDS[0]
    w = window(qapp, board, lock=LOCK, nicknames=names(board))
    with pytest.raises(DeviceStatusError) as e:
        w.client.read_nicknames()
    assert e.value.status == p.Status.LOCKED
    close(w)
    plain = MockDevice(board=without_nicknames("SAYO_3X3"), fw=MOCK_FW)
    assert p.decode_response(plain._handle(p.Request(p.Cmd.READ_NICK, 1, p.read_args(0, 8)))).status         == p.Status.BAD_CMD


def test_clear_bonds_erases_nicknames_in_the_mock():
    board = boards.find("SAYO_2B3").layout
    mock = MockDevice(board=board, fw=MOCK_FW)
    mock.nicknames[:] = names(board)
    mock._handle(p.Request(p.Cmd.CLEAR_BONDS, 1, b""))
    assert mock.nicknames == [""] * board.slot_count


def test_refused_nickname_commit_asks_for_shorter_macros(qapp):
    """Macros stored past the new limit (3584 B) leave no room: the firmware
    refuses COMMIT_NICK and the GUI says how big the macros are."""
    board = NICK_BOARDS[0]
    w = window(qapp, board)
    w.mock.nick_refused = True
    w.set_nickname(0, "메일")
    assert not w.save_to_device(confirm=False)
    assert "매크로를 줄여야 별명을 저장할 수 있습니다" in w.messages[-1]
    assert f"{w.blob_size()}/{w.capacity}바이트" in w.messages[-1]
    assert w.baseline == w.slots                        # the macros were stored
    assert w.has_unsaved() and w.mock.nicknames[0] == ""  # the nickname was not
    w.mock.nick_refused = False
    assert w.save_to_device(confirm=False) and w.mock.nicknames[0] == "메일"
    close(w)


def test_old_config_past_the_new_capacity_still_loads(qapp):
    """Firmware 1.7.3 on CH32V203: macros 3584 B + nicknames 512 B. A config
    stored by older firmware (up to 4096 B) is read in full and then has to
    shrink before it can be saved; its nickname area reads as blank."""
    board = NICK_BOARDS[0]
    slots = ["a" * 1900, "b" * 1900] + [""] * (board.slot_count - 2)
    blob = p.encode_blob(slots, (), board)
    assert 3584 < len(blob) <= 4096
    mock = MockDevice(board=board, fw=MOCK_FW, capacity=3584, storage_capacity=4096, storage=blob)
    w = MainWindow(make_mock_connector(mock), auto_reconnect=False)
    w.mock = mock
    w.messages = []
    w.ask = lambda t, m: True
    w.inform = w.error = lambda t, m: w.messages.append(m)
    w._sleep = lambda s: None
    w.connect_device()
    assert w.slots[:2] == slots[:2]
    assert w.nicknames == [""] * board.slot_count
    assert not w.save_to_device(confirm=False)
    assert "3584바이트" in w.messages[-1] and "별명" in w.messages[-1]
    close(w)
