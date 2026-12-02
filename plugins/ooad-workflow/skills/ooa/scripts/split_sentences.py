# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""ooa 的切句：把需求檔切成句子，寫成需求檔旁的句子清單 ooa-<主題>.sentences.md（前處理判準 Rule 1–Rule 6、切句判準）：
去掉零寬空白；把被拆成一行一個記號的式子還原成一行（後一行重複整個式子，或記號重複兩次時才還原，其餘列為異常）；
抓章節標題（短、沒有句號、前一行已結束的行，以及整行只有粗體標籤加冒號的小標，例如「**驗收情境**：」）；
清單的一個項目連同它底下縮排的續行與子項合成一句（項目中有幾個句號都算一句）；行尾不是句末標點的段落行接到下一行再切句
（拆行的式子片段、章節標題、清單項目、表格與以冒號結尾的行不接）；詞彙表條目「中文 (English)：…」整行算一句，
其他行在 。！？ 處切句，每句記下原檔行號。
stdout 輸出 JSON 異常清單給呼叫者判斷：以冒號結尾的行（可能是清單的開頭）、沒有句號的行、疑似不是需求的段落、沒還原的拆行、
抓到的章節標題，以及提到設計原則或輸入輸出的行；另列「建議略過」的段落（只是建議，不自動略過，附可直接用的 --skip 參數），
並把原文中還沒有答案的提問（以「？」結尾的句子、[NEEDS CLARIFICATION: …]、待確認／尚未確認／待定／TBD 標記）自動記成
前處理的待確認（預設與另一個答案會改寫成〔待填〕，呼叫者以同一行的 --ask 改寫，或以 --no-ask 排除誤判）。
原文已有答案的釐清問答（「問：… → 答：…」）列在 clarifications；落在略過段落裡的問答自動記成該段落的提示，
呼叫者以同一行的 --hint 改寫摘要，或以 --no-hint 排除。
章節標題是「設計需求」的段落，底下的句子自動標成設計需求句（列在 auto_design，誤標的行以 --no-design 排除）；
domain-design 需求檔的「**模式**：…」行與「使用者確認沒有設計需求（…）」紀錄不是需求，自動略過（列在 auto_skips）。
呼叫者判斷後以 --skip、--hint、--no-hint、--group、--merge、--design、--no-design、--ask、--no-ask、--heading、--not-heading 加 --overwrite 再執行一次，
由腳本寫回句子清單；所有判斷都以原檔行號指定。完整清單寫在需求檔旁的 ooa-<主題>.split.json（另含每句的原文、章節、
設計需求標記與前處理待確認所在的句號，供 brief_ooa.py 寫委派交代），stdout 只印摘要。
命名對照 ooa-<主題>.names.md 還不存在時，依詞彙表條目「中文 (English)：…」與條目中的「中文 (English)」寫出候選草稿
（英文名取英文的 PascalCase，第一次出現取最早提到該詞的句號），呼叫者再補同義詞與主要行為的操作名、刪掉不會開成類別或列舉的詞；
已存在時不覆寫。"""

import argparse
import json
import re
import sys
from pathlib import Path

PENDING_PATH_RE = re.compile(r"^問：(.+?)；預設：(.+?)；另一個答案會改：(.+)$")
CHINESE_DIGITS = "零一二三四五六七八九"

ZERO_WIDTH_RE = re.compile("[​‌‍⁠﻿]")
SENTENCE_END_RE = re.compile(r"[。！？][」』）)\]］】\"'”’]*")
OPEN_BRACKETS, CLOSE_BRACKETS = "[［【", "]］】"  # 方括號內的問句（例如 [NEEDS CLARIFICATION: …？]）不在括號中間切句
END_PUNCT = "。！？"
JOIN_NO_SPACE_AFTER = "：:，,。、；;「『（(【〔"
JOIN_NO_SPACE_BEFORE = "，,。、；;：:」』）)】〕！？"
GLOSSARY_RE = re.compile(r"^\s*([^\s：:（(，。]{1,16})\s*(?:[（(]\s*([A-Za-z][A-Za-z0-9 .,'\-]*?)\s*[)）]|([A-Za-z][A-Za-z0-9 .'\-]*?))\s*[：:]")
NON_REQUIREMENT_RE = re.compile(r"！|各位|相信|你們|我們|你|我")
# 使用者故事（「身為會員，我想…」「As a user, I want…」）用了「我」仍是需求，不算對讀者說話
USER_STORY_RE = re.compile(r"(?:身為|作為)[^，,。]{1,20}[，,]\s*我|\bAs an? [^,]{1,40}, I\b", re.I)
# 和 UML 或物件導向術語同名的英文名稱：詞彙表給多個英文名稱時避開它們（ooa-sentence 類別判準 Rule 4）
UML_TERMS = {"role", "class", "object", "interface", "association", "attribute", "operation", "instance",
             "relationship", "aggregation", "composition", "dependency", "generalization", "enum", "enumeration"}
# 設計需求句的兩種訊號，和題目領域無關（前處理判準 Rule 5）：
# (1) 點名設計原則或品質屬性；(2) 改動的用語和程式結構的用語出現在同一行（「新增付款方式時不修改結帳模組」）。
# 「系統」「介面」不算程式結構，否則「系統新增一筆訂單」這類功能句都會被列出。寧可多列，由呼叫者依判準排除。
DESIGN_PRINCIPLE_RE = re.compile(r"設計需求|設計原則|設計模式|原則(?!上)|SOLID|\b(?:OCP|SRP|LSP|ISP|DIP|DRY|KISS|YAGNI)\b|Open-Closed|Single Responsibility|"
                                 r"耦合|內聚|相依性|擴充性|可擴充|易擴充|可維護|維護性|可測試|測試性|可讀性|重用|複用|可抽換|可替換|關注點分離|(?:容易|易於|方便|好)(?:測試|維護|擴充|修改|閱讀|抽換)", re.I)
DESIGN_CHANGE_RE = re.compile(r"擴充|擴展|新增|增加|加入|刪除|移除|抽換|替換|更換|修改|改動|變動|變化|調整|改變")
DESIGN_CODE_RE = re.compile(r"程式|模組|類別|元件|架構|實作|原始碼|函式|套件|框架|設計|code|module|class", re.I)
IO_HINT_RE = re.compile(r"輸入|輸出|測資|格式|指令|畫面")
# 原文說兩個詞是同一件事；只收這幾個說法，單字「即」會誤抓「即使」「立即」「即時」
SAME_MEANING_RE = re.compile(r"意即|亦即|也就是說?|即為|即是|換言之|換句話說")
FRAGMENT_MAX = 3
MD_HEADING_RE = re.compile(r"^#{1,6}\s+")
MD_LIST_RE = re.compile(r"^(?:[-*+]|\d+[.)、]|[A-Za-z][.)])\s+")
MD_BULLET_RE = re.compile(r"^[-*+]\s+")
MD_QUOTE_RE = re.compile(r"^(?:>\s*)+")
MD_STRUCTURE_RE = re.compile(r"^(?:>|#{1,6}\s|[-*+]\s|\d+[.)、]\s|\||\*\*)")
HEADING_MAX = 40
LABEL_ONLY_RE = re.compile(r"^(?:\*\*|__)[^*_]{1,20}(?:\*\*|__)\s*[：:]\s*$")  # 整行只有粗體標籤加冒號的小標
SENTENCE_CLOSED = END_PUNCT + "」』）)]］】\"'”’"
SUBITEM_RE = re.compile(r"清單 (\d+) 項")
HEAD_COUNT = 5  # stdout 摘要每份清單最多列幾筆
# 建議略過：依章節標題判斷的段落（只是建議，由呼叫者依前處理判準 Rule 2 決定）。含「預設」「假設」的章節常有真需求，一律不建議。
SKIP_HEADING_RULES = [
    (re.compile(r"釐清紀錄|澄清紀錄|問答紀錄|Clarification", re.I), "釐清的問答紀錄；答案通常已整併進後面的需求，確認沒有只寫在這裡的答案再略過"),
    (re.compile(r"修訂紀錄|修訂歷史|版本紀錄|變更紀錄|Revision|Change ?log", re.I), "文件的修訂紀錄"),
    (re.compile(r"不保證|未驗證|風險|已知問題|Known issues", re.I), "不保證的範圍與未驗證的風險；多半只會被捨棄"),
    (re.compile(r"範圍限制|不在範圍|範圍外|不做的|非目標|Out of scope|Non-goals", re.I),
     "範圍外的事項；其中「本版本只…」這類限制可能是侷限，看過再決定"),
    (re.compile(r"參考資料|參考文獻|References|附錄|Appendix", re.I), "參考資料或附錄"),
]
KEEP_HEADING_RE = re.compile(r"預設|假設|Assumption", re.I)
EMPTY_CONTENT = {"無", "（無）", "(無)", "無。", "N/A", "n/a", "不適用", "-", "—"}
META_LINE_RE = re.compile(r"^\s*(?:\*\*[^*]{1,16}\*\*|Plan|建立日期|日期|作者|版本|狀態|Status|Created|Author|Date|Version)\s*[：:]", re.I)
BLOCKQUOTE_MIN = 3
NARRATIVE_RATIO = 0.5
NARRATIVE_MIN = 2  # 只有一句的章節不據此建議略過
REQUIREMENT_CHAPTER_RE = re.compile(r"需求|設計|規格|功能|規則|流程|情境|驗收|故事|Requirement|Spec|Stor(?:y|ies)|Use ?case", re.I)
# 自動待確認：原文自己在問、還沒有答案的地方
CLARIFY_RE = re.compile(r"\[NEEDS CLARIFICATION[:：]\s*([^\]]+)\]", re.I)
OPEN_MARK_RE = re.compile(r"待確認|尚未確認|待定|未定案|TBD|TODO")
ANSWERED_RE = re.compile(r"答[：:]|→\s*答")
QUOTED_RE = re.compile(r"「[^」]*」|『[^』]*』|\"[^\"]*\"|“[^”]*”")
QUESTION_PREFIX_RE = re.compile(r"^(?:\[[^\]]*\]\s*)?(?:問[：:]\s*)?")
# 原文已有答案的釐清問答：「問：… → 答：…」，問題前可有「[分類]」
CLARIFIED_RE = re.compile(r"^(?:\[[^\]]*\]\s*)?問[：:]\s*(?P<q>.+?)\s*(?:→|->)\s*答[：:]\s*(?P<a>.+)$")
TODO_FILL = "〔待填〕"
# domain-design 的需求檔（domain/需求.md）固定會有、但不是需求的行：整行符合才自動略過
REQUIREMENT_FILE_NOTES = [
    (re.compile(r"^\*\*模式\*\*\s*[：:]\s*(?:完整 ?OOAD|快速畫圖|這次不需要)$"), "需求檔記下的模式"),
    (re.compile(r"^使用者確認沒有設計需求\s*[（(][^（()）]*(?:[（(][^（()）]*[）)][^（()）]*)*[）)]。?$"), "使用者確認沒有設計需求的紀錄"),
]
DESIGN_HEADING = "設計需求"
DESIGN_CHAPTER = "設計需求句"  # 逐句紀錄的章節名，和 merge_ooa.py 在結尾產生的「設計需求」彙整章節分開


def clean(text: str) -> str:
    return ZERO_WIDTH_RE.sub("", text.replace(" ", " "))


def join_text(a: str, b: str) -> str:
    a, b = a.rstrip(), b.strip()
    if not a or not b:
        return a or b
    if a[-1] in JOIN_NO_SPACE_AFTER or b[0] in JOIN_NO_SPACE_BEFORE:
        return a + b
    return f"{a} {b}"


def join_items(a: str, b: str) -> str:
    """清單合成一句時，前一項沒有標點結尾就補「；」。"""
    a, b = a.rstrip(), b.strip()
    if not a:
        return b
    return a + b if a[-1] in "。！？；;：:，,、」）)" else f"{a}；{b}"


def logical(raw: str, start: int, end: int, fragment: bool = False) -> dict:
    """一般的一行：去掉引用記號「>」、Markdown 的標題記號（記下它是標題）與清單記號（記下它是清單項目、是不是項目符號清單），
    並記下縮排的寬度（續行判斷用）；fragment 是沒還原的拆行式子片段。"""
    unquoted = MD_QUOTE_RE.sub("", clean(raw).rstrip()).expandtabs(4)
    indent = len(unquoted) - len(unquoted.lstrip(" "))
    text = unquoted.strip()
    heading = bool(MD_HEADING_RE.match(text))
    bullet = bool(MD_BULLET_RE.match(text))
    item = bool(MD_LIST_RE.match(text)) and not heading
    text = MD_LIST_RE.sub("", MD_HEADING_RE.sub("", text), count=1)
    return {"text": text, "start": start, "end": end, "restored": False, "exprs": [], "md_heading": heading, "bullet": bullet,
            "item": item, "indent": indent, "table": text.startswith("|"), "fragment": fragment}


def is_fragment(raw: str) -> bool:
    """拆行的式子片段：很短、沒有句末標點，也不是 Markdown 的引用、標題、清單或表格行。"""
    text = clean(raw).strip()
    if not raw.strip() or MD_STRUCTURE_RE.match(text):
        return False
    return not text or (len(text) <= FRAGMENT_MAX and text[-1] not in END_PUNCT)


def restore(raw_lines: list[str]) -> tuple[list[dict], list[dict]]:
    """把拆行的式子還原：回傳邏輯行 {text, start, end, restored} 與沒還原的拆行。"""
    out, unrestored, i, n = [], [], 0, len(raw_lines)
    while i < n:
        raw = raw_lines[i]
        if not is_fragment(raw):
            out.append(logical(raw, i + 1, i + 1))
            i += 1
            continue
        run_start = j = i
        while j < n and is_fragment(raw_lines[j]):
            j += 1
        tokens = [clean(raw_lines[k]).strip() for k in range(i, j)]
        visible = [t for t in tokens if t]
        expr = "".join(visible)
        if not expr:  # 只有零寬空白的行：直接丟掉
            i = j
            continue
        prev = out[-1] if out and out[-1]["text"] and out[-1]["end"] == i else None
        nxt = clean(raw_lines[j]).strip() if j < n else ""
        half = len(visible) // 2
        doubled = len(visible) % 2 == 0 and half and visible[:half] == visible[half:]
        restored_expr = expr.replace(" ", "")
        if nxt and nxt.replace(" ", "").startswith(restored_expr):
            text, end = nxt, j + 1  # 下一行以一般寫法重複整個式子：保留下一行，丟掉拆開的記號
            i = j + 1
        elif doubled:
            text, end = "".join(visible[:half]), j
            restored_expr = text.replace(" ", "")
            if nxt and not is_fragment(raw_lines[j]):
                text, end = join_text(text, nxt), j + 1
                i = j + 1
            else:
                i = j
        else:
            for k in range(i, j):
                out.append(logical(raw_lines[k], k + 1, k + 1, fragment=True))
            unrestored.append({"lines": f"{i + 1}–{j}", "tokens": " ".join(visible)})
            i = j
            continue
        if prev:
            prev.update({"text": join_text(prev["text"], text), "end": end, "restored": True})
            prev["exprs"].append(restored_expr)
        else:
            out.append({"text": text, "start": run_start + 1, "end": end, "restored": True, "exprs": [restored_expr]})
    return out, unrestored


def parse_range(text: str, option: str) -> tuple[int, int, str]:
    m = re.match(r"^\s*(\d+)(?:\s*[-–~]\s*(\d+))?\s*(?:[:：]\s*(.*))?$", text)
    if not m:
        raise ValueError(f"{option} 收到「{text}」；寫成「<起行>-<迄行>」或「<起行>-<迄行>:<說明>」，例如 {option} \"1-15:前言（敘事）\"。")
    a = int(m.group(1))
    b = int(m.group(2) or a)
    return min(a, b), max(a, b), (m.group(3) or "").strip()


def in_ranges(line: int, ranges: list[tuple[int, int, str]]) -> tuple[int, int, str] | None:
    return next((r for r in ranges if r[0] <= line <= r[1]), None)


def detect_headings(lines: list[dict], force: set[int], deny: set[int]) -> set[int]:
    """章節標題的行號（邏輯行的起始行）：短、沒有句號與逗號、不以冒號結尾，前一行已結束（空行、句號、或也是標題），
    而且不是清單項目底下縮排的續行；整行只有粗體標籤加冒號的小標也算。"""
    found, prev, prev_heading, gap = set(), None, False, True
    item_indent = None  # 目前所在清單項目的縮排；離開清單（空行或縮排不深於項目的行）時為 None
    for line in lines:
        text = line["text"]
        if not text:
            gap, item_indent = True, None
            continue
        start = line["start"]
        continuation = item_indent is not None and line.get("indent", 0) > item_indent
        if line.get("item"):
            item_indent = line.get("indent", 0)
        elif not continuation:
            item_indent = None
        candidate = (len(text) <= HEADING_MAX and not re.search(r"[。！？，；]", text) and text[-1] not in "：:" and not continuation
                     and not line["restored"] and not line.get("bullet") and (gap or prev is None or prev[-1] in END_PUNCT or prev_heading))
        label = bool(LABEL_ONLY_RE.match(text))
        is_heading = start in force or line.get("md_heading") or ((candidate or label) and start not in deny)
        if is_heading:
            found.add(start)
        prev, prev_heading, gap = text, is_heading, False
    return found


def join_continuations(lines: list[dict], headings: set[int], skips: list[tuple[int, int, str]]) -> list[dict]:
    """把續行併回前一行（前處理判準 Rule 1）：清單項目底下縮排較深的行（續行與子項）併進該項目，整個項目算一句；
    行尾不是句末標點的段落行接上緊接的下一行。章節標題、略過的行、拆行的式子片段、表格與以冒號結尾的行不接，也不被接；
    還原過式子的行不做段落接行，下一行是詞彙表條目時也不接。"""
    def joinable(line: dict) -> bool:
        return bool(line["text"]) and line["start"] not in headings and not in_ranges(line["start"], skips) \
            and not line.get("fragment") and not line.get("table")

    out: list[dict] = []
    for line in lines:
        prev = out[-1] if out else None
        if prev is not None and joinable(line) and joinable(prev) and line["start"] == prev["end"] + 1:
            if prev.get("item") and line.get("indent", 0) > prev.get("item_indent", 0):
                joiner = join_items if line.get("item") else join_text
                prev.update({"text": joiner(prev["text"], line["text"]), "end": line["end"],
                             "restored": prev["restored"] or line["restored"], "exprs": prev["exprs"] + line["exprs"]})
                continue
            if not prev.get("item") and not line.get("item") and prev["text"][-1] not in SENTENCE_CLOSED + "：:" \
                    and line.get("indent", 0) <= prev.get("indent", 0) and not prev["restored"] and not line["restored"] \
                    and not GLOSSARY_RE.match(line["text"]):
                prev.update({"text": join_text(prev["text"], line["text"]), "end": line["end"],
                             "restored": prev["restored"] or line["restored"], "exprs": prev["exprs"] + line["exprs"]})
                continue
        entry = dict(line)
        if entry.get("item"):
            entry["item_indent"] = entry.get("indent", 0)
        out.append(entry)
    return out


def bracket_depth(text: str) -> int:
    depth = 0
    for ch in text:
        if ch in OPEN_BRACKETS:
            depth += 1
        elif ch in CLOSE_BRACKETS and depth:
            depth -= 1
    return depth


def split_line(line: dict) -> list[dict]:
    text = line["text"]
    base = {"start": line["start"], "end": line["end"], "lines": 1}
    if line.get("item"):  # 清單的一個項目（含續行與子項）算一句
        return [{**base, "text": text, "glossary": bool(GLOSSARY_RE.match(text)), "restored": bool(line.get("exprs"))}]

    def restored(piece: str) -> bool:
        flat = piece.replace(" ", "")
        return any(re.search(rf"(?<![A-Za-z0-9]){re.escape(e)}(?![A-Za-z0-9])", flat) for e in line.get("exprs", []))

    if GLOSSARY_RE.match(text):
        return [{**base, "text": text, "glossary": True, "restored": restored(text)}]
    parts, last = [], 0
    for m in SENTENCE_END_RE.finditer(text):
        if bracket_depth(text[:m.end()]):  # 句末標點落在還沒關上的方括號內，留到括號關上後再切
            continue
        piece = text[last:m.end()].strip()
        if piece:
            parts.append(piece)
        last = m.end()
    rest = text[last:].strip()
    if rest:
        parts.append(rest)
    return [{**base, "text": p, "glossary": False, "restored": restored(p)} for p in parts]


def line_label(start: int, end: int) -> str:
    return f"第 {start} 行" if start == end else f"第 {start}–{end} 行"


def build(args, raw_lines: list[str]) -> tuple[dict, dict]:
    lines, unrestored = restore(raw_lines)
    skips = [parse_range(s, "--skip") for s in args.skip]
    groups = [parse_range(s, "--group") for s in args.group]
    merges = [parse_range(s, "--merge") for s in args.merge]
    designs = [parse_range(s, "--design") for s in args.design]
    no_design = {parse_range(s, "--no-design")[0] for s in args.no_design}
    hints = [parse_range(s, "--hint") for s in args.hint]
    asks = [parse_range(s, "--ask") for s in args.ask]
    force = {parse_range(s, "--heading")[0] for s in args.heading}
    deny = {parse_range(s, "--not-heading")[0] for s in args.not_heading}
    no_ask = {parse_range(s, "--no-ask")[0] for s in args.no_ask}
    problems = []
    for a, b, text in skips:
        if not text:
            problems.append(f"--skip {a}-{b} 沒寫理由；寫成「{a}-{b}:<理由>」（前處理判準 Rule 2）。")
    for a, _, text in hints:
        if not in_ranges(a, skips):
            problems.append(f"--hint 第 {a} 行不在任何 --skip 的範圍內；提示只記在略過的段落底下（前處理判準 Rule 2）。")
        if not text:
            problems.append(f"--hint {a} 沒寫摘要；寫成「{a}:<原文摘要>」。")
    for a, _, text in asks:
        if not PENDING_PATH_RE.match(text):
            problems.append(f"--ask {a} 收到「{text}」；寫成「{a}:問：<問題>；預設：<沒有答案時採用的做法>；另一個答案會改：<哪些點和線>」，"
                            "三欄都不能空白（切句判準）。")
    auto_skips = [(l["start"], l["end"], reason) for l in lines for pattern, reason in REQUIREMENT_FILE_NOTES
                  if pattern.match(l["text"]) and not in_ranges(l["start"], skips)]
    skips = skips + auto_skips
    no_hint = {parse_range(s, "--no-hint")[0] for s in args.no_hint}
    clarified = clarifications(lines, skips)
    explicit = {a for a, _, _ in hints}
    for c in clarified:
        c["hint"] = c["skipped"] and c["line"] not in no_hint
        if c["hint"] and c["line"] not in explicit:
            hints.append((c["line"], c["line"], f"問：{c['question']} → 答：{c['answer']}"))
    for a, b, text in merges:
        if not text:
            problems.append(f"--merge {a}-{b} 沒寫名稱；寫成「{a}-{b}:<合併的名稱>」，會成為「### S#–S#（名稱）」（前處理判準 Rule 4）。")

    content = [l for l in lines if l["text"]]
    title = args.title or (content[0]["text"] if content else "")
    title_line = None if args.title else (content[0]["start"] if content else None)
    title_notes = []
    if title_line is not None and in_ranges(title_line, skips):
        title_notes.append({"line": title_line, "note": f"需求檔第 {title_line} 行在略過的範圍內，標題暫用主題「{args.topic}」；"
                                                        "以 --title \"<系統名稱>\" 指定（不要用略過之後的第一行：它可能是章節標題或需求句）"})
        title, title_line = args.topic, None
    headings = detect_headings(lines, force, deny) - ({title_line} if title_line else set()) - {a for a, _, _ in auto_skips}
    lines = join_continuations(lines, headings | ({title_line} if title_line else set()), skips)
    auto = auto_asks(lines, headings, title_line, skips, {a for a, _, _ in asks} | no_ask)
    asks = asks + [(q["line"], q["line"], q["ask"]) for q in auto]

    # 逐行切句；略過的行不編號；同一個 --group 的行合成一句
    units: list[dict] = []
    chapter = None
    group_units: dict[tuple, dict] = {}
    for line in lines:
        if not line["text"] or line["start"] == title_line:
            continue
        if in_ranges(line["start"], skips):
            continue
        if line["start"] in headings:
            chapter = heading_text(line["text"])
            if chapter == DESIGN_HEADING:
                chapter = DESIGN_CHAPTER
            continue
        group = in_ranges(line["start"], groups)
        pieces = split_line(line)
        if group:
            unit = group_units.get(group)
            if unit is None:
                unit = {"text": "", "start": line["start"], "end": line["end"], "restored": False, "lines": 0, "glossary": False,
                        "chapter": chapter, "group": group, "colon_intro": line["text"].rstrip()[-1:] in "：:"}
                group_units[group] = unit
                units.append(unit)
            unit["text"] = join_items(unit["text"], line["text"])
            unit["end"] = max(unit["end"], line["end"])
            unit["restored"] = unit["restored"] or line["restored"]
            unit["lines"] += 1
            continue
        for piece in pieces:
            units.append({**piece, "chapter": chapter, "group": None})

    # 編號、合併記錄、設計需求句
    design_sections = design_section_ranges(raw_lines, headings)
    auto_design = []
    blocks, number = [], args.start
    current_merge = None
    for unit in units:
        unit["number"] = number
        number += 1
        unit["design"] = bool(in_ranges(unit["start"], designs))
        if not unit["design"] and unit["start"] not in no_design and in_ranges(unit["start"], design_sections):
            unit["design"] = True
            auto_design.append({"line": unit["start"], "sentence": f"S{unit['number']}", "text": short(unit["text"])})
        merge = in_ranges(unit["start"], merges)
        if merge and current_merge and current_merge["range"] == merge and current_merge["chapter"] == unit["chapter"]:
            current_merge["units"].append(unit)
            continue
        current_merge = {"range": merge, "chapter": unit["chapter"], "units": [unit]} if merge else None
        blocks.append(current_merge or {"range": None, "chapter": unit["chapter"], "units": [unit]})
    for block in blocks:
        if block["range"] and len(block["units"]) < 2:
            problems.append(f"--merge {block['range'][0]}-{block['range'][1]} 只涵蓋一句；合併記錄要有兩句以上結構相同的連續句（前處理判準 Rule 4）。")

    anomalies = collect_anomalies(lines, units, headings, title_line, skips, groups, unrestored)
    suggested = suggest_skips(raw_lines, lines, headings, title_line, skips, anomalies["suspect_non_requirement"])
    if title_line is not None:
        title_text = content[0]["text"]
        after = next((l["start"] for l in content[1:]), None)  # 標題之後的第一個非空行
        if any(s["start"] <= title_line <= s["end"] for s in suggested):
            title_notes.append({"line": title_line, "note": f"標題取自第 {title_line} 行，但這一行在建議略過的段落中；確認要略過時另以 --title \"<系統名稱>\" 指定標題"})
        elif after is not None and (any(s["start"] == after for s in suggested) or any(a == after for a, _, _ in skips)):
            title_notes.append({"line": title_line, "note": f"標題取自第 {title_line} 行，緊接在後的第 {after} 行起是略過（或建議略過）的段落，"
                                                            f"第 {title_line} 行可能是同一段的開頭；它不是系統名稱時把略過範圍從第 {title_line} 行起算，或以 --title \"<系統名稱>\" 指定標題"})
        elif len(title_text) > 30 or re.search(r"[！!？?。]", title_text):
            title_notes.append({"line": title_line, "note": f"標題取自第 {title_line} 行「{short(title_text, 30)}」，它像一句話而不是系統名稱；"
                                                            "不是系統名稱時以 --title \"<系統名稱>\" 指定標題"})
    return ({"title": title, "skips": skips, "hints": hints, "asks": asks, "blocks": blocks, "units": units},
            {"problems": problems, "title_notes": title_notes, "suggested_skips": suggested,
             "auto_skips": [{"line": a, "reason": reason} for a, _, reason in auto_skips],
             "auto_design": auto_design, "auto_asks": auto,
             "clarifications": clarified, **anomalies})


def heading_text(text: str) -> str:
    """章節標題去掉粗體、斜體與「（必填）」這類註記，只留名稱。"""
    text = re.sub(r"\*+（[^）]*）\*+|\*+\([^)]*\)\*+", "", text)
    return text.replace("*", "").strip().rstrip("：:").strip()


def heading_level(raw: str) -> int | None:
    m = re.match(r"^\s*(#{1,6})\s", raw)
    return len(m.group(1)) if m else None


def design_section_ranges(raw_lines: list[str], headings: set[int]) -> list[tuple[int, int, str]]:
    """章節標題是「設計需求」的段落範圍：到下一個同級或更上層的標題為止（標題沒有 # 記號時到下一個標題為止）。"""
    marks, ranges = sorted(headings), []
    for idx, start in enumerate(marks):
        raw = clean(raw_lines[start - 1]).strip()
        if heading_text(raw.lstrip("#").strip()) != DESIGN_HEADING:
            continue
        level = heading_level(raw_lines[start - 1])
        end = len(raw_lines)
        for nxt in marks[idx + 1:]:
            nxt_level = heading_level(raw_lines[nxt - 1])
            if level is None or nxt_level is None or nxt_level <= level:
                end = nxt - 1
                break
        ranges.append((start, end, DESIGN_HEADING))
    return ranges


