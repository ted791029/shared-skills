# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 OOA 分析紀錄（ooa-<主題>.md）與類別圖（ooa-<主題>.puml）是否符合 ooa skill 的紀錄格式與萃取規則：
每句都有紀錄、判斷路徑沿思路圖基準（rules/baselines/ooa-詳細思路圖.md）的節點與去向前進、元素沒有重複抽出、沒有引用後面的句子，
2.2、2.3.1、2.3.2 的答案附上原文依據，命名合乎慣例，重跑的列編號接續且對得上標頭的重跑紀錄；
最終類別圖與 .puml 一致、每個元素與線的出處對得上逐句紀錄、追溯索引取第一次抽出的句子、待確認清單與紀錄中的 Q# 一致，
且每個操作都有行為附註。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
NODE_RE = re.compile(r"^\s*(\d\.\d(?:\.\d)?)(?!\d)")
SENTENCE_REF_RE = re.compile(r"(?<![A-Za-z0-9])S(\d+)(?!\d)")
HEADING_IDS_RE = re.compile(r"S(\d+)(?:\s*[–\-~～]\s*S?(\d+))?")
POINT_ID_RE = re.compile(r"^(?:S(\d+)-)?P(\d+)$")
LINE_ID_RE = re.compile(r"^(?:S(\d+)-)?L(\d+)$")
SUPPLEMENT_RE = re.compile(r"補充\s*S\d+-[PL]\d+")
CLASS_DECL_RE = re.compile(r"類別\s*`([A-Za-z_]\w*)`")
MEMBER_DECL_RE = re.compile(r"`([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*[(:]")
STEREOTYPE_RE = re.compile(r"<<([^>]*)>>")
CJK_RE = re.compile(r"[　-鿿＀-￯]")
PUML_CLASS_RE = re.compile(r"^(abstract\s+class|class|enum)\s+([A-Za-z_]\w*)\s*\{\s*$")
MMD_CLASS_RE = re.compile(r"^class\s+([A-Za-z_]\w*)\s*\{\s*$")
MMD_KIND_RE = re.compile(r"^<<(abstract|enumeration)>>\s+([A-Za-z_]\w*)\s*$")
RELATION_RE = re.compile(r'^([A-Za-z_]\w*)\s+(?:"([^"]*)"\s+)?(<\|--|\*-->|o-->|\*--|o--|-->|--|\.\.>)\s+(?:"([^"]*)"\s+)?([A-Za-z_]\w*)\s*(?::\s*(.*?))?\s*$')
DIRECTION_MARKS = ("→", "—")
PUML_MEMBER_NOTE_RE = re.compile(r"^note\s+(?:left|right)\s+of\s+([A-Za-z_]\w*)::(\S+)\s*$")
PUML_CLASS_NOTE_RE = re.compile(r"^note\s+(?:top|bottom|left|right)\s+of\s+([A-Za-z_]\w*)\s*:\s*(.*)$")
MMD_NOTE_RE = re.compile(r'^note\s+for\s+([A-Za-z_]\w*)\s+"(.*)"\s*$')
OPERATION_NAME_RE = re.compile(r"^[+\-#~]?\s*([A-Za-z_]\w*)\s*\(")
POINT_REF_RE = re.compile(r"\[S\d+-P\d+\]")
PSEUDOCODE_RE = re.compile(r"[{}]|\breturn\b|\belse\s+if\b", re.I)
KIND_LABEL = {"class": "一般類別", "abstract": "抽象類別", "enumeration": "列舉"}
MAX_NOTE_LINES = 6


BASELINE_PATH = SCRIPT_DIR.parent / "rules" / "baselines" / "ooa-詳細思路圖.md"
BASELINE_NODE_RE = re.compile(r"^\d\.\d(?:\.\d)?$")
BASELINE_TARGET_RE = re.compile(r"(?:^|→)\s*(\d\.\d(?:\.\d)?)(?![\d.])")
# 以下常數對應 ooa-sentence 的規則：屬性判準 Rule 5、紀錄撰寫判準 Rule 1 與 Rule 4、繼承關聯判準 Rule 3
PRIMITIVE_TYPES = ["int", "number", "string", "bool", "date"]
RELATIONSHIP_TYPES = ["繼承", "複合", "聚合", "關聯", "依賴", "關聯類別", "關聯（衍生）"]
NEW_CLASS_STYLE = "fill:#ffe08a"
HAS_A_REQUIRED_NODES = {"複合": ["2.3.1", "2.4"], "聚合": ["2.3.1", "2.3.2", "2.4"], "關聯": ["2.3.1", "2.3.2", "2.4"], "關聯類別": ["2.3.1", "2.4", "2.5"]}
HAS_A_FORBIDDEN_NODES = {"複合": ["2.3.2"]}
# ooa-sentence 結構行為侷限判準 Rule 4 禁用的操作名稱
FORBIDDEN_OPERATION_RE = re.compile(r"^(handle|on[A-Z]|validate)|[Mm]anager|[Ss]trategy")
PASCAL_RE = re.compile(r"^[A-Z][A-Za-z0-9]*$")
CAMEL_RE = re.compile(r"^[a-z][A-Za-z0-9]*$")
ENUM_VALUE_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
QUESTION_RE = re.compile(r"(?<![A-Za-z0-9])Q(\d+)(?!\d)")
LABEL_REF_RE = re.compile(r"S(\d+)-([PL])(\d+)")
RERUN_MARK_RE = re.compile(r"〔重跑\s*(\d+)")
RERUN_HEADER_RE = re.compile(r"^-\s*重跑\s*(\d+)[（(：:]")
# 依賴判準 Rule 1、繼承關聯判準 Rule 3：這些答案要在括號寫出原文依據
REASON_REQUIRED = [("2.2", "是", "2.2 行為外仍存在？答「是」"), ("2.3.1", "", "2.3.1 部分能獨立存在？"), ("2.3.2", "是", "2.3.2 控制權？答「是」")]


def load_graph() -> dict:
    """解析思路圖基準：條目欄為節點編號的列是判斷節點，去向欄中「→ 節點編號」是邊。
    點的入口：非節點條目（單句分析的兩條路）指向的 1.x 節點、1.1 與它的下一個節點（紀錄可從 1.2 起寫），以及去向接回 1.x 的 2.x 節點；
    線的入口：非節點條目（互動）指向的 2.x 節點。"""
    if not BASELINE_PATH.is_file():
        raise FileNotFoundError(f"找不到思路圖基準 {BASELINE_PATH}。基準要放在 ooa skill 的 rules/baselines/ooa-詳細思路圖.md。")
    nodes, edges, outside_targets = {}, {}, set()
    for line in BASELINE_PATH.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = split_row(line)
        if len(cells) < 3 or cells[0] == "條目":
            continue
        targets = BASELINE_TARGET_RE.findall(cells[2])
        if BASELINE_NODE_RE.match(cells[0]):
            nodes[cells[0]] = cells[1]
            edges[cells[0]] = list(dict.fromkeys(targets))
        else:
            outside_targets.update(targets)
    if not nodes:
        raise ValueError(f"{BASELINE_PATH} 沒有可解析的節點列。條目表第一欄要是節點編號（例如 1.2），去向欄以「→ 節點編號」寫出下一個節點。")
    point_entries = {n for n in outside_targets if n.startswith("1.")} | set(edges.get("1.1", [])) | {"1.1"}
    point_entries |= {n for n, t in edges.items() if n.startswith("2.") and any(x.startswith("1.") for x in t)}
    line_entries = {n for n in outside_targets if n.startswith("2.")}
    return {"nodes": nodes, "edges": edges, "entries": {"point": sorted(point_entries), "line": sorted(line_entries)}}


