"""Screen language from language packs (no Qt).

Every text the user sees goes through ``tr()``: the Korean text is the key,
a language pack maps it to its language, and anything missing stays Korean
(so a half-done pack still runs). Placeholders are ``str.format`` names:
``tr("설정 크기({size}바이트)", size=n)``; without arguments the text is
returned as it is (so "{ENTER}" in a plain text needs no escaping).

Texts kept in module constants (they are made once, at import) are marked
with ``N_()`` and translated where they are shown: ``tr(CONSTANT)``.

Language packs (user 2026-12-07): one JSON file per language,
``{"code": "ja", "name": "日本語", "text": {"한국어 원문": "訳", ...}}``.
They are read from these folders, a later one replacing a pack of the same code:
  1. gui/lang/ (bundled: ko, en, zh_CN, ja)
  2. lang/ beside the exe (frozen build only)
  3. the user folder: %APPDATA%/MacroKeyboard/lang (elsewhere ~/.config/MacroKeyboard/lang)
A new file there adds a language to the menu; nothing in the code changes.
A file that cannot be read is skipped (``load_problems``).

The language changes at once (user 2026-12-07): ``set_language()`` calls the
listeners added with ``on_change()``; the windows put their texts in again.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import weakref
from dataclasses import dataclass, field
from typing import Callable

DEFAULT = "ko"
SETTINGS_KEY = "ui/language"
BUNDLED_DIR = pathlib.Path(__file__).resolve().parent.parent / "lang"
# Packs that must translate every text (tests/gui/test_i18n.py); also the menu order
BUILT_IN = ("ko", "en", "zh_CN", "ja")


@dataclass
class LanguagePack:
    code: str
    name: str                      # shown in the menu, in its own language
    text: dict[str, str] = field(default_factory=dict)
    path: pathlib.Path | None = None


def pack_dirs() -> list[pathlib.Path]:
    """Folders searched for packs, in order (later ones win)."""
    dirs = [BUNDLED_DIR]
    if getattr(sys, "frozen", False):
        dirs.append(pathlib.Path(sys.executable).resolve().parent / "lang")
    base = os.environ.get("APPDATA")
    dirs.append((pathlib.Path(base) if base else pathlib.Path.home() / ".config") / "MacroKeyboard" / "lang")
    return dirs


def read_pack(path: pathlib.Path) -> LanguagePack:
    """One pack file; ValueError (with the reason) when it is not one."""
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"{path.name}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: not a JSON object")
    code, name, text = data.get("code"), data.get("name"), data.get("text", {})
    if not isinstance(code, str) or not code or not isinstance(name, str) or not name:
        raise ValueError(f'{path.name}: needs "code" and "name"')
    if not isinstance(text, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                             for k, v in text.items()):
        raise ValueError(f'{path.name}: "text" must map strings to strings')
    # An empty translation would blank the text: keep Korean for it
    return LanguagePack(code, name, {k: v for k, v in text.items() if v}, path)


def load_packs(dirs: list[pathlib.Path] | None = None) -> tuple[dict[str, LanguagePack], list[str]]:
    """(packs by code, problems); Korean is always there."""
    packs = {DEFAULT: LanguagePack(DEFAULT, "한국어")}
    problems = []
    for d in dirs if dirs is not None else pack_dirs():
        if not d.is_dir():
            continue
        for path in sorted(d.glob("*.json")):
            try:
                pack = read_pack(path)
            except ValueError as e:
                problems.append(str(e))
                continue
            packs[pack.code] = pack
    return packs, problems


PACKS, load_problems = load_packs()
_current = DEFAULT
# Weak references: a closed window does not stay alive (or get called) for its listener
_listeners: list[weakref.ref] = []


def languages() -> dict[str, str]:
    """code -> name for the menu: the built-in order, then the others by code."""
    order = {c: i for i, c in enumerate(BUILT_IN)}
    codes = sorted(PACKS, key=lambda c: (order.get(c, len(order)), c))
    return {c: PACKS[c].name for c in codes}


def N_(text: str) -> str:
    """Marks a text for translation where it is shown (module constants)."""
    return text


def tr(text: str, **kw) -> str:
    """The text in the current language, with ``{name}`` filled from ``kw``.
    A translation that does not fit its arguments falls back to Korean."""
    out = PACKS[_current].text.get(text, text) if text else text
    if not kw:
        return out
    try:
        return out.format(**kw)
    except (KeyError, IndexError, ValueError):
        return text.format(**kw)


def language() -> str:
    return _current


def set_language(lang: str) -> None:
    """Switch the language and tell every listener (no-op when unchanged)."""
    global _current
    if lang not in PACKS:
        lang = DEFAULT
    if lang == _current:
        return
    _current = lang
    for ref in list(_listeners):
        fn = ref()
        if fn is None:
            _drop(ref)
            continue
        try:
            fn(lang)
        except RuntimeError:     # its Qt window is already deleted
            _drop(ref)


def _drop(ref: weakref.ref) -> None:
    if ref in _listeners:
        _listeners.remove(ref)


def on_change(fn: Callable[[str], None]) -> Callable[[], None]:
    """Call ``fn(lang)`` after each switch, as long as ``fn`` (a bound method:
    its object) lives; returns a function that stops it."""
    ref = weakref.WeakMethod(fn) if hasattr(fn, "__self__") else weakref.ref(fn)
    _listeners.append(ref)
    return lambda: _drop(ref)


def from_locale(name: str) -> str:
    """The language for a system locale name ("ko_KR", "ja_JP", "zh_TW", "en_US" ...):
    a pack for it (whole name, then the language part; any Chinese → zh_CN),
    else English."""
    low = (name or "").replace("-", "_").lower()
    by_lower = {c.lower(): c for c in PACKS}
    for code in (low, low.split("_")[0]):
        if code in by_lower:
            return by_lower[code]
    if low.startswith("zh") and "zh_CN" in PACKS:
        return "zh_CN"
    return "en" if "en" in PACKS else DEFAULT