def covered(a: int, b: int, ranges: list[tuple[int, int, str]] | list[dict]) -> bool:
    for r in ranges:
        lo, hi = (r[0], r[1]) if isinstance(r, tuple) else (r["start"], r["end"])
        if lo <= a and b <= hi:
            return True
    return False


def skip_entry(a: int, b: int, reason: str, source: str, label: str) -> dict:
    """label 是 --skip 的理由草稿（章節名稱或段落性質），呼叫者可以改寫。"""
    return {"start": a, "end": b, "lines": f"{a}–{b}" if a != b else str(a), "source": source, "reason": reason,
            "skip_arg": f"--skip \"{a}-{b}:{label}\""}


def suggest_skips(raw_lines: list[str], lines: list[dict], headings: set[int], title_line: int | None,
                  skips: list[tuple[int, int, str]], suspects: list[dict]) -> list[dict]:
    """疑似不是本系統需求的段落：只列建議與可直接用的 --skip 參數，不自動略過（前處理判準 Rule 2 由呼叫者判斷）。"""
    n = len(raw_lines)
    marks = sorted(headings)
    entries = [(s, heading_text(MD_QUOTE_RE.sub("", clean(raw_lines[s - 1]).strip()).lstrip("#").strip()), heading_level(raw_lines[s - 1])) for s in marks]
    entries = [e for e in entries if e[1] not in EMPTY_CONTENT]  # 「無」這類內容被誤抓成標題時，仍算章節的內容
    out: list[dict] = []

    def add(a: int, b: int, reason: str, source: str, label: str) -> None:
        while b > a and not clean(raw_lines[b - 1]).strip():
            b -= 1
        if b < a or covered(a, b, skips) or covered(a, b, out):
            return
        out.append(skip_entry(a, b, reason, source, label))

    # 文件資訊：緊接在標題之後、連續的「**欄位**：值」行（中間可有空行）
    meta, i = [], (title_line or 0) + 1
    while i <= n:
        text = clean(raw_lines[i - 1]).strip()
        if text and not META_LINE_RE.match(text):
            break
        if text:
            meta.append(i)
        i += 1
    if meta:
        add(meta[0], meta[-1], "文件資訊（編號、日期等），不是需求", "文件資訊", "文件資訊")
    # 依章節標題
    for idx, (start, name, level) in enumerate(entries):
        end = n
        for nxt_start, _, nxt_level in entries[idx + 1:]:
            if level is None or nxt_level is None or nxt_level <= level:
                end = nxt_start - 1
                break
        if KEEP_HEADING_RE.search(name):
            continue
        body = [clean(raw_lines[i - 1]).strip() for i in range(start + 1, end + 1)]
        body = [MD_LIST_RE.sub("", t) for t in body if t]
        rule = next((reason for pattern, reason in SKIP_HEADING_RULES if pattern.search(name)), None)
        if rule:
            add(start, end, rule, "章節標題", name)
        elif body and all(t in EMPTY_CONTENT for t in body):
            add(start, end, f"章節內容只有「{body[0]}」", "空章節", f"{name}（內容為{body[0]}）")
    # 引用區塊：連續的「>」行（使用者的原始描述、轉貼的文字），含前面以「「」或「：」結尾的引言行與後面單獨的「」」
    i = 1
    while i <= n:
        if not clean(raw_lines[i - 1]).lstrip().startswith(">"):
            i += 1
            continue
        j = i
        while j + 1 <= n and clean(raw_lines[j]).lstrip().startswith(">"):
            j += 1
        if j - i + 1 >= BLOCKQUOTE_MIN:
            a, b = i, j
            before = next((k for k in (i - 1, i - 2) if k >= 1 and clean(raw_lines[k - 1]).strip()), None)
            prev = clean(raw_lines[before - 1]).strip() if before else ""
            if prev and prev[-1] in "「：:" and before != title_line:
                a = before
            after = next((k for k in (j + 1, j + 2) if k <= n and clean(raw_lines[k - 1]).strip()), None)
            if after and clean(raw_lines[after - 1]).strip() in {"」", "」。"}:
                b = after
            add(a, b, "引用的原始描述或轉貼文字；確認內容已整併進規格、沒有只寫在這裡的需求再略過", "引用區塊", "引用的原始描述")
        i = j + 1
    # 對讀者說話的敘事：同一章過半的句子帶「各位」「我們」這類用語
    for s in suspects:
        if REQUIREMENT_CHAPTER_RE.search(s["chapter"]) or s["total"] < NARRATIVE_MIN:
            continue  # 需求、設計、規則這類章節即使用了「你」「我們」也是需求，只留在 suspect_non_requirement 給呼叫者看
        if s["flagged"] / s["total"] >= NARRATIVE_RATIO:
            a, _, b = s["lines"].partition("–")
            add(int(a), int(b or a), "多數句子是對讀者說話的敘事，不是系統的需求；其中的期待可用 --hint 留下", "敘事", f"{s['chapter']}（敘事）")
    return sorted(out, key=lambda e: e["start"])


