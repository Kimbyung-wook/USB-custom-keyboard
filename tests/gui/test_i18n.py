# 요구사항(docs/REQUIREMENTS.md): REQ-GUI-14 (새 항목, 문서 세션이 추가)
"""Screen language from language packs (gui/lang/*.json, gui/core/i18n.py).

- the built-in packs (ko, en, zh_CN, ja) translate every text, with no
  placeholder the Korean text does not fill and nothing left over
- any other pack found is checked for form and placeholders (missing texts: warning)
- a pack added in a folder shows in the menu; a broken one is skipped
- no Korean text skips tr()
- the language combo box switches the main window at once and remembers it
"""
from __future__ import annotations

import ast
import json
import pathlib
import re
import warnings

import pytest

from gui.core import i18n, lang_keys

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUI = ROOT / "gui"
HANGUL = re.compile("[가-힣]")
TRANSLATED = [c for c in i18n.BUILT_IN if c != i18n.DEFAULT]

# Korean literals that are not shown as they are:
# - verb endings / particles picking a text (boards._PLUG_IN, _SWITCH_ON, _object, reenter_boot("세요"))
# - "한국어": the Korean pack's own name
# - module-level pieces joined into board texts (checked as whole texts: lang_keys.board_texts())
NOT_SHOWN = {"을", "를", "기", "고", "면", "세요", "한국어",
             "블루투스 슬롯 1·2·3. ", "블루투스 연결 슬롯 1·2·3. ", " (보류: 복구 불가)"}
# Developer command lines stay Korean (user 2026-12-07)
DEV_CLI = {("gui/core/hidboot.py", "main"), ("gui/ui/app.py", "main"), ("gui/core/lang_keys.py", "main")}


@pytest.fixture(scope="module")
def texts():
    return lang_keys.all_texts()


@pytest.fixture(autouse=True)
def korean_after():
    yield
    i18n.set_language(i18n.DEFAULT)


def test_built_in_packs_load():
    assert not i18n.load_problems, i18n.load_problems
    assert list(i18n.languages())[:4] == list(i18n.BUILT_IN)
    for code in i18n.BUILT_IN:
        pack = i18n.read_pack(i18n.BUNDLED_DIR / f"{code}.json")
        assert pack.code == code and pack.name


@pytest.mark.parametrize("code", TRANSLATED)
def test_built_in_pack_complete(code, texts):
    result = lang_keys.check_pack(i18n.read_pack(i18n.BUNDLED_DIR / f"{code}.json"), texts)
    assert not result["missing"], f"{code}: 번역 없음 {len(result['missing'])}개, 예: {result['missing'][:5]}"
    assert not result["unused"], f"{code}: 쓰지 않는 번역 {result['unused'][:5]}"
    assert not result["placeholders"], f"{code}: 자리표시자 불일치 {result['placeholders'][:5]}"


def test_other_packs_form(texts):
    """Packs added beside the exe or in the user folder: form and placeholders
    must be right; missing texts are only a warning (they show Korean)."""
    for code, pack in i18n.PACKS.items():
        if code in i18n.BUILT_IN:
            continue
        result = lang_keys.check_pack(pack, texts)
        assert not result["placeholders"], f"{pack.path}: 자리표시자 불일치 {result['placeholders'][:5]}"
        if result["missing"]:
            warnings.warn(f"{pack.path}: 번역 없음 {len(result['missing'])}개 (한국어로 보임)")


def test_new_pack_file_adds_language(tmp_path):
    (tmp_path / "de.json").write_text(json.dumps(
        {"code": "de", "name": "Deutsch", "text": {"연결": "Verbinden", "노브 {value}": "Drehknopf {value}",
                                                   "장치에 저장": ""}}), encoding="utf-8")
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    (tmp_path / "noname.json").write_text('{"code": "xx"}', encoding="utf-8")
    packs, problems = i18n.load_packs([i18n.BUNDLED_DIR, tmp_path])
    assert packs["de"].name == "Deutsch" and set(i18n.BUILT_IN) <= set(packs)
    assert len(problems) == 2 and "xx" not in packs
    saved = i18n.PACKS
    i18n.PACKS = packs
    try:
        assert "de" in i18n.languages()
        i18n.set_language("de")
        assert i18n.tr("연결") == "Verbinden"
        assert i18n.tr("노브 {value}", value=2) == "Drehknopf 2"
        assert i18n.tr("장치에 저장") == "장치에 저장"          # empty: Korean
        assert i18n.tr("새로고침") == "새로고침"                # missing: Korean
        assert i18n.from_locale("de_AT") == "de"
    finally:
        i18n.set_language(i18n.DEFAULT)
        i18n.PACKS = saved


def test_later_folder_replaces_pack(tmp_path):
    (tmp_path / "en.json").write_text(json.dumps({"code": "en", "name": "English (mine)", "text": {}}),
                                      encoding="utf-8")
    packs, _ = i18n.load_packs([i18n.BUNDLED_DIR, tmp_path])
    assert packs["en"].name == "English (mine)"


def test_bad_translation_falls_back():
    saved = i18n.PACKS
    i18n.PACKS = {**saved, "t": i18n.LanguagePack("t", "T", {"노브 {value}": "knob {nope}"})}
    try:
        i18n.set_language("t")
        assert i18n.tr("노브 {value}", value=1) == "노브 1"      # does not stop the program
    finally:
        i18n.set_language(i18n.DEFAULT)
        i18n.PACKS = saved


