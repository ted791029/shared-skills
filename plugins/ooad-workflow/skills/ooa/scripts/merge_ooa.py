# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""把 ooa-sentence 各批寫的片段檔（ooa-<主題>.part-<k>.md）依句號順序合併成 ooa-<主題>.md：
以「### S#」段落為單位依句號排序，片段的句號可以和其他片段交錯（設計需求句的批夾在一般句之間，或 --batch 給了不連續的範圍），
交錯的片段列在輸出；同一句出現在兩個段落時停止；「---」與「## 章節」標題只在章節改變時寫一次；
點表、線表依表頭辨認新舊格式（新格式沒有原文欄，點的原文取自 ① 中帶同一編號的標記，由 check_ooa.read_tables 解析）；
各片段的 Q# 依合併後第一次出現的順序改成全文連續的編號，各片段末尾本批的「## 待確認清單」抽出後同步改號、合併成文末的待確認清單；
跨批補充列「補充 S#-P?」「補充 S#-L?」（新格式線寫成「<節點>（補充 S#-L?；依據）」）在被補充的句子找得到唯一一列時填上編號
（點先認結果欄開頭的 `類別.成員` 或 `類別` 由哪一列宣告，再認原文相同的列，新格式的原文是 ① 的片段），
同一句的增量圖標籤與判斷路徑中其他的「S#-L?」「S#-P?」一起換成同一個編號，路徑寫成「S#-L?（A — B）」的再依兩端對號；
找不到的原樣留下並列在輸出，交給 check_ooa.py 的完整檢查攔下；
名稱與簽章完全相同、由後面的句子再宣告一次的成員自動併掉（刪除後面那一列、從那一句的增量圖移除成員，引用它的編號改指前面那一列），
名稱相同而簽章不同的列在輸出；不是宣告列（侷限列、補充列、同一列的第二個操作）卻寫了帶括號的 `類別.操作(…)` 時列在輸出提醒；
依點表與線表產生追溯索引；待確認清單以各片段的清單為準，清單沒有的 Q# 依待確認列補上
（舊格式從判斷路徑欄取問題、預設與另一個答案會改，新格式只有狀態，出處取它涉及的點 S#-P#）；
另列出被引用（點表結果、線表兩端、本句增量圖的線）卻沒有任何一句宣告的類別與 `類別.成員`，以及同一個類別上由不同批宣告的成員
（操作與屬性，附宣告它的句號、點的編號、點表的原文欄與結果欄）、不同類別上的同名屬性、沒有任何操作列提到的 int 與 bool 屬性
（附提到它的其他列），以及有移除操作、沒有對應加入操作的類別，交給 ooa 修正跨批的問題；這些只是比對的線索，不是錯誤；
同兩端有兩條以上的線時，依兩端欄或基數欄括號內的角色（例如「Address（寄送地址）」）對到同角色的那一條；
同資料夾有 split_sentences.py 寫的句子清單與報告時，另產生紀錄的標頭、閱讀說明（新格式：標註、路徑、增量圖、基數四行說明，
加上節點表「| 節點 | 問什麼 |」，每個節點的問題縮成一句，和樣板 ooa-analysis.example.md 相同）、略過的段落，以及結尾的設計需求表（每句一列）與知識表骨架
（依各句的「知識表：」行；沒有這一行的句子取點表結果欄「<知識表名> +1 列 <值>」，出處寫 S#-P#），需要判斷的地方寫〔待填〕；
合併、填好跨批補充的編號後，依 draw_ooa.py 由點表與線表畫出每句的「④ 本句增量圖」（片段檔不寫 ④）；
列出的跨批問題每一項附上它提到的列（句號與編號、原文欄、兩端欄、結果欄或基數欄），每類最多 ISSUE_LIMIT 項，超過時寫還有幾項；
合併後刪除片段檔、命名對照、句子清單、切句報告與委派交代檔（ooa-<主題>.names.md、.sentences.md、.split.json、.brief-<k>.md），
並在 next_command 給出下一步組主圖的完整指令。"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 匯入同資料夾的 check_ooa 時不在 skill 內留下 __pycache__
from check_ooa import (CLASS_DECL_RE, LIMIT_RE, LINE_ID_RE, MEMBER_DECL_RE, PENDING_PATH_RE, PENDING_RESULT_RE, POINT_ID_RE,  # noqa: E402
                       QUESTION_LIST_HEADER, QUESTION_RE, SUPPLEMENT_RE, parse_ids, query_upgrade, read_tables, split_row)
from split_sentences import chinese_numeral, span_label as sentence_span  # noqa: E402
from draw_ooa import redraw  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
ISSUE_LIMIT = 20  # 每類跨批問題最多列幾項（附原文後輸出較長，超過的只寫還有幾項）
ROW_REF_RE = re.compile(r"(S\d+)[- ]([PL]\d+)")
NAME_REF_RE = re.compile(r"`([A-Za-z_][\w.]*)`（(S\d+)）")

TODO = "〔待填〕"
PRINCIPLES = [(r"開閉原則|開放封閉|Open-Closed|\bOCP\b", "開閉原則（OCP）"), (r"單一職責|Single Responsibility|\bSRP\b", "單一職責原則（SRP）"),
              (r"里氏替換|Liskov|\bLSP\b", "里氏替換原則（LSP）"), (r"介面隔離|Interface Segregation|\bISP\b", "介面隔離原則（ISP）"),
              (r"依賴反轉|依賴倒置|Dependency Inversion|\bDIP\b", "依賴反轉原則（DIP）")]
# 新格式的閱讀說明：四行說明（標註、路徑、增量圖、基數）＋節點表（節點、問什麼）＋略過的段落
READING_GUIDE = [
    "## 閱讀說明", "",
    "- 標註：`〔詞〕類別P1` 是點，`⟨片語⟩關聯L1` 是線，編號對到本句的點表、線表；`〔詞〕✗` 是捨棄；沒有標記的是前面已經抽過的。",
    "- 路徑：節點編號接答案，全形括號是依據；只有要判斷的地方才寫依據。",
    "- 增量圖只畫本句新增的元素，**黃底**是本句新開的類別；線上的 `[S#-L#]` 對到產生它的句子。",
    "- 基數 `A 1 → B 0..*`：每個 B 對應 1 個 A，每個 A 對應 0..* 個 B；`→` 單向、`—` 雙向。",
    "", "| 節點 | 問什麼 |", "|---|---|"]