def auto_asks(lines: list[dict], headings: set[int], title_line: int | None, skips: list[tuple[int, int, str]],
              excluded: set[int]) -> list[dict]:
    """原文自己在問、還沒有答案的地方記成前處理的待確認；預設與另一個答案會改寫〔待填〕，由呼叫者以同一行的 --ask 改寫。"""
    found = []
    for line in lines:
        text, start = line["text"], line["start"]
        if (not text or start == title_line or start in headings or start in excluded or in_ranges(start, skips)
                or narrative(text)):
            continue
        questions = [m.group(1).strip() for m in CLARIFY_RE.finditer(text)]
        source = "NEEDS CLARIFICATION" if questions else ""
        rest = CLARIFY_RE.sub("", text)
        if not questions and not ANSWERED_RE.search(rest):
            bare = QUOTED_RE.sub("", rest)
            if re.search(r"[？?]", bare):
                for piece in split_line({**line, "text": rest}):
                    p = piece["text"].strip()
                    if re.search(r"[？?][」』）)\"'”’]*$", p) and re.search(r"[？?]", QUOTED_RE.sub("", p)):
                        questions.append(QUESTION_PREFIX_RE.sub("", p).strip())
                source = "問句"
            elif (m := OPEN_MARK_RE.search(bare)):
                questions.append(f"原文標記「{m.group(0)}」的內容要怎麼定：「{short(rest, 50)}」？")
                source = f"標記「{m.group(0)}」"
        for q in questions:
            q = q.replace("；", "，")
            found.append({"line": start, "source": source, "question": q,
                          "ask": f"問：{q}；預設：{TODO_FILL}；另一個答案會改：{TODO_FILL}"})
    return found