def strip_parens(text: str) -> str:
    out, depth = [], 0
    for ch in text:
        if ch in "（(":
            depth += 1
        elif ch in "）)" and depth:
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def split_row(line: str) -> list[str]:
    cells = re.split(r"(?<!\\)\|", line.strip())
    return [c.strip() for c in cells[1:-1]]


def parse_ids(text: str) -> list[int]:
    numbers = []
    for m in HEADING_IDS_RE.finditer(text):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else start
        numbers.extend(range(start, end + 1))
    return numbers


def region(lines: list[str], start_marker: str, end_markers: tuple[str, ...]) -> list[str] | None:
    for i, line in enumerate(lines):
        if line.startswith(start_marker):
            out = [line]
            for nxt in lines[i + 1:]:
                if nxt.startswith(end_markers):
                    break
                out.append(nxt)
            return out
    return None


def table_rows(lines: list[str] | None) -> list[list[str]]:
    rows = []
    for line in lines or []:
        if not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = split_row(line)
        if cells and cells[0] == "ID":
            continue
        rows.append(cells)
    return rows


def mermaid_blocks(lines: list[str]) -> list[tuple[int, list[str]]]:
    blocks, i = [], 0
    while i < len(lines):
        if lines[i].strip() == "```mermaid":
            body, j = [], i + 1
            while j < len(lines) and lines[j].strip() != "```":
                body.append(lines[j])
                j += 1
            blocks.append((i + 1, body))
            i = j
        i += 1
    return blocks


def empty_model() -> dict:
    return {"kinds": {}, "members": {}, "relations": [], "class_notes": [], "member_notes": []}


def relation_key(m: re.Match) -> tuple:
    a, ma, arrow, mb, b, label = m.groups()
    return (a, ma or "", arrow, mb or "", b, re.sub(r"\s+", " ", label or "").strip())


def relation_text(key: tuple) -> str:
    a, ma, arrow, mb, b, label = key
    parts = [a, f'"{ma}"' if ma else "", arrow, f'"{mb}"' if mb else "", b]
    text = " ".join(p for p in parts if p)
    return f"{text} : {label}" if label else text


def normalize_note(text: str) -> str:
    return text.replace("<br>", "\n").replace("\\n", "\n").strip()


def read_class_body(lines: list[str], i: int, comment: str) -> tuple[list[tuple[int, str]], int]:
    body = []
    while i < len(lines) and lines[i].strip() != "}":
        text = lines[i].strip()
        if text and not text.startswith(comment):
            body.append((i + 1, text))
        i += 1
    return body, i + 1


def parse_puml(lines: list[str]) -> tuple[dict, list[tuple[int, str]]]:
    model, problems, i = empty_model(), [], 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s.startswith(("'", "@", "hide ", "skinparam ")):
            i += 1
            continue
        if m := PUML_CLASS_RE.match(s):
            kind = {"class": "class", "enum": "enumeration"}.get(m.group(1), "abstract")
            model["kinds"][m.group(2)] = kind
            model["members"][m.group(2)], i = read_class_body(lines, i + 1, "'")
            continue
        if m := PUML_MEMBER_NOTE_RE.match(s):
            start, body, i = i + 1, [], i + 1
            while i < len(lines) and lines[i].strip() != "end note":
                if lines[i].strip():
                    body.append(lines[i].strip())
                i += 1
            if i >= len(lines):
                problems.append((start, f"「{s}」缺少 end note。行為附註要以 end note 獨立一行結尾。"))
            model["member_notes"].append((start, m.group(1), m.group(2), body))
            i += 1
            continue
        if m := PUML_CLASS_NOTE_RE.match(s):
            model["class_notes"].append((m.group(1), normalize_note(m.group(2))))
        elif s.startswith("note"):
            problems.append((i + 1, f"無法辨識的附註「{s}」。行為附註寫成「note left of 類別::操作名」到「end note」，類別附註寫成「note <top|bottom|left|right> of 類別 : 內容」（四個位置都可）。"))
        elif m := RELATION_RE.match(s):
            model["relations"].append(relation_key(m))
        else:
            problems.append((i + 1, f"無法辨識的內容「{s}」。只能寫類別、列舉、關聯、繼承、依賴與附註，格式依 class-diagram.puml 樣板。"))
        i += 1
    return model, problems


def parse_mermaid(lines: list[str]) -> dict:
    model, i = empty_model(), 0
    while i < len(lines):
        s = lines[i].strip()
        if m := MMD_CLASS_RE.match(s):
            model["kinds"].setdefault(m.group(1), "class")
            model["members"][m.group(1)], i = read_class_body(lines, i + 1, "%%")
            continue
        if m := MMD_KIND_RE.match(s):
            model["kinds"][m.group(2)] = m.group(1)
        elif m := MMD_NOTE_RE.match(s):
            model["class_notes"].append((m.group(1), normalize_note(m.group(2))))
        elif m := RELATION_RE.match(s):
            model["relations"].append(relation_key(m))
        i += 1
    return model


def operation_names(members: list[tuple[int, str]]) -> list[str]:
    return [m.group(1) for _, text in members if (m := OPERATION_NAME_RE.match(text))]


