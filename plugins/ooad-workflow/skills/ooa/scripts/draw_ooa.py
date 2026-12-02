# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""由 OOA 分析紀錄（ooa-<主題>.md）每句的點表與線表重畫「④ 本句增量圖」，取代段落中原有的 ④（含「重跑 n：」的圖）：
- 第一張圖畫沒有〔重跑 n：〕標記的列，每個重跑 n 另畫一張「重跑 n：」的圖；某張圖沒有可畫的元素時不畫，全部都沒有時寫「**④ 本句增量圖**：無。」；
- 類別：點表結果欄「類別 `X`」是本句新開的類別（加黃底）；「`X` 宣告為列舉」畫成列舉；宣告列（寫了括號或型別的 `類別.成員`，
  1.4 開的屬性只寫 `類別.成員` 也算）的成員畫在該類別內，操作的回傳型別改成「) 型別」，屬性去掉可見度；線的兩端與成員所屬的既有類別只寫 `class X`；
- 線：線表每列（✗ 捨棄列不畫）依關係欄畫：繼承畫成「父 <|-- 子」（兩端欄寫「子 — 父」）；複合 *--、聚合 o--、關聯與關聯類別 --、
  依基數欄「A m → B n」或「A m — B n」決定左右端、基數與方向（→ 時線尾加 >）；依賴畫成「左端 ..> 右端」，標籤取判斷路徑「從行為（…）」
  括號內冒號前的文字；角色取兩端欄或基數欄括號內的文字；
  標籤寫 `[S#-L#]`，補充列（判斷路徑有「補充 S#-L#」）在同一條線的標籤列出被補充的出處；關聯類別另加
  `note for <類別> "<兩端> 的關聯類別（S#-L#）"`，類別取點表「類別 `X`（L# 的關聯類別）」；「關聯（衍生）」不畫。
點表、線表依表頭辨認新舊格式（新格式沒有原文欄：點表「| ID | 路徑 | 結果 |」、線表「| ID | 兩端 | 關係 | 路徑 | 基數 |」），
由 check_ooa.read_tables 轉成同一組欄位後照上面的規則畫；新格式線的〔重跑 n：〕寫在路徑欄開頭，舊格式寫在原文欄或判斷路徑欄開頭。
沒給 --sentences 時重畫每一句；給了時只重畫那幾句（重跑後用）。stdout 輸出重畫的句子與沒有可畫元素的句子。
也提供 expected_sections() 給 check_ooa.py 比對紀錄裡的 ④ 與重畫結果。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from check_ooa import CLASS_DECL_RE, LINE_ID_RE, MEMBER_DECL_RE, POINT_ID_RE, parse_ids, read_tables  # noqa: E402

NEW_CLASS_STYLE = "fill:#ffe08a,stroke:#b38600,color:#000"
HEADING = "**④ 本句增量圖**"
RERUN_RE = re.compile(r"^〔重跑\s*(\d+)[：:][^〕]*〕")
ENUM_DECL_RE = re.compile(r"`([A-Z]\w*)`\s*宣告為列舉(?:[，,]\s*值\s*([A-Z][A-Z0-9_]*(?:\s*[、,，]\s*[A-Z][A-Z0-9_]*)*))?")
ASSOC_CLASS_RE = re.compile(r"類別\s*`([A-Za-z_]\w*)`\s*（(?:S(\d+)-)?L(\d+)\s*的關聯類別）")
DECL_TEXT_RE = re.compile(r"`([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*([(:][^`]*)?`")
LIMIT_PATH_RE = re.compile(r"侷限(?:（[^）]*）)?\s*$")
SUPPLEMENT_LINE_RE = re.compile(r"補充\s*S(\d+)-L(\d+)")
BEHAVIOR_RE = re.compile(r"從行為（([^）]*)）")
NAME_RE = re.compile(r"[A-Za-z_]\w*")
MULT_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*(?:（([^）]*)）)?\s*([^\s→—（]+)?\s*(?:（([^）]*)）)?\s*(→|—)\s*([A-Za-z_]\w*)\s*(?:（([^）]*)）)?\s*([^\s（]+)?\s*(?:（([^）]*)）)?\s*$")
ARROWS = {"複合": "*--", "聚合": "o--", "關聯": "--", "關聯類別": "--"}