def collect_anomalies(lines, units, headings, title_line, skips, groups, unrestored) -> dict:
    colon, no_period, design, io, same = [], [], [], [], []
    content = [l for l in lines if l["text"]]
    for idx, line in enumerate(content):
        start, text = line["start"], line["text"]
        if line["start"] == title_line or start in headings or in_ranges(start, skips):
            continue
        if m := SAME_MEANING_RE.search(text):
            same.append({"line": start, "text": short(text, 80), "phrase": m.group(0)})
        if DESIGN_PRINCIPLE_RE.search(text) or (DESIGN_CHANGE_RE.search(text) and DESIGN_CODE_RE.search(text)):
            design.append({"line": start, "text": short(text)})
        if IO_HINT_RE.search(text):
            io.append({"line": start, "text": short(text)})
        if in_ranges(start, groups):
            continue
        if text[-1] in "：:":
            following = []
            for nxt in content[idx + 1:idx + 9]:
                if nxt["start"] in headings or nxt["text"][-1] in "：:" or in_ranges(nxt["start"], skips):
                    break
                following.append(nxt)
            span = f"{following[0]['start']}–{following[-1]['end']}" if following else ""
            colon.append({"line": start, "text": short(text), "following": span})
        elif text[-1] not in END_PUNCT + "」』）)]］】" and not GLOSSARY_RE.match(text):
            no_period.append({"line": start, "text": short(text)})
    suspects = []
    chapters: dict[str, list[dict]] = {}
    for unit in units:
        chapters.setdefault(unit["chapter"] or "（章節之前）", []).append(unit)
    for name, items in chapters.items():
        flagged = [u for u in items if narrative(u["text"])]
        if flagged:
            suspects.append({"chapter": name, "lines": f"{items[0]['start']}–{items[-1]['end']}", "flagged": len(flagged), "total": len(items),
                             "examples": [f"第 {u['start']} 行：{short(u['text'])}" for u in flagged[:3]]})
    return {"colon_lines": colon, "no_period": no_period, "suspect_non_requirement": suspects, "unrestored": unrestored,
            "headings": [{"line": l["start"], "text": l["text"]} for l in content if l["start"] in headings],
            "design_mentions": design, "io_mentions": io, "same_meaning": same}