class Checker:
    def __init__(self, md_path: Path, puml_path: Path, graph: dict):
        self.md_path = md_path
        self.puml_path = puml_path
        self.graph = graph
        self.lines = md_path.read_text(encoding="utf-8").splitlines()
        self.puml_lines = puml_path.read_text(encoding="utf-8").splitlines() if puml_path.is_file() else None
        self.errors: list[dict] = []
        self.first_class: dict[str, str] = {}
        self.first_member: dict[str, str] = {}
        self.first_line: dict[tuple[str, str], str] = {}
        self.ids: set[tuple[int, str, int]] = set()
        self.record_questions: set[int] = set()
        self.rerun_marks: list[tuple[str, int]] = []
        self.record_text = ""

    def error(self, location: str, check: str, message: str) -> None:
        self.errors.append({"location": location, "check": check, "message": message})

    def sentence_blocks(self) -> list[tuple[str, list[int], list[str]]]:
        blocks, current = [], None
        for line in self.lines:
            if line.startswith(("## ", "### ")) or line.strip() == "---":
                if current:
                    blocks.append(current)
                    current = None
                m = re.match(r"^### (S\d+.*)$", line)
                if m:
                    heading = m.group(1)
                    current = (heading, parse_ids(heading.split("（")[0]), [])
                continue
            if current:
                current[2].append(line)
        if current:
            blocks.append(current)
        return blocks

    def design_sentences(self) -> list[int]:
        numbers, inside = [], False
        for line in self.lines:
            if line.startswith("## "):
                inside = "設計需求" in line
                continue
            if inside and line.startswith("|"):
                cells = split_row(line)
                if cells and cells[0].startswith("S"):
                    numbers.extend(parse_ids(cells[0]))
        return numbers

    def check_continuity(self, blocks) -> int:
        seen: dict[int, int] = {}
        for _, numbers, _ in blocks:
            for n in numbers:
                seen[n] = seen.get(n, 0) + 1
        for n in self.design_sentences():
            seen[n] = seen.get(n, 0) + 1
        if not seen:
            self.error("全文", "句子紀錄", "找不到任何「### S#」句子標題。每一句都要以「### S1」這類標題開頭記錄。")
            return 0
        top = max(seen)
        missing = [n for n in range(1, top + 1) if n not in seen]
        if missing:
            self.error("全文", "句子紀錄", f"句號不連續，缺少 {', '.join(f'S{n}' for n in missing)}。補上這些句子的紀錄（前處理判準 Rule 1、Rule 4、Rule 5）。")
        dup = [n for n, c in seen.items() if c > 1]
        if dup:
            self.error("全文", "句子紀錄", f"{', '.join(f'S{n}' for n in sorted(dup))} 出現在多個句子段落或設計需求表中。刪除重複的紀錄，只保留一處（前處理判準 Rule 1）。")
        return top

    def check_path(self, location: str, kind: str, path: str) -> None:
        edges = self.graph["edges"]
        segments = strip_parens(path).split("→")
        if len(segments) > 1 and segments[0].strip().startswith("補充"):
            segments = segments[1:]
        nodes = [m.group(1) for seg in segments if (m := NODE_RE.match(seg))]
        if not NODE_RE.match(segments[0]) or not nodes:
            self.error(location, "判斷路徑", f"判斷路徑沒有以節點編號開頭，收到「{path}」。改成以節點編號開頭，例如「1.2 實體？…」或「2.1 需求定義…」（ooa-sentence 紀錄撰寫判準 Rule 2）。")
            return
        prefix = "1." if kind == "point" else "2."
        if SUPPLEMENT_RE.search(path):
            if not nodes[0].startswith(prefix):
                self.error(location, "判斷路徑", f"補充前句的{'點' if kind == 'point' else '線'}的路徑從「{nodes[0]}」開始；改從 {prefix}x 節點開始（ooa-sentence 紀錄撰寫判準 Rule 2）。")
        elif nodes[0] not in self.graph["entries"][kind]:
            entries = "、".join(self.graph["entries"][kind])
            self.error(location, "判斷路徑", f"{'點' if kind == 'point' else '線'}的判斷路徑從「{nodes[0]}」開始，不是思路圖基準的入口；改從 {entries} 開始，補充前句已抽出的元素時在路徑註明「補充 S#-P#」或「補充 S#-L#」（ooa-sentence 紀錄撰寫判準 Rule 2）。")
        for a, b in zip(nodes, nodes[1:]):
            if a not in edges:
                self.error(location, "判斷路徑", f"節點「{a}」不在思路圖基準中；改用 {'、'.join(edges)} 之一（ooa-sentence 紀錄撰寫判準 Rule 2）。")
            elif b not in edges[a]:
                allowed = "、".join(edges[a]) or "結果（不能再接節點）"
                self.error(location, "判斷路徑", f"從 {a} 跳到 {b} 不是思路圖基準的邊；{a} 之後改接 {allowed}（ooa-sentence 紀錄撰寫判準 Rule 2）。")

    def check_has_a(self, location: str, relation: str, path: str, multiplicity: str) -> None:
        required = HAS_A_REQUIRED_NODES.get(relation)
        if required is None:
            return
        if not any(mark in multiplicity for mark in DIRECTION_MARKS) or "↔" in multiplicity:
            self.error(location, "基數與方向", f"{relation}的基數欄沒有寫出導覽方向，收到「{multiplicity}」。單向寫「A m → B n」，雙向寫「A m — B n」（ooa-sentence 基數與方向判準 Rule 1、Rule 3）。")
        if SUPPLEMENT_RE.search(path):
            return
        segments = strip_parens(path).split("→")
        nodes = [m.group(1) for seg in segments if (m := NODE_RE.match(seg))]
        missing = [n for n in required if n not in nodes]
        if missing:
            self.error(location, "HAS-A 細分", f"{relation}的判斷路徑缺少 {'、'.join(missing)}；補上這些節點的問答（ooa-sentence 繼承關聯判準 Rule 3、紀錄撰寫判準 Rule 2）。")
        extra = [n for n in HAS_A_FORBIDDEN_NODES.get(relation, []) if n in nodes]
        if extra:
            self.error(location, "HAS-A 細分", f"{relation}在 2.3.1 已答「否」而完成分類，路徑卻經過 {'、'.join(extra)}；刪除這些節點（ooa-sentence 繼承關聯判準 Rule 3）。")

    def check_forward_refs(self, location: str, text: str, top: int) -> None:
        for m in SENTENCE_REF_RE.finditer(text):
            if int(m.group(1)) > top:
                self.error(location, "只看本句", f"引用了晚於本句的 S{m.group(1)}；刪除這個引用，該內容在那一句以補充列寫出（ooa-sentence 詞彙辨識判準 Rule 1）。")

    def check_block(self, heading: str, numbers: list[int], body: list[str]) -> None:
        sid = heading.split("（")[0].strip()
        top = max(numbers) if numbers else 0
        for line in body:
            self.record_questions.update(int(q) for q in QUESTION_RE.findall(line))
        no_new = [l for l in body if l.startswith("無新增")]
        if no_new:
            self.check_forward_refs(sid, no_new[0], top)
            return
        markers = {"①": "**① 標註原文**", "②": "**② 點的萃取**", "③": "**③ 線的萃取**", "④": "**④ 本句增量圖**"}
        missing = [k for k, v in markers.items() if not any(l.startswith(v) for l in body)]
        if missing:
            self.error(sid, "紀錄結構", f"缺少 {'、'.join(missing)} 段。依 ooa-analysis.md 骨架補上；本句沒有新增元素時改寫成一行「無新增（…）」（ooa-sentence 詞彙辨識判準 Rule 2）。")
        annotation = "\n".join(region(body, markers["①"], ("**② ",)) or [])
        new_classes: list[str] = []
        seen_ids: set[tuple[str, str]] = set()
        rerun_started = {"P": False, "L": False}

        for cells in table_rows(region(body, markers["②"], ("**③ ", "**④ "))):
            loc = f"{sid} {cells[0] if cells else '?'}"
            if len(cells) != 4:
                self.error(loc, "點表格式", f"點表每列要有 4 欄（ID | 原文 | 判斷路徑 | 結果），收到 {len(cells)} 欄。刪除儲存格內的「|」（ooa-sentence 紀錄撰寫判準 Rule 8）。")
                continue
            row_id, _, path, result = cells
            if row_id.startswith("待確認"):
                continue
            m = POINT_ID_RE.match(row_id)
            if not m and row_id != "✗":
                self.error(loc, "點表格式", f"點的 ID 只能是 P#、S#-P#、✗ 或「待確認」，收到「{row_id}」。")
                continue
            if m and m.group(1) and int(m.group(1)) not in numbers:
                self.error(loc, "點表格式", f"ID 的句號 S{m.group(1)} 不在本段的句子 {sid} 中。")
            if m:
                self.register_id(loc, "P", m, numbers, row_id, seen_ids)
                self.check_rerun_order(loc, "P", result, rerun_started)
            self.check_path(loc, "point", path)
            self.check_forward_refs(loc, path + " " + result, top)
            if row_id == "✗":
                continue
            for cls in CLASS_DECL_RE.findall(result):
                if cls in self.first_class:
                    self.error(loc, "不重複", f"類別 {cls} 已在 {self.first_class[cls]} 抽出；刪除本列（ooa-sentence 詞彙辨識判準 Rule 2）。")
                else:
                    self.first_class[cls] = sid
                    new_classes.append(cls)
            for owner, member in MEMBER_DECL_RE.findall(result):
                key = f"{owner}.{member}"
                if key in self.first_member:
                    self.error(loc, "不重複", f"{key} 已在 {self.first_member[key]} 抽出；刪除本列，或只記本句對它新增的侷限（不要再寫型別或括號）（ooa-sentence 詞彙辨識判準 Rule 2）。")
                else:
                    self.first_member[key] = sid

        types = RELATIONSHIP_TYPES
        for cells in table_rows(region(body, markers["③"], ("**④ ",))):
            loc = f"{sid} {cells[0] if cells else '?'}"
            if len(cells) != 6:
                self.error(loc, "線表格式", f"線表每列要有 6 欄（ID | 原文 | 兩端 | 關係 | 判斷路徑 | 基數），收到 {len(cells)} 欄。刪除儲存格內的「|」，繼承寫成「A IS-A B」（ooa-sentence 紀錄撰寫判準 Rule 8）。")
                continue
            row_id, _, ends, relation, path, multiplicity = cells
            if row_id.startswith("待確認"):
                continue
            m = LINE_ID_RE.match(row_id)
            if not m and row_id != "✗":
                self.error(loc, "線表格式", f"線的 ID 只能是 L#、S#-L#、✗ 或「待確認」，收到「{row_id}」。")
                continue
            if m:
                self.register_id(loc, "L", m, numbers, row_id, seen_ids)
                self.check_rerun_order(loc, "L", " ".join(cells), rerun_started)
            self.check_path(loc, "line", path)
            self.check_reasons(loc, path)
            self.check_forward_refs(loc, " ".join([ends, path, multiplicity]), top)
            if row_id == "✗":
                continue
            if relation not in types:
                self.error(loc, "線的類型", f"關係欄收到「{relation}」；改成 {'、'.join(types)} 之一（ooa-sentence 紀錄撰寫判準 Rule 1）。")
                continue
            base = relation.replace("（衍生）", "")
            if f"⟩{base}L{m.group(2)}" not in annotation:
                self.error(loc, "線的類型", f"① 標註原文缺少「⟨片語⟩{base}L{m.group(2)}」。用 ⟨…⟩{base}L{m.group(2)} 標出這條線的原文（ooa-sentence 紀錄撰寫判準 Rule 1）。")
            if relation == "關聯（衍生）":
                continue
            self.check_has_a(loc, relation, path, multiplicity)
            if SUPPLEMENT_RE.search(path):
                continue
            key = (re.sub(r"\s+", "", ends), relation)
            if key in self.first_line:
                self.error(loc, "不重複", f"{ends} 的{relation}已在 {self.first_line[key]} 抽出；刪除本列，或改成路徑以「補充 S#-L#」開頭的補充列（ooa-sentence 詞彙辨識判準 Rule 2、紀錄撰寫判準 Rule 2）。")
            else:
                self.first_line[key] = sid

        incremental = "\n".join(region(body, markers["④"], ("知識表：",)) or [])
        style = NEW_CLASS_STYLE
        for cls in new_classes:
            if not re.search(rf"^\s*style\s+{re.escape(cls)}\s+[^\n]*{re.escape(style)}", incremental, re.M):
                self.error(sid, "增量圖", f"本句新開的類別 {cls} 在增量圖缺少黃底，加上「style {cls} fill:#ffe08a,stroke:#b38600,color:#000」（ooa-sentence 紀錄撰寫判準 Rule 4）。")

    def register_id(self, loc: str, kind: str, m: re.Match, numbers: list[int], row_id: str, seen_ids: set) -> None:
        if (kind, row_id) in seen_ids:
            self.error(loc, "編號接續", f"本段已有 {row_id}；改用表中最大編號的下一號（ooa-sentence 紀錄撰寫判準 Rule 11）。")
        seen_ids.add((kind, row_id))
        owners = [int(m.group(1))] if m.group(1) else numbers
        for n in owners:
            self.ids.add((n, kind, int(m.group(2))))

    def check_rerun_order(self, loc: str, kind: str, text: str, started: dict) -> None:
        marks = RERUN_MARK_RE.findall(text)
        for n in marks:
            self.rerun_marks.append((loc, int(n)))
        if marks:
            started[kind] = True
        elif started[kind]:
            self.error(loc, "編號接續", "這一列沒有「〔重跑 n：…〕」標記，卻排在重跑新增的列之後；把重跑新增的列移到表格末尾，既有列恢復原狀（ooa-sentence 紀錄撰寫判準 Rule 11）。")

    def check_reasons(self, loc: str, path: str) -> None:
        if SUPPLEMENT_RE.search(path):
            return
        for seg in path.split("→"):
            text = seg.strip()
            mm = NODE_RE.match(text)
            for node, answer, label in REASON_REQUIRED:
                if not mm or mm.group(1) != node:
                    continue
                after = text.split("？", 1)[1] if "？" in text else text
                if answer and not after.strip().startswith(answer):
                    continue
                if "（" not in text and "(" not in text:
                    self.error(loc, "判斷理由", f"{label}時沒有在全形括號寫出原文依據，收到「{text}」；補上依據（ooa-sentence 依賴判準 Rule 1、繼承關聯判準 Rule 3）。")

    def check_traceability(self, puml: dict) -> None:
        where = self.puml_path.name
        for cls, kind in puml["kinds"].items():
            if kind == "enumeration":
                if f"`{cls}`" not in self.record_text:
                    self.error(where, "只放已抽出的元素", f"列舉 {cls} 在逐句紀錄中找不到；回到開出它的那一句補上，或從 .puml 刪除（模型彙整判準 Rule 1）。")
                if not PASCAL_RE.match(cls):
                    self.error(where, "命名", f"列舉 {cls} 要寫成 PascalCase（ooa-sentence 屬性判準 Rule 5）。")
                for _, value in puml["members"][cls]:
                    if not ENUM_VALUE_RE.match(value):
                        self.error(where, "命名", f"{cls} 的值「{value}」要寫成大寫底線，例如 VALUE_NAME（ooa-sentence 屬性判準 Rule 5）。")
                continue
            if cls not in self.first_class:
                self.error(where, "只放已抽出的元素", f"類別 {cls} 不在任何一句點表的「類別 `{cls}`」中；回到該句補上，或從 .puml 刪除（模型彙整判準 Rule 1）。")
            if not PASCAL_RE.match(cls):
                self.error(where, "命名", f"類別 {cls} 要寫成 PascalCase 的英文單數名詞（ooa-sentence 類別判準 Rule 5）。")
            for _, text in puml["members"][cls]:
                op = OPERATION_NAME_RE.match(text)
                name = op.group(1) if op else text.split(":")[0].strip().lstrip("+-#~ ")
                key = f"{cls}.{name}"
                if key not in self.first_member and f"`{key}" not in self.record_text:
                    self.error(where, "只放已抽出的元素", f"{key} 在逐句紀錄中找不到；回到該句補上，或從 .puml 刪除（模型彙整判準 Rule 1）。")
                if not CAMEL_RE.match(name):
                    self.error(where, "命名", f"{key} 要寫成 camelCase（ooa-sentence 屬性判準 Rule 3、結構行為侷限判準 Rule 4）。")
                elif op and FORBIDDEN_OPERATION_RE.search(name):
                    self.error(where, "命名", f"操作 {key} 使用了實作或設計用語（handle、on…、manager、validate、strategy），改用原文的動詞（ooa-sentence 結構行為侷限判準 Rule 4）。")
        for rel in puml["relations"]:
            refs = LABEL_REF_RE.findall(rel[5])
            if not refs:
                self.error(where, "線的出處", f"「{relation_text(rel)}」的標籤沒有 [S#-L#] 或 [S#-P#] 出處；補上抽出這條線的出處（模型彙整判準 Rule 1）。")
            for n, kind, k in refs:
                if (int(n), kind, int(k)) not in self.ids:
                    self.error(where, "線的出處", f"「{relation_text(rel)}」標籤的 S{n}-{kind}{k} 在 S{n} 的{'點表' if kind == 'P' else '線表'}找不到；改成正確的出處，或回到該句補上（模型彙整判準 Rule 1）。")

    def check_index(self) -> None:
        index = region(self.lines, "## 追溯索引", ("## ",))
        if index is None:
            self.error("追溯索引", "追溯索引", "找不到「## 追溯索引」。依樣板補上每個元素第一次被抽出的句子。")
            return
        rows = [cells for cells in table_rows(index) if len(cells) >= 2 and cells[0] != "元素"]
        for cls, sid in self.first_class.items():
            hit = [cells for cells in rows if re.search(rf"`{re.escape(cls)}`", cells[0])]
            if not hit:
                self.error("追溯索引", "追溯索引", f"類別 {cls} 沒有列在追溯索引。加在第一次抽出它的 {sid} 那一列（紀錄彙整判準 Rule 2）。")
                continue
            first = SENTENCE_REF_RE.search(hit[0][1])
            if not first or int(first.group(1)) not in parse_ids(sid):
                self.error("追溯索引", "追溯索引", f"類別 {cls} 在點表第一次抽出是 {sid}，追溯索引卻寫「{hit[0][1]}」；出處改成 {sid}（紀錄彙整判準 Rule 2）。")

    def check_questions(self) -> None:
        listing = region(self.lines, "## 待確認清單", ("## ",)) or []
        listed = {int(cells[0][1:]) for cells in table_rows(listing) if cells and re.fullmatch(r"Q\d+", cells[0])}
        resolved = {int(q) for line in listing if line.startswith("已解決") for q in QUESTION_RE.findall(line)}
        for q in sorted(listed - self.record_questions):
            self.error("待確認清單", "待確認清單", f"Q{q} 在逐句紀錄中沒有出現；從清單刪除，或回到出處句的紀錄補上（紀錄彙整判準 Rule 6）。")
        for q in sorted(self.record_questions - listed - resolved):
            self.error("待確認清單", "待確認清單", f"紀錄中標出 Q{q}，待確認清單與已解決都沒有它；把它列入待確認清單（紀錄彙整判準 Rule 6）。")

    def check_reruns(self) -> None:
        header = []
        for line in self.lines:
            if line.startswith("## "):
                break
            header.append(line)
        declared = {int(m.group(1)) for line in header if (m := RERUN_HEADER_RE.match(line))}
        for loc, n in self.rerun_marks:
            if n not in declared:
                self.error(loc, "重跑紀錄", f"這一列標了重跑 {n}，標頭卻沒有「- 重跑 {n}（日期）：…」。在標頭寫出第 {n} 次重跑的句子與送回原因（重跑判準 Rule 2）。")

    def check_mermaid_pitfalls(self) -> None:
        for no, line in enumerate(self.lines, 1):
            if "<sup>" in line:
                self.error(f"第 {no} 行", "Mermaid 技術坑", "出現 <sup>，編輯器會移除它；改成一般文字（ooa-sentence 紀錄撰寫判準 Rule 9）。")
            if line.startswith("|") and ("<|--" in line or "--|>" in line):
                self.error(f"第 {no} 行", "Mermaid 技術坑", "表格儲存格內出現「<|--」，「|」會切壞表格；改寫成「A IS-A B」（ooa-sentence 紀錄撰寫判準 Rule 8）。")
        sources = [(f"{self.md_path.name} 第 {start + offset} 行", line) for start, body in mermaid_blocks(self.lines) for offset, line in enumerate(body, 1)]
        for location, line in sources:
            for st in STEREOTYPE_RE.findall(line):
                if CJK_RE.search(st):
                    self.error(location, "Mermaid 技術坑", f"「<<{st}>>」含中文，Mermaid 無法解析；改用英文，例如 <<abstract>>（ooa-sentence 紀錄撰寫判準 Rule 7）。")
            if line.strip().startswith("note") and "\\n" in line:
                self.error(location, "Mermaid 技術坑", "note 內的「\\n」會原樣顯示；換行改用 <br>（紀錄彙整判準 Rule 8）。")

    def check_attribute_types(self, location: str, body: list[str], require_declared: bool) -> None:
        primitives = set(PRIMITIVE_TYPES)
        declared = {m.group(1) for line in body if (m := re.match(r"^\s*class\s+([A-Za-z_]\w*)", line))}
        current = None
        for line in body:
            stripped = line.strip()
            m = re.match(r"^class\s+([A-Za-z_]\w*)\s*\{", stripped)
            if m:
                current = m.group(1)
                continue
            if stripped == "}":
                current = None
                continue
            if not current or "(" in stripped or ":" not in stripped:
                continue
            attr, type_text = stripped.split(":", 1)
            type_name = type_text.split("=")[0].strip().replace("[*]", "").strip()
            if CJK_RE.search(type_name):
                self.error(location, "屬性型別", f"{current}.{attr.strip()} 的型別「{type_name}」含中文；改成基本型別（{'、'.join(sorted(primitives))}）、已開的類別或以 <<enumeration>> 宣告的列舉（ooa-sentence 屬性判準 Rule 5）。")
            elif require_declared and type_name not in primitives and type_name not in declared:
                self.error(location, "屬性型別", f"{current}.{attr.strip()} 的型別 {type_name} 沒有在圖中宣告。加上 class {type_name} 並標 <<enumeration>> 列出值，或改成基本型別（ooa-sentence 屬性判準 Rule 5）。")

    def check_types(self) -> None:
        final_start = next((i for i, l in enumerate(self.lines) if l.startswith("## 最終模型")), len(self.lines))
        for start, body in mermaid_blocks(self.lines):
            in_final = start > final_start
            self.check_attribute_types(f"{self.md_path.name} 第 {start} 行的圖", body, require_declared=in_final)

    def check_puml_types(self, model: dict) -> None:
        primitives = set(PRIMITIVE_TYPES)
        for cls, members in model["members"].items():
            if model["kinds"][cls] == "enumeration":
                continue
            for no, text in members:
                if "(" in text or ":" not in text:
                    continue
                attr, type_text = text.split(":", 1)
                type_name = type_text.split("=")[0].strip().replace("[*]", "").strip()
                location = f"{self.puml_path.name} 第 {no} 行"
                if CJK_RE.search(type_name):
                    self.error(location, "屬性型別", f"{cls}.{attr.strip()} 的型別「{type_name}」含中文；改成基本型別（{'、'.join(sorted(primitives))}）、已開的類別或以 enum 宣告的列舉（ooa-sentence 屬性判準 Rule 5）。")
                elif type_name not in primitives and type_name not in model["kinds"]:
                    self.error(location, "屬性型別", f"{cls}.{attr.strip()} 的型別 {type_name} 沒有在圖中宣告。加上「enum {type_name} {{ … }}」列出值，或改成基本型別（ooa-sentence 屬性判準 Rule 5）。")

    def check_final_diagram(self, puml: dict | None) -> None:
        final = region(self.lines, "## 最終模型", ("## 追溯索引", "## 待確認清單"))
        diagram = region(final or [], "### 類別圖", ("### ", "## "))
        blocks = mermaid_blocks(diagram or [])
        if not blocks:
            self.error("最終模型", "最終類別圖", "找不到「## 最終模型 > ### 類別圖」下的 mermaid 區塊。依樣板補上最終類別圖（紀錄彙整判準 Rule 7）。")
            return
        link = f"]({self.puml_path.name})"
        if not any(link in line for line in diagram):
            self.error("最終模型", "最終類別圖", f"「### 類別圖」缺少連到 .puml 的連結。在 mermaid 區塊上方加上「含行為附註的類別圖：[{self.puml_path.name}]({self.puml_path.name})」（紀錄彙整判準 Rule 7）。")
        if puml is None:
            return
        md = parse_mermaid(blocks[0][1])
        where = "最終模型"
        for cls in sorted(set(md["kinds"]) | set(puml["kinds"])):
            if cls not in puml["kinds"]:
                self.error(where, "最終類別圖", f"類別 {cls} 只出現在 .md 的最終類別圖，.puml 沒有。在 .puml 補上或從 .md 刪除（紀錄彙整判準 Rule 7）。")
            elif cls not in md["kinds"]:
                self.error(where, "最終類別圖", f"類別 {cls} 只出現在 .puml，.md 的最終類別圖沒有。把它畫進「### 類別圖」的 mermaid 區塊（紀錄彙整判準 Rule 7）。")
            elif md["kinds"][cls] != puml["kinds"][cls]:
                self.error(where, "最終類別圖", f"{cls} 在 .md 是{KIND_LABEL[md['kinds'][cls]]}、在 .puml 是{KIND_LABEL[puml['kinds'][cls]]}。mermaid 用 <<abstract>> 或 <<enumeration>>，puml 用 abstract class 或 enum，改成一致（紀錄彙整判準 Rule 7）。")
            else:
                a = [t for _, t in md["members"].get(cls, [])]
                b = [t for _, t in puml["members"].get(cls, [])]
                if a != b:
                    a += ["（無）"] * (len(b) - len(a))
                    b += ["（無）"] * (len(a) - len(b))
                    i = next(i for i, (x, y) in enumerate(zip(a, b)) if x != y)
                    x, y = a[i], b[i]
                    self.error(where, "最終類別圖", f"{cls} 的第 {i + 1} 個成員在 .md 為「{x}」、在 .puml 為「{y}」。改成相同的成員與順序（紀錄彙整判準 Rule 7）。")
        md_rel, puml_rel = Counter(md["relations"]), Counter(puml["relations"])
        for key in sorted((md_rel - puml_rel).elements()):
            self.error(where, "最終類別圖", f"線「{relation_text(key)}」只出現在 .md 的最終類別圖。在 .puml 補上或從 .md 刪除，兩端、基數與標籤都要相同（紀錄彙整判準 Rule 7）。")
        for key in sorted((puml_rel - md_rel).elements()):
            self.error(where, "最終類別圖", f"線「{relation_text(key)}」只出現在 .puml。把它畫進 .md 的最終類別圖（紀錄彙整判準 Rule 7）。")
        for cls, text in sorted(set(md["class_notes"]) ^ set(puml["class_notes"])):
            side = ".md" if (cls, text) in md["class_notes"] else ".puml"
            self.error(where, "最終類別圖", f"{cls} 的類別附註「{text}」只出現在 {side}。改成兩邊相同；行為附註只寫在 .puml（紀錄彙整判準 Rule 7）。")

    def check_behavior_notes(self, puml: dict, top: int) -> None:
        seen: dict[tuple[str, str], int] = {}
        for no, cls, op, body in puml["member_notes"]:
            location = f"{self.puml_path.name} 第 {no} 行"
            if not re.fullmatch(r"[A-Za-z_]\w*", op):
                self.error(location, "行為附註", f"「{cls}::{op}」的操作名不能帶括號或參數，改寫成「{cls}::{op.split('(')[0]}」（模型彙整判準 Rule 4）。")
                continue
            if puml["kinds"].get(cls) in (None, "enumeration"):
                self.error(location, "行為附註", f"行為附註掛在 {cls}::{op}，但 {cls} 不是圖中宣告的類別。改掛到宣告 {op}() 的類別上（模型彙整判準 Rule 4）。")
                continue
            if op not in operation_names(puml["members"][cls]):
                self.error(location, "行為附註", f"{cls} 沒有宣告 {op}()，PlantUML 無法把附註對準這個操作。改掛到宣告它的類別，或先在 {cls} 宣告這個操作（模型彙整判準 Rule 4）。")
                continue
            if (cls, op) in seen:
                self.error(location, "行為附註", f"{cls}::{op} 已在第 {seen[(cls, op)]} 行有行為附註。把兩則合併（模型彙整判準 Rule 4）。")
                continue
            seen[(cls, op)] = no
            if not body:
                self.error(location, "行為附註", f"{cls}::{op} 的行為附註是空的。寫出各句點表對這個操作記下的行為與侷限（模型彙整判準 Rule 1、Rule 4）。")
                continue
            if len(body) > MAX_NOTE_LINES:
                self.error(location, "行為附註", f"{cls}::{op} 的行為附註有 {len(body)} 行，超過 {MAX_NOTE_LINES} 行。每行寫一句語意，刪掉逐步的細節（模型彙整判準 Rule 5）。")
            if not SENTENCE_REF_RE.search(body[-1]):
                self.error(location, "行為附註", f"{cls}::{op} 的行為附註最後一行沒有出處句。在最後一行以括號列出出處，例如「（S21）」（模型彙整判準 Rule 1）。")
            for line in body:
                if PSEUDOCODE_RE.search(line):
                    self.error(location, "行為附註", f"{cls}::{op} 的「{line}」像虛擬碼（大括號、return 或 else if）。改寫成一句語意，分支只用「IF … → …」（模型彙整判準 Rule 5）。")
                for m in SENTENCE_REF_RE.finditer(line):
                    if int(m.group(1)) > top:
                        self.error(location, "行為附註", f"{cls}::{op} 引用了 S{m.group(1)}，但需求只有 S{top}。改成實際抽出這個行為的句號（模型彙整判準 Rule 1）。")
        for cls, members in puml["members"].items():
            if puml["kinds"][cls] == "enumeration":
                continue
            for op in operation_names(members):
                if (cls, op) not in seen:
                    self.error(self.puml_path.name, "行為附註", f"{cls}::{op} 沒有行為附註。加上「note right of {cls}::{op}」到「end note」，寫出它的行為與出處句（模型彙整判準 Rule 4）。")

    def check_puml(self, top: int) -> dict | None:
        if self.puml_lines is None:
            self.error("最終模型", "最終類別圖", f"找不到 {self.puml_path}。依 class-diagram.puml 樣板在需求檔旁寫入含行為附註的 .puml。")
            return None
        content = [l.strip() for l in self.puml_lines if l.strip()]
        if not content or not content[0].startswith("@startuml") or content[-1] != "@enduml":
            self.error(self.puml_path.name, "PlantUML 格式", "檔案要以 @startuml 開頭、@enduml 結尾。")
        model, problems = parse_puml(self.puml_lines)
        for no, message in problems:
            self.error(f"{self.puml_path.name} 第 {no} 行", "PlantUML 格式", message)
        self.check_puml_types(model)
        self.check_enum_links(model)
        self.check_behavior_notes(model, top)
        return model

    def check_enum_links(self, model: dict) -> None:
        expected: dict[tuple[str, str, str], str] = {}
        for cls, members in model["members"].items():
            if model["kinds"][cls] == "enumeration":
                continue
            for _, text in members:
                if "(" in text or ":" not in text:
                    continue
                attr, type_text = text.split(":", 1)
                raw_type = type_text.split("=")[0].strip()
                enum = raw_type.replace("[*]", "").strip()
                if model["kinds"].get(enum) == "enumeration":
                    expected[(cls, attr.strip(), enum)] = "*" if "[*]" in raw_type else "1"
        enums = {c for c, k in model["kinds"].items() if k == "enumeration"}
        links = [r for r in model["relations"] if r[2] == "-->" and r[4] in enums]
        for r in model["relations"]:
            if (r[0] in enums or r[4] in enums) and r not in links:
                self.error(self.puml_path.name, "列舉關聯", f"「{relation_text(r)}」連到列舉。刪除這條線；列舉只能以「類別 \"m\" --> \"n\" 列舉 : 屬性名 [S#-P#]」的單向關聯連接（模型彙整判準 Rule 6）。")
        used = set()
        for (cls, attr, enum), mult in expected.items():
            fix = f'改成「{cls} "m" --> "{mult}" {enum} : {attr} [S#-P#]」，m 依模型彙整判準 Rule 6 判斷，S#-P# 是開出這個屬性的點'
            match = next((r for r in links if r[0] == cls and r[4] == enum and r[5].split(" ")[0] == attr), None)
            if match is None:
                self.error(self.puml_path.name, "列舉關聯", f"{cls}.{attr} 的型別是列舉 {enum}，但沒有指向 {enum} 的線。{fix}。")
                continue
            used.add(match)
            if not match[1] or match[3] != mult:
                self.error(self.puml_path.name, "列舉關聯", f"「{relation_text(match)}」的基數不對：兩端都要寫基數，{cls}.{attr} 的型別是{'帶 [*] 的' if mult == '*' else '單一的'} {enum}。{fix}。")
            elif not POINT_REF_RE.search(match[5]):
                self.error(self.puml_path.name, "列舉關聯", f"「{relation_text(match)}」的標籤缺少開出屬性的點。{fix}。")
        for r in links:
            if r not in used:
                self.error(self.puml_path.name, "列舉關聯", f"「{relation_text(r)}」沒有對應到型別為列舉的屬性。刪除這條線，或把標籤改成「屬性名 [S#-P#]」（模型彙整判準 Rule 6）。")

    def run(self) -> int:
        blocks = self.sentence_blocks()
        final_start = next((i for i, l in enumerate(self.lines) if l.startswith("## 最終模型")), len(self.lines))
        self.record_text = "\n".join(self.lines[:final_start])
        count = self.check_continuity(blocks)
        for heading, numbers, body in blocks:
            self.check_block(heading, numbers, body)
        self.check_mermaid_pitfalls()
        self.check_types()
        puml = self.check_puml(count)
        self.check_final_diagram(puml)
        if puml is not None:
            self.check_traceability(puml)
        self.check_index()
        self.check_questions()
        self.check_reruns()
        return count


