# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 OOA 分析紀錄（ooa-<主題>.md）與主圖（ood-<主題>.puml）上 OOA 寫的元素是否符合 ooa skill 的紀錄格式與萃取規則：
每句都有紀錄且「④ 本句增量圖」與依點表、線表重畫的結果（draw_ooa.py）一致、判斷路徑沿思路圖基準（rules/baselines/ooa-詳細思路圖.md）的節點與去向前進、元素沒有重複抽出、沒有引用後面的句子，
必寫依據的答案附上原文依據，補充列指到存在的點或線，待確認列的 Q# 與狀態對得上待確認清單，命名合乎慣例，
重跑的列編號接續且對得上標頭的重跑紀錄；主圖上 OOA 寫的元素與線的出處對得上逐句紀錄、追溯索引取第一次抽出的句子、
待確認清單與紀錄中的 Q# 一致且寫出狀態、問題、預設、另一個答案會改什麼與回到哪一步，且 OOA 的每個操作都有行為附註；
點表寫了「`類別.操作` 的限制：」的侷限，該操作有宣告，行為附註也引用同一句。
新舊格式依點表、線表的表頭辨認（read_tables 也給 draw_ooa、merge_ooa、compose_ooa 共用，一律轉成舊格式的欄位，新格式的原文取自 ①）：
- 新格式（點表「| ID | 路徑 | 結果 |」、線表「| ID | 兩端 | 關係 | 路徑 | 基數 |」）：① 的每個點、線標記都帶編號（〔片語〕類別P1、〔片語〕屬性P13 侷限P14、⟨片語⟩關聯L1，
  合併多句時每句一行「- S5：…」），且和點表、線表的編號一一對得上（捨棄 ✗ 與待確認列除外）；必寫依據查 1.1 否、1.2 是（另要寫 (a) 或 (b)）、1.3、2.2 是、2.3.1、2.3.2、2.4；
  路徑接受 1.5 直接接職責、行為、侷限，線的路徑結尾不重複關係名稱；待確認列寫「| 待確認 | P1 | Q1（預設），見待確認清單 |」，問題與預設只寫在待確認清單；
  重跑標記點寫在結果欄開頭、線寫在路徑欄開頭；
- 舊格式（有「原文」欄）：照改版前的檢查，必寫依據只查線的 2.2 是、2.3.1、2.3.2 是，待確認列在判斷路徑欄寫問、預設與另一個答案會改。
閱讀說明不檢查（新的精簡版與舊版都接受）；知識表的出處欄寫 S#-P#、範圍 S5-P1–P3 或 S# 都接受。
主圖上 OOA 寫的元素只接受下游腳本讀得到的寫法（類別宣告寫成「class 名稱 {」與獨立一行的「}」）。
Ⓑ、Ⓒ 後半寫在主圖上的設計元素（出處標籤帶 R#、C# 的線與附註，«C# 角色» 構造型、interface、顏色、版面用的隱藏線）不在 OOA 的範圍，
接受、不檢查；加 --base <快照> 時只檢查和那一版相比這次改動的元素（重跑時給開始時的最新一版快照）。
加 --partial 時只檢查 ooa-sentence 寫的片段檔：跳過需要全文的檢查（從 S1 起連續、主圖、追溯索引），待確認清單改查片段檔末尾本批自己的「## 待確認清單」
（片段檔沒有新格式的待確認列時可不寫），接受指到前一批句子、編號寫成 ? 的跨批補充列，並可用 --known 傳入命名對照，檢查名稱一致、前一批的詞彙不重開類別；片段檔不寫 ④。
完整檢查只渲染主圖 PlantUML（增量圖由 draw_ooa.py 產生，不渲染）；紀錄或主圖有錯誤時不渲染，渲染結果標「渲染未跑」；
通過時在 next_command 給出存主圖快照的指令（輪次留給呼叫者填）。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
NODE_RE = re.compile(r"^\s*(\d\.\d(?:\.\d)?)(?!\d)")
SENTENCE_REF_RE = re.compile(r"(?<![A-Za-z0-9])S(\d+)(?!\d)")
HEADING_IDS_RE = re.compile(r"S(\d+)(?:\s*[–\-~～]\s*S?(\d+))?")
POINT_ID_RE = re.compile(r"^(?:S(\d+)-)?P(\d+)$")
LINE_ID_RE = re.compile(r"^(?:S(\d+)-)?L(\d+)$")
SUPPLEMENT_RE = re.compile(r"補充\s*S\d+-[PL](?:\d+|\?)")
SUPPLEMENT_REF_RE = re.compile(r"補充\s*S(\d+)-([PL])(\d+|\?)")
CLASS_DECL_RE = re.compile(r"類別\s*`([A-Za-z_]\w*)`")
MEMBER_DECL_RE = re.compile(r"`([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*[(:]")
STEREOTYPE_RE = re.compile(r"<<([^>]*)>>")
CJK_RE = re.compile(r"[　-鿿＀-￯]")
# 類別宣告：OOA 只寫「class／abstract class／enum 名稱 {」；Ⓑ、Ⓒ 後半另可寫 interface、«C# 角色» 構造型與顏色
PUML_CLASS_RE = re.compile(r"^(abstract\s+class|abstract|class|enum|interface)\s+([A-Za-z_]\w*)((?:\s*<<[^>]*>>)*)\s*(#\w+)?\s*\{\s*$")
# 看起來是類別宣告、但不是上面的寫法（單行、沒寫大括號、別名）：下游腳本讀不到，一律報錯
LOOSE_CLASS_RE = re.compile(r"^(abstract\s+class|abstract|class|interface|enum)\b")
RELATION_RE = re.compile(r'^([A-Za-z_]\w*)\s+(?:"([^"]*)"\s+)?(<\|--|<\|\.\.|\*-->|o-->|\*--|o--|-->|--|\.\.>)\s+(?:"([^"]*)"\s+)?([A-Za-z_]\w*)\s*(?::\s*(.*?))?\s*$')
# 版面用的寫法（隱藏線、方向）：OOA 不寫，主圖上既有的照樣接受
LAYOUT_RE = re.compile(r"^([A-Za-z_]\w*\s+-\[hidden\][a-z]*-+>?\s+[A-Za-z_]\w*|(left to right|top to bottom) direction)\s*$")
DIRECTION_MARKS = ("→", "—")
PUML_MEMBER_NOTE_RE = re.compile(r"^note\s+(?:left|right)\s+of\s+([A-Za-z_]\w*)::(\S+)\s*$")
PUML_CLASS_NOTE_RE = re.compile(r"^note\s+(?:top|bottom|left|right)\s+of\s+([A-Za-z_]\w*)\s*:\s*(.*)$")
PUML_CLASS_BLOCK_NOTE_RE = re.compile(r"^note\s+(?:top|bottom|left|right)\s+of\s+([A-Za-z_]\w*)\s*$")
MEMBER_MODIFIER_RE = re.compile(r"^\{(abstract|static)\}\s*")
OPERATION_NAME_RE = re.compile(r"^[+\-#~]?\s*([A-Za-z_]\w*)\s*\(")
# 出處標籤：線的 [ ] 或附註的（ ）裡以、分隔的 S#-P#、S#-L#、S#、R#、C#；有 R#、C# 的是 Ⓑ、Ⓒ 後半寫的
TAG_GROUP_RE = re.compile(r"[\[（(]([^\[\]（）()]*)[\]）)]")
DESIGN_TAG_RE = re.compile(r"^[RC]\d+$")
DESIGN_STEREOTYPE_RE = re.compile(r"<<[^>]*\bC\d+")
POINT_REF_RE = re.compile(r"\[S\d+-P\d+\]")
PSEUDOCODE_RE = re.compile(r"[{}]|\breturn\b|\belse\s+if\b", re.I)
MAX_NOTE_LINES = 6
# 逐句紀錄之後的章節：紀錄的本文到這裡為止
RECORD_END_MARKERS = ("## 知識表", "## 追溯索引", "## 待確認清單")
RECORD_NAME_RE = re.compile(r"^ooa-(.+)\.md$")
# 限制某個動作的侷限：點表結果欄寫成「`類別.操作` 的限制：…」（ooa-sentence 結構行為侷限判準 Rule 1）
LIMIT_RE = re.compile(r"`([A-Za-z_]\w*)\.([A-Za-z_]\w*)(?:\([^`]*\))?`\s*的限制：")