def short(text: str, width: int = 60) -> str:
    return text if len(text) <= width else text[:width] + "…"


def span_label(numbers: list[int]) -> str:
    """[47, 48, 49, 52] → S47–S49、S52"""
    spans, start = [], None
    numbers = sorted(set(numbers))
    for i, n in enumerate(numbers):
        start = n if start is None else start
        if i + 1 == len(numbers) or numbers[i + 1] != n + 1:
            spans.append(f"S{start}" if start == n else f"S{start}–S{n}")
            start = None
    return "、".join(spans)


def chinese_numeral(n: int) -> str:
    if n < 10:
        return CHINESE_DIGITS[n]
    tens, ones = divmod(n, 10)
    return f"{'' if tens == 1 else CHINESE_DIGITS[tens]}十{CHINESE_DIGITS[ones] if ones else ''}"


def clarifications(lines: list[dict], skips: list[tuple[int, int, str]]) -> list[dict]:
    """原文已有答案的釐清問答「問：… → 答：…」：記下行號、問題、答案與是否落在略過的段落。"""
    found = []
    for line in lines:
        m = CLARIFIED_RE.match(line["text"])
        if m:
            found.append({"line": line["start"], "question": m.group("q").strip(), "answer": m.group("a").strip(),
                          "skipped": bool(in_ranges(line["start"], skips))})
    return found