def run_renderer(cmd: list[str], src: Path) -> dict:
    print(f"渲染 {src.name}", file=sys.stderr)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    return {"file": str(src), "ok": proc.returncode == 0, "detail": (proc.stderr or proc.stdout).strip()[:1500] if proc.returncode else ""}


def render_mermaid(md_path: Path, mmdc: str | None, puppeteer_config: str | None) -> dict:
    exe = mmdc or shutil.which("mmdc")
    if not exe:
        return {"status": "unverified", "reason": "未驗證：找不到 mmdc，Mermaid 渲染檢查沒有執行。安裝方式：安裝 Node 後執行 npm install -g @mermaid-js/mermaid-cli，或以 --mmdc 指定 mmdc 路徑。"}
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [exe, "-i", str(md_path), "-o", str(Path(tmp) / "out.md")]
        if puppeteer_config:
            cmd += ["-p", puppeteer_config]
        return {"status": "checked", "results": [run_renderer(cmd, md_path)]}


PLANTUML_EXTENSION_GLOBS = (".vscode/extensions/jebbs.plantuml-*/plantuml.jar", ".cursor/extensions/jebbs.plantuml-*/plantuml.jar")


def extension_version(jar: Path) -> tuple[int, ...]:
    match = re.search(r"jebbs\.plantuml-(\d+(?:\.\d+)*)", jar.parent.name)
    return tuple(int(n) for n in match.group(1).split(".")) if match else ()