BASELINE_PATH = SCRIPT_DIR.parent / "rules" / "baselines" / "ooa-詳細思路圖.md"
BASELINE_NODE_RE = re.compile(r"^\d\.\d(?:\.\d)?$")
BASELINE_TARGET_RE = re.compile(r"(?:^|→)\s*(\d\.\d(?:\.\d)?)(?![\d.])")
# 以下常數對應 ooa-sentence 的規則：屬性判準 Rule 5、繼承關聯判準 Rule 3，以及紀錄撰寫判準 Rule 2 與 ooa-analysis.md 閱讀說明（關係類型、黃底）
PRIMITIVE_TYPES = ["int", "number", "string", "bool", "date"]
SIGNATURE_RE = re.compile(r"`([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\(([^`)]*)\)([^`]*)`")
OPERATION_PARTS_RE = re.compile(r"^[+\-#~]?\s*[A-Za-z_]\w*\s*\(([^)]*)\)(.*)$")
PARAM_RE = re.compile(r"^[a-z_][A-Za-z0-9_]*\s*:\s*([A-Za-z_][A-Za-z0-9_]*)(\[\*\])?$")
TYPE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\[\*\])?$")
SIGNATURE_RULE = "ooa-sentence 紀錄撰寫判準 Rule 7"
RELATIONSHIP_TYPES = ["繼承", "複合", "聚合", "關聯", "依賴", "關聯類別", "關聯（衍生）"]
NEW_CLASS_STYLE = "fill:#ffe08a"
# ooa-sentence 詞彙辨識判準 Rule 4：待確認列。舊格式在判斷路徑欄寫問題、預設與另一個答案會改；
# 新格式只在第二欄寫涉及的點（P1、P3，涉及整句寫 —），結果欄寫「Q#（狀態），見待確認清單」，其餘只寫在待確認清單
PENDING_PATH_RE = re.compile(r"^問：(.+?)；預設：(.+?)；另一個答案會改：(.+)$")
PENDING_RESULT_RE = re.compile(r"^Q(\d+)（(要問|預設)）(?:[，,]\s*見待確認清單)?$")
PENDING_POINTS_RE = re.compile(r"^(?:—|-|(?:S\d+-)?P\d+(?:\s*[、,，]\s*(?:S\d+-)?P\d+)*)$")
# 點表與線表的表頭：新格式沒有「原文」欄，原文取自 ① 中帶同一編號的標記；依表頭判斷新舊格式
POINT_HEADERS = {"new": ["ID", "路徑", "結果"], "old": ["ID", "原文", "判斷路徑", "結果"]}
LINE_HEADERS = {"new": ["ID", "兩端", "關係", "路徑", "基數"], "old": ["ID", "原文", "兩端", "關係", "判斷路徑", "基數"]}
# ① 標註原文的標記：點「〔片語〕類別P1」（同一個片語兩個點「〔片語〕屬性P13 侷限P14」），線「⟨片語⟩關聯L1」，捨棄「〔詞〕✗」；
# 合併多句時每句一行「- S5：…」，編號是該句自己的編號
POINT_KINDS = "類別|物件|屬性值|屬性|行為|職責|侷限"
LINE_KINDS = "關聯類別|繼承|複合|聚合|關聯|依賴"
POINT_MARK_RE = re.compile(rf"〔([^〔〕]*)〕((?:{POINT_KINDS})(?:P\d+)?(?:\s*(?:{POINT_KINDS})P\d+)*)")
POINT_LABEL_RE = re.compile(rf"({POINT_KINDS})(?:P(\d+))?")
LINE_MARK_RE = re.compile(rf"⟨([^⟨⟩]*)⟩({LINE_KINDS})(?:L(\d+))?")
MARK_CLEAN_RE = re.compile(rf"〔|〕(?:✗|(?:{POINT_KINDS})(?:P\d+)?(?:\s*(?:{POINT_KINDS})P\d+)*)?")
ANNOTATION_SENTENCE_RE = re.compile(r"^\s*-\s*S(\d+)\s*[：:]")
DISCARD_WORD_RE = re.compile(r"捨棄「([^」]+)」")
RERUN_PREFIX_RE = re.compile(r"^\s*〔重跑\s*\d+[^〕]*〕\s*")
QUESTION_LIST_HEADER = ["#", "出處", "狀態", "問題", "預設", "另一個答案會改什麼", "回到哪一步"]
QUESTION_STATUSES = ["要問", "預設"]
# 與 ooad 流程紀錄的預設表一致：「回到哪一步」只能是這五個步驟；要重跑的句子由出處欄表達
RETURN_STEPS = ["OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ"]
PREMISE_RE = re.compile(r"推論前提：([^）)]+)")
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
# 依賴判準 Rule 1、紀錄撰寫判準 Rule 1：這些答案要在括號寫出原文依據（舊格式只查線的這三項）
REASON_REQUIRED = [("2.2", "是", "2.2（行為外仍存在？）答「是」"), ("2.3.1", "", "2.3.1（部分能獨立存在？）"), ("2.3.2", "是", "2.3.2（控制權？）答「是」")]
# 新格式的必寫依據：點 1.1 否、1.2 是（另要寫 (a) 或 (b)）、1.3；線 2.2 是、2.3.1、2.3.2、2.4
POINT_REASON_REQUIRED_NEW = [("1.1", "否", "1.1（具特定意義的詞彙？）答「否」"), ("1.2", "是", "1.2（實體？）答「是」"), ("1.3", "", "1.3（抽象的分類名詞？）")]
LINE_REASON_REQUIRED_NEW = [("2.2", "是", "2.2（行為外仍存在？）答「是」"), ("2.3.1", "", "2.3.1（部分能獨立存在？）"), ("2.3.2", "", "2.3.2（控制權？）"),
                            ("2.4", "", "2.4（基數）")]
ENTITY_KIND_RE = re.compile(r"[（(]\s*[abａｂ]\s*[）)]")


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


def query_upgrade(path: str, result: str) -> tuple[str, str] | None:
    """後句寫出算法、把前面句子的屬性改成同名查詢的補充列（ooa-sentence 屬性判準 Rule 6）：回傳 (類別, 成員)，不是這種列時為 None。"""
    if not SUPPLEMENT_RE.search(path) or not re.search(r"1\.4[^→]*衍生", path):
        return None
    m = re.match(r"^(?:〔[^〕]*〕)?\s*`([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*\([^`]*\)\s*:\s*[^`\s]", result.strip())
    return (m.group(1), m.group(2)) if m else None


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


def table_format(header: list[str] | None, rows: list[list[str]], headers: dict[str, list[str]]) -> str | None:
    """依表頭判斷新舊格式；表頭不是任一種時，依多數列的欄數判斷；都判斷不出時是 None。"""
    for fmt, names in headers.items():
        if header == names:
            return fmt
    widths = Counter(len(cells) for cells in rows)
    for width, _ in widths.most_common():
        for fmt, names in headers.items():
            if width == len(names):
                return fmt
    return None


def parse_marks(annotation: list[str], numbers: list[int]) -> dict:
    """① 標註原文中的標記：marks 是 (句號, "P" 或 "L", 編號) → [片語]；unnumbered 是沒有編號的點或線標記 (句號, 標記原文)。
    合併多句的段落每句一行「- S5：…」，其餘行算段落的第一句。"""
    marks: dict[tuple[int, str, int], list[str]] = {}
    unnumbered: list[tuple[int, str]] = []
    default = numbers[0] if numbers else 0
    for line in annotation:
        m = ANNOTATION_SENTENCE_RE.match(line)
        n = int(m.group(1)) if m else default
        for pm in POINT_MARK_RE.finditer(line):
            phrase = pm.group(1).strip()
            for kind, num in POINT_LABEL_RE.findall(pm.group(2)):
                if num:
                    marks.setdefault((n, "P", int(num)), []).append(phrase)
                else:
                    unnumbered.append((n, f"〔{phrase}〕{kind}"))
        for lm in LINE_MARK_RE.finditer(line):
            phrase = MARK_CLEAN_RE.sub("", lm.group(1)).strip()
            if lm.group(3):
                marks.setdefault((n, "L", int(lm.group(3))), []).append(phrase)
            else:
                unnumbered.append((n, f"⟨{phrase}⟩{lm.group(2)}"))
    return {"marks": marks, "unnumbered": unnumbered}


def mark_key(row_id: str, kind: str, numbers: list[int], marks: dict) -> tuple[int, str, int] | None:
    """點表、線表的 ID 對到 ① 標記的鍵；ID 沒寫句號時依段落的句號依序找，找不到時取第一句。"""
    m = (POINT_ID_RE if kind == "P" else LINE_ID_RE).match(row_id)
    if not m:
        return None
    candidates = [int(m.group(1))] if m.group(1) else (numbers or [0])
    keys = [(n, kind, int(m.group(2))) for n in candidates]
    return next((k for k in keys if k in marks), keys[0])


def row_source(row_id: str, kind: str, numbers: list[int], marks: dict, result: str = "") -> str:
    """新格式一列的原文：① 中帶同一編號的標記（同一個編號標了幾個片語時以、連接）；捨棄列取結果欄「捨棄「詞」」。"""
    if row_id == "✗":
        m = DISCARD_WORD_RE.search(result)
        return m.group(1) if m else ""
    key = mark_key(row_id, kind, numbers, marks)
    return "、".join(dict.fromkeys(marks.get(key, []))) if key else ""


def read_tables(lines: list[str], start: int, end: int, numbers: list[int]) -> dict:
    """一個「### S#」段落 lines[start:end] 的 ① 標記、點表與線表。
    points、lines 是 (行號, 儲存格) 清單，儲存格一律轉成舊格式的欄位（點：ID | 原文 | 判斷路徑 | 結果；線：ID | 原文 | 兩端 | 關係 | 判斷路徑 | 基數），
    新格式的原文取自 ① 中帶同一編號的標記；欄數和該格式的表頭不同的列原樣留下（由 check_ooa.py 回報）。
    raw 是原始儲存格，format 是點表、線表各自的格式（"new"、"old" 或 None）。"""
    section, annotation = None, []
    raw = {"points": [], "lines": []}
    headers = {"points": None, "lines": None}
    for i in range(start, end):
        line = lines[i]
        if line is None:
            continue
        if line.startswith("**① "):
            section = "annotation"
            continue
        if line.startswith("**② "):
            section = "points"
        elif line.startswith("**③ "):
            section = "lines"
        elif line.startswith(("**④ ", "知識表：")):
            section = None
        elif section == "annotation":
            annotation.append(line)
        elif section in raw and line.startswith("|") and not re.match(r"^\|\s*-", line):
            cells = split_row(line)
            if cells and cells[0] == "ID":
                headers[section] = headers[section] or cells
            elif cells:
                raw[section].append((i, cells))
    parsed = parse_marks(annotation, numbers)
    marks = parsed["marks"]
    fmt = {"points": table_format(headers["points"], [c for _, c in raw["points"]], POINT_HEADERS),
           "lines": table_format(headers["lines"], [c for _, c in raw["lines"]], LINE_HEADERS)}
    points, links = [], []
    for i, cells in raw["points"]:
        if fmt["points"] == "new" and len(cells) == 3:
            source = "" if cells[0].startswith("待確認") else row_source(cells[0], "P", numbers, marks, cells[2])
            cells = [cells[0], source, cells[1], cells[2]]
        points.append((i, cells))
    for i, cells in raw["lines"]:
        if fmt["lines"] == "new" and len(cells) == 5:
            cells = [cells[0], row_source(cells[0], "L", numbers, marks)] + cells[1:]
        links.append((i, cells))
    return {"annotation": annotation, "marks": marks, "unnumbered": parsed["unnumbered"], "points": points, "lines": links,
            "raw": raw, "format": fmt}


def split_segments(path: str) -> list[str]:
    """判斷路徑依括號外的「→」切段。"""
    out, depth, current = [], 0, []
    for ch in path:
        if ch in "（(":
            depth += 1
        elif ch in "）)" and depth:
            depth -= 1
        if ch == "→" and depth == 0:
            out.append("".join(current))
            current = []
        else:
            current.append(ch)
    out.append("".join(current))
    return out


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
    return {"kinds": {}, "members": {}, "relations": [], "class_notes": [], "member_notes": [], "decls": {}, "lines": set()}


def design_tagged(text: str) -> bool:
    """出處標籤裡有 R# 或 C#：這是 Ⓑ、Ⓒ 後半寫或改過的元素。"""
    return any(DESIGN_TAG_RE.match(tag) for group in TAG_GROUP_RE.findall(text) for tag in re.split(r"[、,，\s]+", group) if tag)


def member_text(text: str) -> str:
    return MEMBER_MODIFIER_RE.sub("", text)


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


def read_class_body(lines: list[str], i: int, comment: str, problems: list[tuple[int, str]]) -> tuple[list[tuple[int, str]], int]:
    start, body = i, []
    while i < len(lines) and lines[i].strip() != "}":
        text = lines[i].strip()
        if LOOSE_CLASS_RE.match(text) and "{" in text:
            problems.append((i + 1, f"第 {start} 行的類別還沒以獨立一行的「}}」結束，就出現下一個類別宣告「{text}」。在前一個類別的最後一個成員之後補上「}}」。"))
        if text and not text.startswith(comment):
            body.append((i + 1, text))
        i += 1
    if i >= len(lines):
        problems.append((start, f"第 {start} 行的類別一直到檔尾都沒有獨立一行的「}}」。在最後一個成員之後補上「}}」，下游腳本才讀得到這個類別。"))
    return body, i + 1


