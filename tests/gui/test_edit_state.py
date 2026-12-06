# 요구사항(docs/REQUIREMENTS.md): 없음 (편집 상태·저장 검사, 창 없이)
"""EditState: the slots, nicknames, pattern and auto-lock on screen against
what the keyboard holds, and the save checks. No Qt, no window."""
from gui.core import boards
from gui.core.edit_state import EditState

SAYO_3X3 = boards.find("SAYO_3X3").layout
JUZH = boards.find("JUZH_3B4").layout          # keys and knobs
LOCK = [1, 0, 1, 0]


def test_starts_empty_and_unchanged():
    st = EditState(SAYO_3X3)
    assert st.slots == st.baseline == [""] * SAYO_3X3.slot_count
    assert st.nicknames == st.nickname_baseline == [""] * SAYO_3X3.slot_count
    assert st.lock == [] and st.autolock == 0
    assert not st.has_unsaved()


def test_slot_edit_is_a_change_until_saved():
    st = EditState(SAYO_3X3)
    st.set_slot(0, "a\r\nb")
    assert st.slots[0] == "a\nb"                  # newlines normalized
    assert st.is_modified(0) and not st.is_modified(1) and st.has_unsaved()
    st.mark_saved()
    assert not st.has_unsaved()


def test_nickname_edit_counts_and_is_cut_to_the_limit():
    st = EditState(SAYO_3X3)
    assert st.set_nickname(0, "가" * 10)
    assert st.nicknames[0] == "가" * 8           # 24 bytes
    assert st.is_modified(0)


def test_knobs_have_no_nickname():
    st = EditState(JUZH)
    knob = JUZH.knob_slot(0, 0)
    assert not st.is_key(knob) and not st.set_nickname(knob, "볼륨")
    assert st.nicknames[knob] == ""


def test_stored_nicknames_trim_and_drop_the_key_name():
    st = EditState(SAYO_3X3)
    st.nicknames[0] = "  메일  "
    st.nicknames[1] = SAYO_3X3.key_name(1)
    st.nicknames[2] = "   "
    assert st.stored_nicknames()[:3] == ["메일", "", ""]


def test_removing_the_pattern_turns_auto_lock_off():
    st = EditState(SAYO_3X3)
    st.set_lock(LOCK)
    st.set_autolock(5)
    assert st.lock_modified()
    st.set_lock([])
    assert st.autolock == 0


def test_load_from_device_sets_the_baseline_and_a_file_does_not():
    st = EditState(SAYO_3X3)
    slots = ["x"] + [""] * (SAYO_3X3.slot_count - 1)
    st.load(slots, LOCK, from_device=True, autolock=3, nicknames=["  메일 "] + [""] * 8)
    assert st.baseline == slots and st.lock_baseline == LOCK and st.autolock_baseline == 3
    assert st.nicknames[0] == st.nickname_baseline[0] == "메일"
    assert not st.has_unsaved()
    st.load(["y"] + slots[1:], from_device=False)              # JSON: no lock, no nicknames
    assert st.lock == LOCK and st.nicknames[0] == "메일" and st.is_modified(0)


def test_clear_for_another_board():
    st = EditState(SAYO_3X3)
    st.set_slot(0, "x")
    st.set_lock(LOCK)
    st.clear(JUZH)
    assert st.board == JUZH and len(st.slots) == JUZH.slot_count
    assert st.lock == [] and not st.has_unsaved()


def test_mark_saved_without_nicknames_keeps_them_unsaved():
    st = EditState(SAYO_3X3)
    st.set_slot(0, "x")
    st.set_nickname(0, "메일")
    st.set_lock(LOCK)
    st.mark_saved(nicknames=False)                # COMMIT_NICK refused
    assert not st.lock_modified() and st.slots == st.baseline
    assert st.is_modified(0) and st.has_unsaved()


def test_save_problem_bad_syntax_names_the_first_slot():
    st = EditState(SAYO_3X3)
    st.set_slot(2, "{NOSUCHKEY}")
    problem = st.save_problem(4096)
    assert problem and problem.slot == 2 and SAYO_3X3.slot_label(2) in problem.message


def test_save_problem_bad_pattern():
    st = EditState(SAYO_3X3)
    st.lock = [1]                                  # too short
    problem = st.save_problem(4096)
    assert problem and problem.slot is None and "패턴" in problem.message


def test_save_problem_too_big_mentions_nicknames_only_when_kept():
    st = EditState(SAYO_3X3)
    st.set_slot(0, "a" * 200)
    assert st.save_problem(4096) is None
    plain = st.save_problem(100)
    assert plain and f"({st.blob_size()}바이트)" in plain.message and "별명" not in plain.message
    nick = st.save_problem(100, nickname_area=True)
    assert nick and "512바이트" in nick.message

