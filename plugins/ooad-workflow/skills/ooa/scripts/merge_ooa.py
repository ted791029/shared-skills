# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""把 ooa-sentence 各批寫的片段檔（ooa-<主題>.part-<k>.md）依句號順序合併成 ooa-<主題>.md：
各片段的 Q# 依出現順序改成全文連續的編號；跨批補充列「補充 S#-P?」「補充 S#-L?」在被補充的句子找得到唯一一列時填上編號，
找不到的原樣留下並列在輸出，交給 check_ooa.py 的完整檢查攔下；依點表與線表產生追溯索引，依待確認列產生待確認清單；
另列出被引用（點表結果、線表兩端、本句增量圖的線）卻沒有任何一句宣告的類別與 `類別.成員`，以及同一個類別上由不同批宣告的成員
（操作與屬性，附宣告它的句號、點的編號、點表的原文欄與結果欄），交給 ooa 修正跨批的問題；後者只是比對的線索，不是錯誤；
合併後刪除片段檔與命名對照（ooa-<主題>.names.md）。逐句紀錄以外的其他章節（標頭、閱讀說明、設計需求、知識表）不產生。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 匯入同資料夾的 check_ooa 時不在 skill 內留下 __pycache__
from check_ooa import (CLASS_DECL_RE, LIMIT_RE, LINE_ID_RE, MEMBER_DECL_RE, PENDING_PATH_RE, PENDING_RESULT_RE, POINT_ID_RE,  # noqa: E402
                       QUESTION_LIST_HEADER, QUESTION_RE, SUPPLEMENT_RE, parse_ids, split_row)