def section_bounds(lines: list[str]) -> list[dict]:
    """每個「### S#」段落：句號、段落範圍、④ 的範圍（start、end，end 是 ④ 之後第一個「知識表：」或段落結尾）、點表與線表列。"""
    blocks, current, table = [], None, None
    for i, line in enumerate(lines):
        if line.startswith(("## ", "### ")) or line.strip() == "---":
            if current is not None:
                current["end"] = i
                if current["draw"] and current["draw"][1] is None:
                    current["draw"][1] = i
            current, table = None, None
            if re.match(r"^### S\d+", line):
                current = {"sid": line[4:].split("（")[0].strip(), "start": i, "end": len(lines), "points": [], "lines": [],
                           "draw": None, "no_new": False, "after_lines": None}
                blocks.append(current)
            continue
        if current is None:
            continue
        if line.startswith("無新增"):
            current["no_new"] = True
        if line.startswith("**② "):
            table = "points"
        elif line.startswith("**③ "):
            table = "lines"
            current["after_lines"] = i
        elif line.startswith(HEADING):
            table = None
            current["draw"] = [i, None]
        elif line.startswith(("**① ", "知識表：")):
            table = None
            if line.startswith("知識表：") and current["draw"] and current["draw"][1] is None:
                current["draw"][1] = i
        elif table and line.startswith("|") and not re.match(r"^\|\s*-", line):
            current["after_lines"] = i if table == "lines" else current["after_lines"]
    for b in blocks:
        if b["draw"] and b["draw"][1] is None:
            b["draw"][1] = b["end"]
        # 點表、線表依表頭辨認新舊格式，儲存格一律轉成舊格式的欄位（check_ooa.read_tables）
        tables = read_tables(lines, b["start"] + 1, b["end"], parse_ids(b["sid"]))
        b["points"] = [cells for _, cells in tables["points"]]
        b["lines"] = [cells for _, cells in tables["lines"]]
    return blocks


def full_tag(sid: str, row_id: str) -> str:
    return row_id if row_id.startswith("S") else f"{sid}-{row_id}"


def round_of(result: str) -> int:
    m = RERUN_RE.match(result.strip())
    return int(m.group(1)) if m else 0


def mermaid_member(spec: str | None, member: str) -> str:
    """點表的 `類別.成員…` 寫法轉成增量圖：操作加「+」、回傳型別改成右括號後空一格；屬性寫「名稱: 型別」。"""
    spec = (spec or "").strip()
    if spec.startswith("("):
        depth, end = 0, len(spec)
        for k, ch in enumerate(spec):
            depth += ch == "("
            depth -= ch == ")"
            if depth == 0:
                end = k + 1
                break
        rest = spec[end:].strip()
        rest = rest[1:].strip() if rest.startswith(":") else rest
        return f"+{member}{spec[:end]}" + (f" {rest}" if rest else "")
    if spec.startswith(":"):
        return f"{member}: {spec[1:].strip()}"
    return member


def empty_diagram() -> dict:
    return {"classes": {}, "order": [], "enums": [], "new": [], "relations": {}, "rel_order": [], "notes": []}


def touch(d: dict, name: str) -> None:
    if name not in d["classes"]:
        d["classes"][name] = []
        d["order"].append(name)


def add_point(d: dict, path: str, result: str, sid: str, assoc: dict) -> None:
    text = RERUN_RE.sub("", result.strip()).strip()
    for name in CLASS_DECL_RE.findall(text):
        touch(d, name)
        if name not in d["new"]:
            d["new"].append(name)
    for m in ASSOC_CLASS_RE.finditer(text):
        assoc[f"S{m.group(2) or sid[1:]}-L{m.group(3)}"] = m.group(1)
    for name, values in ENUM_DECL_RE.findall(text):
        touch(d, name)
        if name not in d["enums"]:
            d["enums"].append(name)
        for value in (v.strip() for v in re.split(r"[、,，]", values) if v.strip()):
            if value not in d["classes"][name]:
                d["classes"][name].append(value)
    if LIMIT_PATH_RE.search(path.strip()):
        return
    found = [(m.group(1), m.group(2), m.group(3)) for m in DECL_TEXT_RE.finditer(text) if MEMBER_DECL_RE.match(m.group(0))]
    if not found and "1.4" in path:
        m = re.match(r"^`([A-Za-z_]\w*)\.([A-Za-z_]\w*)`", text)
        if m:
            found = [(m.group(1), m.group(2), None)]
    for owner, member, spec in found:
        touch(d, owner)
        line = mermaid_member(spec, member)
        if line not in d["classes"][owner]:
            d["classes"][owner].append(line)


def parse_multiplicity(text: str) -> dict | None:
    m = MULT_RE.match(text.replace("　", " "))
    if not m:
        return None
    return {"left": m.group(1), "left_mult": m.group(3), "dir": m.group(5), "right": m.group(6), "right_mult": m.group(8),
            "role": next((r for r in (m.group(2), m.group(4), m.group(7), m.group(9)) if r), "")}