def sentences_at(units: list[dict], line: int) -> str:
    """原檔第 line 行切出的句號，例如「S12」或「S12、S13」；那一行沒有編號的句子時是空字串。"""
    return "、".join(f"S{u['number']}" for u in units if u["start"] <= line <= u["end"])


def narrative(text: str) -> bool:
    """對讀者說話的句子（帶「各位」「我們」「你」這類用語）；使用者故事句型不算。"""
    return bool(NON_REQUIREMENT_RE.search(text)) and not USER_STORY_RE.search(text)


def pascal(english: str) -> str:
    """「Credit Card」→ CreditCard；「Wi-Fi」→ WiFi；有多個英文名稱（「A or B」「A/B」）時取第一個
    不和 UML 或物件導向術語同名的，例如「Role or Member」→ Member；都同名時取第一個。"""
    names = [n for n in re.split(r"\s+or\s+|[/,，、]", english.strip()) if n.strip()] or [english]
    first = next((n for n in names if n.strip().lower() not in UML_TERMS), names[0])
    words = re.findall(r"[A-Za-z0-9]+", first)
    return "".join(w[:1].upper() + w[1:] for w in words)


def name_candidates(units: list[dict]) -> list[dict]:
    """命名對照的候選：詞彙表條目開頭的「中文 (English)：」與條目中的「中文 (English)」，依第一次出現的句號排序。"""
    found: dict[str, dict] = {}
    inline_re = re.compile(r"([一-鿿]{1,10})\s*[（(]\s*([A-Za-z][A-Za-z0-9 .'\-]*?)\s*[)）]")
    for unit in units:
        if not unit.get("glossary"):
            continue
        terms = []
        m = GLOSSARY_RE.match(unit["text"])
        if m and m.group(2) and re.search(r"[一-鿿]", m.group(1)):
            terms.append((m.group(1).strip(), m.group(2).strip(), "詞彙表條目"))
        terms += [(re.sub(r"^(?:可能為|或是|或者|以及|稱為|叫做|或|和|與|及|為|是|的|把|將|由|在)+", "", a) or a, b, "條目中的說法")
                  for a, b in inline_re.findall(unit["text"])[1 if terms else 0:]]
        for chinese, english, source in terms:
            name = pascal(english)
            if not name or not name[0].isalpha():
                continue
            entry = found.setdefault(name, {"class": name, "terms": [], "english": english, "source": source})
            if chinese not in entry["terms"]:
                entry["terms"].append(chinese)
    for entry in found.values():
        first = next((u["number"] for u in units if any(t in u["text"] for t in entry["terms"])
                      or re.search(rf"\b{re.escape(entry['english'])}\b", u["text"])), None)
        entry["first"] = f"S{first}" if first else ""
    return sorted(found.values(), key=lambda e: int(e["first"][1:] or 0))


