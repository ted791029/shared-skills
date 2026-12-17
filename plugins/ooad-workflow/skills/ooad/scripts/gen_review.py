# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""流程結束時，由流程紀錄（ood-<主題>-reference/ood-<主題>-loop.md）、精煉紀錄（-refine.md）、察覺紀錄（-forces.md）、
對照表（-form.md）與架構紀錄（-architecture.md）（和流程紀錄同在 reference；察覺紀錄以外沒有就略過）、
需求檔旁的主圖 ood-<主題>.puml 與模組圖 模組/，在 ood-<主題>-reference/ 產生審查摘要 ood-<主題>-review.md，
給人或 AI 檢查設計；需求檔資料夾是 reference 的上一層。
檔頭連到主圖、最終版的快照與模組圖（從 reference 出發寫 ../…，同在 reference 的紀錄直接寫檔名）：
一、套了哪些模式：察覺紀錄各輪衝突表的每個衝突，附衝突點、Problem 與察覺表中這個衝突的每個 Force（分類、出處）；
    有對照表時只列對照表中存成新版的那一輪照卡套用的衝突（卡片標題「（Form：…；衝突 n）」對上該輪「衝突表：… 第 k 輪」）；
二、沒修好的問題：流程紀錄「沒修好的問題」，加上架構紀錄「仍存在的耦合」中以「沒修好」開頭的列、精煉紀錄「驗收核對」中矛盾的列；
三、直接修了什麼：對照表與架構紀錄各輪「### 直接修」、流程紀錄「直接修」的每一列；
四、驗收核對：精煉紀錄各輪「### 驗收核對」的每一列；
五、預設表：流程紀錄的預設表原樣列出（只有需求預設）；
六、沒套的候選與設計決定：衝突表上有、對照表卻沒有套成的衝突，察覺紀錄各輪「沒有衝突的候選」「預設的候選」「被擋住的候選」，
    以及精煉紀錄、對照表、架構紀錄各輪「### 設計決定」的每一列，每列標出來自哪一步、哪一輪；
七、沒有出處的元素：主圖上，類別、操作與線都找不到 S#、R#、C#、Q# 出處的（Q# 是依使用者的答案或需求預設寫上的元素，
    和 S#、R#、C# 一樣算有出處；屬性不檢查，主圖沒有掛在屬性上的出處）。
只讀紀錄、不判斷設計好壞；流程紀錄的狀態不是結束時不產生。"""

import argparse
import json
import re
import sys
from pathlib import Path

STATUS_RE = re.compile(r"^- 狀態：\s*結束.*?最終版\s*(v\d+)")
ROUND_RE = re.compile(r"^## 第\s*(\d+)\s*輪")
TAG_RE = re.compile(r"(?<![A-Za-z])[SRCQ]\d+")   # 出處：S#（需求句）、R#（Ⓑ）、C#（Ⓒ 後半）、Q#（使用者的答案或需求預設）
STEREO_C_RE = re.compile(r"<<\s*C\d+")
CLASS_RE = re.compile(r"^\s*(?:abstract\s+class|class|interface|enum)\s+([A-Za-z_]\w*)([^{]*)(\{)?\s*$")
OP_RE = re.compile(r"^\s*(?:\{abstract\}\s*|\{static\}\s*)*[+\-#~]?\s*(?:\{abstract\}\s*)?([A-Za-z_]\w*)\s*\(")
NOTE_OP_RE = re.compile(r"^\s*note\s+(?:left|right|top|bottom)\s+of\s+([A-Za-z_]\w*)::([A-Za-z_]\w*)\s*(?::\s*(.*))?$")
NOTE_CLASS_RE = re.compile(r"^\s*note\s+(?:left|right|top|bottom)\s+of\s+([A-Za-z_]\w*)\s*(?::\s*(.*))?$")
DESIGN_TITLE = "設計決定"
DESIGN_HEADER = ["要決定的事", "原文", "決定與理由", "另一種做法會改什麼", "回到哪一步"]
DESIGN_RECORDS = [("Ⓑ", "refine"), ("Ⓒ 後半", "form"), ("Ⓓ", "architecture")]   # (步驟, 紀錄檔名 ood-<主題>-<後綴>.md)
FIX_HEADER = ["步驟", "R#", "問題", "怎麼修", "依據"]
UNFIXED_HEADER = ["步驟", "問題", "在哪裡", "試過什麼"]
ACCEPTANCE_HEADER = ["情境", "走到哪些元素", "結果"]
NA_HEADER = ["步驟", "輪", "類型", "候選或要決定的事", "原文", "理由、預設或決定", "另一種做法會改什麼", "回到哪一步"]
FORM_FORCES_ROUND_RE = re.compile(r"衝突表：.*?第\s*(\d+)\s*輪")
FORM_CARD_RE = re.compile(r"^\*\*C\d+.*（Form：.*；\s*衝突\s*([\d、,，\s]+)）")
REL_RE = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:"[^"]*"\s*)?(<\|--|<\|\.\.|\*-->?|o-->?|-(?:\[[^\]]*\])?->|--|\.\.>|\.\.)\s*(?:"[^"]*"\s*)?([A-Za-z_]\w*)\s*(?::\s*(.*))?$')


def cells(line: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def tables_by_heading(lines: list[str]) -> list[tuple[str, str, list[str], list[list[str]], list[str]]]:
    """回傳 (輪, 小節標題, 表頭, 資料列, 小節中不在表格裡的文字行)；輪是「## 第 n 輪」的 n，沒有輪的寫空字串。"""
    result, rnd, title, header, rows, text = [], "", None, None, [], []

    def flush():
        if title is not None:
            result.append((rnd, title, header or [], rows[:], text[:]))

    for line in lines:
        if m := ROUND_RE.match(line):
            flush(); rnd, title, header, rows, text = m.group(1), None, None, [], []
        elif line.startswith("## "):
            flush(); rnd, title, header, rows, text = "", line[3:].strip(), None, [], []
        elif line.startswith("### "):
            flush(); title, header, rows, text = line[4:].strip(), None, [], []
        elif line.startswith("|") and title is not None:
            if re.match(r"^\|\s*-", line):
                continue
            if header is None:
                header = cells(line)
            else:
                rows.append(cells(line))
        elif title is not None and line.strip():
            text.append(line.strip())
    flush()
    return result


