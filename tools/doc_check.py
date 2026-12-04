"""Pre-commit documentation-sync report (read-only; changes nothing).

  uv run python tools/doc_check.py [--memory <메모리 폴더>]

Reports, in Korean, with OK / 주의 per item:
- git 상태: uncommitted files and the role that owns each (CLAUDE.md 역할)
- CHANGELOG.md 미출시의 미반영(☐) 항목
- gen_docs 생성 구역이 최신인지 (tools/gen_docs.py --check)
- VERIFY_LOG.md ↔ REQUIREMENTS.md 대조 (tools/doc_sync.py)
- docs/WORK_TIME.md 집계 날짜가 마지막 커밋보다 오래됐는지
- --memory 를 주면 메모리 other-keyboards.md 의 modified 날짜가 오래됐는지

Exit code 1 when there is any 주의, else 0. It does not run pytest; run that
separately. Self-tested by tests/gui/test_doc_check.py.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import doc_sync  # noqa: E402
import gen_docs  # noqa: E402
import repo_facts as rf  # noqa: E402

ROOT = rf.ROOT
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# tests/gui/ is GUI's, except these tool·firmware checks owned by the 펌웨어(도구) role
TOOL_TEST_FILES = ("test_docs.py", "test_consistency.py", "test_doc_check.py",
                   "test_host_firmware.py", "test_dongle_host.py")


def owner(path: str) -> str:
    """The role that owns a repository path (CLAUDE.md 역할), a rough hint."""
    p = path.replace("\\", "/")
    base = p.rsplit("/", 1)[-1]
    if base == "macro-keyboard.json":
        return "사용자 파일, 커밋 안 함"
    if p.endswith(".md") or p.startswith("docs/images/"):
        return "문서"
    if p.startswith("gui/"):
        return "GUI"
    if p.startswith("tests/gui/"):
        return "펌웨어" if base in TOOL_TEST_FILES else "GUI"
    if p.startswith(("firmware/", "tools/", "tests/hw")):
        return "펌웨어"
    return "PM"


def changelog_todos(text: str) -> list[str]:
    """CHANGELOG.md 미출시 items still marked 미반영(☐), without the 양식 규칙 example."""
    m = re.search(r"^## 미출시\s*$(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        return []
    return [line.strip() for line in m.group(1).splitlines()
            if line.startswith("- [") and line.rstrip().endswith("반영: ☐")]


def work_time_date(text: str) -> str | None:
    """The 'YYYY-MM-DD 집계' date on line 3 of docs/WORK_TIME.md."""
    m = re.search(r"(\d{4}-\d{2}-\d{2})\s*집계", text)
    return m.group(1) if m else None


def memory_modified(text: str) -> str | None:
    """The frontmatter 'modified: YYYY-MM-DD...' date of a memory file."""
    m = re.search(r"^\s*modified:\s*(\d{4}-\d{2}-\d{2})", text, re.M)
    return m.group(1) if m else None


# ---- git (only here; the pure functions above stay testable without a repo) --

def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8").stdout


def last_commit_date() -> str:
    return git("log", "-1", "--format=%cd", "--date=short").strip()


def commits_since(date: str) -> int:
    out = git("rev-list", "--count", f"--since={date} 23:59:59", "HEAD").strip()
    return int(out) if out.isdigit() else 0


# ---- the report --------------------------------------------------------------

def run(memory: Path | None = None, out=print) -> int:
    warnings = 0

    def item(ok: bool, head: str, *detail: str) -> None:
        nonlocal warnings
        warnings += not ok
        out(f"[{'OK' if ok else '주의'}] {head}")
        for d in detail:
            out(f"    {d}")

    # 1) git: uncommitted files and their owner
    changed = [line[3:].strip().strip('"') for line in git("status", "--porcelain").splitlines() if line.strip()]
    item(not changed, f"커밋 안 된 파일 {len(changed)}개",
         *[f"{p}  ({owner(p)})" for p in changed])

    commit_date = last_commit_date()

    # 2) CHANGELOG 미출시 ☐
    cl = ROOT / "CHANGELOG.md"
    todos = changelog_todos(cl.read_text(encoding="utf-8")) if cl.exists() else []
    item(not todos, f"CHANGELOG 미출시 미반영(☐) {len(todos)}개", *[t[:90] for t in todos])

    # 3) gen_docs 생성 구역
    try:
        _, stale = gen_docs.process(write=False, out=lambda *_: None)
        item(not stale, "생성 구역(gen_docs) 최신",
             *([f"오래됨: {', '.join(stale)} (uv run python tools/gen_docs.py)"] if stale else []))
    except KeyError as e:
        item(False, "생성 구역(gen_docs) 오류", str(e.args[0]))

    # 4) VERIFY_LOG ↔ REQUIREMENTS
    if not doc_sync.VERIFY_LOG.exists():
        item(True, "실기 확인 기록(VERIFY_LOG) 없음: 검사 건너뜀")
    else:
        hard, warn = doc_sync.problems()
        item(not hard, f"VERIFY_LOG 대조 문제 {len(hard)}개", *hard)
        if warn:
            out(f"    참고: 보드 이름 없는 '기판 확인됨' {len(warn)}개(실패 아님)")
            for w in warn:
                out(f"      - {w}")

    # 5) WORK_TIME 집계 날짜
    wt = ROOT / "docs" / "WORK_TIME.md"
    wt_date = work_time_date(wt.read_text(encoding="utf-8")) if wt.exists() else None
    if wt_date and commit_date and wt_date < commit_date:
        item(False, "WORK_TIME 집계 날짜가 마지막 커밋보다 오래됨",
             f"집계 {wt_date} < 마지막 커밋 {commit_date}, 그 뒤 커밋 {commits_since(wt_date)}개")
    else:
        item(True, f"WORK_TIME 집계 날짜 {wt_date or '?'}")

    # 6) memory (optional)
    if memory is not None:
        mem = memory / "other-keyboards.md"
        mod = memory_modified(mem.read_text(encoding="utf-8")) if mem.exists() else None
        if mod and commit_date and mod < commit_date:
            item(False, "메모리 other-keyboards modified 날짜가 마지막 커밋보다 오래됨",
                 f"modified {mod} < 마지막 커밋 {commit_date}")
        elif mod:
            item(True, f"메모리 other-keyboards modified {mod}")
        else:
            item(True, "메모리 other-keyboards modified 날짜 없음")

    out(f"\n주의 {warnings}개")
    return 1 if warnings else 0


def utf8_stream(stream):
    """Make a text stream emit UTF-8, replacing what it cannot encode, so the
    ☐/✅/◐ report does not die with UnicodeEncodeError on a cp949 console
    (Git Bash, PYTHONIOENCODING unset). A stream with no reconfigure is left
    as is. Returns the stream."""
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    return stream


def main(argv: list[str]) -> int:
    utf8_stream(sys.stdout)
    utf8_stream(sys.stderr)
    memory = None
    if "--memory" in argv:
        memory = Path(argv[argv.index("--memory") + 1])
    return run(memory)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