def render_names(candidates: list[dict]) -> str:
    out = ["# 命名對照", "", "| 詞彙 | 英文名 | 第一次出現 |", "|---|---|---|"]
    out += [f"| {'、'.join(e['terms'])} | `{e['class']}` | {e['first']} |" for e in candidates]
    return "\n".join(out) + "\n"


def sentence_list(model: dict) -> list[dict]:
    """每句的原文、章節、設計需求標記與所在段落的標題（合併記錄時是「S#–S#（名稱）」）。"""
    out = []
    for block in model["blocks"]:
        units = block["units"]
        heading = f"S{units[0]['number']}" if len(units) == 1 else f"S{units[0]['number']}–S{units[-1]['number']}（{block['range'][2]}）"
        for unit in units:
            out.append({"id": f"S{unit['number']}", "text": unit["text"], "chapter": unit["chapter"], "design": unit["design"],
                        "block": heading, "lines": line_label(unit["start"], unit["end"])})
    return out


def render(model: dict, source: Path, output: Path) -> str:
    design = [u["number"] for u in model["units"] if u["design"]]
    rel = Path(*([".."] * 0), source.name) if source.parent.resolve() == output.parent.resolve() else source.resolve()
    out = [f"# {model['title']} — 句子清單", "", f"- 需求來源：[{source.name}]({rel.as_posix()})",
           f"- 設計需求句：{span_label(design) if design else '無'}", ""]
    if model["skips"]:
        out += ["**略過的段落**（不是本系統的需求）", ""]
        for a, b, reason in sorted(model["skips"]):
            out.append(f"- {line_label(a, b)}：{reason}")
            out += [f"  - 提示：{text}（第 {h} 行）" for h, _, text in sorted(model["hints"]) if a <= h <= b]
        out.append("")
    if model["asks"]:
        out += ["**待確認**（前處理；由該句的逐句萃取寫成待確認列）", ""]
        for a, b, text in sorted(model["asks"]):
            where = sentences_at(model["units"], a)
            out.append(f"- {line_label(a, b)}（{where or '不在任何一句'}）：{text}")
        out.append("")
    chapter, count = object(), 0
    for block in model["blocks"]:
        if block["chapter"] != chapter:
            chapter = block["chapter"]
            if chapter is not None:
                count += 1
                out += ["---", "", f"## {chinese_numeral(count)}、{chapter}", ""]
        units = block["units"]
        if len(units) == 1:
            unit = units[0]
            out += [f"### S{unit['number']}", "", f"> 「{unit['text']}」", ""]
        else:
            out += [f"### S{units[0]['number']}–S{units[-1]['number']}（{block['range'][2]}）", ""]
            out += [f"> S{u['number']}「{u['text']}」" for u in units]
            out += ["", f"這 {len(units)} 句結構相同，合併記錄。", ""]
        for unit in units:
            notes = []
            if unit["group"]:
                items = unit["lines"] - (1 if unit.get("colon_intro") else 0)
                notes.append(f"清單 {max(items, 1)} 項合成一句")
            if unit["restored"]:
                notes.append("原檔的式子被拆成很多行，這裡已還原")
            if notes:
                prefix = f"S{unit['number']}：" if len(units) > 1 else ""
                out += [f"（{prefix}{source.name} {line_label(unit['start'], unit['end'])}；{'；'.join(notes)}）", ""]
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="把需求檔切句，寫成需求檔旁的句子清單 ooa-<主題>.sentences.md 與完整報告 ooa-<主題>.split.json，"
                                                 "命名對照不存在時寫出候選草稿 ooa-<主題>.names.md，並列出要呼叫者判斷的異常與釐清問答；判斷以原檔行號寫回。")
    parser.add_argument("requirement", help="需求檔，例如 docs/requirements.md")
    parser.add_argument("--topic", required=True, help="主題（英文小寫、數字與連字號），例如 order-system；句子清單寫成需求檔旁的 ooa-order-system.sentences.md")
    parser.add_argument("--title", help="系統名稱；未給時取需求檔第一個非空行（那一行不編句號）")
    parser.add_argument("--start", type=int, default=1, help="第一句的句號；增量時給呼叫者的起始 S#（預設 1）")
    parser.add_argument("--skip", action="append", default=[], help="略過的段落「<起行>-<迄行>:<理由>」，可重複")
    parser.add_argument("--hint", action="append", default=[], help="略過的段落中的提示「<行>:<原文摘要>」，只記對本系統設計或驗收的期待；給在自動記成提示的釐清問答那一行時取代它，可重複")
    parser.add_argument("--no-hint", action="append", default=[], help="略過的段落中自動記成提示、但不是本系統需求的釐清問答行號，可重複")
    parser.add_argument("--group", action="append", default=[], help="合成一句的清單「<起行>-<迄行>」：清單的開頭與它的子項，可重複")
    parser.add_argument("--merge", action="append", default=[], help="結構相同、合併記錄的連續句「<起行>-<迄行>:<名稱>」，可重複")
    parser.add_argument("--design", action="append", default=[], help="設計需求句所在的行「<起行>-<迄行>」，可重複")
    parser.add_argument("--no-design", action="append", default=[], help="「設計需求」段落中自動標成設計需求句、但其實不是的行號，可重複")
    parser.add_argument("--ask", action="append", default=[], help="前處理的待確認「<行>:問：…；預設：…；另一個答案會改：…」，例如需求提到輸入輸出卻沒寫格式，可重複；"
                        "給在 auto_asks 列出的行時取代那一行自動記下的待確認（用來填上預設與另一個答案會改）")
    parser.add_argument("--no-ask", action="append", default=[], help="auto_asks 誤判的行號（例如反問句、畫面上顯示的提示文字），不記成待確認，可重複")
    parser.add_argument("--heading", action="append", default=[], help="腳本沒抓到的章節標題行號，可重複")
    parser.add_argument("--not-heading", action="append", default=[], help="腳本誤抓成章節標題的行號，可重複")
    parser.add_argument("--overwrite", action="store_true", help="句子清單已存在時覆寫（依判斷重寫時加）；未加時已有句子清單就停止並沿用它")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    source = Path(args.requirement)
    if not source.is_file():
        print(f"錯誤：找不到需求檔 {source}。", file=sys.stderr)
        return 1
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.topic):
        print(f"錯誤：主題「{args.topic}」要是英文小寫、數字與連字號，例如 order-system，用在輸出檔名 ooa-<主題>.md。", file=sys.stderr)
        return 1
    output = source.with_name(f"ooa-{args.topic}.sentences.md")
    if output.exists() and not args.overwrite:
        print(f"錯誤：{output} 已存在。沿用它，或要依新的判斷重寫時加 --overwrite（切句判準）。", file=sys.stderr)
        return 1
    try:
        model, report = build(args, source.read_text(encoding="utf-8").splitlines())
    except ValueError as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return 1
    if report["problems"]:
        print(json.dumps({"ok": False, "problems": report["problems"]}, ensure_ascii=False, indent=2))
        return 1
    if not model["units"]:
        print("錯誤：沒有切出任何句子；檢查 --skip 是否涵蓋了整份需求。", file=sys.stderr)
        return 1
    output.write_text(render(model, source, output), encoding="utf-8")
    units = model["units"]
    report.pop("problems")
    names_path = source.with_name(f"ooa-{args.topic}.names.md")
    candidates = name_candidates(units)
    names_written = not names_path.exists() and bool(candidates)
    if names_written:
        names_path.write_text(render_names(candidates), encoding="utf-8")
    pending = [{"line": a, "sentence": sentences_at(units, a), "ask": text, "unfilled": TODO_FILL in text}
               for a, _, text in sorted(model["asks"])]
    full = {"ok": True, "requirement": source.as_posix(), "sentences_file": output.as_posix(),
            "sentences": f"S{units[0]['number']}–S{units[-1]['number']}",
            "design": span_label([u["number"] for u in units if u["design"]]) or "無",
            "names_file": str(names_path), "names_written": names_written, **report,
            "name_candidates": candidates, "pending": pending, "sentence_list": sentence_list(model)}
    report_path = source.with_name(f"ooa-{args.topic}.split.json")
    report_path.write_text(json.dumps(full, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {k: full[k] for k in ("ok", "sentences_file", "sentences", "design", "names_file", "names_written")}
    summary["report"] = str(report_path)
    for key, items in list(report.items()) + [("name_candidates", candidates)]:
        summary[f"{key}_count"] = len(items)
        if items:
            summary[f"{key}_head"] = items[:HEAD_COUNT]
    hints = ["完整清單在 report；只讀列出的行判斷，判斷以原檔行號加在指令上、加 --overwrite 再執行一次"]
    if names_written:
        hints.append("命名對照是由詞彙表寫出的候選草稿：補上原文中其他可能開成類別或列舉的名詞、同義詞與主要行為的操作名（`類別.操作`），"
                     "刪掉不會開成類別的詞（委派判準 Rule 1）")
    elif candidates:
        hints.append("命名對照已存在，沒有覆寫；name_candidates 列出詞彙表的候選，需要時自行補進去")
    if any(p["unfilled"] for p in pending):
        hints.append("pending 中 unfilled 為 true 的待確認還是〔待填〕：以同一行的 --ask 填上預設與另一個答案會改，brief_ooa.py 不接受〔待填〕")
    if report["suggested_skips"]:
        hints.append("suggested_skips 只是建議：依前處理判準 Rule 2 看過那幾行再決定，要略過時照 skip_arg 加上 --skip")
    if report["auto_design"]:
        hints.append("auto_design 的句子在「設計需求」段落底下，已標成設計需求句；不符合前處理判準 Rule 5 的行以 --no-design 排除")
    if report["title_notes"]:
        hints.append("title_notes：標題可能不是系統名稱（取自略過的行、緊接略過段落或像一句話），看過後以 --title 指定系統名稱")
    if report["same_meaning"]:
        hints.append("same_meaning 的句子說兩個詞是同一件事：命名對照把兩個詞列在同一列、對到同一個類別名")
    if report["auto_asks"]:
        hints.append("auto_asks 已寫進句子清單的待確認，預設與另一個答案會改是〔待填〕：以同一行的 --ask 填上，誤判的行以 --no-ask 排除")
    if report["clarifications"]:
        hints.append("clarifications 是原文已有答案的釐清問答：落在略過段落的已自動記成提示（hint 為 true），"
                     "答案只寫在這裡、沒整併進需求時保留；摘要要改寫時以同一行的 --hint 取代，不是本系統的期待時以 --no-hint 排除")
    summary["hint"] = hints
    script = Path(__file__).resolve()
    rerun_args = [a for a in sys.argv[1:] if a != "--overwrite"] + ["--overwrite"]
    summary["rerun_command"] = f'uv run "{script.as_posix()}" ' + " ".join(f'"{a}"' if not a.startswith("--") else a for a in rerun_args)
    summary["next_command"] = (f'uv run "{(script.parent / "brief_ooa.py").as_posix()}" "{source.with_name(f"ooa-{args.topic}.md").as_posix()}"'
                               "（判斷完切句報告、補完命名對照之後）")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