def find_plantuml(explicit: str | None, option: str = "--plantuml-jar") -> tuple[list[str] | None, str]:
    """依序找 PlantUML：參數 → 環境變數 PLANTUML_JAR → PATH 上的 plantuml → VS Code／Cursor 擴充套件附的 plantuml.jar（取版本最新）。
    回傳 (指令前綴, 來源說明)；找不到時指令前綴為 None，說明是未驗證的原因。"""
    env = os.environ.get("PLANTUML_JAR")
    if explicit:
        target, source = explicit, option
    elif env:
        target, source = env, "環境變數 PLANTUML_JAR"
    elif exe := shutil.which("plantuml"):
        return [exe], f"PATH 上的 {exe}"
    else:
        jars = [jar for pattern in PLANTUML_EXTENSION_GLOBS for jar in Path.home().glob(pattern) if jar.is_file()]
        if not jars:
            return None, (f"找不到 PlantUML：請以 {option} 或環境變數 PLANTUML_JAR 指定 plantuml.jar，"
                          "或把 plantuml 放上 PATH，或安裝 VS Code／Cursor 的 PlantUML 擴充套件（jebbs.plantuml）")
        target = str(max(jars, key=extension_version))
        source = "VS Code／Cursor 擴充套件附的 plantuml.jar"
    if not Path(target).is_file() and not shutil.which(target):
        return None, f"{source} 指到的 {target} 不存在：請改成 plantuml.jar 或 plantuml 執行檔的實際路徑"
    if not target.lower().endswith(".jar"):
        return [shutil.which(target) or target], f"{source}（{target}）"
    java = shutil.which("java")
    if java is None:
        return None, f"找不到 java：{source} 的 {target} 需要 Java 才能執行，請安裝 Java 或把 java 放上 PATH"
    return [java, "-jar", target], f"{source}（{target}）"