def loose_class_problem(text: str) -> str:
    return (f"類別宣告「{text}」不是下游腳本讀得到的寫法。宣告寫成「class 名稱 {{」、「abstract class 名稱 {{」或「enum 名稱 {{」獨立一行，每個成員各一行，再以獨立一行的「}}」結束；"
            "沒有成員時也要寫成兩行的「{」與「}」，OOA 不加構造型、別名、顏色或 interface（格式依 class-diagram.puml 樣板）。")


def parse_puml(lines: list[str]) -> tuple[dict, list[tuple[int, str, str]]]:
    """回傳 (模型, 問題)；問題是 (行號, 該行文字, 訊息)，該行文字給 --base 比對用。
    類別宣告的寫法（構造型、顏色、interface）記在 decls，由 Checker 依是不是 OOA 寫的元素判斷。"""
    model, problems, i = empty_model(), [], 0
    while i < len(lines):
        s = lines[i].strip()
        if s:
            model["lines"].add(s)
        if not s or s.startswith(("'", "@", "hide ", "skinparam ")) or LAYOUT_RE.match(s):
            i += 1
            continue
        if m := PUML_CLASS_RE.match(s):
            word = re.sub(r"\s+", " ", m.group(1))
            kind = {"class": "class", "enum": "enumeration", "interface": "interface"}.get(word, "abstract")
            model["kinds"][m.group(2)] = kind
            model["decls"][m.group(2)] = {"line": i + 1, "text": s, "word": word, "stereotypes": m.group(3).strip(), "color": m.group(4) or ""}
            body_problems: list[tuple[int, str]] = []
            members, i = read_class_body(lines, i + 1, "'", body_problems)
            model["members"][m.group(2)] = [(no, member_text(text)) for no, text in members]
            model["lines"].update(text for _, text in members)
            problems += [(no, lines[no - 1].strip(), msg) for no, msg in body_problems]
            continue
        if LOOSE_CLASS_RE.match(s):
            problems.append((i + 1, s, loose_class_problem(s)))
            i += 1
            continue
        member_note = PUML_MEMBER_NOTE_RE.match(s)
        block_note = PUML_CLASS_BLOCK_NOTE_RE.match(s)
        if member_note or block_note:
            start, body, i = i + 1, [], i + 1
            while i < len(lines) and lines[i].strip() != "end note":
                if lines[i].strip():
                    body.append(lines[i].strip())
                i += 1
            if i >= len(lines):
                problems.append((start, s, f"「{s}」缺少 end note。附註要以 end note 獨立一行結尾。"))
            if member_note:
                model["member_notes"].append((start, member_note.group(1), member_note.group(2), body))
            else:
                # 多行的類別附註：Ⓑ、Ⓒ 後半寫的設計附註；OOA 寫的由 Checker 回報
                model["class_notes"].append((block_note.group(1), "\n".join(body), start, True))
            i += 1
            continue
        if m := PUML_CLASS_NOTE_RE.match(s):
            model["class_notes"].append((m.group(1), normalize_note(m.group(2)), i + 1, False))
        elif s.startswith("note"):
            problems.append((i + 1, s, f"無法辨識的附註「{s}」。行為附註寫成「note left of 類別::操作名」到「end note」，類別附註寫成「note <top|bottom|left|right> of 類別 : 內容」（四個位置都可）。"))
        elif m := RELATION_RE.match(s):
            model["relations"].append(relation_key(m))
        else:
            problems.append((i + 1, s, f"無法辨識的內容「{s}」。只能寫類別、列舉、關聯、繼承、依賴與附註，格式依 class-diagram.puml 樣板。"))
        i += 1
    return model, problems


def signature_problems(params: str, tail: str, style: str, known: set[str] | None = None) -> list[str]:
    """操作的參數要寫成「名稱: 型別」；回傳型別在點表與主圖寫成「): 型別」。
    型別是基本型別或 PascalCase 的類別、列舉；給了 known 時型別還要在圖中宣告。"""
    problems = []
    types = []
    for param in (p.strip() for p in params.split(",") if p.strip()):
        m = PARAM_RE.match(param)
        if not m:
            problems.append(f"參數「{param}」沒有寫成「名稱: 型別」（名稱 camelCase，型別是基本型別、類別或列舉，多個值加 [*]）")
        else:
            types.append(m.group(1))
    tail = tail.strip()
    if tail:
        m = re.match(r"^:\s*(.+)$", tail)
        if not m:
            problems.append(f"回傳型別「{tail}」要寫成「): 型別」，冒號不能省略")
        elif t := TYPE_RE.match(m.group(1).strip()):
            types.append(t.group(1))
        else:
            problems.append(f"回傳型別「{m.group(1).strip()}」不是一個型別名稱")
    primitives = set(PRIMITIVE_TYPES)
    for name in types:
        if name in primitives:
            continue
        if not PASCAL_RE.match(name):
            problems.append(f"型別「{name}」不是基本型別（{'、'.join(PRIMITIVE_TYPES)}），也不是 PascalCase 的類別或列舉")
        elif known is not None and name not in known:
            problems.append(f"型別 {name} 沒有在圖中宣告")
    return problems


def operation_names(members: list[tuple[int, str]]) -> list[str]:
    return [m.group(1) for _, text in members if (m := OPERATION_NAME_RE.match(text))]


def member_name(text: str) -> str:
    op = OPERATION_NAME_RE.match(text)
    return op.group(1) if op else text.split(":")[0].strip().lstrip("+-#~ ")


def load_known(path: Path) -> dict:
    """讀命名對照（ooa-<主題>.names.md）：每列「詞彙（以、分隔） | `英文名` | 第一次出現的 S#」，
    英文名是類別或列舉的 `ClassName`，或主要行為的 `ClassName.operation`。"""
    names, terms = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = split_row(line)
        if len(cells) < 3 or cells[0] == "詞彙":
            continue
        name = cells[1].strip("` ")
        first = SENTENCE_REF_RE.search(cells[2])
        existing = cells[2].strip() == "既有"  # 增量時既有主圖上的類別（增量判準 Rule 1）
        if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[a-z_]\w*)?", name) or not (first or existing):
            raise ValueError(f"{path} 的「{line.strip()}」格式不對。每列寫成「| 詞彙、同義詞 | `ClassName` | S# |」或「| 詞彙、同義詞 | `ClassName.operation` | S# |」，"
                             "類別名用 PascalCase、操作名用 camelCase，第三欄寫第一次出現的句號，既有主圖上的類別寫「既有」。")
        names[name] = int(first.group(1)) if first else 0
        for term in re.split(r"[、,，]", cells[0]):
            if term.strip():
                terms[term.strip()] = name
    return {"names": names, "terms": terms}