def md_row(values: list[str]) -> str:
    return "| " + " | ".join(v.replace("\n", " ") for v in values) + " |"


def form_applied(form_lines: list[str] | None) -> set[tuple[str, str]] | None:
    """對照表中「產生」寫存成新版的每一輪照卡套用的 (察覺紀錄的輪, 衝突編號)；沒有對照表時回傳 None（衝突表全列）。"""
    if form_lines is None:
        return None
    applied, rounds, current = set(), [], None
    for line in form_lines:
        if ROUND_RE.match(line):
            current = {"forces": None, "saved": False, "cards": []}
            rounds.append(current)
        elif current is None:
            continue
        elif (m := FORM_FORCES_ROUND_RE.search(line)) and line.startswith("- 衝突表"):
            current["forces"] = m.group(1)
        elif line.startswith("- 產生") and "存成" in line:
            current["saved"] = True
        elif m := FORM_CARD_RE.match(line):
            current["cards"] += re.findall(r"\d+", m.group(1))
    for r in rounds:
        if r["saved"] and r["forces"]:
            applied |= {(r["forces"], n) for n in r["cards"]}
    return applied


def applied_patterns(forces_lines: list[str], applied: set[tuple[str, str]] | None) -> tuple[list[str], list[list[str]]]:
    """第一節的內容，以及衝突表上有、對照表沒有套成的衝突（寫成 NA_HEADER 的八欄，放第六節）。"""
    sections = tables_by_heading(forces_lines)
    out, skipped = [], []
    for rnd, title, _, rows, _ in sections:
        if title != "衝突表":
            continue
        for row in rows:
            if len(row) < 4:
                continue
            number = re.match(r"\d+", row[0])
            n = number.group(0) if number else row[0]
            if applied is not None and (rnd, n) not in applied:
                skipped.append(["Ⓒ 前半", rnd, "衝突沒有套成", f"衝突 {row[0]}：{row[1]}", "—",
                                f"衝突表選了 {row[3]}，對照表沒有照卡套成（理由見對照表）", "—", "—"])
                continue
            out += [f"### 衝突 {row[0]}（第 {rnd} 輪）→ {row[3]}", "", f"- 衝突點：{row[1]}", f"- Problem：{row[2]}", "",
                    "| Force | 分類 | 出處 |", "|---|---|---|"]
            for frnd, ftitle, _, frows, _ in sections:
                if frnd == rnd and ftitle == "察覺表":
                    out += [md_row([f[1], f[3], f[4]]) for f in frows if len(f) >= 5 and re.match(rf"^{re.escape(n)}\b", f[0])]
            out.append("")
    return out or ["無（察覺紀錄沒有套成的衝突）", ""], skipped


