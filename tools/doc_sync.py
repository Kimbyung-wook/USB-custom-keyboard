"""Cross-check docs/REQUIREMENTS.md against docs/VERIFY_LOG.md (실기 확인 기록).

Shared by tools/gen_docs.py (the `verify_matrix` region), tests/gui/test_docs.py
(the pytest checks) and tools/doc_check.py (the pre-commit report). Pure text
parsing with regular expressions; nothing here is generated code.

VERIFY_LOG.md holds one table under `## 기록`:

    | 날짜 | 보드 | REQ | 범위 | 결과 | 근거 |

- 날짜: YYYY-MM-DD, or `이전` when an older check's date is unknown
- 보드: a board name of gui/core/boards.py (MK6K1NL, SAYO_3X3 …)
- REQ: one `REQ-XXX-NN`, or several joined by `, `
- 결과: 통과 | 실패 | 부분
- 범위·근거: free text (UID, firmware version, source …)

The file is written by the doc session; this module only reads it, and treats
it as absent (no rows, no problems) until it exists.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import repo_facts as rf  # noqa: E402
from gui.core import boards  # noqa: E402

REQUIREMENTS = rf.ROOT / "docs" / "REQUIREMENTS.md"
VERIFY_LOG = rf.ROOT / "docs" / "VERIFY_LOG.md"

RESULTS = ("통과", "부분", "실패")
MARK = {"통과": "✅", "부분": "◐", "실패": "❌"}
# Results cross-checked against the status cell (실패 is recorded but not matched)
CHECKED = ("통과", "부분")

REQ_ID = re.compile(r"REQ-[A-Z]+-\d+")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")
# Generated regions (e.g. the verify_matrix table) also have REQ-prefixed rows;
# drop them so requirement_status() reads only the authored requirement tables.
GEN_REGION = re.compile(r"<!-- gen:[\w-]+ -->.*?<!-- /gen:[\w-]+ -->", re.S)
# A status cell's segments are separated by " · "; only the first counts (below).
SEP = " · "


def board_names() -> list[str]:
    """The supported board names, in gui/core/boards.py order."""
    return [b.name for b in boards.BOARDS]


def board_in(text: str, board: str) -> bool:
    """Whether a status cell mentions a board, by full name or (for SAYO_* boards)
    its short form used in REQUIREMENTS.md, e.g. SAYO_2B3 also as "2B3"."""
    if board in text:
        return True
    if board.startswith("SAYO_"):
        return re.search(rf"(?<![0-9A-Za-z_]){re.escape(board[5:])}", text) is not None
    return False


# ---- REQUIREMENTS.md ---------------------------------------------------------

def requirement_status() -> dict[str, str]:
    """REQ id -> its status cell (the last table column), in file order."""
    out: dict[str, str] = {}
    for line in GEN_REGION.sub("", rf.text(REQUIREMENTS)).splitlines():
        if not line.startswith("| REQ-"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        m = REQ_ID.match(cells[0])
        if m and len(cells) >= 2:
            out[m.group(0)] = cells[-1]
    return out


def requirement_ids() -> set[str]:
    return set(requirement_status())


def claimed(names: list[str]) -> tuple[set[tuple[str, str]], list[str]]:
    """({(REQ, board)} confirmed, [REQ whose confirm names no board]).

    Only the first segment of a status (before the first " · ") counts, and only
    when it is a 확인/기판 확인됨 cell (DOC_SYNC.md 5). Every supported board name
    in that first segment is a confirmed board; names in a later segment
    ('· SAYO_2X6 확인 전', '· … 같은 코드') are deliberately excluded. A first
    segment that confirms but names no board (a bare '기판 확인됨') is only a
    warning: there is no board to cross-check."""
    confirmed: set[tuple[str, str]] = set()
    bare: list[str] = []
    for req, status in requirement_status().items():
        seg0 = status.split(SEP)[0]
        if not (seg0.startswith("기판 확인됨") or seg0.startswith("확인(")):
            continue
        found = [b for b in names if board_in(seg0, b)]
        for b in found:
            confirmed.add((req, b))
        if not found:
            bare.append(req)
    return confirmed, bare


# ---- VERIFY_LOG.md -----------------------------------------------------------

def verify_rows() -> list[dict]:
    """The `기록` table rows as dicts {date, board, reqs, scope, result, note}.
    Empty when docs/VERIFY_LOG.md is absent."""
    if not VERIFY_LOG.exists():
        return []
    rows = []
    for line in rf.text(VERIFY_LOG).splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 6:
            continue
        date, board, reqs, scope, result, note = cells
        if date == "날짜" or set(date) <= set("-:"):   # header or |---|--- separator
            continue
        rows.append({"date": date, "board": board,
                     "reqs": [m.group(0) for m in REQ_ID.finditer(reqs)],
                     "scope": scope, "result": result, "note": note})
    return rows


# ---- cross-checks ------------------------------------------------------------

def problems() -> tuple[list[str], list[str]]:
    """(hard problems, warnings). Both empty while VERIFY_LOG.md is absent.

    DOC_SYNC.md 5-3 cross-check, both directions on the status cell's first
    segment (before the first " · "): (a) malformed rows, (b) a first-segment
    확인/기판 확인됨 board with no 통과/부분 row, (c) a 통과/부분 row whose board is
    not in that REQ's first-segment 확인 boards. 실패 rows are not matched.
    Warnings: a bare 기판 확인됨 that names no board, so it cannot be cross-checked."""
    if not VERIFY_LOG.exists():
        return [], []
    names = board_names()
    ids = requirement_ids()
    rows = verify_rows()
    hard: list[str] = []
    warn: list[str] = []

    # (a) each row is well formed
    for r in rows:
        tag = f"{r['date']} {r['board']} {','.join(r['reqs']) or '?'}"
        if r["date"] != "이전" and not DATE.match(r["date"]):
            hard.append(f"VERIFY_LOG: 날짜 형식 아님: {tag}")
        if r["board"] not in names:
            hard.append(f"VERIFY_LOG: 보드 이름 아님: {tag}")
        if not r["reqs"]:
            hard.append(f"VERIFY_LOG: REQ 없음: {tag}")
        for req in r["reqs"]:
            if req not in ids:
                hard.append(f"VERIFY_LOG: REQUIREMENTS에 없는 REQ {req}: {tag}")
        if r["result"] not in RESULTS:
            hard.append(f"VERIFY_LOG: 결과 값 아님 '{r['result']}': {tag}")

    # 통과·부분 rows (실패 is not matched); whole-key (REQ, board)
    passed = {(req, r["board"]) for r in rows if r["result"] in CHECKED for req in r["reqs"]}

    # confirmed = (REQ, board) named in a status cell's first segment
    confirmed, bare = claimed(names)

    # (b) every first-segment 확인 board is backed by a 통과/부분 row
    for req, b in sorted(confirmed):
        if (req, b) not in passed:
            hard.append(f"REQUIREMENTS: {req} {b} 확인 주장에 VERIFY_LOG 통과/부분 기록 없음")
    warn += [f"REQUIREMENTS: {req} '기판 확인됨'에 보드 이름이 없어 VERIFY_LOG와 대조 못 함"
             for req in sorted(set(bare))]

    # (c) every 통과/부분 row is reflected in the status cell's first segment
    for req, b in sorted(passed):
        if (req, b) not in confirmed:
            hard.append(f"VERIFY_LOG: {req} {b} 통과/부분인데 REQUIREMENTS 상태 첫 조각 확인 보드에 없음")

    return hard, warn


# ---- the verify_matrix region (REQ × board, last result + date) --------------

def date_key(date: str) -> str:
    """Sort key for a VERIFY_LOG date: "이전" (date unknown) comes before any
    YYYY-MM-DD. Plain string order would put the Hangul "이전" after every date."""
    return "" if date == "이전" else date


def verify_matrix() -> str:
    names = board_names()
    rows = verify_rows()
    order = list(requirement_status())            # REQ ids in REQUIREMENTS order
    seen = {req for r in rows for req in r["reqs"]}
    reqs = [req for req in order if req in seen] + sorted(seen - set(order))

    # last (latest date) result per (REQ, board); "이전" sorts before any date
    last: dict[tuple[str, str], dict] = {}
    for r in rows:
        for req in r["reqs"]:
            key = (req, r["board"])
            if key not in last or date_key(r["date"]) >= date_key(last[key]["date"]):
                last[key] = r

    head = ["REQ", *names]
    body = []
    for req in reqs:
        cells = [req]
        for b in names:
            r = last.get((req, b))
            cells.append(f"{MARK.get(r['result'], '')} {r['date']}".strip() if r else "")
        body.append(cells)
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    lines += ["| " + " | ".join(c) + " |" for c in body]
    return "\n".join(lines)