class Checker:
    def __init__(self, md_path: Path, puml_path: Path, graph: dict, partial: list[int] | None = None, known: dict | None = None,
                 base_path: Path | None = None):
        self.md_path = md_path
        self.puml_path = puml_path
        self.base = parse_puml(base_path.read_text(encoding="utf-8").splitlines())[0] if base_path else None
        self.model: dict = empty_model()
        self.scope = {"classes": 0, "members": 0, "relations": 0, "notes": 0, "design_skipped": 0}
        self.graph = graph
        self.partial = sorted(set(partial)) if partial else None
        self.partial_start = self.partial[0] if self.partial else 0
        self.known = known or {"names": {}, "terms": {}}
        self.lines = md_path.read_text(encoding="utf-8").splitlines()
        self.puml_lines = puml_path.read_text(encoding="utf-8").splitlines() if puml_path.is_file() else None
        self.pending: list[dict] = []
        self.cross_refs: list[str] = []
        self.errors: list[dict] = []
        self.first_class: dict[str, str] = {}
        self.first_member: dict[str, str] = {}
        self.attributes: set[str] = set()  # 點表宣告成屬性、還沒被後句改成查詢的成員
        self.first_line: dict[tuple[str, str], dict[str, str]] = {}
        self.ids: set[tuple[int, str, int]] = set()
        self.record_questions: set[int] = set()
        self.behavior_limits: list[tuple[str, list[int], str, str, int | None]] = []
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

    def incremental(self) -> bool:
        stem = self.puml_path.stem
        return (self.puml_path.parent / f"{stem}-history" / "主圖" / "v1-起點-第0輪.puml").is_file()

    def check_continuity(self, blocks) -> int:
        # 設計需求句同時有逐句紀錄段落（抽出它寫出的事實）與設計需求表的一列（品質要求），兩處各算一次（前處理判準 Rule 5）
        sections = Counter(n for _, numbers, _ in blocks for n in numbers)
        design = Counter(self.design_sentences())
        seen = {n: max(sections.get(n, 0), design.get(n, 0)) for n in set(sections) | set(design)}
        if not seen:
            self.error("全文", "句子紀錄", "找不到任何「### S#」句子標題。每一句都要以「### S1」這類標題開頭記錄。")
            return 0
        top = max(seen)
        # 增量（主圖資料夾的 v1 是起點）時句號從呼叫者給的起始號接續，連續性從最小的句號算起（增量判準 Rule 2）
        start = min(seen) if self.incremental() else 1
        missing = [n for n in range(start, top + 1) if n not in seen]
        if missing:
            self.error("全文", "句子紀錄", f"句號不連續，缺少 {', '.join(f'S{n}' for n in missing)}。補上這些句子的紀錄（前處理判準 Rule 1、Rule 4、Rule 5）。")
        dup = [n for n, c in seen.items() if c > 1]
        if dup:
            self.error("全文", "句子紀錄", f"{', '.join(f'S{n}' for n in sorted(dup))} 在多個句子段落出現，或在設計需求表出現多列。刪除重複的紀錄，段落與設計需求表各只保留一處（前處理判準 Rule 1、Rule 5）。")
        todo = [i + 1 for i, line in enumerate(self.lines) if "〔待填" in line]
        if todo:
            shown = "、".join(str(n) for n in todo[:10]) + ("…" if len(todo) > 10 else "")
            self.error("全文", "待填", f"紀錄第 {shown} 行還有 merge_ooa.py 留下的〔待填〕（共 {len(todo)} 行）。依紀錄彙整判準填上"
                                     "設計需求的侷限與知識表的內容（舊格式的紀錄另有圖例的知識表說明），表名與欄位照實際內容取。")
        return top

    def check_partial_scope(self, blocks) -> int:
        seen = Counter(n for _, numbers, _ in blocks for n in numbers)
        expected = set(self.partial)
        missing = sorted(expected - set(seen))
        extra = sorted(set(seen) - expected)
        if missing:
            self.error("片段", "句子紀錄", f"本批要萃取的 {', '.join(f'S{n}' for n in missing)} 沒有紀錄。補上這些句子的「### S#」段落；沒有新增元素時寫一行「無新增（…）」（ooa-sentence 詞彙辨識判準 Rule 2）。")
        if extra:
            self.error("片段", "句子紀錄", f"{', '.join(f'S{n}' for n in extra)} 不在本批的範圍 {self.partial_label()}。刪除這些段落，它們由別的批次或 ooa 處理。")
        dup = sorted(n for n, c in seen.items() if c > 1)
        if dup:
            self.error("片段", "句子紀錄", f"{', '.join(f'S{n}' for n in dup)} 出現在多個句子段落。只保留一處（前處理判準 Rule 1）。")
        for marker in ("## 知識表", "## 追溯索引", "## 閱讀說明"):
            if any(line.startswith(marker) for line in self.lines):
                self.error("片段", "片段內容", f"片段檔出現「{marker}」。片段只寫本批的逐句紀錄（含新章節的章節標題）與末尾本批的「## 待確認清單」，其他章節由 ooa 合併後彙整。")
        listing = next((i for i, line in enumerate(self.lines) if line.startswith("## 待確認清單")), None)
        last_section = max((i for i, line in enumerate(self.lines) if re.match(r"^### S\d+", line)), default=-1)
        if listing is not None and listing < last_section:
            self.error("片段", "片段內容", "片段檔的「## 待確認清單」後面還有句子段落。把待確認清單移到片段檔末尾（所有「### S#」段落之後）。")
        return max(seen) if seen else 0

    def partial_label(self) -> str:
        spans, start = [], None
        for i, n in enumerate(self.partial):
            start = n if start is None else start
            if i + 1 == len(self.partial) or self.partial[i + 1] != n + 1:
                spans.append(f"S{start}" if start == n else f"S{start}–S{n}")
                start = None
        return "、".join(spans)

    def check_path(self, location: str, kind: str, path: str) -> None:
        edges = self.graph["edges"]
        path = RERUN_PREFIX_RE.sub("", path)  # 新格式線的重跑標記寫在路徑欄開頭
        segments = strip_parens(path).split("→")
        if len(segments) > 1 and segments[0].strip().startswith("補充"):
            segments = segments[1:]
        nodes = [m.group(1) for seg in segments if (m := NODE_RE.match(seg))]
        if not NODE_RE.match(segments[0]) or not nodes:
            self.error(location, "判斷路徑", f"判斷路徑沒有以節點編號開頭，收到「{path}」。改成以節點編號開頭，例如「1.2 實體？…」或「2.1 需求定義…」（ooa-sentence 紀錄撰寫判準 Rule 1）。")
            return
        prefix = "1." if kind == "point" else "2."
        if SUPPLEMENT_RE.search(path):
            if not nodes[0].startswith(prefix):
                self.error(location, "判斷路徑", f"補充前句的{'點' if kind == 'point' else '線'}的路徑從「{nodes[0]}」開始；改從 {prefix}x 節點開始（ooa-sentence 紀錄撰寫判準 Rule 1）。")
        elif nodes[0] not in self.graph["entries"][kind]:
            entries = "、".join(self.graph["entries"][kind])
            self.error(location, "判斷路徑", f"{'點' if kind == 'point' else '線'}的判斷路徑從「{nodes[0]}」開始，不是思路圖基準的入口；改從 {entries} 開始，補充前句已抽出的元素時在路徑註明「補充 S#-P#」或「補充 S#-L#」（ooa-sentence 紀錄撰寫判準 Rule 1）。")
        for a, b in zip(nodes, nodes[1:]):
            if a not in edges:
                self.error(location, "判斷路徑", f"節點「{a}」不在思路圖基準中；改用 {'、'.join(edges)} 之一（ooa-sentence 紀錄撰寫判準 Rule 1）。")
            elif b not in edges[a]:
                allowed = "、".join(edges[a]) or "結果（不能再接節點）"
                self.error(location, "判斷路徑", f"從 {a} 跳到 {b} 不是思路圖基準的邊；{a} 之後改接 {allowed}（ooa-sentence 紀錄撰寫判準 Rule 1）。")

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
            self.error(location, "HAS-A 細分", f"{relation}的判斷路徑缺少 {'、'.join(missing)}；補上這些節點的問答（ooa-sentence 繼承關聯判準 Rule 3、紀錄撰寫判準 Rule 1）。")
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
        missing = [k for k, v in markers.items() if not any(l.startswith(v) for l in body) and not (k == "④" and self.partial)]
        if missing:
            hint = "；④ 由 draw_ooa.py 依點表與線表畫出，執行它補上" if "④" in missing else ""
            self.error(sid, "紀錄結構", f"缺少 {'、'.join(missing)} 段。依 ooa-analysis.md 骨架補上{hint}；本句沒有新增元素時改寫成一行「無新增（…）」（ooa-sentence 詞彙辨識判準 Rule 2）。")
        tables = read_tables(body, 0, len(body), numbers)
        annotation = "\n".join(tables["annotation"])
        fmt = {k: v or "old" for k, v in tables["format"].items()}
        new_classes: list[str] = []
        seen_ids: set[tuple[str, str]] = set()
        rerun_started = {"P": False, "L": False}
        pending_points: list[tuple[str, str]] = []
        table_keys: dict[str, set] = {"P": set(), "L": set()}

        for _, cells in tables["points"]:
            loc = f"{sid} {cells[0] if cells else '?'}"
            if len(cells) != 4:
                header = POINT_HEADERS[fmt["points"]]
                self.error(loc, "點表格式", f"點表每列要有 {len(header)} 欄（{' | '.join(header)}），收到 {len(cells)} 欄。刪除儲存格內的「|」（ooa-sentence 紀錄撰寫判準 Rule 3）。")
                continue
            row_id, source, path, result = cells
            if row_id.startswith("待確認"):
                self.check_pending(loc, sid, numbers, path, result, fmt["points"])
                if fmt["points"] == "new":
                    pending_points.append((loc, path))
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
                table_keys["P"].add(mark_key(row_id, "P", numbers, tables["marks"]))
            if fmt["points"] == "new":
                self.check_rerun_place(loc, "P", path, result)
                self.check_reasons(loc, path, POINT_REASON_REQUIRED_NEW)
            self.check_path(loc, "point", path)
            self.check_supplement_refs(loc, path, numbers)
            self.check_forward_refs(loc, path + " " + result, top)
            if row_id == "✗":
                continue
            if path.strip().startswith("補充") and not re.match(r"(類別\s*)?`", re.sub(r"^〔[^〕]*〕", "", result).strip()):
                self.error(loc, "補充列開頭", "補充列的結果要以被補充的元素開頭，例如「`Order.cancel` 的限制：…」或「`Account` 的額度初始為 1000」，"
                                         "升級成類別時寫「類別 `Address`」；不要以「取消的限制」這類中文動作名稱開頭。")
            if "侷限" in path:
                rerun = RERUN_MARK_RE.search(result)
                for owner, operation in LIMIT_RE.findall(result):
                    cited = [int(m.group(1))] if m.group(1) else numbers
                    self.behavior_limits.append((loc, cited, owner, operation, int(rerun.group(1)) if rerun else None))
            supplement = bool(SUPPLEMENT_RE.search(path))
            for cls in CLASS_DECL_RE.findall(result):
                self.check_known(loc, source, cls, supplement)
                if cls in self.first_class:
                    self.error(loc, "不重複", f"類別 {cls} 已在 {self.first_class[cls]} 抽出；刪除本列，或改成路徑以「補充 S#-P#」開頭的補充列（ooa-sentence 詞彙辨識判準 Rule 2）。")
                else:
                    self.first_class[cls] = sid
                    new_classes.append(cls)
            for owner, member in MEMBER_DECL_RE.findall(result):
                key = f"{owner}.{member}"
                self.check_known_member(loc, source, key, supplement)
                upgrade = query_upgrade(path, result) == (owner, member) and key in self.attributes
                if key in self.first_member and not upgrade:
                    hint = (f"；本句寫出它由其他值算出時，改寫成「補充 S#-P# → 1.4 開新屬性（衍生）」、結果欄以 `{key}(): 型別` 開頭的補充列（屬性判準 Rule 6）"
                            if key in self.attributes else "")
                    self.error(loc, "不重複", f"{key} 已在 {self.first_member[key]} 抽出；刪除本列，或只記本句對它新增的侷限（不要再寫型別或括號）（ooa-sentence 詞彙辨識判準 Rule 2）{hint}。")
                else:
                    self.first_member.setdefault(key, sid)
                    if re.search(rf"`{owner}\.{member}\s*:", result):
                        self.attributes.add(key)
                    else:
                        self.attributes.discard(key)
                    if self.base is None or RERUN_MARK_RE.search(result):
                        for o, n, params, tail in SIGNATURE_RE.findall(result):
                            if (o, n) == (owner, member):
                                for problem in signature_problems(params, tail, "record"):
                                    self.error(loc, "操作簽章", f"{key} 的{problem}；寫成「`{owner}.{member}(參數: 型別): 回傳型別`」（{SIGNATURE_RULE}）。")

        types = RELATIONSHIP_TYPES
        for _, cells in tables["lines"]:
            loc = f"{sid} {cells[0] if cells else '?'}"
            if len(cells) != 6:
                header = LINE_HEADERS[fmt["lines"]]
                self.error(loc, "線表格式", f"線表每列要有 {len(header)} 欄（{' | '.join(header)}），收到 {len(cells)} 欄。刪除儲存格內的「|」，繼承寫成「A IS-A B」（ooa-sentence 紀錄撰寫判準 Rule 3）。")
                continue
            row_id, _, ends, relation, path, multiplicity = cells
            if row_id.startswith("待確認"):
                self.error(loc, "待確認列", "待確認列只寫在點表。移到本句點表，欄位依 ooa-sentence 詞彙辨識判準 Rule 4。")
                continue
            m = LINE_ID_RE.match(row_id)
            if not m and row_id != "✗":
                self.error(loc, "線表格式", f"線的 ID 只能是 L#、S#-L# 或 ✗，收到「{row_id}」。")
                continue
            if m:
                self.register_id(loc, "L", m, numbers, row_id, seen_ids)
                self.check_rerun_order(loc, "L", " ".join(cells), rerun_started)
                table_keys["L"].add(mark_key(row_id, "L", numbers, tables["marks"]))
            self.check_path(loc, "line", path)
            self.check_supplement_refs(loc, path, numbers)
            if fmt["lines"] == "new":
                self.check_rerun_place(loc, "L", path, " ".join(c for k, c in enumerate(cells) if k not in (1, 4)))
                self.check_reasons(loc, path, LINE_REASON_REQUIRED_NEW)
            else:
                self.check_reasons(loc, path)
            self.check_forward_refs(loc, " ".join([ends, path, multiplicity]), top)
            if row_id == "✗":
                continue
            if relation not in types:
                self.error(loc, "線的類型", f"關係欄收到「{relation}」；改成 {'、'.join(types)} 之一（ooa-sentence 紀錄撰寫判準 Rule 2）。")
                continue
            base = relation.replace("（衍生）", "")
            if f"⟩{base}L{m.group(2)}" not in annotation:
                self.error(loc, "線的類型", f"① 標註原文缺少「⟨片語⟩{base}L{m.group(2)}」。用 ⟨…⟩{base}L{m.group(2)} 標出這條線的原文（ooa-sentence 紀錄撰寫判準 Rule 2）。")
            if relation == "關聯（衍生）":
                continue
            self.check_has_a(loc, relation, path, multiplicity)
            if SUPPLEMENT_RE.search(path):
                continue
            role_m = re.search(r"[（(]([^）)]+)[）)]", ends) or re.search(r"[（(]([^）)]+)[）)]", multiplicity)
            role = role_m.group(1).strip() if role_m else ""
            key = (re.sub(r"\s+|[（(][^）)]*[）)]", "", ends), relation)
            earlier = self.first_line.get(key, {})
            clash = next((s for r, s in earlier.items() if not r or not role or r == role), None)
            if clash:
                self.error(loc, "不重複", f"{ends} 的{relation}已在 {clash} 抽出；刪除本列，或改成路徑以「補充 S#-L#」開頭的補充列"
                                         f"（ooa-sentence 詞彙辨識判準 Rule 2、紀錄撰寫判準 Rule 1）。兩條是同兩端、不同角色的線時，"
                                         f"兩列都在兩端欄或基數欄寫出角色，例如「Order — Address（寄送地址）」與「Order — Address（帳單地址）」。")
            else:
                self.first_line.setdefault(key, {})[role] = sid

        self.check_pending_points(sid, pending_points, seen_ids, numbers)
        self.check_marks(sid, numbers, tables, fmt, table_keys)

    def check_marks(self, sid: str, numbers: list[int], tables: dict, fmt: dict[str, str], table_keys: dict[str, set]) -> None:
        """新格式：① 的每個點、線標記都帶編號，且和點表、線表的編號一一對得上（捨棄 ✗ 與待確認列除外）。"""
        checked = {"P": fmt["points"] == "new", "L": fmt["lines"] == "new"}
        if not any(checked.values()):
            return
        merged = len(numbers) > 1
        for n, text in tables["unnumbered"]:
            kind = "L" if text.startswith("⟨") else "P"
            if checked[kind]:
                table = "點表" if kind == "P" else "線表"
                self.error(f"{sid} ①", "標註編號", f"① 的標記「{text}」沒有編號。在類別名稱後接{f'S{n} ' if merged else '本句'}{table}的編號，例如「{text}{kind}1」；"
                           f"同一個片語抽出兩個點時寫「〔片語〕屬性P1 侷限P2」（ooa-sentence 紀錄撰寫判準 Rule 2）。")
        for key in sorted(k for k in table_keys["P"] | table_keys["L"] if k and checked[k[1]] and k not in tables["marks"]):
            n, kind, num = key
            what, sample = ("點", "〔片語〕類別") if kind == "P" else ("線", "⟨片語⟩關聯")
            where = f"S{n} 那一行「- S{n}：…」" if merged else "本句"
            self.error(f"{sid} {f'S{n}-' if merged else ''}{kind}{num}", "標註編號", f"① 標註原文的{where}沒有帶 {kind}{num} 的標記。"
                       f"在原文中把這個{what}的片語標成「{sample}{kind}{num}」；{what}的原文就是 ① 中帶同一編號的標記（ooa-sentence 紀錄撰寫判準 Rule 2）。")
        for key, phrases in tables["marks"].items():
            n, kind, num = key
            if checked[kind] and key not in table_keys[kind]:
                table = "點表" if kind == "P" else "線表"
                self.error(f"{sid} ①", "標註編號", f"① 的「{phrases[0]}」標了 {kind}{num}，但 S{n} 的{table}沒有 {kind}{num}。改成{table}中這個片語對應的編號，"
                           f"或在{table}補上這一列（ooa-sentence 紀錄撰寫判準 Rule 2）。")

    def check_pending_points(self, sid: str, pending_points: list[tuple[str, str]], seen_ids: set, numbers: list[int]) -> None:
        """新格式待確認列的第二欄：涉及的點（P1、P3 或 S5-P1），涉及整句寫 —；每個點要在本句點表。"""
        for loc, text in pending_points:
            if not PENDING_POINTS_RE.match(text.strip()):
                self.error(loc, "待確認列", f"待確認列的第二欄寫它涉及的點，例如「P1」或「P1、P3」，涉及整句寫「—」，收到「{text}」（ooa-sentence 詞彙辨識判準 Rule 4）。")
                continue
            for ref in re.findall(r"(?:S\d+-)?P\d+", text):
                if ("P", ref) not in seen_ids and not any(("P", f"S{n}-{ref}") in seen_ids for n in numbers):
                    self.error(loc, "待確認列", f"待確認列涉及的 {ref} 不在 {sid} 的點表。改成本句點表中實際涉及的點，涉及整句寫「—」（ooa-sentence 詞彙辨識判準 Rule 4）。")

    def check_rerun_place(self, loc: str, kind: str, path: str, others: str) -> None:
        """新格式的重跑標記：點寫在結果欄開頭，線寫在路徑欄開頭。kind 是 P 時 others 是結果欄，L 時是路徑欄以外的欄。"""
        if kind == "P":
            marks_elsewhere = RERUN_MARK_RE.search(path) or (RERUN_MARK_RE.search(others) and not RERUN_PREFIX_RE.match(others))
            where = "結果欄開頭"
        else:
            marks_elsewhere = RERUN_MARK_RE.search(others) or (RERUN_MARK_RE.search(path) and not RERUN_PREFIX_RE.match(path))
            where = "路徑欄開頭"
        if marks_elsewhere:
            self.error(loc, "重跑紀錄", f"{'點' if kind == 'P' else '線'}的「〔重跑 n：送回原因〕」要寫在{where}，其他欄不寫（ooa-sentence 紀錄撰寫判準 Rule 4）。")

    def check_pending(self, loc: str, sid: str, numbers: list[int], path: str, result: str, fmt: str = "old") -> None:
        status = PENDING_RESULT_RE.match(result)
        if fmt == "new":
            if not status:
                self.error(loc, "待確認列", f"待確認列的結果欄要寫成「Q#（要問），見待確認清單」或「Q#（預設），見待確認清單」，收到「{result}」。"
                           "問題、預設、另一個答案會改什麼與狀態寫在待確認清單（ooa-sentence 詞彙辨識判準 Rule 4）。")
                return
            self.pending.append({"question": f"Q{status.group(1)}", "source": sid, "sentences": numbers, "status": status.group(2),
                                 "text": "", "default": "", "changes": "", "format": "new"})
            return
        fields = PENDING_PATH_RE.match(path)
        if not fields:
            self.error(loc, "待確認列", f"待確認列的判斷路徑欄要寫成「問：<問題>；預設：<採用的讀法>；另一個答案會改：<哪些點和線>」，收到「{path}」（ooa-sentence 詞彙辨識判準 Rule 4）。")
        if not status:
            self.error(loc, "待確認列", f"待確認列的結果欄要寫成「Q#（要問）」或「Q#（預設）」，收到「{result}」。猜錯要推翻已完成的產出或改變可觀察的行為時寫要問，只需追加時寫預設（ooa-sentence 詞彙辨識判準 Rule 4）。")
        if fields and status:
            self.pending.append({"question": f"Q{status.group(1)}", "source": sid, "sentences": numbers, "status": status.group(2),
                                 "text": fields.group(1).strip(), "default": fields.group(2).strip(), "changes": fields.group(3).strip(), "format": "old"})

    def check_supplement_refs(self, loc: str, path: str, numbers: list[int]) -> None:
        for m in SUPPLEMENT_REF_RE.finditer(path):
            n, kind, num = int(m.group(1)), m.group(2), m.group(3)
            table = "點表" if kind == "P" else "線表"
            if num == "?":
                if self.partial and n < self.partial_start:
                    self.cross_refs.append(f"{loc}：補充 S{n}-{kind}?")
                elif self.partial:
                    self.error(loc, "補充列", f"「補充 S{n}-{kind}?」指的 S{n} 在本批，直接寫出它在 S{n} {table}的編號；只有指到前一批的句子才寫 ?（ooa-sentence 紀錄撰寫判準 Rule 5）。")
                else:
                    self.error(loc, "補充列", f"跨批補充「補充 S{n}-{kind}?」還沒對號。到 S{n} 的{table}找出被補充的那一列，把 ? 改成它的編號；找不到時表示前一批沒有抽出它，把本列改成一般的新列（ooa 委派判準 Rule 4）。")
                continue
            if self.partial and n < self.partial_start:
                continue
            if n > max(numbers):
                continue  # 晚於本句的引用由 check_forward_refs 回報
            if (n, kind, int(num)) not in self.ids:
                self.error(loc, "補充列", f"補充的 S{n}-{kind}{num} 在 S{n} 的{table}找不到。改成被補充那一列的實際編號（ooa-sentence 紀錄撰寫判準 Rule 1）。")

    def check_known(self, loc: str, source: str, cls: str, supplement: bool) -> None:
        if not self.partial:
            return
        expected = self.known["terms"].get(source.strip())
        if expected and "." not in expected and expected != cls:
            self.error(loc, "命名對照", f"「{source}」在命名對照寫成 {expected}，本列卻開出 {cls}。改用 {expected}，各批才會合併成同一個類別（ooa 委派判準 Rule 1）。")
        first = self.known["names"].get(cls)
        if first == 0 and not supplement:
            self.error(loc, "命名對照", f"{cls} 是既有主圖上的元素（命名對照寫「既有」）。不在句子紀錄重新宣告；本句有新證據時改寫成補充列（增量判準 Rule 1）。")
        elif first and first < self.partial_start and not supplement:
            self.error(loc, "命名對照", f"{cls} 在命名對照第一次出現於 S{first}，由前一批判斷。本批不再開這個類別；本句有新證據時改寫成「補充 S{first}-P? → …」的補充列（ooa-sentence 紀錄撰寫判準 Rule 5）。")

    def check_known_member(self, loc: str, source: str, key: str, supplement: bool) -> None:
        """命名對照列出的行為：原文欄就是對照中的說法時要用對照的 `類別.操作`；對照中第一次出現早於本批的操作不在本批再宣告。"""
        if not self.partial:
            return
        expected = self.known["terms"].get(source.strip())
        if expected and "." in expected and expected != key:
            self.error(loc, "命名對照", f"「{source}」在命名對照寫成 {expected}，本列卻宣告 {key}。改用 {expected}，各批才會是同一個操作（ooa 委派判準 Rule 1）。")
        first = self.known["names"].get(key)
        if first == 0 and not supplement:
            self.error(loc, "命名對照", f"{key} 是既有主圖上的元素（命名對照寫「既有」）。不在句子紀錄重新宣告；本句有新證據時改寫成補充列（增量判準 Rule 1）。")
        elif first and first < self.partial_start and not supplement:
            self.error(loc, "命名對照", f"{key} 在命名對照第一次出現於 S{first}，由前一批宣告。本批不再宣告；本句有新證據時改寫成「補充 S{first}-P? → …」的補充列，"
                                    f"結果欄以 `{key}` 開頭（ooa-sentence 紀錄撰寫判準 Rule 5）。")

    def register_id(self, loc: str, kind: str, m: re.Match, numbers: list[int], row_id: str, seen_ids: set) -> None:
        if (kind, row_id) in seen_ids:
            self.error(loc, "編號接續", f"本段已有 {row_id}；改用表中最大編號的下一號（ooa-sentence 紀錄撰寫判準 Rule 4）。")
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
            self.error(loc, "編號接續", "這一列沒有「〔重跑 n：…〕」標記，卻排在重跑新增的列之後；把重跑新增的列移到表格末尾，既有列恢復原狀（ooa-sentence 紀錄撰寫判準 Rule 4）。")

    def check_reasons(self, loc: str, path: str, required: list[tuple[str, str, str]] | None = None) -> None:
        """必寫依據的節點答案要在括號寫出原文依據。舊格式只查線的 REASON_REQUIRED（路徑依「→」切段，與改版前相同）；
        新格式依 required 查點或線，1.2 答「是」的依據還要寫 (a) 或 (b)。"""
        if SUPPLEMENT_RE.search(path):
            return
        new = required is not None
        path = RERUN_PREFIX_RE.sub("", path)
        for seg in (split_segments(path) if new else path.split("→")):
            text = seg.strip()
            mm = NODE_RE.match(text)
            for node, answer, label in (required if new else REASON_REQUIRED):
                if not mm or mm.group(1) != node:
                    continue
                rest = text[len(node):]
                after = rest.split("？", 1)[1] if "？" in rest else rest
                if answer and not after.strip().startswith(answer):
                    continue
                if "（" not in text and "(" not in text:
                    self.error(loc, "判斷理由", f"{label}時沒有在全形括號寫出原文依據，收到「{text}」；補上依據（ooa-sentence 依賴判準 Rule 1、紀錄撰寫判準 Rule 1）。")
                elif new and node == "1.2" and not ENTITY_KIND_RE.search(text):
                    self.error(loc, "判斷理由", f"1.2（實體？）答「是」的依據要寫 (a) 或 (b) 與原文，例如「1.2 是（(b) 每筆訂單各自記錄金額）」，收到「{text}」（ooa-sentence 紀錄撰寫判準 Rule 1）。")

    # 主圖上哪些元素歸 OOA 檢查：Ⓑ、Ⓒ 後半寫的設計元素不查；給 --base 時只查和那一版相比改過的元素
    def is_design_class(self, cls: str) -> bool:
        """不是逐句紀錄開出的類別，而且帶設計寫法（interface、«C# 角色»、顏色）或它的附註、線帶 R#、C# 出處。"""
        if cls in self.first_class or f"`{cls}`" in self.record_text:
            return False
        decl = self.model["decls"].get(cls, {})
        if decl.get("word") == "interface" or decl.get("color") or DESIGN_STEREOTYPE_RE.search(decl.get("stereotypes", "")):
            return True
        notes = [" ".join(body) for _, c, _, body in self.model["member_notes"] if c == cls]
        notes += [text for c, text, *_ in self.model["class_notes"] if c == cls]
        lines = [r[5] for r in self.model["relations"] if cls in (r[0], r[4])]
        return any(design_tagged(text) for text in notes + lines)

    def member_note(self, cls: str, name: str) -> list[str]:
        return next((body for _, c, op, body in self.model["member_notes"] if (c, op) == (cls, name)), [])

    def is_design_member(self, cls: str, text: str) -> bool:
        """設計類別的成員，或紀錄沒有記下、而行為附註帶 R#、C# 出處或型別與參數用到設計類別的成員。"""
        if self.is_design_class(cls):
            return True
        name = member_name(text)
        if f"{cls}.{name}" in self.first_member or f"`{cls}.{name}" in self.record_text:
            return False
        if design_tagged(" ".join(self.member_note(cls, name))):
            return True
        designs = {c for c in self.model["kinds"] if self.is_design_class(c)}
        return any(t in designs for t in re.findall(r"[A-Za-z_]\w*", text.split("(", 1)[-1] if "(" in text else text.split(":", 1)[-1]))

    def is_design_relation(self, rel: tuple) -> bool:
        return design_tagged(f"[{rel[5]}]") or design_tagged(rel[5]) or self.is_design_class(rel[0]) or self.is_design_class(rel[4])

    def changed_class(self, cls: str) -> bool:
        return self.base is None or self.base["kinds"].get(cls) != self.model["kinds"].get(cls) \
            or self.base["decls"].get(cls, {}).get("text") != self.model["decls"].get(cls, {}).get("text")

    def changed_member(self, cls: str, text: str) -> bool:
        return self.base is None or text not in [t for _, t in self.base["members"].get(cls, [])]

    def changed_relation(self, rel: tuple) -> bool:
        return self.base is None or rel not in self.base["relations"]

    def changed_note(self, cls: str, op: str, body: list[str]) -> bool:
        return self.base is None or (cls, op, body) not in [(c, o, b) for _, c, o, b in self.base["member_notes"]]

    def ooa_class(self, cls: str) -> bool:
        if self.is_design_class(cls):
            self.scope["design_skipped"] += 1
            return False
        return self.changed_class(cls) or any(self.changed_member(cls, t) for _, t in self.model["members"].get(cls, []))

    def ooa_member(self, cls: str, text: str) -> bool:
        return not self.is_design_member(cls, text) and self.changed_member(cls, text)

    def ooa_relation(self, rel: tuple) -> bool:
        return not self.is_design_relation(rel) and self.changed_relation(rel)

    def check_declarations(self) -> None:
        for cls, decl in self.model["decls"].items():
            if self.is_design_class(cls) or not self.changed_class(cls):
                continue
            stereotypes = re.findall(r"<<[^>]*>>", decl["stereotypes"])
            if decl["word"] == "abstract" or any(not DESIGN_STEREOTYPE_RE.search(s) for s in stereotypes):
                self.error(f"{self.puml_path.name} 第 {decl['line']} 行", "PlantUML 格式", loose_class_problem(decl["text"]))
        for cls, text, line, block in self.model["class_notes"]:
            if block and not design_tagged(text) and not self.is_design_class(cls) and (self.base is None or text not in
                                                                                         [t for c, t, *_ in self.base["class_notes"] if c == cls]):
                self.error(f"{self.puml_path.name} 第 {line} 行", "PlantUML 格式",
                           f"{cls} 的多行類別附註沒有 R#、C# 出處，不是設計附註。OOA 的類別附註寫成一行「note <top|bottom|left|right> of {cls} : 內容」，"
                           "操作的行為寫進「note left of 類別::操作名」（模型彙整判準 Rule 3、class-diagram.puml 樣板）。")

    def check_traceability(self, puml: dict) -> None:
        where = self.puml_path.name
        for cls, kind in puml["kinds"].items():
            if not self.ooa_class(cls):
                continue
            self.scope["classes"] += 1
            if kind == "enumeration":
                if self.changed_class(cls) and f"`{cls}`" not in self.record_text:
                    self.error(where, "只放已抽出的元素", f"列舉 {cls} 在逐句紀錄中找不到；回到開出它的那一句補上，或從主圖刪除（模型彙整判準 Rule 1）。")
                if self.changed_class(cls) and not PASCAL_RE.match(cls):
                    self.error(where, "命名", f"列舉 {cls} 要寫成 PascalCase（ooa-sentence 屬性判準 Rule 5）。")
                for _, value in puml["members"][cls]:
                    if self.changed_member(cls, value) and not ENUM_VALUE_RE.match(value):
                        self.error(where, "命名", f"{cls} 的值「{value}」要寫成大寫底線，例如 VALUE_NAME（ooa-sentence 屬性判準 Rule 5）。")
                continue
            if self.changed_class(cls) and cls not in self.first_class:
                self.error(where, "只放已抽出的元素", f"類別 {cls} 不在任何一句點表的「類別 `{cls}`」中；回到該句補上，或從主圖刪除（模型彙整判準 Rule 1）。"
                           "Ⓑ、Ⓒ 後半加的設計類別要帶 «C# 角色» 構造型、interface，或在附註、線標出 R#、C# 出處。")
            if self.changed_class(cls) and not PASCAL_RE.match(cls):
                self.error(where, "命名", f"類別 {cls} 要寫成 PascalCase 的英文單數名詞（ooa-sentence 類別判準 Rule 4）。")
            for _, text in puml["members"][cls]:
                if not self.ooa_member(cls, text):
                    continue
                self.scope["members"] += 1
                op = OPERATION_NAME_RE.match(text)
                name = member_name(text)
                key = f"{cls}.{name}"
                if key not in self.first_member and f"`{key}" not in self.record_text:
                    self.error(where, "只放已抽出的元素", f"{key} 在逐句紀錄中找不到；回到該句補上，或從主圖刪除（模型彙整判準 Rule 1）。")
                if not CAMEL_RE.match(name):
                    self.error(where, "命名", f"{key} 要寫成 camelCase（ooa-sentence 屬性判準 Rule 3、結構行為侷限判準 Rule 4）。")
                elif op and FORBIDDEN_OPERATION_RE.search(name):
                    self.error(where, "命名", f"操作 {key} 使用了實作或設計用語（handle、on…、manager、validate、strategy），改用原文的動詞（ooa-sentence 結構行為侷限判準 Rule 4）。")
        for rel in puml["relations"]:
            if not self.ooa_relation(rel):
                continue
            self.scope["relations"] += 1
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
        """待確認清單與逐句紀錄的 Q# 一致。完整紀錄查文末的清單；片段檔查片段檔末尾本批自己的清單
        （片段檔沒有新格式的待確認列時可以不寫清單）。新格式待確認列的問題、預設與另一個答案會改取自清單。"""
        listing = region(self.lines, "## 待確認清單", ("## ",))
        if listing is None:
            if self.partial and not any(item.get("format") == "new" for item in self.pending):
                return
            where = "片段檔末尾" if self.partial else "紀錄文末"
            self.error("待確認清單", "待確認清單", f"找不到「## 待確認清單」。依樣板在{where}補上，待確認列的 Q# 都要列在清單（沒有問題時只留表頭）。")
            return
        header = next((split_row(l) for l in listing if l.startswith("|")), None)
        if header != QUESTION_LIST_HEADER:
            self.error("待確認清單", "待確認清單", f"表頭要是「| {' | '.join(QUESTION_LIST_HEADER)} |」，收到「{' | '.join(header or [])}」（ooa-analysis.md 的待確認清單）。")
        rows = [cells for cells in table_rows(listing) if cells and re.fullmatch(r"Q\d+", cells[0])]
        listed = {int(cells[0][1:]) for cells in rows}
        resolved = {int(q) for line in listing if line.startswith("已解決") for q in QUESTION_RE.findall(line)}
        for q in sorted(listed - self.record_questions):
            self.error("待確認清單", "待確認清單", f"Q{q} 在逐句紀錄中沒有出現；從清單刪除，或回到出處句的紀錄補上（ooa-analysis.md 的待確認清單）。")
        for q in sorted(self.record_questions - listed - resolved):
            self.error("待確認清單", "待確認清單", f"紀錄中標出 Q{q}，待確認清單與已解決都沒有它；把它列入待確認清單（ooa-analysis.md 的待確認清單）。")
        pending: dict[str, list[dict]] = {}
        for item in self.pending:
            pending.setdefault(item["question"], []).append(item)
        for cells in rows:
            q = cells[0]
            if len(cells) != len(QUESTION_LIST_HEADER):
                self.error("待確認清單", "待確認清單", f"{q} 有 {len(cells)} 欄，要有 {len(QUESTION_LIST_HEADER)} 欄（{'、'.join(QUESTION_LIST_HEADER)}）（ooa-analysis.md 的待確認清單）。")
                continue
            _, sources, status, *fields = cells
            if status not in QUESTION_STATUSES:
                self.error("待確認清單", "待確認清單", f"{q} 的狀態是「{status}」；只能寫 {'、'.join(QUESTION_STATUSES)}，已解決的問題移到表下的「已解決：」（重跑判準 Rule 3）。")
            empty = [QUESTION_LIST_HEADER[3 + i] for i, text in enumerate(fields) if not text or text in ("—", "-")]
            if empty:
                self.error("待確認清單", "待確認清單", f"{q} 的 {'、'.join(empty)} 是空的；寫出問題、預設與另一個答案會改什麼（舊格式的紀錄照出處句待確認列的問、預設、另一個答案會改），回到哪一步寫 OOA（ooa-analysis.md 的待確認清單）。")
            if fields[-1] and fields[-1] not in ("—", "-") and fields[-1] not in RETURN_STEPS:
                self.error("待確認清單", "待確認清單", f"{q} 的回到哪一步是「{fields[-1]}」；只能寫 {'、'.join(RETURN_STEPS)} 之一，OOA 的問題寫 OOA，要重跑的句子寫在出處欄（ooa-analysis.md 的待確認清單）。")
            items = pending.get(q)
            if not items:
                self.error("待確認清單", "待確認清單", f"{q} 在逐句紀錄沒有待確認列。回到出處句的點表補上「| 待確認 | <涉及的點，例如 P1；涉及整句寫 —> | {q}（{status}），見待確認清單 |」"
                           "（舊格式的紀錄寫「| 待確認 | … | 問：…；預設：…；另一個答案會改：… | Q#（狀態） |」）（ooa-sentence 詞彙辨識判準 Rule 4）。")
                continue
            for item in items:
                if item.get("format") == "new":
                    item["text"], item["default"], item["changes"] = fields[0], fields[1], fields[2]
            listed_sources = set(parse_ids(sources))
            for item in items:
                if not listed_sources & set(item["sentences"]):
                    self.error("待確認清單", "待確認清單", f"{q} 的待確認列在 {item['source']}，出處欄卻寫「{sources}」；把 {item['source']} 列入出處（ooa-analysis.md 的待確認清單）。")
                if item["status"] != status:
                    self.error("待確認清單", "待確認清單", f"{q} 在 {item['source']} 的待確認列是「{item['status']}」，清單寫「{status}」；改成一致（ooa-analysis.md 的待確認清單）。")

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

    def check_table_pitfalls(self) -> None:
        for no, line in enumerate(self.lines, 1):
            if "<sup>" in line:
                self.error(f"第 {no} 行", "寫法", "出現 <sup>，編輯器會移除它；改成一般文字（ooa-sentence 紀錄撰寫判準 Rule 3）。")
            if line.startswith("|") and ("<|--" in line or "--|>" in line):
                self.error(f"第 {no} 行", "寫法", "表格儲存格內出現「<|--」，「|」會切壞表格；改寫成「A IS-A B」（ooa-sentence 紀錄撰寫判準 Rule 3）。")

    def check_diagrams(self) -> None:
        """每句的 ④ 要與 draw_ooa.py 依點表、線表重畫的結果相同（手動改過或表格改了沒重畫時會不同）。"""
        from draw_ooa import expected_sections, section_bounds  # draw_ooa 匯入本模組，延後匯入避免循環
        expected = expected_sections(self.lines)
        stale = []
        for b in section_bounds(self.lines):
            if b["no_new"] or not b["draw"]:
                continue
            start, end = b["draw"]
            actual = [l for l in self.lines[start:end]]
            while actual and actual[-1] == "":
                actual.pop()
            want = list(expected[b["sid"]])
            while want and want[-1] == "":
                want.pop()
            if actual != want:
                stale.append(b["sid"])
        if stale:
            self.error("、".join(stale), "增量圖", f"{len(stale)} 句的「④ 本句增量圖」與點表、線表不一致（手動改過圖，或改了表格沒重畫）。"
                       f"不要手改增量圖：執行 draw_ooa.py 重畫，例如 uv run \"{(SCRIPT_DIR / 'draw_ooa.py').as_posix()}\" \"{self.md_path.as_posix()}\" --sentences \"{stale[0]}\"。")

    def check_attribute_types(self, location: str, body: list[str]) -> None:
        primitives = set(PRIMITIVE_TYPES)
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

    def check_types(self) -> None:
        for start, body in mermaid_blocks(self.lines):
            self.check_attribute_types(f"{self.md_path.name} 第 {start} 行的圖", body)

    def check_puml_types(self, model: dict) -> None:
        primitives = set(PRIMITIVE_TYPES)
        for cls, members in model["members"].items():
            if model["kinds"][cls] == "enumeration":
                continue
            for no, text in members:
                if "(" in text and self.ooa_member(cls, text) and (m := OPERATION_PARTS_RE.match(text)):
                    for problem in signature_problems(m.group(1), m.group(2), "puml", set(model["kinds"])):
                        self.error(f"{self.puml_path.name} 第 {no} 行", "操作簽章", f"{cls} 的「{text}」：{problem}；寫成「+操作(參數: 型別): 回傳型別」（class-diagram.puml 樣板、{SIGNATURE_RULE}）。")
                if "(" in text or ":" not in text or not self.ooa_member(cls, text):
                    continue
                attr, type_text = text.split(":", 1)
                type_name = type_text.split("=")[0].strip().replace("[*]", "").strip()
                location = f"{self.puml_path.name} 第 {no} 行"
                if CJK_RE.search(type_name):
                    self.error(location, "屬性型別", f"{cls}.{attr.strip()} 的型別「{type_name}」含中文；改成基本型別（{'、'.join(sorted(primitives))}）、已開的類別或以 enum 宣告的列舉（ooa-sentence 屬性判準 Rule 5）。")
                elif type_name not in primitives and type_name not in model["kinds"]:
                    self.error(location, "屬性型別", f"{cls}.{attr.strip()} 的型別 {type_name} 沒有在圖中宣告。加上「enum {type_name} {{ … }}」列出值，或改成基本型別（ooa-sentence 屬性判準 Rule 5）。")

    def check_behavior_notes(self, puml: dict, top: int) -> None:
        seen: dict[tuple[str, str], int] = {}
        for no, cls, op, body in puml["member_notes"]:
            location = f"{self.puml_path.name} 第 {no} 行"
            if self.is_design_class(cls) or design_tagged(" ".join(body)) or not self.changed_note(cls, op, body):
                seen.setdefault((cls, op), no)  # Ⓑ、Ⓒ 後半寫或改過的附註、和 --base 相同的附註：不檢查，只記下這個操作有附註
                continue
            self.scope["notes"] += 1
            if not re.fullmatch(r"[A-Za-z_]\w*", op):
                self.error(location, "行為附註", f"「{cls}::{op}」的操作名不能帶括號或參數，改寫成「{cls}::{op.split('(')[0]}」（class-diagram.puml 樣板）。")
                continue
            if puml["kinds"].get(cls) in (None, "enumeration"):
                self.error(location, "行為附註", f"行為附註掛在 {cls}::{op}，但 {cls} 不是圖中宣告的類別。改掛到宣告 {op}() 的類別上（class-diagram.puml 樣板）。")
                continue
            if op not in operation_names(puml["members"][cls]):
                self.error(location, "行為附註", f"{cls} 沒有宣告 {op}()，PlantUML 無法把附註對準這個操作。改掛到宣告它的類別，或先在 {cls} 宣告這個操作（class-diagram.puml 樣板）。")
                continue
            if (cls, op) in seen:
                self.error(location, "行為附註", f"{cls}::{op} 已在第 {seen[(cls, op)]} 行有行為附註。把兩則合併（class-diagram.puml 樣板）。")
                continue
            seen[(cls, op)] = no
            if not body:
                self.error(location, "行為附註", f"{cls}::{op} 的行為附註是空的。寫出各句點表對這個操作記下的行為與侷限（模型彙整判準 Rule 1、class-diagram.puml 樣板）。")
                continue
            if len(body) > MAX_NOTE_LINES:
                self.error(location, "行為附註", f"{cls}::{op} 的行為附註有 {len(body)} 行，超過 {MAX_NOTE_LINES} 行。每行寫一句語意，刪掉逐步的細節（模型彙整判準 Rule 4、class-diagram.puml 樣板）。")
            if not SENTENCE_REF_RE.search(body[-1]):
                self.error(location, "行為附註", f"{cls}::{op} 的行為附註最後一行沒有出處句。在最後一行以括號列出出處，例如「（S21）」（class-diagram.puml 樣板）。")
            for line in body:
                if PSEUDOCODE_RE.search(line):
                    self.error(location, "行為附註", f"{cls}::{op} 的「{line}」像虛擬碼（大括號、return 或 else if）。改寫成一句語意，分支只用「IF … → …」（模型彙整判準 Rule 4）。")
                for m in SENTENCE_REF_RE.finditer(line):
                    if int(m.group(1)) > top:
                        self.error(location, "行為附註", f"{cls}::{op} 引用了 S{m.group(1)}，但需求只有 S{top}。改成實際抽出這個行為的句號（模型彙整判準 Rule 1）。")
        self.check_behavior_limits(puml)
        for cls, members in puml["members"].items():
            if puml["kinds"][cls] == "enumeration":
                continue
            for _, text in members:
                op = OPERATION_NAME_RE.match(text)
                if op and (cls, op.group(1)) not in seen and self.ooa_member(cls, text):
                    self.error(self.puml_path.name, "行為附註", f"{cls}::{op.group(1)} 沒有行為附註。加上「note right of {cls}::{op.group(1)}」到「end note」，寫出它的行為與出處句（class-diagram.puml 樣板）。")

    def check_behavior_limits(self, puml: dict) -> None:
        """點表寫了「`類別.操作` 的限制：」的侷限，該操作要宣告在類別上，行為附註要引用同一句。
        給 --base 時只查最近一次重跑新增的列。"""
        latest = max((n for _, n in self.rerun_marks), default=None)
        notes = {(cls, op): body for _, cls, op, body in puml["member_notes"]}
        for loc, cited, cls, op, rerun in self.behavior_limits:
            if self.base is not None and (rerun is None or rerun != latest):
                continue
            if op not in operation_names(puml["members"].get(cls, [])):
                self.error(loc, "侷限承接", f"這條侷限限制 {cls}.{op}()，但主圖 {self.puml_path.name} 的 {cls} 沒有宣告 {op}()。"
                           f"在 {cls} 宣告這個操作，或把點表結果改成它實際限制的操作（模型彙整判準 Rule 1、ooa-sentence 結構行為侷限判準 Rule 1）。")
                continue
            body = notes.get((cls, op), [])
            refs = {int(m.group(1)) for line in body for m in SENTENCE_REF_RE.finditer(line)}
            if not refs & set(cited):
                sentences = "、".join(f"S{n}" for n in cited)
                self.error(loc, "侷限承接", f"這條侷限限制 {cls}.{op}()，但它的行為附註沒有引用 {sentences}。把這條限制寫進 "
                           f"note … of {cls}::{op}，並在最後一行的出處列出 {sentences}；不要只寫在類別附註（模型彙整判準 Rule 1、class-diagram.puml 樣板）。")

    def check_puml(self, top: int) -> dict | None:
        if self.puml_lines is None:
            self.error(self.puml_path.name, "主圖", f"找不到主圖 {self.puml_path}。第一次萃取時以 compose_ooa.py 在需求檔旁組出 ood-<主題>.puml，再依 class-diagram.puml 樣板寫入行為附註。")
            return None
        content = [l.strip() for l in self.puml_lines if l.strip()]
        if not content or not content[0].startswith("@startuml") or content[-1] != "@enduml":
            self.error(self.puml_path.name, "PlantUML 格式", "檔案要以 @startuml 開頭、@enduml 結尾。")
        model, problems = parse_puml(self.puml_lines)
        self.model = model
        for no, text, message in problems:
            if self.base is None or text not in self.base["lines"]:
                self.error(f"{self.puml_path.name} 第 {no} 行", "PlantUML 格式", message)
        self.check_declarations()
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
                if "(" in text or ":" not in text or not self.ooa_member(cls, text):
                    continue
                attr, type_text = text.split(":", 1)
                raw_type = type_text.split("=")[0].strip()
                enum = raw_type.replace("[*]", "").strip()
                if model["kinds"].get(enum) == "enumeration":
                    expected[(cls, attr.strip().lstrip("+-#~ "), enum)] = "*" if "[*]" in raw_type else "1"
        enums = {c for c, k in model["kinds"].items() if k == "enumeration"}
        links = [r for r in model["relations"] if r[2] == "-->" and r[4] in enums]
        for r in model["relations"]:
            if (r[0] in enums or r[4] in enums) and r not in links and self.ooa_relation(r):
                self.error(self.puml_path.name, "列舉關聯", f"「{relation_text(r)}」連到列舉。刪除這條線；列舉只能以「類別 \"m\" --> \"n\" 列舉 : 屬性名 [S#-P#]」的單向關聯連接（模型彙整判準 Rule 5）。")
        used = set()
        for (cls, attr, enum), mult in expected.items():
            fix = f'改成「{cls} "m" --> "{mult}" {enum} : {attr} [S#-P#]」，m 依模型彙整判準 Rule 5 判斷，S#-P# 是開出這個屬性的點'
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
            if r not in used and self.ooa_relation(r):
                self.error(self.puml_path.name, "列舉關聯", f"「{relation_text(r)}」沒有對應到型別為列舉的屬性。刪除這條線，或把標籤改成「屬性名 [S#-P#]」（模型彙整判準 Rule 5）。")

    def record_end(self) -> int:
        return next((i for i, l in enumerate(self.lines) if l.startswith(RECORD_END_MARKERS)), len(self.lines))

    def run(self) -> int:
        blocks = self.sentence_blocks()
        self.record_text = "\n".join(self.lines[:self.record_end()])
        count = self.check_partial_scope(blocks) if self.partial else self.check_continuity(blocks)
        for heading, numbers, body in blocks:
            self.check_block(heading, numbers, body)
        self.check_table_pitfalls()
        if self.partial:
            self.check_questions()
            return count
        self.check_diagrams()
        self.check_types()
        puml = self.check_puml(count)
        if puml is not None:
            self.check_traceability(puml)
        self.check_index()
        self.check_questions()
        self.check_reruns()
        return count

    def summary(self) -> dict:
        """給呼叫者回報用：待確認列（依 Q# 合併出處句）與推論前提。"""
        questions: dict[str, dict] = {}
        for item in self.pending:
            entry = questions.setdefault(item["question"], {k: item[k] for k in ("question", "status", "text", "default", "changes")} | {"sources": []})
            entry["sources"].append(item["source"])
        premises = []
        sid = None
        for line in self.lines[:self.record_end()]:
            if m := re.match(r"^### (S\d+[^（]*)", line):
                sid = m.group(1).strip()
            for m in PREMISE_RE.finditer(line):
                premises.append({"source": sid, "premise": m.group(1).strip()})
        return {"questions": list(questions.values()), "premises": premises}