# 節點表的「問什麼」：思路圖每個節點的問題縮成一句（樣板 ooa-analysis.example.md 的閱讀說明）
NODE_QUESTIONS = [
    ("1.1", "具備特定意義的詞彙？"), ("1.2", "是可實際存在的實體？"), ("1.3", "不是抽象的分類名詞？（否：存在且唯一 → 物件）"),
    ("1.4", "開新屬性"), ("1.5", "區分職責、行為、侷限"), ("2.1", "關係的時機：需求定義，或從行為發現"),
    ("2.2", "關係在行為之外仍存在？"), ("2.3", "IS-A 或 HAS-A"), ("2.3.1", "部分能獨立存在於整體之外？"),
    ("2.3.2", "擁有者有控制權？"), ("2.4", "基數與導覽方向"), ("2.5", "升級成關聯類別？")]
# 新格式點表結果欄的屬性值：「<知識表名> +1 列 <值>」
KNOWLEDGE_ROW_RE = re.compile(r"([\u4e00-\u9fffA-Za-z]+表)\s*\+\s*1\s*列\s*([^；;，,|]*)")
LISTING_HEADING = "## 待確認清單"
KNOWLEDGE_TABLE_RE = re.compile(r"([一-鿿A-Za-z]+表)\s*\+\s*(\d+)\s*列")
KNOWLEDGE_ENUM_RE = re.compile(r"`([A-Z]\w*)`\s*\+\s*\d+\s*值\s*([A-Z][A-Z0-9_]*(?:\s*[、,，]\s*[A-Z][A-Z0-9_]*)*)")

