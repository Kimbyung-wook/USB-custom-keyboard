"""What is being edited and what the keyboard holds (no Qt here).

The slot texts, key nicknames, lock pattern and auto-lock minutes on screen,
each with its baseline (what the keyboard holds, or what was last saved or
read), and the rules built on them: what changed, how big the config is,
whether it may be saved. gui/ui/app.py (MainWindow) keeps one EditState and
draws it; the device talk stays in MainWindow.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import macro
from . import protocol as p
from .i18n import tr


@dataclass(frozen=True)
class SaveProblem:
    """Why the screen cannot be saved; ``slot`` is the first bad slot, if any."""
    message: str
    slot: int | None = None


@dataclass
class EditState:
    board: p.Board = p.DEFAULT_BOARD
    slots: list[str] = field(default_factory=list)
    baseline: list[str] = field(default_factory=list)          # what the device holds
    # Per-key nicknames (boards with the nickname bit; "" otherwise and for knobs)
    nicknames: list[str] = field(default_factory=list)
    nickname_baseline: list[str] = field(default_factory=list)
    lock: list[int] = field(default_factory=list)
    lock_baseline: list[int] = field(default_factory=list)
    autolock: int = 0                  # auto-lock minutes, 0 = never
    autolock_baseline: int = 0

    def __post_init__(self) -> None:
        n = self.board.slot_count
        for name in ("slots", "baseline", "nicknames", "nickname_baseline"):
            if not getattr(self, name):
                setattr(self, name, [""] * n)

    # ------------------------------------------------------------ whole state
    def clear(self, board: p.Board | None = None) -> None:
        """Everything empty (for ``board``, or the current one), nothing changed."""
        if board is not None:
            self.board = board
        n = self.board.slot_count
        self.slots = [""] * n
        self.baseline = [""] * n
        self.nicknames = [""] * n
        self.nickname_baseline = [""] * n
        self.lock = []
        self.lock_baseline = []
        self.autolock = self.autolock_baseline = 0

    def load(self, slots: list[str], lock: list[int] | None = None, *, from_device: bool,
             autolock: int | None = None, nicknames: list[str] | None = None) -> None:
        """Load slot texts; lock/autolock None keep the current ones (JSON has none),
        nicknames None keep the ones on screen (a file without nicknames).
        From the device, what is loaded becomes the baseline."""
        self.slots = list(slots)
        if nicknames is not None:
            self.nicknames = [p.fit_nickname(p.clean_nickname(n)) if self.is_key(i) else ""
                              for i, n in enumerate(nicknames)]
        if lock is not None:
            self.lock = list(lock)
        if autolock is not None:
            self.autolock = autolock
        if from_device:
            self.baseline = list(slots)
            self.nickname_baseline = list(self.nicknames)
            self.lock_baseline = list(self.lock)
            self.autolock_baseline = self.autolock

    def mark_saved(self, nicknames: bool = True) -> None:
        """The keyboard now holds the screen. nicknames=False: the strings, pattern
        and auto-lock were stored but the nicknames were not (COMMIT_NICK refused)."""
        self.baseline = list(self.slots)
        self.lock_baseline = list(self.lock)
        self.autolock_baseline = self.autolock
        if nicknames:
            self.nickname_baseline = list(self.nicknames)

    # ------------------------------------------------------------ edits
    def is_key(self, slot: int) -> bool:
        return self.board.knob_of(slot) is None

    def set_slot(self, slot: int, text: str) -> None:
        self.slots[slot] = macro.normalize_newlines(text)

    def set_nickname(self, slot: int, text: str) -> bool:
        """The nickname of one key, cut to the byte limit; False for a knob (none)."""
        if not self.is_key(slot):
            return False
        self.nicknames[slot] = p.fit_nickname(text)
        return True

    def set_lock(self, steps: list[int]) -> None:
        self.lock = list(steps)
        if not self.lock:
            self.autolock = 0      # nothing to lock without a pattern

    def set_autolock(self, minutes: int) -> None:
        self.autolock = minutes

    def stored_nicknames(self) -> list[str]:
        """What goes to the keyboard and the JSON file: trimmed, "" for the
        default (empty, spaces only, or the key name itself) and for knobs."""
        out = []
        for i, n in enumerate(self.nicknames):
            n = p.clean_nickname(n) if self.is_key(i) else ""
            out.append("" if n and n == self.board.key_name(i) else n)
        return out

    # ------------------------------------------------------------ checks
    def is_modified(self, slot: int) -> bool:
        return (self.slots[slot] != self.baseline[slot]
                or self.nicknames[slot] != self.nickname_baseline[slot])

    def lock_modified(self) -> bool:
        return self.lock != self.lock_baseline or self.autolock != self.autolock_baseline

    def has_unsaved(self) -> bool:
        return self.lock_modified() or any(self.is_modified(i) for i in range(len(self.slots)))

    def blob_size(self) -> int:
        return p.blob_size(self.slots, self.lock, self.autolock)

    def invalid_slots(self) -> list[int]:
        return [i for i, s in enumerate(self.slots) if not macro.parse(s).ok]

    def save_problem(self, capacity: int, nickname_area: bool = False) -> SaveProblem | None:
        """Why the screen cannot go to a keyboard of ``capacity`` bytes (None: it can).
        nickname_area: the firmware keeps nicknames (part of the old store went to them)."""
        bad = self.invalid_slots()
        if bad:
            names = ", ".join(self.board.slot_label(i) for i in bad)
            return SaveProblem(tr("문법 오류가 있는 슬롯이 있습니다: {names}\n오류를 고친 뒤 다시 저장하세요.", names=names),
                               bad[0])
        lock_err = p.lock_error(self.lock, self.board)
        if lock_err:
            return SaveProblem(tr("{lock_err}.\n패턴을 고치거나 모두 지운 뒤 다시 저장하세요.", lock_err=lock_err))
        size = self.blob_size()
        if size > capacity:
            msg = tr("설정 크기({size}바이트)가 장치 용량({capacity}바이트)을 넘습니다.", size=size, capacity=capacity)
            if nickname_area:
                msg += (tr("\n펌웨어 1.7.3부터 설정 영역 일부(512바이트)를 키 별명에 씁니다. 문자열을 줄인 뒤 저장하세요."))
            return SaveProblem(msg)
        return None
