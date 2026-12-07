"""Every text a language pack translates, and a pack template for translators.

    uv run python -m gui.core.lang_keys ja                 # 빠진 문장만 보기
    uv run python -m gui.core.lang_keys ja -o ja.json      # 팩 틀 만들기/채우기

The texts are the literal first arguments of ``tr()`` / ``N_()`` in gui/ and
the board texts as BoardSpec keeps them (some are joined at import). The
template keeps the pack's existing translations, leaves the missing ones
empty (an empty one shows Korean) and drops texts the program no longer uses.
"""
from __future__ import annotations

import argparse
import ast
import json
import pathlib
import string
import sys

from . import boards, i18n

GUI = pathlib.Path(__file__).resolve().parent.parent


def source_texts() -> dict[str, str]:
    """Literal first arguments of tr() / N_() in gui/ -> "file:line"."""
    found: dict[str, str] = {}
    for path in sorted(GUI.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("tr", "N_") and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.setdefault(node.args[0].value,
                                 f"{path.relative_to(GUI.parent).as_posix()}:{node.lineno}")
    return found


def board_texts() -> set[str]:
    out = set()
    for spec in boards.ALL_BOARDS:
        out.update(t for t in (spec.description, spec.factory_boot, spec.boot_text, spec.boot_led) if t)
        for name, text in spec.leds:
            out.update((name, text))
    return out


def all_texts() -> dict[str, str]:
    """Every text to translate -> where it is used, in source order."""
    texts = source_texts()
    for t in sorted(board_texts() - set(texts)):
        texts[t] = "gui/core/boards.py (BoardSpec)"
    return texts


def fields(text: str) -> set[str] | None:
    """The str.format field names, None when it is not a format text."""
    try:
        return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}
    except ValueError:
        return None


def check_pack(pack: i18n.LanguagePack, texts: dict[str, str] | None = None) -> dict[str, list[str]]:
    """{"missing": [...], "unused": [...], "placeholders": [...]}: texts without a
    translation, translations of texts no longer used, and translations whose
    {name} fields are not among the Korean text's (or break the format)."""
    texts = all_texts() if texts is None else texts
    bad = []
    for ko, out in pack.text.items():
        src, dst = fields(ko), fields(out)
        if (src is None) != (dst is None) or (src is not None and not dst <= src):
            bad.append(ko)
    return {"missing": [t for t in texts if t not in pack.text],
            "unused": sorted(set(pack.text) - set(texts)),
            "placeholders": bad}


def template(pack: i18n.LanguagePack, texts: dict[str, str] | None = None) -> dict:
    texts = all_texts() if texts is None else texts
    return {"code": pack.code, "name": pack.name,
            "text": {t: pack.text.get(t, "") for t in texts}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="언어팩 검사·틀 만들기")
    ap.add_argument("code", help="언어 코드 (예: ja, de). 없는 언어면 새 틀")
    ap.add_argument("--name", help="메뉴에 보일 이름 (새 언어, 예: Deutsch)")
    ap.add_argument("-o", "--output", help="이 파일에 팩 틀을 씀 (기존 번역 유지, 빠진 것은 빈 문자열)")
    args = ap.parse_args(argv)
    pack = i18n.PACKS.get(args.code) or i18n.LanguagePack(args.code, args.name or args.code)
    if args.name:
        pack.name = args.name
    texts = all_texts()
    if args.output:
        pathlib.Path(args.output).write_text(
            json.dumps(template(pack, texts), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    result = check_pack(pack, texts)
    print(f"{pack.code} ({pack.name}): 문장 {len(texts)}개, 번역 {len(texts) - len(result['missing'])}개, "
          f"빠짐 {len(result['missing'])}개, 안 쓰는 번역 {len(result['unused'])}개, "
          f"자리표시자 오류 {len(result['placeholders'])}개")
    if not args.output:
        for t in result["missing"]:
            print(f"  빠짐: {texts[t]}  {t!r}")
    for t in result["placeholders"]:
        print(f"  자리표시자: {t!r}")
    return 1 if result["placeholders"] else 0


if __name__ == "__main__":
    sys.exit(main())