def line_chains(blocks: list[dict]) -> dict[str, list[str]]:
    """每條線（S#-L#）到它為止的所有出處：補充列沿「補充 S#-L#」找到最早那一條，列出同一條線依紀錄順序到這一列為止的編號。"""
    root, group, upto = {}, {}, {}
    for b in blocks:
        for cells in b["lines"]:
            if len(cells) != 6 or not LINE_ID_RE.match(cells[0]):
                continue
            m = LINE_ID_RE.match(cells[0])
            own = f"S{m.group(1)}-L{m.group(2)}" if m.group(1) else f"{b['sid']}-L{m.group(2)}"
            refs = [f"S{a}-L{c}" for a, c in SUPPLEMENT_LINE_RE.findall(cells[4])]
            r = root.get(refs[0], refs[0]) if refs else own
            root[own] = r
            chain = group.setdefault(r, [r] if r != own else [])
            for ref in refs:
                if ref not in chain:
                    chain.append(ref)
            if own not in chain:
                chain.append(own)
            upto[own] = list(chain)
    return upto


def add_line(d: dict, sid: str, cells: list[str], assoc: dict, chains: dict[str, list[str]]) -> None:
    row_id, _, ends, relation, path, multiplicity = cells
    relation = relation.strip()
    if not LINE_ID_RE.match(row_id) or relation not in ("繼承", "依賴", *ARROWS):
        return
    names = NAME_RE.findall(re.sub(r"（[^）]*）", "", ends))
    if len(names) < 2:
        return
    role_m = re.search(r"（([^）]*)）", ends)
    role = role_m.group(1).strip() if role_m else ""
    own = full_tag(sid, row_id)
    tags = chains.get(own) or [f"S{a}-L{b}" for a, b in SUPPLEMENT_LINE_RE.findall(path)] + [own]
    if relation == "繼承":
        left, arrow, right, lm, rm, label = names[1], "<|--", names[0], None, None, ""
    elif relation == "依賴":
        verb = BEHAVIOR_RE.search(path)
        label = re.split(r"[：:]", verb.group(1))[0].strip() if verb else ""
        left, arrow, right, lm, rm = names[0], "..>", names[1], None, None
    else:
        mult = parse_multiplicity(multiplicity)
        if mult:
            left, right, lm, rm = mult["left"], mult["right"], mult["left_mult"], mult["right_mult"]
            role = role or mult["role"]
            arrow = ARROWS[relation] + (">" if mult["dir"] == "→" else "")
        else:
            left, right, lm, rm, arrow = names[0], names[1], None, None, ARROWS[relation]
        label = role
    touch(d, left)
    touch(d, right)
    key = (left, arrow, right, label)
    if key in d["relations"]:
        rel = d["relations"][key]
        rel["tags"] += [t for t in tags if t not in rel["tags"]]
        rel["lm"], rel["rm"] = lm or rel["lm"], rm or rel["rm"]
    else:
        d["relations"][key] = {"lm": lm, "rm": rm, "tags": tags}
        d["rel_order"].append(key)
    if relation == "關聯類別":
        d.setdefault("assoc_lines", []).append((full_tag(sid, row_id), f"{names[0]} — {names[1]}"))


def build(block: dict, chains: dict[str, list[str]]) -> dict[int, dict]:
    """依點表與線表建出每一輪（0 是第一次萃取，n 是重跑 n）的圖。"""
    diagrams: dict[int, dict] = {}
    assoc: dict[str, str] = {}
    sid = block["sid"]
    for cells in block["points"]:
        if len(cells) != 4 or not POINT_ID_RE.match(cells[0]):
            continue
        row_sid = f"S{POINT_ID_RE.match(cells[0]).group(1)}" if cells[0].startswith("S") else sid
        add_point(diagrams.setdefault(round_of(cells[3]), empty_diagram()), cells[2], cells[3], row_sid, assoc)
    for cells in block["lines"]:
        if len(cells) != 6:
            continue
        row_sid = f"S{LINE_ID_RE.match(cells[0]).group(1)}" if LINE_ID_RE.match(cells[0]) and cells[0].startswith("S") else sid
        rnd = round_of(cells[1]) or round_of(cells[4])
        add_line(diagrams.setdefault(rnd, empty_diagram()), row_sid, cells, assoc, chains)
    for d in diagrams.values():
        for tag, ends in d.get("assoc_lines", []):
            if tag in assoc:
                touch(d, assoc[tag])
                d["notes"].append((assoc[tag], f"{ends} 的關聯類別（{tag}）"))
    return {k: d for k, d in sorted(diagrams.items()) if drawable(d)}