def test_every_korean_text_goes_through_tr():
    """Korean literals outside tr()/N_() would stay Korean in every language."""
    left = []
    for path in sorted(GUI.rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {ch: node for node in ast.walk(tree) for ch in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and HANGUL.search(node.value)):
                continue
            if node.value in NOT_SHOWN or isinstance(parents.get(node), ast.Expr):   # docstring
                continue
            q, inside, func = node, False, None
            while q in parents:
                q = parents[q]
                if isinstance(q, ast.Call) and getattr(q.func, "id", "") in ("tr", "N_"):
                    inside = True
                if isinstance(q, ast.FunctionDef) and func is None:
                    func = q.name
            if not inside and (rel, func) not in DEV_CLI:
                left.append(f"{rel}:{node.lineno} {node.value[:30]!r}")
    assert not left, "tr() 밖의 한국어: " + ", ".join(left[:8])


def test_template_keeps_translations(texts):
    pack = i18n.LanguagePack("de", "Deutsch", {"연결": "Verbinden", "옛 문장": "alt"})
    t = lang_keys.template(pack, texts)
    assert t["code"] == "de" and t["name"] == "Deutsch"
    assert t["text"]["연결"] == "Verbinden" and "옛 문장" not in t["text"]
    assert set(t["text"]) == set(texts) and t["text"]["새로고침"] == ""


def test_tr_lookup_and_format():
    i18n.set_language("en")
    assert i18n.tr("연결") != "연결"
    assert i18n.tr("없는 문장 {n}", n=3) == "없는 문장 3"   # missing: Korean as it is
    i18n.set_language("xx")                                  # unknown: Korean
    assert i18n.language() == "ko" and i18n.tr("연결") == "연결"


def test_from_locale():
    assert i18n.from_locale("ko_KR") == "ko"
    assert i18n.from_locale("ja_JP") == "ja"
    assert i18n.from_locale("zh_TW") == "zh_CN"
    assert i18n.from_locale("zh-Hans-CN") == "zh_CN"
    assert i18n.from_locale("de_DE") == "en"
    assert i18n.from_locale("") == "en"


def test_listener_of_dead_object_dropped():
    class Owner:
        calls = 0

        def changed(self, _lang):
            Owner.calls += 1

    owner = Owner()
    i18n.on_change(owner.changed)
    i18n.set_language("en")
    del owner
    i18n.set_language("zh_CN")
    assert Owner.calls == 1


# ---------------------------------------------------------------- main window
PySide6 = pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gui.core import protocol as p  # noqa: E402
from gui.core.transport import MockDevice  # noqa: E402
from gui.ui import app as app_mod  # noqa: E402
from gui.ui.app import MainWindow, SAMPLE_SLOTS, make_mock_connector  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def settings(tmp_path):
    return QSettings(str(tmp_path / "gui.ini"), QSettings.IniFormat)


@pytest.fixture
def win(qapp, settings):
    w = MainWindow(make_mock_connector(MockDevice(storage=p.encode_blob(SAMPLE_SLOTS))),
                   auto_reconnect=False, settings=settings)
    w.show()
    yield w
    w.close()


def _texts(win):
    return (win.windowTitle(), win.save_btn.text(), win.conn_label.text(), win.editor.title(),
            win.capacity_bar.format(), win.lock_editor.title())


def test_starts_in_korean(win):
    assert i18n.language() == "ko"
    assert win.save_btn.text() == "장치에 저장"
    combo = win.language_combo
    assert combo.currentData() == "ko" and combo.currentText() == "한국어"
    assert [combo.itemText(i) for i in range(4)] == [i18n.PACKS[c].name for c in i18n.BUILT_IN]
    assert win.menuBar().actions() == []           # the combo box only, no menu


@pytest.mark.parametrize("lang", TRANSLATED)
def test_combo_switches_at_once(win, settings, lang):
    win.connect_device()
    ko = _texts(win)
    combo = win.language_combo
    combo.setCurrentIndex(combo.findData(lang))
    combo.activated.emit(combo.currentIndex())    # as when picked
    assert i18n.language() == lang
    assert settings.value(i18n.SETTINGS_KEY) == lang
    for before, after in zip(ko, _texts(win)):
        assert before != after and not HANGUL.search(after), (before, after)
    assert win.save_btn.text() == i18n.PACKS[lang].text["장치에 저장"]
    assert combo.currentData() == lang
    combo.activated.emit(combo.findData("ko"))    # and back
    assert _texts(win) == ko and combo.currentData() == "ko"


def test_combo_follows_switch_elsewhere(win):
    """Switched another way (startup, another window): the combo box shows it."""
    i18n.set_language("ja")
    assert win.language_combo.currentText() == i18n.PACKS["ja"].name


def test_startup_language(settings):
    assert app_mod.startup_language(settings, "ko_KR") == "ko"
    assert app_mod.startup_language(settings, "ja_JP") == "ja"
    assert app_mod.startup_language(settings, "zh_CN") == "zh_CN"
    assert app_mod.startup_language(settings, "en_US") == "en"
    settings.setValue(i18n.SETTINGS_KEY, "zh_CN")
    assert app_mod.startup_language(settings, "en_US") == "zh_CN"    # the saved one wins
    settings.setValue(i18n.SETTINGS_KEY, "gone")                     # its pack removed
    assert app_mod.startup_language(settings, "ja_JP") == "ja"
