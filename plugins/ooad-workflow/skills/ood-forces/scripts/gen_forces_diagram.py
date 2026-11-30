# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""由底圖（最新的總版本 ood-<主題>-v<n>.puml）與察覺紀錄（ood-<主題>-forces.md）的一輪產生衝突圖 ood-<主題>-v<n>-forces.puml 的初稿：
照搬底圖的類別、關係與不是衝突點的附註；察覺表每個 Force 一個紅色標籤、每組衝突一則紅底衝突點附註（內容取自底圖該操作的附註）
與一則 Problem 便條紙，Force 以粗箭頭往下射進衝突點；--resolved-round 指定上一輪時，另把那一輪的 Force 畫成綠色、射進標著同一個 C# 的類別。
衝突點附註的行為拆分與版面由 agent 依衝突圖判準調整。"""

import argparse
import json
import re
import sys
from pathlib import Path

CLASS_RE = re.compile(r'^(abstract\s+class|class|interface|enum)\s+([A-Za-z_]\w*)\b.*\{\s*$')
REL_RE = re.compile(r'^[A-Za-z_]\w*\s+(?:"[^"]*"\s+)?\S*(?:--|\.\.|-\[[^\]]*\]-)\S*\s+(?:"[^"]*"\s+)?[A-Za-z_]\w*(\s*:.*)?$')
OP_NOTE_RE = re.compile(r"^note\s+(left|right)\s+of\s+([A-Za-z_]\w*)::(\w+)\s*$")
CLASS_NOTE_BLOCK_RE = re.compile(r"^note\s+(top|bottom|left|right)\s+of\s+([A-Za-z_]\w*)\s*$")
BACKTICK_RE = re.compile(r"`([^`]+)`")
WRAP = 22


def split_row(line: str) -> list[str]:
    cells = re.split(r"(?<!\\)\|", line.strip())
    return [c.strip().replace("\\|", "|") for c in cells[1:-1]]


def read_round(record: Path, round_no: int | None) -> tuple[int, dict]:
    """讀察覺紀錄的一輪：察覺表的每個 Force、衝突表的每組衝突與「產生」行。"""
    text = record.read_text(encoding="utf-8")
    sections = re.split(r"^## 第 (\d+) 輪\s*$", text, flags=re.M)
    rounds = {int(sections[i]): sections[i + 1] for i in range(1, len(sections), 2)}
    if not rounds:
        raise ValueError(f"{record} 沒有「## 第 n 輪」的節。")
    n = round_no or max(rounds)
    if n not in rounds:
        raise ValueError(f"{record} 沒有第 {n} 輪；現有的輪次：{sorted(rounds)}。")
    body = rounds[n]

    def table(title: str) -> list[list[str]]:
        m = re.search(rf"^### {title}\s*$(.*?)(?=^### |\Z)", body, flags=re.M | re.S)
        if not m:
            return []
        rows = [split_row(l) for l in m.group(1).splitlines() if l.startswith("|")]
        return [r for r in rows[2:] if r and r[0]]

    forces = [{"no": r[0], "sentence": r[1], "category": re.sub(r"（色條：.*?）$", "", r[3]), "sources": r[4]} for r in table("察覺表") if len(r) >= 5]
    conflicts = []
    for r in table("衝突表"):
        if len(r) < 4:
            continue
        m = re.match(r"(\d+)\s*(.*)", r[0])
        conflicts.append({"no": m.group(1) if m else r[0], "title": (m.group(2) if m else ""), "point": r[1], "problem": r[2], "patterns": r[3]})
    return n, {"forces": forces, "conflicts": conflicts}


def wrap(text: str, width: int = WRAP) -> list[str]:
    """依全形逗號、句號切行，過長的再依寬度切開。"""
    parts = [p for p in re.split(r"(?<=[，。；])", text) if p]
    lines, cur = [], ""
    for p in parts:
        if len(cur) + len(p) > width and cur:
            lines.append(cur)
            cur = ""
        cur += p
        while len(cur) > width * 2:
            lines.append(cur[:width])
            cur = cur[width:]
    if cur:
        lines.append(cur)
    return lines


def parse_base(text: str) -> dict:
    """把底圖分成類別區塊、關係行、操作附註與類別附註。"""
    lines = text.splitlines()
    classes, relations, op_notes, class_notes, single_notes = [], [], {}, [], []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if CLASS_RE.match(s):
            block = [line]
            i += 1
            while i < len(lines) and lines[i].strip() != "}":
                block.append(lines[i])
                i += 1
            block.append(lines[i] if i < len(lines) else "}")
            classes.append(block)
            i += 1
            continue
        m = OP_NOTE_RE.match(s)
        if m:
            block = [line]
            i += 1
            while i < len(lines) and lines[i].strip() != "end note":
                block.append(lines[i])
                i += 1
            block.append("end note")
            op_notes[(m.group(2), m.group(3))] = block
            i += 1
            continue
        m = CLASS_NOTE_BLOCK_RE.match(s)
        if m:
            block = [line]
            i += 1
            while i < len(lines) and lines[i].strip() != "end note":
                block.append(lines[i])
                i += 1
            block.append("end note")
            class_notes.append((m.group(2), block))
            i += 1
            continue
        if s.startswith("note ") and " of " in s and ":" in s:
            single_notes.append(line)
        elif REL_RE.match(s):
            relations.append(line)
        i += 1
    return {"classes": classes, "relations": relations, "op_notes": op_notes, "class_notes": class_notes, "single_notes": single_notes}


def conflict_targets(point: str, base: dict) -> tuple[list[tuple[str, str]], str]:
    """從衝突點欄找出 `類別.操作`，或「`A`、`B` 的 `op`」寫法的具體類別與操作；回傳 (類別, 操作) 清單與連線用的 類別::操作。"""
    names = BACKTICK_RE.findall(point)
    pairs = [tuple(n.split(".", 1)) for n in names if "." in n]
    if not pairs:
        ops = [n for n in names if n[:1].islower()]
        owners = [n for n in names if n[:1].isupper()]
        pairs = [(c, ops[-1]) for c in owners] if ops else []
    link = ""
    for cls, op in pairs:
        if (cls, op) in base["op_notes"]:
            link = f"{cls}::{op}"
            break
    if not link and pairs:
        op = pairs[0][1]
        parent = next((c for (c, o) in base["op_notes"] if o == op), pairs[0][0])
        link = f"{parent}::{op}"
    return pairs, link


def behavior_lines(pairs: list[tuple[str, str]], base: dict, used_class_lines: set) -> list[str]:
    """衝突點附註的行為：操作附註原文；具體類別的行為取自類別附註中「操作：」開頭的行。"""
    out = []
    for cls, op in pairs:
        note = base["op_notes"].get((cls, op))
        if note:
            out += [l.strip() for l in note[1:-1]]
            continue
        for owner, block in base["class_notes"]:
            if owner != cls:
                continue
            for l in block[1:-1]:
                if l.strip().startswith(f"{op}："):
                    out.append(f"{cls}：{l.strip()[len(op) + 1:]}")
                    used_class_lines.add((owner, l))
    return out


def force_label(alias: str, color: str, force: dict) -> str:
    body = "\\n".join(f"<color:{color}>{l}" for l in wrap(force["sentence"]))
    return (f'rectangle "<color:{color}><b>Force（衝突 {force["no"]}）－{force["category"]}</b>\\n{body}'
            f'\\n<color:gray><size:10>出處：{force["sources"]}" <<force>> as {alias}')


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="由底圖與察覺紀錄的一輪產生衝突圖初稿。")
    parser.add_argument("base", help="這一輪的底圖：最新的總版本 ood-<主題>-v<n>.puml")
    parser.add_argument("record", help="察覺紀錄 ood-<主題>-forces.md")
    parser.add_argument("--round", type=int, help="察覺紀錄的第幾輪；預設最後一輪")
    parser.add_argument("--resolved-round", type=int, help="需求要求標示已化解的 Force 時，上一輪的輪次；那一輪的 Force 畫成綠色，射進標著同一個 C# 的類別")
    parser.add_argument("--output", help="輸出路徑；預設為底圖旁的 ood-<主題>-v<n>-forces.puml")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    base_path, record_path = Path(args.base), Path(args.record)
    for p, what in ((base_path, "底圖"), (record_path, "察覺紀錄")):
        if not p.is_file():
            print(f"錯誤：找不到{what} {p}。用法：uv run <skill>/scripts/gen_forces_diagram.py docs/ood-<主題>-v<n>.puml docs/ood-<主題>-forces.md", file=sys.stderr)
            return 1
    try:
        round_no, data = read_round(record_path, args.round)
        resolved = read_round(record_path, args.resolved_round)[1] if args.resolved_round else None
    except ValueError as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return 1
    if not data["forces"] and not resolved:
        print(f"錯誤：第 {round_no} 輪的察覺表沒有 Force，也沒有指定 --resolved-round；這一輪不畫衝突圖。", file=sys.stderr)
        return 1
    base = parse_base(base_path.read_text(encoding="utf-8"))
    stem = base_path.stem
    topic_version = stem
    out_path = Path(args.output) if args.output else base_path.with_name(f"{stem}-forces.puml")
    warnings: list[str] = []

    out = [f"@startuml {out_path.stem}", "!pragma layout smetana",
           f"' 衝突圖：Ⓒ 前半第 {round_no} 輪，畫在總版本 {topic_version.rsplit('-', 1)[-1]} 上。底圖：{base_path.name}；察覺紀錄：{record_path.name} 第 {round_no} 輪",
           "' 衝突點的行為改成獨立附註：紅底、第一行標「✕ 衝突點 n」，以虛線連到操作",
           "' 紅色＝衝突尚未化解；綠色＝衝突已被化解",
           "' 每組衝突一則 Problem 便條紙，內文照衝突表的 Problem，以虛線連到衝突點",
           "' 類別、關係與其餘的行為附註沿用底圖",
           "allowmixing", "hide empty members", "hide <<force>> stereotype", "skinparam classAttributeIconSize 0",
           "skinparam shadowing false", "skinparam nodesep 5", "skinparam ranksep 50",
           "skinparam rectangle<<force>> {", "  BorderColor transparent", "  BackgroundColor transparent", "}",
           f"title {out_path.stem}（Ⓒ 前半第 {round_no} 輪）", "", "' ===== Forces ====="]
    aliases: dict[str, list[str]] = {}
    for force in data["forces"]:
        lst = aliases.setdefault(force["no"], [])
        alias = f"F{force['no']}{chr(ord('a') + len(lst))}"
        lst.append(alias)
        out.append(force_label(alias, "red", force))
    green: dict[str, list[str]] = {}
    if resolved:
        for force in resolved["forces"]:
            lst = green.setdefault(force["no"], [])
            alias = f"G{force['no']}{chr(ord('a') + len(lst))}"
            lst.append(alias)
            out.append(force_label(alias, "green", force))

    out += ["", "' ===== 類別（沿用底圖） ====="]
    for block in base["classes"]:
        out += block
    out += ["", "' ===== 關係（沿用底圖） ====="] + base["relations"]

    used_ops, used_class_lines, links = set(), set(), {}
    out += ["", "' ===== 衝突點（行為改成獨立附註） ====="]
    for c in data["conflicts"]:
        pairs, link = conflict_targets(c["point"], base)
        if not link:
            warnings.append(f"衝突 {c['no']} 的衝突點「{c['point']}」找不到 `類別.操作`；衝突點附註要手動補上連線")
            continue
        link_key = tuple(link.split("::", 1))
        behavior = behavior_lines(pairs, base, used_class_lines)
        if link_key not in pairs and link_key in base["op_notes"]:
            behavior = [l.strip() for l in base["op_notes"][link_key][1:-1]] + behavior
        behavior = [w for line in behavior for w in wrap(line, 40)] or ["（底圖沒有這個操作的附註，請補上行為）"]
        used_ops.update(pairs)
        used_ops.add(link_key)
        title = BACKTICK_RE.sub(r"\1", c["point"])
        body = "\\n".join(behavior)
        out.append(f'note "<color:red><b>✕ 衝突點 {c["no"]}：{title}</b></color>\\n{body}" as N{c["no"]} #FFE4E4')
        out.append(f"N{c['no']} .. {link}")
        links[c["no"]] = f"N{c['no']}"

    out += ["", "' ===== Problem（每組衝突一則便條紙） ====="]
    for c in data["conflicts"]:
        if c["no"] not in links:
            continue
        body = "\\n".join(wrap(BACKTICK_RE.sub(r"\1", c["problem"]), 40))
        out.append(f'note "<b>Problem（衝突 {c["no"]}）</b>\\n{body}" as P{c["no"]}')
        out.append(f"P{c['no']} .. N{c['no']}")

    out += ["", "' ===== Force 射向衝突點 ====="]
    groups = [lst for lst in aliases.values()] + [lst for lst in green.values()]
    for lst in groups:
        out += [f"{a} -[hidden]right- {b}" for a, b in zip(lst, lst[1:])]
    out += [f"{a[0]} -[hidden]down- {b[0]}" for a, b in zip(groups, groups[1:])]
    for no, lst in aliases.items():
        target = links.get(no)
        if not target:
            warnings.append(f"衝突 {no} 沒有衝突點附註，Force 的箭頭沒有畫")
            continue
        out += [f"{a} -[#red,thickness=5]down-> {target}" for a in lst]
    if green:
        for no, lst in green.items():
            role_classes = [b[0].split()[2] if b[0].strip().startswith("abstract class") else b[0].split()[1]
                            for b in base["classes"] if re.search(rf"<<[^>]*\bC{no}\b[^>]*>>|<<C{no}[、 ]", b[0])]
            if not role_classes:
                warnings.append(f"上一輪衝突 {no} 在底圖找不到標著 C{no} 的類別，綠色箭頭沒有畫")
                continue
            for i, a in enumerate(lst):
                out.append(f"{a} -[#green,thickness=5]down-> {role_classes[min(i, len(role_classes) - 1)]}")

    out += ["", "' ===== 其餘操作的行為附註（沿用底圖） ====="]
    for key, block in base["op_notes"].items():
        if key not in used_ops:
            out += block
    for owner, block in base["class_notes"]:
        kept = [l for l in block[1:-1] if (owner, l) not in used_class_lines]
        out += [block[0]] + kept + [block[-1]]
    out += base["single_notes"]
    out.append("@enduml")
    out_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "output": str(out_path), "round": round_no, "forces": len(data["forces"]),
                      "conflicts": len(links), "resolved_forces": sum(len(v) for v in green.values()), "warnings": warnings}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