def drawable(d: dict) -> bool:
    return bool(d["new"] or d["enums"] or d["rel_order"] or any(d["classes"].values()))


def render(d: dict) -> list[str]:
    out = ["```mermaid", "classDiagram"]
    for name in d["order"]:
        members = d["classes"][name]
        if members:
            out.append(f"  class {name} {{")
            out += [f"    {m}" for m in members]
            out.append("  }")
        else:
            out.append(f"  class {name}")
        if name in d["enums"]:
            out.append(f"  <<enumeration>> {name}")
    for key in d["rel_order"]:
        left, arrow, right, label = key
        rel = d["relations"][key]
        lm = f' "{rel["lm"]}"' if rel["lm"] else ""
        rm = f'"{rel["rm"]}" ' if rel["rm"] else ""
        text = " ".join(p for p in (label, f"[{'、'.join(rel['tags'])}]") if p)
        out.append(f"  {left}{lm} {arrow} {rm}{right} : {text}")
    for name, text in d["notes"]:
        out.append(f'  note for {name} "{text.replace(chr(34), chr(39))}"')
    for name in d["new"]:
        out.append(f"  style {name} {NEW_CLASS_STYLE}")
    out.append("```")
    return out


def expected_section(block: dict, chains: dict[str, list[str]]) -> list[str]:
    """這一句的 ④ 應有的內容（從「**④ 本句增量圖**」那一行起，不含後面的知識表）。"""
    diagrams = build(block, chains)
    if not diagrams:
        return [f"{HEADING}：無。"]
    out = [HEADING, ""]
    for rnd, d in diagrams.items():
        if rnd:
            out += [f"重跑 {rnd}：", ""]
        out += render(d) + [""]
    return out


def expected_sections(lines: list[str]) -> dict[str, list[str]]:
    blocks = section_bounds(lines)
    chains = line_chains(blocks)
    return {b["sid"]: expected_section(b, chains) for b in blocks if not b["no_new"]}


def redraw(lines: list[str], only: set[str] | None) -> tuple[list[str], list[str], list[str]]:
    every = section_bounds(lines)
    chains = line_chains(every)
    blocks = [b for b in every if not b["no_new"] and (only is None or b["sid"] in only)]
    drawn, empty = [], []
    for b in reversed(blocks):
        section = expected_section(b, chains)
        (empty if len(section) == 1 else drawn).append(b["sid"])
        while section and section[-1] == "":
            section.pop()
        if b["draw"]:
            start, end = b["draw"]
            lines[start:end] = section + ([""] if end < len(lines) else [])
        else:
            at = (b["after_lines"] + 1) if b["after_lines"] is not None else b["end"]
            lines[at:at] = [""] + section
    return lines, list(reversed(drawn)), list(reversed(empty))


def parse_sentences(text: str) -> set[str]:
    found = set()
    for part in re.split(r"[,，、]", text):
        m = re.match(r"^\s*S?(\d+)(?:\s*[-–~]\s*S?(\d+))?\s*$", part)
        if not m:
            raise ValueError(part)
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        found |= {f"S{n}" for n in range(min(a, b), max(a, b) + 1)}
    return found


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="由 OOA 分析紀錄每句的點表與線表重畫「④ 本句增量圖」。")
    parser.add_argument("record", help="OOA 分析紀錄 ooa-<主題>.md 的路徑，例如 docs/ooa-rpg.md")
    parser.add_argument("--sentences", help="只重畫這幾句，例如 S5 或 S3-S7,S12；重跑後給本次重跑的句子；不給時重畫每一句")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    record = Path(args.record)
    if not record.is_file():
        print(f"錯誤：找不到 {record}。請傳入 OOA 分析紀錄的路徑，例如 docs/ooa-<主題>.md。", file=sys.stderr)
        return 2
    only = None
    if args.sentences:
        try:
            only = parse_sentences(args.sentences)
        except ValueError as e:
            print(f"錯誤：--sentences 的「{e}」看不懂；寫成 S5、S3-S7 或 S3-S7,S12。", file=sys.stderr)
            return 2
    lines = record.read_text(encoding="utf-8").split("\n")
    lines, drawn, empty = redraw(lines, only)
    if only:
        missing = sorted(only - set(drawn) - set(empty), key=lambda s: int(s[1:]))
        if missing:
            print(f"錯誤：紀錄中找不到 {'、'.join(missing)} 的段落（或該句寫的是「無新增」）。確認句號後重新執行。", file=sys.stderr)
            return 1
    record.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"ok": True, "record": str(record), "drawn": drawn, "no_drawable": empty}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