def run_renderer(cmd: list[str], src: Path) -> dict:
    print(f"渲染 {src.name}", file=sys.stderr)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    return {"file": str(src), "ok": proc.returncode == 0, "detail": (proc.stderr or proc.stdout).strip()[:1500] if proc.returncode else ""}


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
    parser = argparse.ArgumentParser(description="檢查 OOA 分析紀錄（ooa-<主題>.md）與主圖（ood-<主題>.puml）上 OOA 寫的元素，或以 --partial 檢查逐句萃取寫的片段檔。"
                                     "主圖上 Ⓑ、Ⓒ 後半寫的設計元素（R#、C# 出處、«C# 角色»、interface、顏色、隱藏線）接受、不檢查。")
    parser.add_argument("md_path", help="OOA 分析紀錄的路徑，例如 docs/ooa-<主題>.md；給 --partial 時是片段檔，例如 docs/ooa-<主題>.part-2.md")
    parser.add_argument("--partial", metavar="RANGE", help="只檢查片段：RANGE 是本批要萃取的句號，例如 S12-S20 或 S12-S20,S25。"
                        "跳過從 S1 起連續、④ 本句增量圖、主圖、追溯索引與重跑標頭的檢查，不做渲染；待確認清單查片段檔末尾本批自己的「## 待確認清單」")
    parser.add_argument("--known", help="給 --partial 時可加：命名對照 ooa-<主題>.names.md 的路徑，檢查開出的類別名與命名對照一致、前一批的詞彙不重開類別")
    parser.add_argument("--puml", help="主圖的路徑；預設為 md_path 同一個資料夾的 ood-<主題>.puml（md_path 是 ooa-<主題>.md）")
    parser.add_argument("--base", help="比對用的主圖快照，例如 docs/ood-rpg-history/主圖/v3-C後-第1輪.puml；給了時主圖只檢查和這一版相比這次改動的元素"
                        "（新增或改過的類別、成員、線與行為附註），點表的侷限只查最近一次重跑的列。重跑或回寫時給開始時的最新一版快照；第一次萃取不給")
    parser.add_argument("--plantuml", help="plantuml 執行檔或 plantuml.jar 的路徑；未給時依序找環境變數 PLANTUML_JAR、PATH 上的 plantuml、"
                        "~/.vscode 或 ~/.cursor 擴充套件 jebbs.plantuml-* 附的 plantuml.jar（取版本最新），都找不到時 PlantUML 渲染標未驗證")
    parser.add_argument("--no-render", action="store_true", help="不做主圖的 PlantUML 渲染檢查；標未驗證")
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
    partial = parse_ids(args.partial) if args.partial else None
    if args.partial and not partial:
        print(f"錯誤：--partial 收到「{args.partial}」，讀不出句號。寫成本批的句號範圍，例如 --partial S12-S20 或 S12-S20,S25。", file=sys.stderr)
        return 2
    if args.known and not args.partial:
        print("錯誤：--known 只能和 --partial 一起用。檢查完整紀錄時不需要命名對照。", file=sys.stderr)
        return 2
    known = None
    if args.known:
        known_path = Path(args.known)
        if not known_path.is_file():
            print(f"錯誤：找不到命名對照 {known_path}。傳入 ooa 前處理寫的 ooa-<主題>.names.md，或拿掉 --known。", file=sys.stderr)
            return 2
        try:
            known = load_known(known_path)
        except ValueError as exc:
            print(f"錯誤：{exc}", file=sys.stderr)
            return 2
    if args.base and args.partial:
        print("錯誤：--base 不能和 --partial 一起用。片段檔不檢查主圖；檢查合併後的 ooa-<主題>.md 時再給 --base。", file=sys.stderr)
        return 2
    base_path = Path(args.base) if args.base else None
    if base_path and not base_path.is_file():
        print(f"錯誤：找不到快照 {base_path}。--base 給 ood-<主題>-history/主圖/ 底下開始時的最新一版，例如 docs/ood-rpg-history/主圖/v3-C後-第1輪.puml。", file=sys.stderr)
        return 2
    if args.puml:
        puml_path = Path(args.puml)
    elif m := RECORD_NAME_RE.match(md_path.name):
        puml_path = md_path.with_name(f"ood-{m.group(1)}.puml")
    elif partial:
        puml_path = md_path.with_suffix(".puml")  # 片段檔不檢查主圖
    else:
        print(f"錯誤：{md_path.name} 不是 ooa-<主題>.md，推不出主圖檔名。改傳 ooa-<主題>.md，或以 --puml 指定主圖 ood-<主題>.puml。", file=sys.stderr)
        return 2
    checker = Checker(md_path, puml_path, load_graph(), partial, known, base_path)
    count = checker.run()
    if partial:
        ok = not checker.errors
        print(json.dumps({"ok": ok, "file": str(md_path), "mode": "partial", "range": checker.partial_label(), "error_count": len(checker.errors),
                          "errors": checker.errors, "cross_batch_refs": checker.cross_refs} | checker.summary(), ensure_ascii=False, indent=2))
        return 0 if ok else 1
    if checker.errors:
        rendered = {"plantuml": {"status": "skipped", "reason": "渲染未跑：紀錄或主圖還有錯誤，先修正，重新檢查時才渲染。"}}
    elif args.no_render:
        rendered = {"plantuml": {"status": "unverified", "reason": "未驗證：指定了 --no-render，渲染檢查沒有執行。"}}
    else:
        rendered = {"plantuml": render_plantuml(puml_path, args.plantuml)}
    render_failed = any(r["status"] == "checked" and not all(x["ok"] for x in r["results"]) for r in rendered.values())
    unverified = [name for name, r in rendered.items() if r["status"] == "unverified"]
    ok = not checker.errors and not render_failed and (not unverified or args.allow_unverified)
    if unverified:
        note = "（--allow-unverified：不阻擋 ok）" if args.allow_unverified else "（不算通過；依 rules/未驗證判準.md Rule 1 處理，不得自行加 --allow-unverified）"
        print(f"未驗證：{'、'.join(unverified)} 渲染檢查沒有執行{note}", file=sys.stderr)
    checked = {"main": str(puml_path), "base": str(base_path) if base_path else None} | checker.scope
    result = {"ok": ok, "file": str(md_path), "sentence_count": count, "checked": checked, "error_count": len(checker.errors), "errors": checker.errors,
              "unverified": unverified, "allow_unverified": args.allow_unverified, "render": rendered} | checker.summary()
    if ok:
        result["next_command"] = (f'uv run "{(SCRIPT_DIR / "save_snapshot.py").as_posix()}" "{puml_path.as_posix()}" --step "OOA" --round "<輪>"'
                                  "（主圖有改動時；<輪> 第一次萃取與增量填 1，第 n 次重跑填 n+1）")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