PART_RE = re.compile(r"\.part-(\d+)$")
CROSS_REF_RE = re.compile(r"補充\s*S(\d+)-([PL])\?")
NUMBERED_REF_RE = re.compile(r"補充\s*S(\d+)-([PL])(\d+)")
ENUM_DECL_RE = re.compile(r"`([A-Z]\w*)`\s*宣告為列舉")
IDENT_RE = re.compile(r"`([A-Za-z_][\w.]*)")
MEMBER_REF_RE = re.compile(r"`([A-Z]\w*)\.([a-z_]\w*)")
DIAGRAM_CLASS_RE = re.compile(r"^\s*class\s+([A-Za-z_]\w*)\s*(\{)?\s*$")
DIAGRAM_ENUM_RE = re.compile(r"^\s*<<enumeration>>\s+([A-Za-z_]\w*)\s*$")
DIAGRAM_MEMBER_RE = re.compile(r"^\s*[+\-#~]?\s*([A-Za-z_]\w*)\s*[(:]")
DIAGRAM_RELATION_RE = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:"([^"]*)"\s*)?(<\|--|\*-->|\*--|o-->|o--|-->|--|\.\.>|\.\.)\s*(?:"([^"]*)"\s*)?([A-Za-z_]\w*)\s*(?::\s*(.*))?$')
STATE_TYPE_RE = re.compile(r"^(?:int|bool)$")  # 另加本次宣告的列舉（find_state_without_writer）
REMOVE_VERB_RE = re.compile(r"^(remove|delete|clear|drop|discard)([A-Z]\w*)?$")
ADD_VERB_RE = re.compile(r"^(add|create|insert|register|save|put|append|push|store|record|new)([A-Z]\w*)?$")
LEAD_RE = re.compile(r"^(?:〔[^〕]*〕)?\s*`([A-Za-z_]\w*)(?:\.([A-Za-z_]\w*))?")
LIMIT_PATH_RE = re.compile(r"侷限(?:（[^）]*）)?\s*$")
OPEN_REF_RE = re.compile(r"(補充\s*)?S(\d+)-([PL])\?(（[^）]*）)?")
CALL_RE = re.compile(r"`([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\([^`]*`")


def find_parts(record: Path) -> list[tuple[int, Path]]:
    parts = []
    for path in record.parent.glob(f"{record.stem}.part-*.md"):
        m = PART_RE.search(path.stem)
        if m:
            parts.append((int(m.group(1)), path))
    return sorted(parts)


def heading_ids(line: str) -> list[int]:
    return parse_ids(line[4:].split("（")[0])


def part_sections(k: int, text: str) -> list[dict]:
    """片段中每個「### S#」段落：片段編號、句號、所屬章節（片段中在它之前最近的「## 」標題）與段落內容
    （到下一個段落、章節標題或分隔線為止，前後空行去掉）。段落之外的其他文字併進下一個段落的開頭，片段最後的併進最後一個段落。"""
    sections, chapter, current, loose = [], None, None, []
    for line in text.strip("\n").splitlines():
        if line.startswith("## "):
            chapter, current = line.strip(), None
        elif line.strip() == "---":
            current = None
        elif re.match(r"^### S\d+", line):
            current = {"part": k, "numbers": heading_ids(line), "chapter": chapter, "lines": loose + [line]}
            loose = []
            sections.append(current)
        else:
            (current["lines"] if current is not None else loose).append(line)
    if sections and any(line.strip() for line in loose):
        sections[-1]["lines"] += loose
    for section in sections:
        while section["lines"] and not section["lines"][0].strip():
            section["lines"].pop(0)
        while section["lines"] and not section["lines"][-1].strip():
            section["lines"].pop()
    return sections


def join_sections(sections: list[dict], names: dict[int, str]) -> tuple[list[str], list[str]]:
    """依句號順序接起所有片段的段落；章節改變時寫一次「---」與「## 章節」，同一章節的段落來自不同片段時列出。"""
    lines, merged, chapter, part = [], [], object(), None
    for section in sorted(sections, key=lambda s: min(s["numbers"])):
        if section["chapter"] != chapter:
            chapter = section["chapter"]
            if chapter:
                lines += ([""] if lines else []) + ["---", "", chapter]
        elif section["part"] != part and chapter:
            merged.append(f"{chapter}（{names[section['part']]}）")
        lines += ([""] if lines else []) + section["lines"]
        part = section["part"]
    return lines, list(dict.fromkeys(merged))


def split_listing(text: str) -> tuple[str, list[list[str]]]:
    """片段檔末尾本批的「## 待確認清單」（從標題到下一個「## 」標題或檔尾）：回傳去掉清單後的內容與清單中 Q# 開頭的列。"""
    out, rows, inside = [], [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.startswith(LISTING_HEADING)
            if inside:
                continue
        if not inside:
            out.append(line)
        elif line.startswith("|") and not re.match(r"^\|\s*-", line):
            cells = split_row(line)
            if cells and re.fullmatch(r"Q\d+", cells[0]):
                rows.append(cells)
    return "\n".join(out), rows


def renumber_questions(sections: list[dict], names: dict[int, str], listings: dict[int, list[list[str]]]) -> tuple[dict[str, str], list[list[str]]]:
    """各片段的 Q# 依合併後第一次出現的順序改成全文連續的編號；同一個片段的同一個 Q# 改成同一個編號。
    各片段末尾待確認清單的列改成同一個編號（只在清單出現、逐句紀錄沒有的 Q# 接在最後），回傳 (改號對照, 改號後清單的列)。"""
    mapping: dict[tuple[int, int], int] = {}

    def renumber(m: re.Match, k: int) -> str:
        key = (k, int(m.group(1)))
        mapping.setdefault(key, len(mapping) + 1)
        return f"Q{mapping[key]}"

    for section in sorted(sections, key=lambda s: min(s["numbers"])):
        section["lines"] = [QUESTION_RE.sub(lambda m: renumber(m, section["part"]), line) for line in section["lines"]]
    rows = []
    for k in sorted(listings):
        for cells in listings[k]:
            rows.append([QUESTION_RE.sub(lambda m: renumber(m, k), cells[0])] + cells[1:])
    rows.sort(key=lambda cells: int(cells[0][1:]))
    return {f"{names[k]} Q{a}": f"Q{b}" for (k, a), b in mapping.items() if a != b}, rows


def interleaved_parts(sections: list[dict], names: dict[int, str]) -> list[str]:
    """句號範圍和其他片段交錯的片段（例如設計需求句的批夾在一般句之間，或 --batch 給了不連續的範圍）。"""
    spans: dict[int, list[int]] = {}
    for section in sections:
        spans.setdefault(section["part"], []).extend(section["numbers"])
    found = []
    for a, b in ((a, b) for a in sorted(spans) for b in sorted(spans) if a < b):
        if min(spans[a]) < max(spans[b]) and min(spans[b]) < max(spans[a]):
            found.append(f"{names[a]}（{sentence_span(spans[a])}）與 {names[b]}（{sentence_span(spans[b])}）")
    return found


def parse_blocks(lines: list[str]) -> list[dict]:
    """每個「### S#」段落：句號、標題文字、段落範圍（start、end）、點表列與線表列（列在 lines 中的位置與儲存格）。
    點表、線表依表頭辨認新舊格式，儲存格一律轉成舊格式的欄位（點：ID | 原文 | 判斷路徑 | 結果；線：ID | 原文 | 兩端 | 關係 | 判斷路徑 | 基數），
    新格式的原文取自 ① 中帶同一編號的標記（check_ooa.read_tables）；formats 是點表、線表各自的格式。"""
    blocks, current = [], None
    for i, line in enumerate(lines):
        if line is None:
            continue
        if line.startswith(("## ", "### ")) or line.strip() == "---":
            if current is not None:
                current["end"] = i
            current = None
            if re.match(r"^### S\d+", line):
                current = {"sid": line[4:].split("（")[0].strip(), "numbers": heading_ids(line), "points": [], "lines": [],
                           "start": i, "end": len(lines)}
                blocks.append(current)
    for block in blocks:
        tables = read_tables(lines, block["start"] + 1, block["end"], block["numbers"])
        block["points"], block["lines"], block["formats"] = tables["points"], tables["lines"], tables["format"]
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


def line_role(ends: str, multiplicity: str = "") -> str:
    """線的角色：兩端欄「A — B（角色）」或基數欄「A * → B（角色）0..1」括號內的文字；都沒寫時是空字串。"""
    for text in (ends, multiplicity):
        if m := re.search(r"[（(]([^）)]+)[）)]", text):
            return m.group(1).strip()
    return ""


def pick_by_role(matches: list[tuple[list[str], int]], role: str) -> list[int]:
    """同兩端的線有兩條以上、要找的寫了角色時，只留角色相同的；其餘照原樣。"""
    if role and len(matches) > 1:
        same = [num for c, num in matches if line_role(c[2], c[5]) == role]
        if same:
            return same
    return [num for _, num in matches]


def search_targets(blocks: list[dict], owner: dict[int, dict], block: dict, n: int, finder) -> list[tuple[int, int]]:
    """先在 S{n} 那一句找（loose），找不到時再找本段之前的所有句子（嚴格）。finder(b, k, loose) 回傳編號清單。"""
    found = [(n, num) for num in finder(owner[n], n, True)] if n in owner else []
    if not found:
        earlier = [b for b in blocks if max(b["numbers"], default=0) < min(block["numbers"], default=0)]
        found = [(k, num) for b in earlier for k in b["numbers"] for num in finder(b, k, False)]
    return found


def resolve_cross_refs(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """把「補充 S#-P?」「補充 S#-L?」換成被補充那一列的句號與編號：先找 S# 那一句，找不到時再找更早的所有句子；
    點先認宣告結果欄開頭元素的列，再認原文相同的列，線只認兩端相同的原始列；找不到唯一一列時原樣留下。
    同一段其他位置（增量圖標籤、其他判斷路徑）的「S#-L?」「S#-P?」換成同一段補充列對到的編號；
    寫成「S#-L?（A — B）」的依兩端在 S# 找線。"""
    blocks = parse_blocks(lines)
    resolved, unresolved = [], []
    owner = {n: b for b in blocks for n in b["numbers"]}
    for block in blocks:
        targets: dict[str, set[str]] = {}
        for kind, rows in (("P", block["points"]), ("L", block["lines"])):
            for i, cells in rows:
                path = cells[2] if kind == "P" else (cells[4] if len(cells) > 4 else "")
                for m in CROSS_REF_RE.finditer(path):
                    n = int(m.group(1))
                    found = search_targets(blocks, owner, block, n, lambda b, k, loose: find_target(b, k, kind, cells, loose))
                    label = f"{block['sid']} {cells[0]}：補充 S{n}-{kind}?"
                    if len(found) == 1:
                        k, num = found[0]
                        lines[i] = lines[i].replace(m.group(0), f"補充 S{k}-{kind}{num}", 1)
                        resolved.append(f"{label} → S{k}-{kind}{num}")
                        targets.setdefault(f"S{n}-{kind}?", set()).add(f"S{k}-{kind}{num}")
                    else:
                        reason = "找不到被補充的列" if not found else f"有 {len(found)} 列都可能是被補充的列"
                        unresolved.append(f"{label}（{reason}）")
        for i in range(block["start"], block["end"]):
            lines[i] = OPEN_REF_RE.sub(lambda m: resolve_open_ref(m, block, blocks, owner, targets, i, resolved, unresolved), lines[i])
    return lines, resolved, unresolved


def resolve_open_ref(m: re.Match, block: dict, blocks: list[dict], owner: dict[int, dict], targets: dict[str, set[str]],
                     i: int, resolved: list[str], unresolved: list[str]) -> str:
    """段落內不是補充列開頭的「S#-L?」「S#-P?」：用同一段補充列對到的編號，或依括號內的兩端找線。"""
    if m.group(1):
        return m.group(0)  # 補充列本身：上一步已處理，留下的是對不上的
    n, kind, ends = int(m.group(2)), m.group(3), m.group(4) or ""
    key, label = f"S{n}-{kind}?", f"{block['sid']} 第 {i + 1} 行：S{n}-{kind}?"
    choice = targets.get(key, set())
    if len(choice) != 1 and kind == "L" and ends:
        wanted = (normalize_ends(ends[1:-1]), line_role(ends[1:-1]))
        found = search_targets(blocks, owner, block, n, lambda b, k, loose: find_line_by_ends(b, k, wanted, loose))
        choice = {f"S{k}-L{num}" for k, num in found}
    if len(choice) == 1:
        target = next(iter(choice))
        resolved.append(f"{label} → {target}")
        return target + ends
    reason = "同一段沒有對到編號的補充列" if not choice else f"同一段對到 {len(choice)} 個不同的編號"
    unresolved.append(f"{label}（{reason}）")
    return m.group(0)


def declares(cells: list[str], cls: str, member: str | None) -> bool:
    """點表一列（不是補充列）是否宣告了 `cls` 或 `cls.member`。"""
    if SUPPLEMENT_RE.search(cells[2]):
        return False
    if member:
        return (cls, member) in declared_members(cells[2], cells[3])
    return cls in CLASS_DECL_RE.findall(cells[3]) or cls in ENUM_DECL_RE.findall(cells[3])


def find_target(block: dict, n: int, kind: str, cells: list[str], loose: bool) -> list[int]:
    """在 block 中找 S{n} 被補充的那一列。點先認宣告結果欄開頭元素的列，再認原文相同的列，loose 時也接受結果欄有相同的元素名稱；
    線認兩端相同的原始列，loose 時也接受補充列。"""
    if kind == "P":
        candidates = [(c, row_number(c[0])) for _, c in block["points"] if len(c) == 4 and row_number(c[0]) is not None and row_sentence(block, c[0]) == f"S{n}"]
        if lead := LEAD_RE.match(cells[3].strip()):
            declaring = [num for c, num in candidates if declares(c, lead.group(1), lead.group(2))]
            if declaring:
                return declaring
        same_source = [num for c, num in candidates if c[1].strip() == cells[1].strip()]
        if len(same_source) == 1 or not loose:
            return same_source
        wanted = identifiers(cells[3])
        return [num for c, num in candidates if wanted & identifiers(c[3])]
    if len(cells) != 6:
        return []
    return find_line_by_ends(block, n, (normalize_ends(cells[2]), line_role(cells[2], cells[5])), loose)


def find_line_by_ends(block: dict, n: int, ends: tuple[tuple[str, ...], str], loose: bool) -> list[int]:
    candidates = [(c, row_number(c[0])) for _, c in block["lines"] if len(c) == 6 and row_number(c[0]) is not None and row_sentence(block, c[0]) == f"S{n}"]
    names, role = ends
    same_ends = [(c, num) for c, num in candidates if normalize_ends(c[2]) == names]
    originals = pick_by_role([(c, num) for c, num in same_ends if not SUPPLEMENT_RE.search(c[4])], role)
    if originals or not loose:
        return originals
    return pick_by_role(same_ends, role)


def parse_increments(lines: list[str]) -> dict[str, dict]:
    """每句「④ 本句增量圖」的所有圖（第一次萃取與各次重跑，依出現順序合在一起）：類別、列舉、成員原文與線。"""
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
            merged = result.setdefault(sid, {"classes": {}, "enums": set(), "relations": []})
            for name, members in block["classes"].items():
                target = merged["classes"].setdefault(name, [])
                target += [m for m in members if m not in target]
            merged["enums"] |= block["enums"]
            merged["relations"] += block["relations"]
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
    路徑以侷限結束（可帶括號說明）的列只是限制其他元素，結果欄引用的成員不算宣告。"""
    if LIMIT_PATH_RE.search(path.strip()):
        return []
    found = MEMBER_DECL_RE.findall(result)
    if not found and "1.4" in path:
        m = re.match(r"^(?:〔[^〕]*〕)?\s*`([A-Za-z_]\w*)\.([A-Za-z_]\w*)`", result.strip())
        if m:
            found = [(m.group(1), m.group(2))]
    return found


def full_id(block: dict, row_id: str) -> str:
    return row_id if row_id.startswith("S") else f"{row_sentence(block, row_id)}-{row_id}"


def member_signature(result: str, owner: str, member: str) -> str:
    """結果欄中 `owner.member…` 的括號、參數、冒號與型別，去掉空白；沒寫括號與型別時是空字串。"""
    m = re.search(rf"`{owner}\.{member}\s*([(:][^`]*)`", result)
    return re.sub(r"\s+", "", m.group(1)) if m else ""


def remove_diagram_member(lines: list[str], block: dict, owner: str, member: str) -> bool:
    """從段落的增量圖中 `class owner { … }` 移除名稱為 member 的成員；類別只剩空的大括號時，
    圖中還有其他行提到它（線、style）就改成一行「class owner」，沒有就整個移除。"""
    fence, start, removed = None, None, False
    for i in range(block["start"], block["end"]):
        if lines[i] is None:
            continue
        text = lines[i].strip()
        if text.startswith("```mermaid"):
            fence = i
        elif text.startswith("```"):
            fence = None
        elif fence is not None and (m := DIAGRAM_CLASS_RE.match(text)) and m.group(2):
            start = i if m.group(1) == owner else None
        elif fence is not None and start is not None and not removed and member_name(text) == member:
            lines[i] = None
            removed = True
        elif fence is not None and start is not None and text == "}":
            if removed and all(lines[j] is None or not lines[j].strip() for j in range(start + 1, i)):
                lines[i] = None
                end = next((j for j in range(i, block["end"]) if (lines[j] or "").strip().startswith("```")), block["end"])
                mentioned = any(lines[j] is not None and re.search(rf"\b{owner}\b", lines[j])
                                for j in range(fence + 1, end) if j != start)
                lines[start] = re.sub(r"\s*\{\s*$", "", lines[start]) if mentioned else None
            if removed:
                return True
            start = None
    return removed


def merge_identical_members(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """後面的句子再宣告一次名稱與簽章完全相同的成員時，刪除後面那一列、從那一句的增量圖移除該成員，
    全文引用那一列編號的地方改指第一次宣告的列；名稱相同而簽章不同的只列出，不改。同一句內的重複留給 check_ooa.py。"""
    first: dict[tuple[str, str], tuple[str, str, str]] = {}
    merged, conflicts, renames = [], [], {}
    for block in parse_blocks(lines):
        for i, cells in block["points"]:
            if len(cells) != 4 or row_number(cells[0]) is None or SUPPLEMENT_RE.search(cells[2]):
                continue
            sid, row = row_sentence(block, cells[0]), full_id(block, cells[0])
            decls = declared_members(cells[2], cells[3])
            for owner, member in decls:
                key, sig = (owner, member), member_signature(cells[3], owner, member)
                if key not in first:
                    first[key] = (row, sig, sid)
                    continue
                kept, kept_sig, kept_sid = first[key]
                if kept_sid == sid:
                    continue
                if sig != kept_sig:
                    conflicts.append(f"`{owner}.{member}`：{kept} 寫「{kept_sig or '（無）'}」，{row} 寫「{sig or '（無）'}」")
                elif len(decls) == 1 and not CLASS_DECL_RE.search(cells[3]) and not ENUM_DECL_RE.search(cells[3]):
                    lines[i] = None
                    removed = remove_diagram_member(lines, block, owner, member)
                    renames[row] = kept
                    merged.append(f"{row} `{owner}.{member}` 與 {kept} 相同，已刪除 {row}"
                                  + ("並從增量圖移除" if removed else "（增量圖找不到這個成員）")
                                  + f"；原文「{cells[1]}」若還有新的侷限，在 {sid} 補一列「補充 {kept}」")
                else:
                    conflicts.append(f"`{owner}.{member}`：{row} 和 {kept} 相同，但 {row} 還宣告了其他元素，沒有自動刪除")
    out = [line for line in lines if line is not None]
    for old, new in renames.items():
        pattern = re.compile(rf"(?<![\w-]){re.escape(old)}(?!\d)")
        out = [pattern.sub(new, line) for line in out]
    return out, merged, conflicts


def find_paren_calls(lines: list[str]) -> list[str]:
    """點表中不是宣告的位置寫了帶括號的 `類別.操作(…)`：侷限列與補充列的每一個，宣告列開頭元素以外的每一個。
    把前面句子的屬性改成查詢的補充列（ooa-sentence 屬性判準 Rule 6）算宣告列。"""
    found = []
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or row_number(cells[0]) is None:
                continue
            path, result = cells[2], cells[3].strip()
            calls = list(CALL_RE.finditer(result))
            declaring = not LIMIT_PATH_RE.search(path.strip()) and (not SUPPLEMENT_RE.search(path) or query_upgrade(path, result) is not None)
            lead = LEAD_RE.match(result)
            if declaring and calls and lead and calls[0].start() == lead.start(1) - 1:
                calls = calls[1:]
            for m in calls:
                found.append(f"{full_id(block, cells[0])}：{m.group(0)} 改成 `{m.group(1)}.{m.group(2)}`（只有宣告的那一列寫括號）")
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


def find_duplicate_declarations(lines: list[str]) -> tuple[list[str], list[str]]:
    """不同句子各自開出的同一個類別（非補充列的「類別 `X`」），以及不同句子各自畫的同一條線（兩端依序、關係與角色相同、都不是補充列）。"""
    classes: dict[str, list[str]] = {}
    relations: dict[tuple, list[str]] = {}
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or row_number(cells[0]) is None or SUPPLEMENT_RE.search(cells[2]):
                continue
            for cls in CLASS_DECL_RE.findall(cells[3]):
                classes.setdefault(cls, []).append(full_id(block, cells[0]))
        for _, cells in block["lines"]:
            if len(cells) != 6 or row_number(cells[0]) is None or SUPPLEMENT_RE.search(cells[2] + cells[4]):
                continue
            ends = tuple(n for n in (re.sub(r"[（(].*?[）)]", "", part).strip() for part in re.split(r"—|-", cells[2])) if n)
            key = (ends, cells[3].strip(), line_role(cells[2], cells[5]))
            relations.setdefault(key, []).append(full_id(block, cells[0]))
    dup_classes = [f"類別 `{cls}` 在 {'、'.join(rows)} 各開一次" for cls, rows in classes.items()
                   if len({row.split('-')[0] for row in rows}) >= 2]
    dup_lines = [f"{' — '.join(ends)} {kind}{f'（{role}）' if role else ''} 在 {'、'.join(rows)} 各畫一次"
                 for (ends, kind, role), rows in relations.items() if len({row.split('-')[0] for row in rows}) >= 2]
    return dup_classes, dup_lines


def attribute_declarations(lines: list[str]) -> list[tuple[str, str, str, str]]:
    """點表宣告的屬性 (類別, 屬性, 型別, 宣告的點)，型別取結果欄「`類別.屬性: 型別`」；後句已改成查詢的屬性不算。"""
    found = []
    upgraded = {key for block in parse_blocks(lines) for _, cells in block["points"]
                if len(cells) == 4 and (key := query_upgrade(cells[2], cells[3]))}
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or row_number(cells[0]) is None or SUPPLEMENT_RE.search(cells[2]):
                continue
            for owner, member in declared_members(cells[2], cells[3]):
                m = re.search(rf"`{owner}\.{member}\s*:\s*([^`=]+?)\s*(?:=[^`]*)?`", cells[3])
                if m and "(" not in m.group(0).split(":")[0] and (owner, member) not in upgraded:
                    found.append((owner, member, m.group(1).strip(), full_id(block, cells[0])))
    return found


def find_same_name_attributes(lines: list[str]) -> dict[str, list[str]]:
    """不同類別上宣告的同名屬性：屬性名 → 每個「`類別.屬性: 型別`（宣告的點）」，只列兩個以上類別的。"""
    by_name: dict[str, list[tuple[str, str]]] = {}
    for owner, member, kind, point in attribute_declarations(lines):
        by_name.setdefault(member, []).append((owner, f"`{owner}.{member}: {kind}`（{point}）"))
    return {name: [text for _, text in entries] for name, entries in by_name.items() if len({o for o, _ in entries}) >= 2}


def find_state_without_writer(lines: list[str]) -> list[dict]:
    """int、bool 與列舉型別的屬性中，沒有任何操作列（宣告操作或限制操作的列）提到它的：附提到它的其他列，交給 ooa 判斷有沒有操作改變它。"""
    enums = set(ENUM_DECL_RE.findall("\n".join(lines)))
    rows = []
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) == 4 and row_number(cells[0]) is not None:
                rows.append((full_id(block, cells[0]), cells[3]))
    found = []
    for owner, member, kind, point in attribute_declarations(lines):
        base_kind = kind.removesuffix("[*]").strip()
        if not STATE_TYPE_RE.match(base_kind) and base_kind not in enums:
            continue
        word = re.compile(rf"(?<![\w.]){re.escape(member)}(?!\w)|`{owner}\.{member}\b")
        mentions = [(rid, result) for rid, result in rows if rid != point and word.search(result)]
        by_operation = [rid for rid, result in mentions
                        if re.search(r"`[A-Za-z_]\w*\.[a-z_]\w*\s*\(", result) or LIMIT_RE.search(result)]
        if not by_operation:
            found.append({"attribute": f"`{owner}.{member}: {kind}`（{point}）",
                          "mentions": [f"{rid}：{result}" for rid, result in mentions]})
    return found


def find_remove_without_add(lines: list[str]) -> list[str]:
    """有移除操作（remove…、delete…、clear…）卻沒有對應加入操作（add…、create…、insert…、save…）的類別：
    移除的對象（操作名的後半或參數型別）沒有任何加入操作處理時列出。"""
    ops: dict[str, list[tuple[str, str, str]]] = {}
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or row_number(cells[0]) is None or SUPPLEMENT_RE.search(cells[2]):
                continue
            for owner, name, params in re.findall(r"`([A-Za-z_]\w*)\.([a-z_]\w*)\s*\(([^)]*)\)", cells[3]):
                types = " ".join(re.findall(r":\s*([A-Za-z_]\w*)", params))
                ops.setdefault(owner, []).append((name, types, full_id(block, cells[0])))
    found = []
    for owner, items in ops.items():
        adds = [(m.group(2) or "", types) for name, types, _ in items if (m := ADD_VERB_RE.match(name))]
        for name, types, point in items:
            m = REMOVE_VERB_RE.match(name)
            if not m:
                continue
            noun_removed = "" if (m.group(2) or "") in ("All", "Every", "Each") else (m.group(2) or "")

            def handles(noun: str, kind: str) -> bool:
                """加入操作處理同一個對象：加入操作的名稱沒寫對象（例如 add(item)），移除的對象沒寫，或對象名稱與參數型別互相包含。"""
                if not noun or not (noun_removed or types):
                    return True
                return any(a and b and (a in b or b in a) for a in (noun_removed, types) for b in (noun, kind))

            if not any(handles(noun, kind) for noun, kind in adds):
                target = noun_removed or types
                found.append(f"`{owner}.{name}`（{point}）：{owner} 沒有加入{(' ' + target) if target else ''}的操作")
    return found


def row_texts(lines: list[str]) -> dict[str, str]:
    """每一列的完整編號（S#-P#、S#-L#）對到「原文｜結果」或「原文｜兩端｜關係｜基數」。"""
    texts = {}
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) == 4 and POINT_ID_RE.match(cells[0]):
                texts[full_id(block, cells[0])] = f"{cells[1]}｜{cells[3]}"
        for _, cells in block["lines"]:
            if len(cells) == 6 and LINE_ID_RE.match(cells[0]):
                texts[full_id(block, cells[0])] = f"{cells[1]}｜{cells[2]}｜{cells[3]}｜{cells[5]}"
    return texts


def rows_mentioning(lines: list[str], sid: str, name: str) -> list[str]:
    """S# 那一段中提到 `name` 的列，寫成「S#-P#：原文｜結果」。"""
    found = []
    for block in parse_blocks(lines):
        if block["sid"] != sid and f"S{block['numbers'][0] if block['numbers'] else ''}" != sid:
            continue
        for kind in ("points", "lines"):
            for _, cells in block[kind]:
                if f"`{name}" in "|".join(cells) or (kind == "lines" and len(cells) > 2 and name in cells[2]):
                    found.append(f"{full_id(block, cells[0])}：{'｜'.join(cells[1:])}")
    return found


def with_rows(items: list, texts: dict[str, str], lines: list[str]) -> dict:
    """每項問題附上它提到的列；最多 ISSUE_LIMIT 項。"""
    out = []
    for item in items[:ISSUE_LIMIT]:
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        refs = list(dict.fromkeys(f"{a}-{b}" for a, b in ROW_REF_RE.findall(text)))
        rows = [f"{ref}：{texts[ref]}" for ref in refs if ref in texts]
        if not rows:
            for name, sid in NAME_REF_RE.findall(text):
                rows += rows_mentioning(lines, sid, name)
        out.append({"issue": item, "rows": rows})
    return {"count": len(items), "items": out, "more": max(0, len(items) - ISSUE_LIMIT)}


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


def pending_sources(block: dict, points: str) -> list[str]:
    """新格式待確認列涉及的點（P1、P3 或 S5-P1）寫成清單的出處 S#-P#；涉及整句（—）時是句號。"""
    refs = re.findall(r"(?:S\d+-)?P\d+", points)
    if not refs:
        return [block["sid"]]
    first = f"S{block['numbers'][0]}" if block["numbers"] else block["sid"]
    return [ref if ref.startswith("S") else f"{first}-{ref}" for ref in refs]


def build_questions(lines: list[str], listing: list[list[str]]) -> list[dict]:
    """待確認清單：先取各片段末尾清單的列（已改成全文編號），再補上逐句紀錄中清單沒有的 Q#：
    舊格式的待確認列從判斷路徑欄取問題、預設與另一個答案會改；新格式只有 Q# 與狀態，出處取它涉及的點。"""
    questions: dict[str, dict] = {}
    for cells in listing:
        cells = (cells + [""] * len(QUESTION_LIST_HEADER))[:len(QUESTION_LIST_HEADER)]
        questions.setdefault(cells[0], {"question": cells[0], "sources": [s for s in re.split(r"\s*、\s*", cells[1]) if s], "status": cells[2],
                                        "text": cells[3], "default": cells[4], "changes": cells[5], "step": cells[6] or "OOA"})
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or not cells[0].startswith("待確認"):
                continue
            status = PENDING_RESULT_RE.match(cells[3])
            q = status.group(1) if status else (QUESTION_RE.search(cells[3]).group(1) if QUESTION_RE.search(cells[3]) else None)
            if q is None:
                continue
            new = block["formats"]["points"] == "new"
            fields = None if new else PENDING_PATH_RE.match(cells[2])
            entry = questions.setdefault(f"Q{q}", {"question": f"Q{q}", "sources": [], "status": status.group(2) if status else "",
                                                   "text": fields.group(1).strip() if fields else "", "default": fields.group(2).strip() if fields else "",
                                                   "changes": fields.group(3).strip() if fields else "", "step": "OOA", "derived": True})
            if not entry.get("derived"):
                continue  # 片段的待確認清單已寫出處
            for source in (pending_sources(block, cells[2]) if new else [block["sid"]]):
                if source not in entry["sources"]:
                    entry["sources"].append(source)
    return sorted(questions.values(), key=lambda e: int(e["question"][1:]))


def knowledge_targets(lines: list[str]) -> dict[str, dict]:
    """各句「知識表：」行提到的表：「X表 +n 列」以表名為準，同一行的列舉值放進這張表；只有「`X` +n 值」時以列舉為一張表。
    沒有「知識表：」行的句子，取點表結果欄「X表 +1 列 <值>」（新格式的屬性值），出處寫 S#-P#。"""
    tables: dict[str, dict] = {}
    for block in parse_blocks(lines):
        sid = block["sid"]
        if not any(lines[i].startswith("知識表：") for i in range(block["start"], block["end"])):
            for _, cells in block["points"]:
                if len(cells) == 4 and row_number(cells[0]) is not None and (m := KNOWLEDGE_ROW_RE.search(cells[3])):
                    tables.setdefault(m.group(1), {"heading": m.group(1), "rows": []})["rows"].append((m.group(2).strip(), full_id(block, cells[0])))
            continue
        for i in range(block["start"], block["end"]):
            if not lines[i].startswith("知識表："):
                continue
            text = lines[i]
            named = KNOWLEDGE_TABLE_RE.findall(text)
            enums = [(name, re.split(r"\s*[、,，]\s*", values)) for name, values in KNOWLEDGE_ENUM_RE.findall(text)]
            if named:
                entry = tables.setdefault(named[0][0], {"heading": named[0][0], "rows": []})
                values = [v for _, vs in enums for v in vs]
                entry["rows"] += [(v, sid) for v in values] or [("", sid)] * int(named[0][1])
            for name, values in ([] if named else enums):
                entry = tables.setdefault(f"`{name}`", {"heading": f"{TODO}（`{name}` 的值）", "rows": []})
                entry["rows"] += [(v, sid) for v in values]
    return tables


def build_frame(record: Path, lines: list[str]) -> tuple[list[str], list[str], dict]:
    """紀錄的標頭、閱讀說明、略過的段落，以及結尾的設計需求與知識表骨架；需要判斷的地方寫〔待填〕。
    沒有 split_sentences.py 寫的句子清單時不產生，回傳空的骨架。"""
    sentences_path = record.with_name(f"{record.stem}.sentences.md")
    report_path = record.with_name(f"{record.stem}.split.json")
    if not sentences_path.is_file() or not report_path.is_file():
        return [], [], {"generated": False, "reason": f"找不到 {sentences_path.name} 或 {report_path.name}，標頭與彙整章節的骨架沒有產生"}
    source = sentences_path.read_text(encoding="utf-8").splitlines()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    title = re.sub(r"\s*—\s*句子清單\s*$", "", source[0].lstrip("# ").strip()) if source else record.stem
    requirement = next((line for line in source if line.startswith("- 需求來源：")), f"- 需求來源：{report.get('requirement', TODO)}")
    sop = Path.cwd() / "ooa-sop.svg"
    method = "物件導向分析：詳細思路圖"
    if sop.is_file():  # 專案根目錄有原圖時才連結，沒有時只寫名稱，不留失效的連結
        try:
            sop_link = Path(os.path.relpath(sop, record.resolve().parent)).as_posix()
        except ValueError:
            sop_link = sop.as_posix()
        method = f"[ooa-sop.svg]({sop_link})（{method}）"
    head = [f"# {title} — OOA 分析紀錄", "", requirement, f"- 分析方法：{method}",
            ""]
    head += READING_GUIDE + [f"| {n} | {text} |" for n, text in NODE_QUESTIONS]
    knowledge = knowledge_targets(lines)
    skipped, inside = [], False
    for line in source:
        if line.startswith("**略過的段落**"):
            inside = True
        elif inside and (line.startswith("**") or line.startswith("#")):
            break
        if inside:
            skipped.append(line)
    while skipped and (not skipped[-1].strip() or skipped[-1].strip() == "---"):
        skipped.pop()  # 句子清單在略過的段落後接「---」；逐句紀錄開頭自己會寫分隔線
    if skipped:
        head += [""] + skipped
    tail = []
    design = [s for s in report.get("sentence_list", []) if s["design"]]
    if design:
        chapters = sum(1 for line in lines if re.match(r"^## [一二三四五六七八九十]+、", line))
        text = " ".join(s["text"] for s in design) + " " + " ".join(s["chapter"] or "" for s in design)
        principle = next((name for pattern, name in PRINCIPLES if re.search(pattern, text, re.I)), TODO)
        span = sentence_span([int(s["id"][1:]) for s in design])
        tail += ["---", "", f"## {chinese_numeral(chapters + 1)}、設計需求", "",
                 f"{span} 是{principle}的要求，屬於 OOD 的範圍。OOA 只把品質要求記成侷限。",
                 "", "| 句 | 原文摘要 | 侷限 |", "|---|---|---|"]
        tail += [f"| {s['id']} | {s['text'].strip().removeprefix('「').removesuffix('」')} | {TODO} |" for s in design]
        tail.append("")
    if knowledge:
        tail += ["---", "", "## 知識表", ""]
        for key, entry in knowledge.items():
            tail += [f"### {entry['heading']}", "", f"{TODO}（說明這張表記的是什麼）", "",
                     f"| 名稱 | {TODO} | 出處 |", "|---|---|---|"]
            tail += [f"| {TODO} ({value}) | {TODO} | {sid} |" if value else f"| {TODO} | {TODO} | {sid} |" for value, sid in entry["rows"]]
            tail.append("")
    while tail and not tail[-1]:
        tail.pop()
    todo = sum(line.count(TODO) for line in head + tail)
    return head, tail, {"generated": True, "todo": todo, "design": [s["id"] for s in design], "knowledge_tables": list(knowledge)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="把 ooa-<主題>.part-<k>.md 以「### S#」段落為單位依句號順序合併成 ooa-<主題>.md（片段的句號可以交錯）：併掉重複的章節標題、填上跨批補充的編號（含增量圖標籤與判斷路徑）、自動併掉名稱與簽章完全相同的成員，產生追溯索引與待確認清單，並列出對不上的補充、不同句子各自開出的同一個類別與各自畫的同一條線、簽章不同的同名成員、非宣告列的帶括號呼叫、被引用卻沒有宣告的類別與成員，以及同一個類別上由不同批宣告的成員。")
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
    sections, spans, owner, names = [], [], {}, {k: path.name for k, path in parts}
    listings: dict[int, list[list[str]]] = {}
    for k, path in parts:
        text, listings[k] = split_listing(path.read_text(encoding="utf-8"))
        found = part_sections(k, text)
        numbers = [n for section in found for n in section["numbers"]]
        if not numbers:
            print(f"錯誤：{path.name} 沒有任何「### S#」段落。重新委派這一批，或刪除這個空的片段檔再合併。", file=sys.stderr)
            return 1
        for n in numbers:
            if n in owner:
                where = "同一個片段裡出現兩次" if owner[n] == k else f"同時在 {names[owner[n]]} 與 {path.name}"
                print(f"錯誤：S{n} {where}。每一句只能有一個段落；刪除重複的段落後再合併。", file=sys.stderr)
                return 1
            owner[n] = k
        sections += found
        spans.append(f"{path.name}：{sentence_span(numbers)}")
    part_of = {n: f"part-{k}" for n, k in owner.items()}
    interleaved = interleaved_parts(sections, names)
    renumbered, listing = renumber_questions(sections, names, listings)
    lines, merged_headings = join_sections(sections, names)
    lines, resolved, unresolved = resolve_cross_refs(lines)
    lines, merged_members, member_conflicts = merge_identical_members(lines)
    lines, drawn, no_drawable = redraw(lines, None)
    paren_calls = find_paren_calls(lines)
    index_rows = build_index(lines)
    undeclared_classes, undeclared_members = find_undeclared(lines)
    cross_batch_members = find_cross_batch_members(lines, part_of)
    duplicate_classes, duplicate_lines = find_duplicate_declarations(lines)
    same_name_attributes = find_same_name_attributes(lines)
    state_without_writer = find_state_without_writer(lines)
    remove_without_add = find_remove_without_add(lines)
    questions = build_questions(lines, listing)
    head, tail, frame = build_frame(record, lines)
    out = (head + [""] if head else []) + lines + ([""] + tail if tail else [])
    out += ["", "---", "", "## 追溯索引", "", "每個元素第一次被抽出的句子。", "", "| 元素 | 出處 |", "|---|---|"] + index_rows
    out += ["", "## 待確認清單", "", "| " + " | ".join(QUESTION_LIST_HEADER) + " |", "|" + "---|" * len(QUESTION_LIST_HEADER)]
    for q in questions:
        out.append(f"| {q['question']} | {'、'.join(q['sources'])} | {q['status']} | {q['text']} | {q['default']} | {q['changes']} | {q['step']} |")
    record.write_text("\n".join(out) + "\n", encoding="utf-8")
    deleted = []
    if not args.keep_parts:
        extras = [record.with_name(f"{record.stem}.{suffix}") for suffix in ("names.md", "sentences.md", "split.json")]
        extras += sorted(record.parent.glob(f"{record.stem}.brief-*.md"))
        for path in [p for _, p in parts] + [p for p in extras if p.exists()]:
            path.unlink()
            deleted.append(path.name)
    if frame.get("todo"):
        frame["hint"] = f"紀錄有 {frame['todo']} 處〔待填〕：依紀錄彙整判準填上設計需求的侷限與知識表內容，check_ooa.py 會攔下沒填的〔待填〕"
    texts = row_texts(out)
    flat = lambda d: [f"`{k}`：{v}" for k, vs in d.items() for v in vs]  # noqa: E731
    print(json.dumps({"ok": True, "record": str(record), "parts": spans, "interleaved_parts": interleaved,
                      "frame": frame, "merged_headings": merged_headings,
                      "questions_renumbered": renumbered,
                      "resolved_cross_refs": resolved, "unresolved_cross_refs": with_rows(unresolved, texts, out),
                      "merged_members": merged_members, "member_conflicts": with_rows(member_conflicts, texts, out),
                      "paren_calls": with_rows(paren_calls, texts, out),
                      "undeclared_classes": with_rows(undeclared_classes, texts, out),
                      "undeclared_members": with_rows(undeclared_members, texts, out),
                      "duplicate_classes": with_rows(duplicate_classes, texts, out),
                      "duplicate_lines": with_rows(duplicate_lines, texts, out),
                      "cross_batch_members": with_rows(flat(cross_batch_members), texts, out),
                      "same_name_attributes": with_rows(flat(same_name_attributes), texts, out),
                      "state_without_writer": with_rows(state_without_writer, texts, out),
                      "remove_without_add": with_rows(remove_without_add, texts, out),
                      "diagrams_drawn": len(drawn), "sentences_without_diagram": no_drawable,
                      "index_rows": len(index_rows), "questions": [q["question"] for q in questions], "deleted": deleted,
                      "next_command": f'uv run "{(SCRIPT_DIR / "compose_ooa.py").as_posix()}" "{record.as_posix()}"'},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
