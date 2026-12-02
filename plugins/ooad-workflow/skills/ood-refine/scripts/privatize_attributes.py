# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""把主圖 ood-<主題>.puml 範圍內沒有可見度的屬性改成私有（診斷表「屬性不是私有的」），編一個 R#。
範圍和 refine_scope.py 相同：沒有給 --base、--changed 與 --element 時是整張圖，否則是和快照相比改過的元素與送回的發現指到的 S#、元素；
照 Form 畫的屬性（對照表列為照 Form，或所屬類別帶 «C# 角色»）不改。
R# 接在紀錄與主圖上既有的 R# 之後；在主圖檔頭的 R# 清單接續寫一行，並在 stdout 印出 R# 與改動表的那一列。
沒有要改的屬性時不改檔、不編 R#。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refine_scope as scope  # noqa: E402

INTRO = "' Ⓑ 初步精煉類別圖：只用設計原則精煉，不套模式。標籤 [S#-L#]、[S#-P#] 沿用 OOA 出處，[R#] 是本次精煉的改動："
HEADER_REF = re.compile(r"^'\s*R\d+\s")
PREFIX = re.compile(r"^(\{(?:abstract|static)\}\s*)?")
TOP_DIRECTIVE = re.compile(r"^(@startuml|hide\b|show\b|skinparam\b|!|title\b|allowmixing\b|left to right|top to bottom|scale\b)")


def targets(model: dict, result: dict) -> list[tuple[str, str]]:
    """範圍內要改的屬性：（類別, 屬性名）；跳過照 Form 的、所屬類別帶 C# 的與已有可見度的。"""
    found = []
    for item in result["diagnose"]:
        if item["kind"] != "attribute":
            continue
        cls_name, member = item["id"].split(".", 1)
        cls = model["classes"][cls_name]
        if cls["cards"]:
            continue
        if scope.visibility(cls["members"][member]["decl"]) == "":
            found.append((cls_name, member))
    return found


def used_refs(diagram_text: str, record: Path | None) -> set[int]:
    texts = [diagram_text]
    if record is not None and record.is_file():
        texts.append(record.read_text(encoding="utf-8"))
    return {int(n) for text in texts for n in re.findall(r"(?<![A-Za-z0-9])R(\d+)(?!\d)", text)}


def rewrite(lines: list[str], wanted: set[tuple[str, str]]) -> list[str]:
    """在類別區塊內把指定屬性的宣告前加上 -；{static}、{abstract} 前綴保留在最前面。"""
    out, current = [], None
    for raw in lines:
        line = raw.strip()
        if current is None:
            if (match := scope.CLASS_HEADER.match(line)) and match.group(4):
                current = match.group(2)
            out.append(raw)
            continue
        if line == "}":
            current = None
            out.append(raw)
            continue
        if line and not line.startswith("'") and line not in ("--", "=="):
            kind, name = scope.member_name(line)
            if kind == "attribute" and (current, name) in wanted:
                indent = raw[: len(raw) - len(raw.lstrip())]
                prefix = PREFIX.match(line).group(1) or ""
                out.append(f"{indent}{prefix}-{line[len(prefix):]}")
                continue
        out.append(raw)
    return out


def insert_header(lines: list[str], header_line: str) -> list[str]:
    """接在檔頭最後一行 R# 之後；還沒有 R# 清單時，在開頭的指令之後寫入說明行與這一行。"""
    last_ref = max((i for i, raw in enumerate(lines) if HEADER_REF.match(raw.strip())), default=None)
    if last_ref is not None:
        return lines[: last_ref + 1] + [header_line] + lines[last_ref + 1:]
    intro = next((i for i, raw in enumerate(lines) if raw.strip().startswith("' Ⓑ 初步精煉類別圖")), None)
    if intro is not None:
        return lines[: intro + 1] + [header_line] + lines[intro + 1:]
    end = 0
    for i, raw in enumerate(lines):
        if TOP_DIRECTIVE.match(raw.strip()):
            end = i + 1
        elif raw.strip():
            break
    return lines[:end] + ["", INTRO, header_line] + lines[end:]