def forces_not_applied(forces_lines: list[str]) -> list[list[str]]:
    """察覺紀錄各輪沒套的候選，每列寫成 NA_HEADER 的八欄。"""
    step, out = "Ⓒ 前半", []
    for rnd, title, _, rows, text in tables_by_heading(forces_lines):
        if title == "沒有衝突的候選":
            for row in rows:
                if len(row) >= 2:
                    out.append([step, rnd, "沒有衝突", row[0], "—", row[1], "—", "—"])
            for line in text:
                if line.startswith("沿用"):
                    out.append([step, rnd, "沿用前一輪", "—", "—", line, "—", "—"])
        elif title == "預設的候選":
            for row in rows:
                if len(row) >= 6:
                    back = row[6] if len(row) >= 7 else "—"
                    out.append([step, rnd, f"預設（{row[0]}）", row[1], row[2], row[4], row[5], back])
        elif title == "被擋住的候選":
            for row in rows:
                if len(row) >= 3:
                    out.append([step, rnd, "被擋住", row[0], "—", f"{row[1]}（{row[2]}）", "—", "—"])
    return out


def design_decisions(step: str, lines: list[str]) -> list[list[str]]:
    """一份紀錄各輪「### 設計決定」的每一列，寫成 NA_HEADER 的八欄；欄位依固定表頭的欄名找，找不到欄名時依位置取。
    只寫「無」或「—」的列略過。"""
    out = []
    for rnd, title, header, rows, _ in tables_by_heading(lines):
        if title != DESIGN_TITLE:
            continue
        index = [header.index(name) if name in header else i for i, name in enumerate(DESIGN_HEADER)]
        for row in rows:
            if not any(c and c not in ("無", "—") for c in row):
                continue
            values = [row[i] if i < len(row) and row[i] else "—" for i in index]
            out.append([step, rnd, "設計決定"] + values)
    return out


def not_applied(forces_lines: list[str], records: list[tuple[str, list[str]]], skipped: list[list[str]]) -> list[str]:
    """第六節：沒有套成的衝突與察覺紀錄沒套的候選，接著是各步紀錄的設計決定（依 DESIGN_RECORDS 的步驟順序）。"""
    rows = skipped + forces_not_applied(forces_lines)
    for step, lines in records:
        rows += design_decisions(step, lines)
    if not rows:
        return ["無", ""]
    return [md_row(NA_HEADER), "|" + "---|" * len(NA_HEADER)] + [md_row(r) for r in rows] + [""]


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ([md_row(header), "|" + "---|" * len(header)] + [md_row(r) for r in rows] if rows else ["無"]) + [""]


def rows_of(lines: list[str], wanted: str, width: int) -> list[list[str]]:
    """一份紀錄各輪某個小節的資料列，欄數不足的補「—」；只寫「無」或「—」的列略過。"""
    return [(row + ["—"] * width)[:width] for _, title, _, rows, _ in tables_by_heading(lines) if title == wanted
            for row in rows if any(c not in ("", "無", "—") for c in row)]


def direct_fixes(records: list[tuple[str, list[str]]], loop_lines: list[str]) -> list[list[str]]:
    out = [[step] + row for step, lines in records for row in rows_of(lines, "直接修", 4)]
    return out + [[row[1], row[0]] + row[2:] for row in rows_of(loop_lines, "直接修", 5)]


def unfixed(records: list[tuple[str, list[str]]], loop_lines: list[str]) -> list[list[str]]:
    out = [["流程紀錄"] + row for row in rows_of(loop_lines, "沒修好的問題", 3)]
    known = " ".join(c for row in out for c in row)
    for step, lines in records:
        out += [[step, row[0], "—", row[1]] for row in rows_of(lines, "仍存在的耦合", 2) if row[1].startswith("沒修好") and row[0] not in known]
        out += [[step, f"驗收情境 {row[0]} 和需求矛盾", row[1], row[2]] for row in rows_of(lines, "驗收核對", 3)
                if row[2].startswith("矛盾") and row[0] not in known]
    return out


def preset_table(loop_lines: list[str]) -> list[str]:
    for _, title, header, rows, _ in tables_by_heading(loop_lines):
        if title == "預設表" and header:
            return [md_row(header), "|" + "---|" * len(header)] + [md_row(r) for r in rows] + [""]
    return ["流程紀錄沒有預設表。", ""]