PART_RE = re.compile(r"\.part-(\d+)$")
CROSS_REF_RE = re.compile(r"補充\s*S(\d+)-([PL])\?")
NUMBERED_REF_RE = re.compile(r"補充\s*S(\d+)-([PL])(\d+)")
ENUM_DECL_RE = re.compile(r"`([A-Z]\w*)`\s*宣告為列舉")
IDENT_RE = re.compile(r"`([A-Za-z_][\w.]*)")
MEMBER_REF_RE = re.compile(r"`([A-Z]\w*)\.([a-z_]\w*)")
DIAGRAM_CLASS_RE = re.compile(r"^\s*class\s+([A-Za-z_]\w*)\s*(\{)?\s*$")
DIAGRAM_ENUM_RE = re.compile(r"^\s*<<enumeration>>\s+([A-Za-z_]\w*)\s*$")
DIAGRAM_MEMBER_RE = re.compile(r"^\s*[+\-#~]?\s*([A-Za-z_]\w*)\s*[(:]")
DIAGRAM_RELATION_RE = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:"([^"]*)"\s*)?(<\|--|\*--|o--|-->|--|\.\.>|\.\.)\s*(?:"([^"]*)"\s*)?([A-Za-z_]\w*)\s*(?::\s*(.*))?$')


def find_parts(record: Path) -> list[tuple[int, Path]]:
    parts = []
    for path in record.parent.glob(f"{record.stem}.part-*.md"):
        m = PART_RE.search(path.stem)
        if m:
            parts.append((int(m.group(1)), path))
    return sorted(parts)


def heading_ids(line: str) -> list[int]:
    return parse_ids(line[4:].split("（")[0])


def parse_blocks(lines: list[str]) -> list[dict]:
    """每個「### S#」段落：句號、標題文字、點表列與線表列（列在 lines 中的位置與儲存格）。"""
    blocks, current, section = [], None, None
    for i, line in enumerate(lines):
        if line.startswith(("## ", "### ")) or line.strip() == "---":
            current, section = None, None
            if re.match(r"^### S\d+", line):
                current = {"sid": line[4:].split("（")[0].strip(), "numbers": heading_ids(line), "points": [], "lines": []}
                blocks.append(current)
            continue
        if current is None:
            continue
        if line.startswith("**② "):
            section = "points"
        elif line.startswith("**③ "):
            section = "lines"
        elif line.startswith(("**① ", "**④ ", "知識表：")):
            section = None
        elif section and line.startswith("|") and not re.match(r"^\|\s*-", line):
            cells = split_row(line)
            if cells and cells[0] != "ID":
                current[section].append((i, cells))
    return blocks


def row_sentence(block: dict, row_id: str) -> str:
    m = re.match(r"^S(\d+)-", row_id)
    return f"S{m.group(1)}" if m else block["sid"]


def row_number(row_id: str) -> int | None:
    m = POINT_ID_RE.match(row_id) or LINE_ID_RE.match(row_id)
    return int(m.group(2)) if m else None


def identifiers(text: str) -> set[str]:
    found = set()
    for token in IDENT_RE.findall(text):
        found.add(token)
        found.add(token.split(".")[-1])
    return found


def normalize_ends(ends: str) -> tuple[str, ...]:
    names = [re.sub(r"[（(].*?[）)]", "", part).strip() for part in re.split(r"—|-", ends)]
    return tuple(sorted(n for n in names if n))


def resolve_cross_refs(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """把「補充 S#-P?」「補充 S#-L?」換成被補充那一列的句號與編號：先找 S# 那一句，找不到時再找更早的所有句子，
    點只認原文相同的列、線只認兩端相同的原始列；找不到唯一一列時原樣留下。"""
    blocks = parse_blocks(lines)
    resolved, unresolved = [], []
    owner = {n: b for b in blocks for n in b["numbers"]}
    for block in blocks:
        earlier = [b for b in blocks if max(b["numbers"], default=0) < min(block["numbers"], default=0)]
        for kind, rows in (("P", block["points"]), ("L", block["lines"])):
            for i, cells in rows:
                path = cells[2] if kind == "P" else (cells[4] if len(cells) > 4 else "")
                for m in CROSS_REF_RE.finditer(path):
                    n = int(m.group(1))
                    found = [(n, num) for num in find_target(owner[n], n, kind, cells, loose=True)] if n in owner else []
                    if not found:
                        found = [(k, num) for b in earlier for k in b["numbers"] for num in find_target(b, k, kind, cells, loose=False)]
                    label = f"{block['sid']} {cells[0]}：補充 S{n}-{kind}?"
                    if len(found) == 1:
                        k, num = found[0]
                        lines[i] = lines[i].replace(m.group(0), f"補充 S{k}-{kind}{num}", 1)
                        resolved.append(f"{label} → S{k}-{kind}{num}")
                    else:
                        reason = "找不到被補充的列" if not found else f"有 {len(found)} 列都可能是被補充的列"
                        unresolved.append(f"{label}（{reason}）")
    return lines, resolved, unresolved


def find_target(block: dict, n: int, kind: str, cells: list[str], loose: bool) -> list[int]:
    """在 block 中找 S{n} 被補充的那一列。loose 時點也接受結果欄有相同的元素名稱，線也接受補充列。"""
    if kind == "P":
        candidates = [(c, row_number(c[0])) for _, c in block["points"] if len(c) == 4 and row_number(c[0]) is not None and row_sentence(block, c[0]) == f"S{n}"]
        same_source = [num for c, num in candidates if c[1].strip() == cells[1].strip()]
        if len(same_source) == 1 or not loose:
            return same_source
        wanted = identifiers(cells[3])
        return [num for c, num in candidates if wanted & identifiers(c[3])]
    if len(cells) != 6:
        return []
    ends = normalize_ends(cells[2])
    candidates = [(c, row_number(c[0])) for _, c in block["lines"] if len(c) == 6 and row_number(c[0]) is not None and row_sentence(block, c[0]) == f"S{n}"]
    originals = [num for c, num in candidates if normalize_ends(c[2]) == ends and not SUPPLEMENT_RE.search(c[4])]
    if originals or not loose:
        return originals
    return [num for c, num in candidates if normalize_ends(c[2]) == ends]


def parse_increments(lines: list[str]) -> dict[str, dict]:
    """每句「④ 本句增量圖」的最後一張圖（重跑時後面的圖取代前面的）：類別、列舉、成員原文與線。"""
    result, sid, in_section, block, current = {}, None, False, None, None
    for line in lines:
        if m := re.match(r"^### (S\d+)", line):
            sid, in_section = m.group(1), False
            continue
        if line.startswith(("## ", "### ")) or line.strip() == "---":
            sid, in_section = None, False
            continue
        if sid is None:
            continue
        if line.startswith("**④ "):
            in_section = True
        elif line.startswith("**"):
            in_section = False
        if not in_section:
            continue
        if line.strip().startswith("```mermaid"):
            block, current = {"classes": {}, "enums": set(), "relations": []}, None
            continue
        if line.strip().startswith("```") and block is not None:
            result[sid] = block
            block = None
            continue
        if block is None:
            continue
        text = line.strip()
        if text == "}":
            current = None
        elif m := DIAGRAM_ENUM_RE.match(text):
            name = current or m.group(1)
            block["enums"].add(name)
            block["classes"].setdefault(name, [])
        elif m := DIAGRAM_CLASS_RE.match(text):
            block["classes"].setdefault(m.group(1), [])
            current = m.group(1) if m.group(2) else None
        elif current is not None and text and not text.startswith(("style ", "%%")):
            block["classes"][current].append(text)
        elif m := DIAGRAM_RELATION_RE.match(text):
            block["relations"].append({"left": m.group(1), "left_mult": m.group(2), "arrow": m.group(3),
                                       "right_mult": m.group(4), "right": m.group(5), "label": (m.group(6) or "").strip()})
    return result


def member_name(text: str) -> str | None:
    m = DIAGRAM_MEMBER_RE.match(text)
    return m.group(1) if m else None


def find_undeclared(lines: list[str]) -> tuple[list[str], list[str]]:
    """被引用卻沒有任何一句宣告的類別與 `類別.成員`，各附第一次引用的句號。"""
    declared_classes, declared_members = set(), set()
    referenced_classes, referenced_members = {}, {}
    for sid, block in parse_increments(lines).items():
        for name, members in block["classes"].items():
            declared_classes.add(name)
            for text in members:
                if (member := member_name(text)) and name not in block["enums"]:
                    declared_members.add(f"{name}.{member}")
        for rel in block["relations"]:
            for end in (rel["left"], rel["right"]):
                referenced_classes.setdefault(end, sid)
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4:
                continue
            sid, result = row_sentence(block, cells[0]), cells[3]
            declared_classes.update(CLASS_DECL_RE.findall(result))
            declared_classes.update(ENUM_DECL_RE.findall(result))
            for owner, member in MEMBER_DECL_RE.findall(result):
                declared_members.add(f"{owner}.{member}")
            for owner, member in LIMIT_RE.findall(result) + MEMBER_REF_RE.findall(result):
                referenced_members.setdefault(f"{owner}.{member}", sid)
                referenced_classes.setdefault(owner, sid)
        for _, cells in block["lines"]:
            if len(cells) != 6 or row_number(cells[0]) is None:
                continue
            for end in normalize_ends(cells[2]):
                if re.fullmatch(r"[A-Za-z_]\w*", end):
                    referenced_classes.setdefault(end, row_sentence(block, cells[0]))
    classes = [f"`{name}`（{sid}）" for name, sid in referenced_classes.items() if name not in declared_classes]
    members = [f"`{name}`（{sid}）" for name, sid in referenced_members.items()
               if name not in declared_members and name.split(".")[0] in declared_classes]
    return classes, members


def declared_members(path: str, result: str) -> list[tuple[str, str]]:
    """點表一列宣告的 (類別, 成員)：寫了括號或型別的 `類別.成員`；1.4 開的屬性沒寫括號與型別時，取結果欄開頭的 `類別.成員`。
    路徑以侷限結束的列只是限制其他元素，結果欄引用的成員不算宣告。"""
    if re.search(r"侷限\s*$", path.strip()):
        return []
    found = MEMBER_DECL_RE.findall(result)
    if not found and "1.4" in path:
        m = re.match(r"^(?:〔[^〕]*〕)?\s*`([A-Za-z_]\w*)\.([A-Za-z_]\w*)`", result.strip())
        if m:
            found = [(m.group(1), m.group(2))]
    return found


def find_cross_batch_members(lines: list[str], part_of: dict[int, str]) -> dict[str, list[str]]:
    """同一個類別上由不同批（片段檔）宣告的成員：只列有兩批以上各自宣告成員的類別，每個成員一行。"""
    by_class: dict[str, list[tuple[str, str]]] = {}
    for block in parse_blocks(lines):
        part = part_of.get(min(block["numbers"], default=0), "?")
        for _, cells in block["points"]:
            if len(cells) != 4 or row_number(cells[0]) is None or SUPPLEMENT_RE.search(cells[2]):
                continue
            sid = row_sentence(block, cells[0])
            point = cells[0] if cells[0].startswith("S") else f"{sid}-{cells[0]}"
            for owner, member in declared_members(cells[2], cells[3]):
                by_class.setdefault(owner, []).append(
                    (part, f"`{member}`（{part}）{point}｜原文：{cells[1]}｜結果：{cells[3]}"))
    return {owner: [text for _, text in entries] for owner, entries in by_class.items()
            if len({part for part, _ in entries}) >= 2}


def build_index(lines: list[str]) -> list[str]:
    """追溯索引：每個元素第一次出現在點表或線表的句子；補充它的句子附在同一列的括號內。"""
    order, elements, supplements, seen_elements, seen_lines = [], {}, {}, set(), set()

    def add(sid: str, text: str) -> None:
        if sid not in elements:
            order.append(sid)
            elements[sid] = []
        elements[sid].append(text)

    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or row_number(cells[0]) is None:
                continue
            sid, result = row_sentence(block, cells[0]), cells[3]
            if m := NUMBERED_REF_RE.search(cells[2]):
                supplements.setdefault(f"S{m.group(1)}", []).append(sid)
            found = [f"`{c}`" for c in CLASS_DECL_RE.findall(result)] + [f"`{e}`" for e in ENUM_DECL_RE.findall(result)]
            for owner, member in MEMBER_DECL_RE.findall(result):
                after = result.split(f"{owner}.{member}", 1)[1].lstrip()
                found.append(f"`{owner}.{member}()`" if after.startswith("(") else f"`{owner}.{member}`")
            for text in found:
                if text not in seen_elements:
                    seen_elements.add(text)
                    add(sid, text)
        for _, cells in block["lines"]:
            if len(cells) != 6 or row_number(cells[0]) is None or cells[3] == "關聯（衍生）":
                continue
            sid = row_sentence(block, cells[0])
            if m := NUMBERED_REF_RE.search(cells[4]):
                supplements.setdefault(f"S{m.group(1)}", []).append(sid)
                continue
            key = (normalize_ends(cells[2]), cells[3])
            if key not in seen_lines:
                seen_lines.add(key)
                add(sid, f"{cells[2]} {cells[3]}")
    rows = []
    for sid in order:
        extra = [s for s in dict.fromkeys(supplements.get(sid, [])) if s != sid]
        source = f"{sid}（補充：{'、'.join(extra)}）" if extra else sid
        rows.append(f"| {'、'.join(elements[sid])} | {source} |")
    return rows


def build_questions(lines: list[str]) -> list[dict]:
    questions: dict[str, dict] = {}
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or not cells[0].startswith("待確認"):
                continue
            status = PENDING_RESULT_RE.match(cells[3])
            q = status.group(1) if status else (QUESTION_RE.search(cells[3]).group(1) if QUESTION_RE.search(cells[3]) else None)
            if q is None:
                continue
            fields = PENDING_PATH_RE.match(cells[2])
            entry = questions.setdefault(f"Q{q}", {"question": f"Q{q}", "sources": [], "status": status.group(2) if status else "",
                                                   "text": fields.group(1).strip() if fields else "", "default": fields.group(2).strip() if fields else "",
                                                   "changes": fields.group(3).strip() if fields else ""})
            if block["sid"] not in entry["sources"]:
                entry["sources"].append(block["sid"])
    return sorted(questions.values(), key=lambda e: int(e["question"][1:]))


def renumber_questions(text: str, start: int) -> tuple[str, dict[int, int]]:
    mapping: dict[int, int] = {}
    for m in QUESTION_RE.finditer(text):
        local = int(m.group(1))
        if local not in mapping:
            mapping[local] = start + len(mapping)
    return QUESTION_RE.sub(lambda m: f"Q{mapping[int(m.group(1))]}", text), mapping


def span_label(numbers: list[int]) -> str:
    return f"S{min(numbers)}–S{max(numbers)}" if numbers else "（無）"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="把 ooa-<主題>.part-<k>.md 依句號順序合併成 ooa-<主題>.md，產生追溯索引與待確認清單，並列出被引用卻沒有宣告的類別與成員，以及同一個類別上由不同批宣告的成員。")
    parser.add_argument("record", help="要產生的 OOA 分析紀錄，例如 docs/ooa-rpg.md；片段檔與命名對照要在同一個資料夾，檔名為 ooa-rpg.part-1.md…、ooa-rpg.names.md")
    parser.add_argument("--keep-parts", action="store_true", help="合併後保留片段檔與命名對照（預設刪除）")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    record = Path(args.record)
    if record.exists():
        print(f"錯誤：{record} 已存在。合併只用在第一次萃取；重跑時直接改 {record.name}，要重新合併請先刪除它。", file=sys.stderr)
        return 1
    parts = find_parts(record)
    if not parts:
        print(f"錯誤：在 {record.parent} 找不到 {record.stem}.part-<k>.md。確認各批的片段檔名與紀錄同主題，例如 {record.stem}.part-1.md。", file=sys.stderr)
        return 1
    texts, spans, renumbered, next_q, previous, part_of = [], [], {}, 1, 0, {}
    for k, path in parts:
        text = path.read_text(encoding="utf-8")
        numbers = [n for line in text.splitlines() if line.startswith("### S") for n in heading_ids(line)]
        if not numbers:
            print(f"錯誤：{path.name} 沒有任何「### S#」段落。重新委派這一批，或刪除這個空的片段檔再合併。", file=sys.stderr)
            return 1
        if min(numbers) <= previous:
            print(f"錯誤：{path.name} 的句號從 S{min(numbers)} 開始，和前一個片段（到 S{previous}）重疊或順序顛倒。"
                  f"片段編號要依句號順序，每批的句號不重疊；改正檔名或刪除重複的段落後再合併。", file=sys.stderr)
            return 1
        previous = max(numbers)
        part_of.update({n: f"part-{k}" for n in numbers})
        text, mapping = renumber_questions(text, next_q)
        next_q += len(mapping)
        renumbered.update({f"{path.name} Q{a}": f"Q{b}" for a, b in mapping.items() if a != b})
        texts.append(text.strip("\n"))
        spans.append(f"{path.name}：{span_label(numbers)}")
    lines = "\n\n".join(texts).splitlines()
    lines, resolved, unresolved = resolve_cross_refs(lines)
    index_rows = build_index(lines)
    undeclared_classes, undeclared_members = find_undeclared(lines)
    cross_batch_members = find_cross_batch_members(lines, part_of)
    questions = build_questions(lines)
    out = lines + ["", "---", "", "## 追溯索引", "", "每個元素第一次被抽出的句子。", "", "| 元素 | 出處 |", "|---|---|"] + index_rows
    out += ["", "## 待確認清單", "", "| " + " | ".join(QUESTION_LIST_HEADER) + " |", "|" + "---|" * len(QUESTION_LIST_HEADER)]
    for q in questions:
        out.append(f"| {q['question']} | {'、'.join(q['sources'])} | {q['status']} | {q['text']} | {q['default']} | {q['changes']} | OOA |")
    record.write_text("\n".join(out) + "\n", encoding="utf-8")
    deleted = []
    if not args.keep_parts:
        names = record.with_name(f"{record.stem}.names.md")
        for path in [p for _, p in parts] + ([names] if names.exists() else []):
            path.unlink()
            deleted.append(path.name)
    print(json.dumps({"ok": True, "record": str(record), "parts": spans, "questions_renumbered": renumbered,
                      "resolved_cross_refs": resolved, "unresolved_cross_refs": unresolved,
                      "undeclared_classes": undeclared_classes, "undeclared_members": undeclared_members,
                      "cross_batch_members": cross_batch_members,
                      "index_rows": len(index_rows), "questions": [q["question"] for q in questions], "deleted": deleted},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