def render_plantuml(puml_path: Path, plantuml: str | None) -> dict:
    if not puml_path.is_file():
        return {"status": "unverified", "reason": f"未驗證：找不到 {puml_path.name}，PlantUML 渲染檢查沒有執行。"}
    base, source = find_plantuml(plantuml, "--plantuml")
    if base is None:
        return {"status": "unverified", "reason": f"未驗證：{source}，PlantUML 渲染檢查沒有執行。"}
    print(f"PlantUML：{source}", file=sys.stderr)
    result = {"status": "checked", "source": source}
    result["results"] = [run_renderer(base + ["-charset", "UTF-8", "-checkonly", str(puml_path)], puml_path)]
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 OOA 分析紀錄（ooa-<主題>.md）與類別圖（.puml）。")
    parser.add_argument("md_path", help="OOA 分析紀錄的路徑，例如 docs/ooa-<主題>.md")
    parser.add_argument("--puml", help="類別圖 .puml 的路徑；預設為與 md_path 同名的 .puml")
    parser.add_argument("--mmdc", help="mmdc 執行檔路徑；預設從 PATH 尋找，找不到時 Mermaid 渲染標未驗證")
    parser.add_argument("--puppeteer-config", help="傳給 mmdc -p 的 puppeteer 設定檔（例如指定本機 Chrome）")
    parser.add_argument("--plantuml", help="plantuml 執行檔或 plantuml.jar 的路徑；未給時依序找環境變數 PLANTUML_JAR、PATH 上的 plantuml、"
                        "~/.vscode 或 ~/.cursor 擴充套件 jebbs.plantuml-* 附的 plantuml.jar（取版本最新），都找不到時 PlantUML 渲染標未驗證")
    parser.add_argument("--no-render", action="store_true", help="不做 Mermaid 與 PlantUML 渲染檢查；兩者都標未驗證")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="允許未驗證的渲染檢查不阻擋 ok；輸出仍標未驗證。只有依 rules/未驗證判準.md 取得使用者同意後才可加；未給時任何未驗證都讓 ok 為 false")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    md_path = Path(args.md_path)
    if not md_path.is_file():
        print(f"錯誤：找不到 {md_path}。請傳入 OOA 分析紀錄的路徑，例如：uv run <skill>/scripts/check_ooa.py docs/ooa-<主題>.md", file=sys.stderr)
        return 2
    puml_path = Path(args.puml) if args.puml else md_path.with_suffix(".puml")
    checker = Checker(md_path, puml_path, load_graph())
    count = checker.run()
    if args.no_render:
        reason = "未驗證：指定了 --no-render，渲染檢查沒有執行。"
        rendered = {"mermaid": {"status": "unverified", "reason": reason}, "plantuml": {"status": "unverified", "reason": reason}}
    else:
        rendered = {"mermaid": render_mermaid(md_path, args.mmdc, args.puppeteer_config), "plantuml": render_plantuml(puml_path, args.plantuml)}
    render_failed = any(r["status"] == "checked" and not all(x["ok"] for x in r["results"]) for r in rendered.values())
    unverified = [name for name, r in rendered.items() if r["status"] == "unverified"]
    ok = not checker.errors and not render_failed and (not unverified or args.allow_unverified)
    if unverified:
        note = "（--allow-unverified：不阻擋 ok）" if args.allow_unverified else "（不算通過；依 rules/未驗證判準.md Rule 1 處理，不得自行加 --allow-unverified）"
        print(f"未驗證：{'、'.join(unverified)} 渲染檢查沒有執行{note}", file=sys.stderr)
    print(json.dumps({"ok": ok, "file": str(md_path), "sentence_count": count, "error_count": len(checker.errors), "errors": checker.errors,
                      "unverified": unverified, "allow_unverified": args.allow_unverified, "render": rendered}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
