# 요구사항(docs/REQUIREMENTS.md): 없음 (도구 자체 시험)
"""tools/doc_check.py pure helpers (no git, no files)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import doc_check  # noqa: E402


def test_owner():
    assert doc_check.owner("gui/core/boards.py") == "GUI"
    assert doc_check.owner("docs/MANUAL.md") == "문서"
    assert doc_check.owner("docs/images/editor.png") == "문서"
    assert doc_check.owner("firmware/macro_keyboard/src/config.h") == "펌웨어"
    assert doc_check.owner("tools/gen_docs.py") == "펌웨어"
    assert doc_check.owner("tests/hw/ch573/test_ch573/README.md") == "문서"   # .md wins
    assert doc_check.owner("tests/hw/ch573/x.c") == "펌웨어"
    assert doc_check.owner("macro-keyboard.json") == "사용자 파일, 커밋 안 함"
    assert doc_check.owner("pyproject.toml") == "PM"
    assert doc_check.owner(r"gui\ui\main.py") == "GUI"               # backslashes too
    # tests/gui/ is GUI's, except the tool·firmware checks
    assert doc_check.owner("tests/gui/test_boards.py") == "GUI"
    assert doc_check.owner("tests/gui/test_docs.py") == "펌웨어"
    assert doc_check.owner("tests/gui/test_doc_check.py") == "펌웨어"
    assert doc_check.owner(r"tests\gui\test_consistency.py") == "펌웨어"  # backslashes too


def test_utf8_stream():
    class Fake:
        def __init__(self):
            self.args = None

        def reconfigure(self, encoding, errors):
            self.args = (encoding, errors)

    s = Fake()
    assert doc_check.utf8_stream(s) is s
    assert s.args == ("utf-8", "replace")
    # a stream without reconfigure is returned unchanged, no error
    plain = object()
    assert doc_check.utf8_stream(plain) is plain


def test_changelog_todos():
    text = (
        "# 변경 기록\n\n### 양식 규칙\n\n```\n- [영역] 예시 — 문서 영향: x — 반영: ☐\n```\n\n"
        "## 미출시\n\n"
        "- [도구] 한 일 — 문서 영향: docs/A.md — 반영: ☐\n"
        "- [GUI] 다른 일 — 문서 영향: 없음 — 반영: ☑\n"
        "- [문서] 또 — 문서 영향: docs/B.md — 반영: ☐\n\n"
        "## 1.7.2 (2026-11-10)\n\n"
        "- [펌웨어] 지난 일 — 문서 영향: docs/C.md — 반영: ☐\n"   # released section: ignored
    )
    todos = doc_check.changelog_todos(text)
    assert len(todos) == 2
    assert todos[0].startswith("- [도구]")
    assert todos[1].startswith("- [문서]")
    assert all("☐" in t for t in todos)


def test_changelog_todos_none():
    assert doc_check.changelog_todos("# 변경 기록\n\n## 미출시\n\n- 없음\n") == []


def test_work_time_date():
    assert doc_check.work_time_date("- 오래된 순. 2026-11-24 집계\n") == "2026-11-24"
    assert doc_check.work_time_date("집계 없음") is None


def test_memory_modified():
    fm = "---\nname: x\nmetadata:\n  modified: 2026-11-24T09:00:00.000Z\n---\n본문"
    assert doc_check.memory_modified(fm) == "2026-11-24"
    assert doc_check.memory_modified("본문뿐") is None