def describe(found: list[tuple[str, str]]) -> str:
    groups: dict[str, list[str]] = {}
    for cls_name, member in found:
        groups.setdefault(cls_name, []).append(member)
    return "，".join(f"`{cls_name}` 的 {'、'.join(members)}" for cls_name, members in groups.items())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="把主圖範圍內沒有可見度的屬性改成私有，編一個 R# 並印出改動表的那一列。")
    parser.add_argument("diagram", help="主圖 ood-<主題>.puml（需求檔旁，不是快照）")
    parser.add_argument("--record", help="精煉紀錄 ood-<主題>-reference/ood-<主題>-refine.md；用來接續 R# 編號，還不存在時可照寫")
    parser.add_argument("--base", help="重跑時比對的快照，和 refine_scope.py 的 --base 相同；第 1 輪不給")
    parser.add_argument("--changed", help="送回的發現指到的 S#，以逗號分隔；和 refine_scope.py 相同")
    parser.add_argument("--element", action="append", default=[], help="送回的發現指到的元素；可重複；和 refine_scope.py 相同")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；主圖有 C# 標記時必填")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    diagram = Path(args.diagram)
    if diagram.is_file() and "-history" in diagram.parent.as_posix():
        print(f"錯誤：{diagram} 是快照，不是主圖。第一個參數傳需求檔旁的 ood-<主題>.puml，快照用 --base 傳入。", file=sys.stderr)
        return 1
    try:
        changed = scope.parse_changed(args.changed)
    except ValueError:
        print(f"錯誤：--changed 要寫 S#，例如 S3,S7；收到 {args.changed}。", file=sys.stderr)
        return 1
    model = scope.load_diagram(diagram, "主圖")
    if model is None:
        return 1
    changed_ids = None
    if args.base:
        base = scope.load_diagram(Path(args.base), "快照")
        if base is None:
            return 1
        changed_ids, _ = scope.diff_snapshot(base, model)
    mapping = None
    if args.mapping:
        mapping_path = Path(args.mapping)
        if not mapping_path.is_file():
            print(f"錯誤：找不到對照表 {mapping_path}。請傳入 Ⓒ 後半的 ood-<主題>-form.md。", file=sys.stderr)
            return 1
        mapping = scope.parse_mapping(mapping_path)
    elif scope.has_cards(model) and (changed is not None or args.element or changed_ids is not None):
        print("錯誤：主圖有 C# 標記，但沒有給 --mapping。重跑時必須傳入 Ⓒ 後半的對照表，才分得出照 Form 畫的屬性。", file=sys.stderr)
        return 1
    result = scope.classify(model, mapping, changed, args.element, changed_ids)
    found = targets(model, result)
    if not found:
        print("範圍內沒有缺可見度的屬性，主圖不變，不編 R#", file=sys.stderr)
        print(json.dumps({"diagram": str(diagram), "ref": None, "attributes": [], "row": None}, ensure_ascii=False, indent=2))
        return 0
    text = diagram.read_text(encoding="utf-8")
    record = Path(args.record) if args.record else None
    ref = f"R{max(used_refs(text, record), default=0) + 1}"
    names = [f"{cls_name}.{member}" for cls_name, member in found]
    header_line = f"' {ref} 封裝：屬性一律私有（{'、'.join(names)}）"
    lines = insert_header(rewrite(text.splitlines(), set(found)), header_line)
    diagram.write_text("\n".join(lines) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    row = f"| {ref} | 封裝 | {describe(found)} 沒有可見度 | 全部 `-` | 屬性不是私有的 |"
    print(f"{ref}：{len(found)} 個屬性改成私有，已寫入主圖與檔頭；把 row 原樣放進本輪改動表", file=sys.stderr)
    print(json.dumps({"diagram": str(diagram), "ref": ref, "attributes": names, "row": row}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