def unsourced(puml_lines: list[str]) -> list[str]:
    classes, ops, stereo, class_notes, op_notes, rels = {}, {}, set(), {}, {}, []
    current, note_target, note_buf = None, None, []
    for line in puml_lines:
        text = line.strip()
        if text.startswith("'") or not text:
            continue
        if note_target is not None:
            if text == "end note":
                kind, key = note_target
                (op_notes if kind == "op" else class_notes).setdefault(key, []).extend(note_buf)
                note_target, note_buf = None, []
            else:
                note_buf.append(text)
            continue
        if m := NOTE_OP_RE.match(text):
            key = f"{m.group(1)}.{m.group(2)}"
            if m.group(3):
                op_notes.setdefault(key, []).append(m.group(3))
            else:
                note_target = ("op", key)
            continue
        if m := NOTE_CLASS_RE.match(text):
            if m.group(2):
                class_notes.setdefault(m.group(1), []).extend(m.group(2).split("\\n"))
            else:
                note_target = ("class", m.group(1))
            continue
        if current is not None:
            if text == "}":
                current = None
            elif (m := OP_RE.match(text)) and not classes[current]:
                ops[f"{current}.{m.group(1)}"] = current
            continue
        if m := CLASS_RE.match(text):
            name = m.group(1)
            classes[name] = text.startswith("enum")
            if STEREO_C_RE.search(m.group(2) or ""):
                stereo.add(name)
            current = name if m.group(3) else None
            continue
        if m := REL_RE.match(text):
            rels.append((m.group(1), m.group(2), m.group(3), m.group(4) or ""))

    def tagged(texts: list[str]) -> bool:
        return any(TAG_RE.search(t) for t in texts)

    def op_sourced(op: str, cls: str) -> bool:
        name = op.split(".", 1)[1]
        notes = class_notes.get(cls, [])
        return tagged(op_notes.get(op, [])) or (any(name in t for t in notes) and tagged(notes))

    out = []
    for op, cls in ops.items():
        if not op_sourced(op, cls):
            out.append(f"- 操作 `{op}`")
    rel_tagged = {end for a, _, b, label in rels if TAG_RE.search(label) for end in (a, b)}
    for name, is_enum in classes.items():
        members = [op for op, cls in ops.items() if cls == name]
        if not (name in stereo or tagged(class_notes.get(name, [])) or name in rel_tagged
                or any(op_sourced(op, name) for op in members)):
            out.append(f"- {'列舉' if is_enum else '類別'} `{name}`")
    for a, arrow, b, label in rels:
        if not TAG_RE.search(label):
            out.append(f"- 線 `{a} {arrow} {b}`" + (f"（{label}）" if label else ""))
    return (out or ["無"]) + [""]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="由流程紀錄、各步的紀錄、主圖與模組圖產生審查摘要 ood-<主題>-review.md。")
    parser.add_argument("loop", help="流程紀錄 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md；察覺紀錄與精煉紀錄、對照表、架構紀錄在它旁邊"
                                     "（後三者沒有就略過），"
                                     "主圖 ood-<主題>.puml、模組/ 與歷史資料夾 ood-<主題>-history/ 在 reference 的上一層")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    loop = Path(parse_args().loop)
    if not loop.exists() or not loop.name.endswith("-loop.md"):
        print(f"錯誤：找不到流程紀錄 {loop}。傳入 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md。", file=sys.stderr)
        return 1
    stem = loop.name[: -len("-loop.md")]
    ref = loop.absolute().parent
    if ref.name != f"{stem}-reference":
        print(f"錯誤：流程紀錄 {loop} 不在 {stem}-reference/ 裡。把各步的紀錄與流程紀錄移進需求檔旁的 {stem}-reference/，"
              f"再傳入 {stem}-reference/{loop.name}。", file=sys.stderr)
        return 1
    outer = ref.parent
    loop_lines = loop.read_text(encoding="utf-8").splitlines()
    final = next((m.group(1) for line in loop_lines if (m := STATUS_RE.match(line))), None)
    if final is None:
        print("錯誤：流程紀錄的狀態不是「結束，最終版 v<n>」。流程結束後再產生審查摘要。", file=sys.stderr)
        return 1
    forces, puml = ref / f"{stem}-forces.md", outer / f"{stem}.puml"
    missing = [str(p) for p in (forces, puml) if not p.exists()]
    if missing:
        print(f"錯誤：找不到 {'、'.join(missing)}。審查摘要要讀察覺紀錄（和流程紀錄同在 {ref.name}/）與主圖（在 {ref.name}/ 的上一層）。",
              file=sys.stderr)
        return 1
    history = outer / f"{stem}-history"
    snapshot = next(iter(sorted((history / "主圖").glob(f"{final}-*.puml"))), None)
    if snapshot is None:
        print(f"錯誤：找不到最終版 {final} 的快照 {history.name}/主圖/{final}-*.puml。確認改主圖的步驟都用 save_snapshot.py 存了快照。", file=sys.stderr)
        return 1
    module_dir = outer / "模組"
    if not (module_dir / "總覽.mmd").is_file():
        print(f"錯誤：找不到 {module_dir}/總覽.mmd。以 ood-architecture 的 gen_mermaid.py --publish 把模組圖發布到主圖旁。", file=sys.stderr)
        return 1
    modules = sorted(module_dir.rglob("*.mmd"), key=lambda q: (q.parent != module_dir, q.relative_to(module_dir).as_posix()))
    rel = lambda q: "../" + q.relative_to(outer).as_posix()   # 從 reference 出發
    forces_lines = forces.read_text(encoding="utf-8").splitlines()
    records = [(step, ref / f"{stem}-{suffix}.md") for step, suffix in DESIGN_RECORDS]
    records = [(step, path) for step, path in records if path.is_file()]   # 沒有的紀錄略過
    out = [f"# {stem[4:] if stem.startswith('ood-') else stem} 審查摘要", "",
           f"- 最終版：{final}，主圖 [{puml.name}]({rel(puml)})（快照 [{snapshot.name}]({rel(snapshot)})）",
           "- 模組圖：" + "、".join(f"[{q.relative_to(module_dir).as_posix()}]({rel(q)})" for q in modules),
           "- 依據：" + "、".join(f"[{q.name}]({q.name})" for q in [loop, forces] + [path for _, path in records]), "",
           "## 一、套了哪些模式", ""]
    record_lines = [(step, path.read_text(encoding="utf-8").splitlines()) for step, path in records]
    form_lines = next((lines for step, lines in record_lines if step == "Ⓒ 後半"), None)
    section1, skipped = applied_patterns(forces_lines, form_applied(form_lines))
    out += section1
    accepted = [row for _, lines in record_lines for row in rows_of(lines, "驗收核對", 3)]
    fixes, broken = direct_fixes(record_lines, loop_lines), unfixed(record_lines, loop_lines)
    out += ["## 二、沒修好的問題", ""] + table(UNFIXED_HEADER, broken)
    out += ["## 三、直接修了什麼", "", "初步精煉之後當場修的改動；Ⓑ 自己的改動見精煉紀錄的改動表。", ""] + table(FIX_HEADER, fixes)
    out += ["## 四、驗收核對", ""] + table(ACCEPTANCE_HEADER, accepted)
    out += ["## 五、預設表", "", "需求問題的預設（設計的事不進預設表，見第六節）。", ""] + preset_table(loop_lines)
    section6 = not_applied(forces_lines, record_lines, skipped)
    out += ["## 六、沒套的候選與設計決定", "",
            "衝突表上有、對照表沒有套成的衝突，察覺紀錄沒套的候選，以及精煉紀錄、對照表、架構紀錄的設計決定；設計決定由各步依判準決定，不是待確認的問題。", ""] + section6
    section7 = unsourced(puml.read_text(encoding="utf-8").splitlines())
    out += ["## 七、沒有出處的元素", "", "主圖上找不到 S#、R#、C#、Q# 出處的類別、操作與線（屬性不檢查）。", ""] + section7
    review = ref / f"{stem}-review.md"
    review.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "review": str(review), "final": final, "snapshot": snapshot.name,
                      "modules": [q.relative_to(module_dir).as_posix() for q in modules],
                      "design_records": [path.name for _, path in records],
                      "conflicts_not_applied": [r[3] for r in skipped],
                      "unfixed": [row[1] for row in broken], "direct_fixes": [row[1] for row in fixes], "acceptance_checked": len(accepted),
                      "design_decisions": sum(1 for l in section6 if l.startswith("| ") and "| 設計決定 |" in l),
                      "unsourced": [l[2:] for l in section7 if l.startswith("- ")]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
