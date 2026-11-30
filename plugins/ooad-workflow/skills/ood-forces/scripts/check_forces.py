# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 Ⓒ 前半的察覺紀錄與衝突圖（只比到受檢的那一輪）：Force 照關鍵句型逐字、定位與分類和句型所屬的卡一致、
每組衝突至少兩個 Force、每個候選都有結論、擴充性的出處是設計需求且衝突表寫出現在的設計做不到之處、
色條的標籤不當成句型且用到一張卡就交代它的每一句、衝突點附註連到存在的操作並被箭頭射到、衝突圖的格式
（以底圖為底、只用 down、只用紅綠、每組衝突一則 Problem 附註、化解檢視射進新版的 «C# 角色»、能編譯、寬度在 4096 以內）、
掃描表第 1、4 列的目標與要重核的既有 Force 都有交代，被擋住的候選每列對到一個 Ⓒ前-2 且不問模型判斷，
以及紀錄的輪次、節首（含補記）、小節、衝突編號與本步的發現。目標與重核清單依 scan_targets.py 的判定。
PlantUML 依序找 --plantuml-jar、環境變數 PLANTUML_JAR、PATH 上的 plantuml、VS Code／Cursor 擴充套件附的 plantuml.jar；
都找不到時第 8 項標「未驗證」且不算通過；加 --allow-unverified 時仍標未驗證，但不阻擋通過。"""

import argparse
import difflib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import json
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_targets as scan  # noqa: E402

BASELINE = Path(__file__).resolve().parent.parent / "rules" / "baselines" / "關鍵句型.md"
FAMILIES = ("創建型", "行為型", "結構型")
MAX_WIDTH = 4096
BULLETS = ["看的是", "候選來源", "被改動的句子", "產生"]
ADDENDUM = re.compile(r"^(Q\d+(?:\s*[、,，]\s*Q\d+)*)\s*回答後補（(\d{4}-\d{2}-\d{2})）$")
BLOCKED = "被擋住的候選"
TABLE_HEADERS = {
    "重核既有的 Force": ["既有的 Force 或候選", "出處含的被改動句子", "重核結果"],
    "察覺表": ["衝突", "Force（照句型，〈〉為目前情境）", "定位", "分類", "出處"],
    "衝突表": ["衝突", "衝突點", "Problem", "解方（模式）"],
    "沒有衝突的候選": ["候選", "句型的哪個空格填不出來"],
    BLOCKED: ["候選", "擋住的需求問題", "哪個空格"],
    "本步的發現": ["發現", "發現類型"],
}
FINDING_TYPES = ("Ⓒ前-1", "Ⓒ前-2", "Ⓒ前-3", "分流-1", "分流-7")
FLOW_WORDS = re.compile(r"下一步|Ⓒ 後半|ood-form|回 OOA|回 Ⓑ|回 Ⓒ|迴圈停止|接 Ⓓ|回報主流程|交給下一輪")
NO_DIAGRAM = "沒有衝突，不畫衝突圖"
RESOLUTION_VIEW = "化解檢視"
UNDECIDED = re.compile(r"下不了結論|還不能判斷|無法判斷|待使用者|等使用者|等.{0,6}回答|被\s*`?Q\d+`?\s*擋住|待確認")
# 察覺判準 Rule 10：以「現在的設計已做到」為理由時，要寫出做到它的元素與出處（C# 或 S#）；Ⓑ 的 R# 依 Rule 12 列為衝突，不算做到
ALREADY_DONE = re.compile(r"已(?:經)?做到")
SOURCE_TAG = re.compile(r"(?<![A-Za-z0-9])[SC]\d+")
MODEL_QUESTION = re.compile(r"填不填得上|填得上嗎|能不能當成|可不可以當成|能否當成|算不算|成不成立|是否成立|要不要套|該不該套|能不能套")
QUESTION_ID = re.compile(r"Q\d+")
SPECULATION = re.compile(r"如果|假如|萬一|(?:之後|以後|未來|將來)(?:可能|也許|或許)")
# 察覺判準 Rule 11：擴充性的 Problem 要引用做不到之處的元素；這兩種寫法另有規定（Rule 12、Rule 9），不必引用
PROBLEM_EXEMPT = re.compile(r"已由 Ⓑ 的 R\d+ 化解|超出原始規格，經使用者同意")
RESOLVED_BY_B = re.compile(r"已由 Ⓑ 的 R\d+ 化解")
DESIGN_REQ = re.compile(r"設計需求\s*(S\d+(?:[–-]S?\d+)?(?:\s*[、,，]\s*S\d+(?:[–-]S?\d+)?)*)")
FORCE_PH = re.compile(r"〈[^〈〉]*〉")
BASE_PH = re.compile(r"<[^<>]*>")
QUOTE = re.compile(r"「([^「」]*)」")
SPAN = re.compile(r"`([^`]+)`|〈([^〈〉]*)〉")
IDENT = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?")
TAG = re.compile(r"</?(?:b|i|u)>|</?color(?::[#\w]+)?>|</?size(?::\d+)?>")
COLOR_TAG = re.compile(r"<color:([#\w]+)>")


# ===== 關鍵句型 =====
def parse_baseline(path: Path) -> dict[str, dict]:
    cards, current, in_sentences = {}, None, False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            name = line[3:].strip()
            current = None if name == "轉錄註記" else {"family": "", "red": [], "blue": [], "sentences": []}
            if current is not None:
                cards[name] = current
            in_sentences = False
            continue
        if current is None:
            continue
        if match := re.match(r"^- (家族|紅色條|藍色條|句型)：(.*)$", line):
            key, value = match.groups()
            in_sentences = key == "句型"
            if key == "家族":
                current["family"] = value.strip()
            elif key in ("紅色條", "藍色條"):
                current["red" if key == "紅色條" else "blue"] = [v.strip() for v in value.split("、") if v.strip()]
        elif in_sentences and (match := re.match(r"^\s+\d+\.\s+(.+?)：(.+)$", line)):
            name, text = match.groups()
            current["sentences"].append({"name": name.strip(), "text": text.strip(), "norm": normalize(text, BASE_PH)})
    return cards


def normalize(text: str, placeholder: re.Pattern) -> str:
    """去掉空白、把空格換成 ◇；「好比」後面連續的空格當成一個，「兩者」「三者」這類數量字跟著例子走，不比對。"""
    s = re.sub(r"\s+", "", text)
    s = placeholder.sub("◇", s)
    s = re.sub(r"◇(?:[,，、]◇)+", "◇", s)
    s = re.sub(r"◇[兩二三四五六七八九十幾多]者", "◇", s)
    return s


def allowed_classes(card: dict, name: str) -> set[str]:
    """分類欄可以寫的字：句型的名稱（去掉英文括號）、以它開頭的色條文字；卡上沒標名稱的句子寫藍色條的文字。"""
    if name.startswith("（"):
        inner = name.strip("（）")
        return ({inner} if inner != "卡上未標名稱" else set()) | set(card["blue"])
    base = re.sub(r"\s*\([^)]*\)", "", name).strip()
    return {name, base} | {label for label in card["red"] + card["blue"] if label.startswith(base)}


def matches(text: str, cards: dict) -> list[tuple[str, int]]:
    norm = normalize(text, FORCE_PH)
    return [(name, i) for name, card in cards.items() for i, s in enumerate(card["sentences"]) if s["norm"] == norm]


def closest(text: str, cards: dict) -> str:
    norm = normalize(text, FORCE_PH)
    best = max(((difflib.SequenceMatcher(None, norm, s["norm"]).ratio(), name, s) for name, card in cards.items()
                for s in card["sentences"]), key=lambda x: x[0])
    return f"{best[1]}「{best[2]['name']}：{best[2]['text']}」"


def split_class(cell: str) -> tuple[str, str | None]:
    match = re.match(r"^(.*?)（色條：(.*)）$", cell.strip())
    return (match.group(1).strip(), match.group(2).strip()) if match else (cell.strip(), None)


def last_family(text: str) -> str | None:
    found = [(text.rfind(f), f) for f in FAMILIES if f in text]
    return max(found)[1] if found else None


def is_bar_label(text: str, cards: dict) -> str | None:
    head = re.split(r"[：:]", text.strip(), maxsplit=1)[0].strip()
    names = {re.sub(r"\s*\([^)]*\)", "", s["name"]).strip() for c in cards.values() for s in c["sentences"]}
    for card in cards.values():
        for label in card["red"] + card["blue"]:
            if head == label and label not in names:
                return label
    return None


# ===== 紀錄 =====
def conflict_no(cell: str) -> str | None:
    match = re.match(r"^\s*(\d+)", cell)
    return match.group(1) if match else None


def force_rows(round_: dict) -> list[dict]:
    """察覺表的每一列；定位寫「同上」時沿用上一列。"""
    rows, previous = [], ""
    for row in scan.table_rows(round_, "察覺表"):
        row = row + [""] * (5 - len(row))
        place = previous if row[2].startswith("同上") else row[2]
        previous = place
        rows.append({"conflict": conflict_no(row[0]), "force": row[1], "place": place, "class": row[3],
                     "source": row[4], "raw": row})
    return rows


def conflicts_table(round_: dict) -> dict[str, list[str]]:
    found = {}
    for row in scan.table_rows(round_, "衝突表"):
        row = row + [""] * (4 - len(row))
        if (number := conflict_no(row[0])) is not None:
            found[number] = row
    return found


def resolve_cards(rows: list[dict], cards: dict) -> None:
    """每個 Force 對到的卡：句型只對得到一張卡就是它；對得到多張（例如擴充性）時，取同一組衝突已確定的卡。"""
    for row in rows:
        row["matches"] = matches(row["force"], cards)
    by_conflict: dict[str, set[str]] = {}
    for row in rows:
        names = {name for name, _ in row["matches"]}
        if len(names) == 1:
            by_conflict.setdefault(row["conflict"], set()).update(names)
    for row in rows:
        names = {name for name, _ in row["matches"]}
        definite = by_conflict.get(row["conflict"], set())
        keep = names & definite if names & definite else names
        row["matches"] = [m for m in row["matches"] if m[0] in keep]
        row["card"] = next(iter(keep)) if len(keep) == 1 else None


def check_verbatim(rows, cards):
    problems = []
    for row in rows:
        if not row["matches"]:
            problems.append(f"衝突 {row['conflict']} 的 Force「{row['force']}」對不上任何句型：照句型逐字寫，只把 <佔位符> 換成〈目前情境〉。"
                            f"最接近的是 {closest(row['force'], cards)}")
    return problems


def check_attributes(rows, cards):
    problems = []
    for row in rows:
        label = f"衝突 {row['conflict']} 的 Force「{row['force'][:30]}…」"
        if not row["place"].strip():
            problems.append(f"{label} 沒有定位：寫出 Forces 在哪裡，最後寫「→ 家族」")
        if not row["source"].strip():
            problems.append(f"{label} 沒有出處：寫出 S#、設計需求 S# 或藍圖附註")
        if not row["matches"]:
            continue
        main, bar = split_class(row["class"])
        ok_class = [m for m in row["matches"] if main in allowed_classes(cards[m[0]], cards[m[0]]["sentences"][m[1]]["name"])]
        if not ok_class:
            name, i = row["matches"][0]
            allowed = "、".join(sorted(allowed_classes(cards[name], cards[name]["sentences"][i]["name"])))
            problems.append(f"{label} 的分類「{row['class']}」和 {name} 這一句不一致：要寫 {allowed}")
            continue
        if bar and not any(bar in cards[m[0]]["red"] + cards[m[0]]["blue"] for m in ok_class):
            problems.append(f"{label} 的分類註明的色條「{bar}」不在 {ok_class[0][0]} 的色條上")
        family = last_family(row["place"])
        if family is None or not any(cards[m[0]]["family"] == family for m in ok_class):
            want = "、".join(sorted({cards[m[0]]["family"] for m in ok_class}))
            problems.append(f"{label} 的定位要以「→ {want}」結尾（家族照卡片），現在是「{row['place']}」")
    return problems


def check_pairs(rows, table):
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["conflict"]] = counts.get(row["conflict"], 0) + 1
    problems = [f"衝突 {n} 只有 {c} 個 Force：同一個地方有兩個以上的 Force 成立才算衝突；只有一個時移到「沒有衝突的候選」"
                for n, c in sorted(counts.items(), key=lambda x: int(x[0] or 0)) if c < 2]
    problems += [f"衝突表的衝突 {n} 在察覺表沒有 Force：每組衝突的 Force 各寫一列" for n in table if n not in counts]
    return problems


def cited_numbers(text: str) -> set[int]:
    return scan.sentence_numbers(scan.TOKEN.findall(text))


def quoted_blank_ok(reason: str, cards: dict) -> bool:
    norms = [s["norm"] for c in cards.values() for s in c["sentences"]]
    for quote in QUOTE.findall(reason):
        q = normalize(quote, FORCE_PH)
        if len(q) >= 4 and any(q in n for n in norms):
            return True
    return reason.startswith("同上") or re.search(r"第 \d+(?:[–-]\d+)? 輪", reason) is not None


def check_conclusions(round_, rows, table, cards, leftovers):
    problems = []
    for n in sorted({r["conflict"] for r in rows if r["conflict"]} - set(table), key=int):
        problems.append(f"察覺表的衝突 {n} 沒有寫進衝突表：寫出衝突點、Problem 與解方")
    conflict_cards: dict[str, set[str]] = {}
    for row in rows:
        if row["card"]:
            conflict_cards.setdefault(row["conflict"], set()).add(row["card"])
    for n, row in table.items():
        for i, name in ((1, "衝突點"), (2, "Problem"), (3, "解方（模式）")):
            if not row[i].strip():
                problems.append(f"衝突 {n} 的「{name}」是空的")
        solution = re.sub(r"（[^（）]*）", "", row[3])
        patterns = {p.strip() for p in re.split(r"[、,，＋+]", solution) if p.strip()}
        unknown = sorted(p for p in patterns if p not in cards)
        if unknown:
            problems.append(f"衝突 {n} 的解方只能寫模式名稱（關鍵句型的條目名），{'、'.join(unknown)} 不是")
        elif n in conflict_cards and patterns != conflict_cards[n]:
            problems.append(f"衝突 {n} 的解方是 {'、'.join(sorted(patterns))}，Force 卻來自 {'、'.join(sorted(conflict_cards[n]))}："
                            "兩張卡的句子都填得上就兩個模式都寫")
    for row in scan.table_rows(round_, "沒有衝突的候選"):
        row = row + [""] * (2 - len(row))
        if not row[0].strip() or not row[1].strip():
            problems.append(f"沒有衝突的候選「{row[0]}」要寫出句型的哪個空格填不出來")
        elif not quoted_blank_ok(row[1], cards):
            problems.append(f"沒有衝突的候選「{row[0]}」：用「」逐字引出填不出來的那一段句型（空格寫成〈…〉），"
                            "或寫「同上」、寫明是第幾輪已判定的結論")
        if row[1].strip() and (word := UNDECIDED.search(row[1])):
            problems.append(f"沒有衝突的候選「{row[0]}」寫了「{word.group(0)}」：還下不了結論的候選寫進「{BLOCKED}」，"
                            "不放在沒有衝突的候選")
        if ALREADY_DONE.search(row[1]) and not (re.search(r"`[^`]+`", row[1]) and SOURCE_TAG.search(row[1])):
            problems.append(f"沒有衝突的候選「{row[0]}」以「現在的設計已做到」為理由，卻沒有寫出做到它的元素（反引號）與它的出處"
                            "（C#、S#）：寫出是哪個元素、哪個出處做到的；附註裡沒有出處的做法不能作為依據，"
                            "Ⓑ 以 R# 化解的依察覺判準 Rule 12 列為衝突（察覺判準 Rule 10）")
    if leftovers is not None:
        number, items = leftovers
        cited = set()
        for r in rows:
            cited |= cited_numbers(r["source"])
        for name in ("沒有衝突的候選", BLOCKED):
            for row in scan.table_rows(round_, name):
                cited |= cited_numbers(" ".join(row))
        for item in items:
            wanted = cited_numbers(item[1] if len(item) > 1 else "")
            if wanted and not wanted & cited:
                problems.append(f"Ⓑ 第 {number} 輪留給 Ⓒ 的「{item[0]}」（{item[1]}）沒有結論：察覺表的出處、沒有衝突的候選"
                                f"或{BLOCKED}要寫到它的 S#")
    return problems


def findings_of(round_: dict) -> list[tuple[str, str]]:
    return [(row[0].strip() if row else "", row[1].strip().strip("`").strip() if len(row) > 1 else "")
            for row in scan.table_rows(round_, "本步的發現")]


def addendum_questions(round_: dict) -> set[str]:
    found = set()
    for text in round_.get("addenda", []):
        found |= set(QUESTION_ID.findall(text))
    return found


def check_blocked(round_, cards):
    """被擋住的候選：每列寫出需求問題與哪個空格，對到一個 Ⓒ前-2；需求問題與 Ⓒ前-2 都不問模型判斷；補記回答過的 Q# 不再留著。"""
    problems = []
    blocked_findings = [f for f, kind in findings_of(round_) if kind == "Ⓒ前-2"]
    answered = addendum_questions(round_)
    for row in scan.table_rows(round_, BLOCKED):
        row = row + [""] * (3 - len(row))
        name, question, blank = row[0].strip(), row[1].strip(), row[2].strip()
        if not name or not question or not blank:
            problems.append(f"{BLOCKED}「{name}」三欄都要寫：候選、擋住的需求問題、哪個空格")
            continue
        if not quoted_blank_ok(blank, cards):
            problems.append(f"{BLOCKED}「{name}」的「哪個空格」要用「」逐字引出被擋住的那一段句型（空格寫成〈…〉）")
        if word := MODEL_QUESTION.search(question):
            problems.append(f"{BLOCKED}「{name}」的問題問的是模型判斷（「{word.group(0)}」）：只問需求沒寫的知識，"
                            "句型填不填得上、能不能當成某個角色、衝突成不成立由本步自己判斷")
        ids = set(QUESTION_ID.findall(question))
        if ids & answered:
            problems.append(f"{BLOCKED}「{name}」的 {'、'.join(sorted(ids & answered))} 已在節首補記回答："
                            "補上結論（察覺表、衝突表或沒有衝突的候選）並刪掉這一列")
        compact = re.sub(r"\s+", "", question)
        if ids:
            hit = any(ids & set(QUESTION_ID.findall(f)) for f in blocked_findings)
        else:
            hit = any(compact in re.sub(r"\s+", "", f) or name in f for f in blocked_findings)
        if not hit:
            problems.append(f"{BLOCKED}「{name}」沒有對到本步的發現裡的 `Ⓒ前-2`：每個被擋住的候選，發現欄寫出同一個需求問題"
                            "（或它的 Q#），發現類型 `Ⓒ前-2`")
    for finding in blocked_findings:
        if word := MODEL_QUESTION.search(finding):
            problems.append(f"`Ⓒ前-2` 的發現「{finding[:40]}…」問的是模型判斷（「{word.group(0)}」）：寫成需求問題")
        elif not QUESTION_ID.search(finding) and not ("？" in finding or "?" in finding):
            problems.append(f"`Ⓒ前-2` 的發現「{finding[:40]}…」要附上要問的需求問題（原文 S#、原文沒寫的、可選的答案），或寫出它的 Q#")
    return problems


def on_base(token: str, base: dict) -> bool:
    """token 是底圖上的類別，或底圖上某個類別的操作（類別.操作）。"""
    cls, _, op = token.partition(".")
    if cls not in base["classes"]:
        return False
    return not op or base["classes"][cls]["members"].get(op, {}).get("kind") == "operation"


def conflict_elements(n: str, rows, table, base) -> set[str]:
    """這組衝突的衝突點（衝突表的衝突點欄）與 Context（衝突點的類別、察覺表這組 Force 寫到的類別）在底圖上的元素。

    除了類別與 `類別.操作`，也收衝突點欄寫到的操作的單獨名稱（衝突點是 `DrinkInstruction.getText` 時收 `getText`）。
    """
    found = set()
    for token in IDENT.findall(" ".join(a or b for a, b in SPAN.findall(table[n][1]))):
        found.add(token)
        found.add(token.split(".", 1)[0])
    for row in rows:
        if row["conflict"] == n:
            idents, _ = spans(" ".join(row["raw"][1:]))
            found.update(i for i in idents if i in base["classes"])
    elements = {token for token in found if on_base(token, base)}
    return elements | {token.split(".", 1)[1] for token in elements if "." in token}


def check_extensibility(rows, table, design_reqs, base):
    problems = []
    need_problem = set()
    for row in rows:
        main, _ = split_class(row["class"])
        if not main.startswith("擴充性"):
            continue
        need_problem.add(row["conflict"])
        cited = DESIGN_REQ.findall(row["source"])
        if not cited:
            problems.append(f"衝突 {row['conflict']} 的擴充性 Force 出處要寫「設計需求 S#」，現在是「{row['source']}」")
            continue
        if design_reqs is not None:
            numbers = set().union(*(scan.sentence_numbers(scan.TOKEN.findall(c)) for c in cited))
            outside = sorted(numbers - design_reqs)
            if outside:
                problems.append(f"衝突 {row['conflict']} 寫的設計需求 {'、'.join(f'S{n}' for n in outside)} 不在 OOA 紀錄的設計需求裡")
    for n in sorted(need_problem, key=lambda x: int(x or 0)):
        if n not in table or PROBLEM_EXEMPT.search(table[n][2]):
            continue
        allowed = conflict_elements(n, rows, table, base)
        cited = {token for span in SPAN.findall(table[n][2]) for token in IDENT.findall(span[0])}
        if not cited & allowed:
            hint = f"可引用的有 {'、'.join(f'`{t}`' for t in sorted(allowed))}" if allowed else \
                "衝突點欄與察覺表都沒有寫到底圖上的元素，先在衝突點欄寫出 `類別.操作`"
            got = f"現在引用的是 {'、'.join(f'`{t}`' for t in sorted(cited))}，" if cited else "現在沒有以反引號引用任何元素，"
            problems.append(f"衝突 {n} 的 Problem 要寫出現在的設計做不到之處：以反引號引用至少一個這組衝突的衝突點或 Context "
                            f"在底圖上的元素（類別、`類別.操作`，或衝突點的操作名），並寫出擴充時那裡要怎麼改；{got}{hint}。"
                            "已由 Ⓑ 化解寫「已由 Ⓑ 的 R# 化解」，需求已滿足卻經使用者同意保留時寫「超出原始規格，經使用者同意」")
    for n, row in sorted(table.items(), key=lambda item: int(item[0] or 0)):
        if len(row) > 2 and (word := SPECULATION.search(row[2])):
            problems.append(f"衝突 {n} 的 Problem 有推測的「{word.group(0)}」：Problem 由本衝突的 Forces 推出，"
                            "寫出它們在衝突點上怎麼拉扯，不寫 Forces 沒有帶進來的推測")
    return problems


def concluded_sentences(round_: dict, cards: dict) -> set[tuple[str, int]]:
    """「沒有衝突的候選」與「被擋住的候選」以「」引出的句型片段，對到的 (卡, 第幾句)：那一句已經寫了結論或被擋住。"""
    found = set()
    for name in ("沒有衝突的候選", BLOCKED):
        for row in scan.table_rows(round_, name):
            for quote in QUOTE.findall(" ".join(row[1:])):
                q = normalize(quote, FORCE_PH)
                if len(q) < 4:
                    continue
                found |= {(card, i) for card, c in cards.items() for i, s in enumerate(c["sentences"]) if q in s["norm"]}
    return found


def check_cards(rows, cards, round_=None):
    problems = []
    concluded = concluded_sentences(round_, cards) if round_ is not None else set()
    for row in rows:
        if not row["matches"] and (label := is_bar_label(row["force"], cards)):
            problems.append(f"衝突 {row['conflict']} 把色條的標籤「{label}」當成 Force：色條上的字只寫在分類欄")
    by_conflict: dict[str, dict[str, set[int]]] = {}
    for row in rows:
        if row["card"]:
            used = by_conflict.setdefault(row["conflict"], {}).setdefault(row["card"], set())
            used.update(i for name, i in row["matches"] if name == row["card"])
    for n, used in by_conflict.items():
        for name, indexes in used.items():
            missing = [cards[name]["sentences"][i]["name"] for i in range(len(cards[name]["sentences"]))
                       if i not in indexes and (name, i) not in concluded]
            if missing:
                problems.append(f"衝突 {n} 用到 {name} 的句型，卻沒有列出它的 {'、'.join(missing)}：卡上每一句都要試，填得上就列成 Force；"
                                f"填不出來寫進沒有衝突的候選、被需求問題擋住寫進{BLOCKED}，都要用「」引出那一段句型")
    if round_ is not None:
        problems += check_candidate_cards(round_, cards)
    return problems


SUBITEM = re.compile(r"\((\d)\)")


def sentence_parts(sentence: dict) -> list[tuple[str, str]]:
    """一句句型要分別交代的部分：有 (1)、(2) 分項時每一項各一部分，否則整句一部分。回傳 [(部分名稱, 正規化文字)]。"""
    pieces = SUBITEM.split(sentence["norm"])
    if len(pieces) < 3:
        return [(sentence["name"], sentence["norm"])]
    return [(f"{sentence['name']} ({pieces[k]})", pieces[k + 1]) for k in range(1, len(pieces) - 1, 2)]


def covers(quote: str, part_name: str, part_norm: str, sentence_norm: str) -> bool:
    """引文涵蓋這一部分：整句沒有分項時引文是句子的一段；有分項時引文含該分項的編號，或是該分項文字的一段。"""
    if quote not in sentence_norm:
        return False
    marker = re.search(r"\((\d)\)$", part_name)
    if not marker:
        return True
    return f"({marker.group(1)})" in quote or quote in part_norm


def check_candidate_cards(round_: dict, cards: dict) -> list[str]:
    """沒有衝突的候選與被擋住的候選：候選欄括號裡寫的每張卡，每一句（有分項時每一項）都要在同一個候選的列裡用「」引到。
    「同上」的列沿用上一列的引文；寫明第幾輪已判定的列不檢查；寫「見衝突 n」的列，衝突 n 在察覺表列成 Force 的句子算已交代。"""
    in_conflict: dict[str, set[tuple[str, int]]] = {}
    for force in force_rows(round_):
        if force["conflict"]:
            in_conflict.setdefault(force["conflict"], set()).update(matches(force["force"], cards))
    problems, quotes_by_candidate, cards_by_candidate, listed_by_candidate, previous = [], {}, {}, {}, []
    for name in ("沒有衝突的候選", BLOCKED):
        for row in scan.table_rows(round_, name):
            if not row or not row[0].strip():
                continue
            rest = " ".join(row[1:])
            if re.search(r"第 \d+(?:[–-]\d+)? 輪", rest) and not QUOTE.search(rest):
                continue
            candidate = row[0].strip()
            named = set()
            for inner in re.findall(r"（([^（）]*)）", candidate):
                named |= {c.strip() for c in re.split(r"[、,，＋+]", inner) if c.strip() in cards}
            quotes = [q for q in (normalize(x, FORCE_PH) for x in QUOTE.findall(rest)) if len(q) >= 4]
            if rest.strip().startswith("同上"):
                quotes = quotes or previous
            previous = quotes
            cards_by_candidate.setdefault(candidate, set()).update(named)
            quotes_by_candidate.setdefault(candidate, []).extend(quotes)
            for n in re.findall(r"見衝突\s*(\d+)", rest):
                listed_by_candidate.setdefault(candidate, set()).update(in_conflict.get(n, set()))
    for candidate, named in cards_by_candidate.items():
        quotes = quotes_by_candidate.get(candidate, [])
        listed = listed_by_candidate.get(candidate, set())
        for card in sorted(named):
            missing = [part for i, s in enumerate(cards[card]["sentences"]) for part, norm in sentence_parts(s)
                       if (card, i) not in listed and not any(covers(q, part, norm, s["norm"]) for q in quotes)]
            if missing:
                problems.append(f"候選「{candidate}」試了 {card}，卻沒有交代它的 {'、'.join(missing)}：用到一張卡就試它的每一句，"
                                "有 (1)、(2) 分項時每一項都要試；每一部分都用「」引出填不出來的那一段，或寫進察覺表、被擋住的候選（察覺判準 Rule 7）")
    return problems


# ===== 衝突圖 =====
FORCE_RECT = re.compile(r'^rectangle\s+"(.*)"\s+<<force>>\s+as\s+(\w+)\s*$')
POINT_NOTE = re.compile(r'^note\s+"(.*)"\s+as\s+(\w+)\s*(#\w+)?\s*$')
POINT_LINK = re.compile(r"^(\w+)\s*\.\.\s*(\w+)::(\w+)\s*$")
ARROW_LINE = re.compile(r"^(\w+)\s*(\S*->|\S*-)\s*(\w+)\s*$")
PROBLEM_TITLE = re.compile(r"^\s*(?:<[^>]*>)*\s*Problem（衝突 (\d+)）")
PROBLEM_LINK = re.compile(r"^(\w+)\s*\.\.\s*(\w+)\s*$")


def parse_diagram(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    forces, points, problem_notes = {}, {}, {}
    for raw in lines:
        line = raw.strip()
        if match := FORCE_RECT.match(line):
            forces[match.group(2)] = match.group(1)
        elif match := POINT_NOTE.match(line):
            note = {"text": match.group(1), "color": (match.group(3) or "").upper(), "links": []}
            if title := PROBLEM_TITLE.match(match.group(1)):
                note["conflict"] = title.group(1)
                problem_notes[match.group(2)] = note
            else:
                points[match.group(2)] = note
    ids = set(forces) | set(points) | set(problem_notes)
    rest, arrows, layout = [], [], []
    for raw in lines:
        line = raw.strip()
        if FORCE_RECT.match(line) or POINT_NOTE.match(line):
            continue
        first = re.match(r"^(\w+)\b", line)
        if first and first.group(1) in problem_notes and (match := PROBLEM_LINK.match(line)):
            problem_notes[match.group(1)]["links"].append(match.group(2))
            continue
        if first and first.group(1) in ids:
            if match := POINT_LINK.match(line):
                points[match.group(1)]["links"].append((match.group(2), match.group(3)))
            elif "[hidden]" in line:
                layout.append(line)
            elif match := ARROW_LINE.match(line):
                arrows.append({"src": match.group(1), "arrow": match.group(2), "dst": match.group(3), "text": line})
            else:
                rest.append(raw)
            continue
        rest.append(raw)
    model = scan.parse_lines(rest)
    return {"lines": lines, "forces": forces, "points": points, "problem_notes": problem_notes, "arrows": arrows,
            "model": model}


def label_parts(label: str) -> dict:
    segments = label.split("\\n")
    colors = COLOR_TAG.findall(label)
    header = TAG.sub("", segments[0]).strip()
    body = [TAG.sub("", s).strip() for s in segments[1:] if "<color:gray>" not in s]
    source = [TAG.sub("", s).strip() for s in segments[1:] if "<color:gray>" in s]
    match = re.match(r"^Force（衝突 (\d+)）－(.+)$", header)
    return {"conflict": match.group(1) if match else None, "class": match.group(2).strip() if match else None,
            "header": header, "body": "".join(body), "source": " ".join(source), "colors": colors}


def check_points(diagram, table):
    problems = []
    model = diagram["model"]
    hit = {a["dst"] for a in diagram["arrows"] if a["src"] in diagram["forces"]}
    for pid, point in diagram["points"].items():
        title = re.search(r"✕ 衝突點 (\d+)：([^<\\]*)", point["text"])
        if not title:
            problems.append(f"附註 {pid} 的第一行要標「✕ 衝突點 n：類別.操作」")
            continue
        if not point["links"]:
            problems.append(f"衝突點 {pid}（衝突 {title.group(1)}）沒有以虛線連到操作：加一行 `{pid} .. 類別::操作`")
        for cls, op in point["links"]:
            members = model["classes"].get(cls, {}).get("members", {})
            if members.get(op, {}).get("kind") != "operation":
                problems.append(f"衝突點 {pid} 連到的 {cls}::{op} 不是圖上存在的操作")
            elif op not in title.group(2):
                problems.append(f"衝突點 {pid} 的標題「{title.group(2).strip()}」要寫出它連到的操作 {op}")
            if (cls, op) in model["op_notes"]:
                problems.append(f"{cls}::{op} 的行為已畫成衝突點 {pid}，底圖上對應的附註要拿掉")
        if pid not in hit:
            problems.append(f"衝突點 {pid} 沒有被任何 Force 的箭頭射到")
    for a in diagram["arrows"]:
        if a["src"] in diagram["forces"] and a["dst"] not in diagram["points"] and a["dst"] not in model["classes"]:
            problems.append(f"Force 的箭頭 {a['text']} 要射進衝突點附註或類別")
    for n in table:
        targets = {a["dst"] for a in diagram["arrows"] if a["src"] in diagram["forces"]
                   and label_parts(diagram["forces"][a["src"]])["conflict"] == n}
        if not targets:
            problems.append(f"衝突 {n} 在圖上沒有衝突點：行為上的衝突畫成紅底附註，結構上的衝突讓箭頭射進類別")
        for t in targets:
            if t in diagram["points"]:
                title = re.search(r"✕ 衝突點 (\d+)", diagram["points"][t]["text"])
                if title and title.group(1) != n:
                    problems.append(f"衝突 {n} 的 Force 射進了衝突點 {title.group(1)} 的附註 {t}")
    return problems


def check_force_labels(diagram, rows, table, prior):
    problems = []
    record = {}
    for row in rows:
        record.setdefault(row["conflict"], []).append(row)
    for row in prior["rows"]:
        if row["conflict"] in prior["table"] and row["conflict"] not in table:
            record.setdefault(row["conflict"], []).append(row)
    drawn: dict[str, int] = {}
    with_arrow = {a["src"] for a in diagram["arrows"]}
    for fid, label in diagram["forces"].items():
        parts = label_parts(label)
        if parts["conflict"] is None:
            problems.append(f"Force {fid} 的第一行要是粗體「Force（衝突 n）－<分類>」，現在是「{parts['header']}」")
            continue
        n = parts["conflict"]
        drawn[n] = drawn.get(n, 0) + 1
        if n not in table and n not in prior["table"]:
            where = f"也不在上一輪（第 {prior['number']} 輪）的衝突表" if prior["number"] else ""
            problems.append(f"Force {fid} 標的衝突 {n} 不在這一輪的衝突表{('，' + where) if where else ''}："
                            "化解檢視只畫上一輪的 Force")
            continue
        body = re.sub(r"\s+", "", parts["body"])
        same = [r for r in record.get(n, []) if re.sub(r"\s+", "", r["force"]) == body]
        if not same:
            problems.append(f"Force {fid} 的內文和察覺表衝突 {n} 的任何一個 Force 都不同：內文照察覺表的句型寫")
        elif not any(split_class(r["class"])[0] == parts["class"] for r in same):
            problems.append(f"Force {fid} 的分類「{parts['class']}」和察覺表的「{split_class(same[0]['class'])[0]}」不同")
        if not parts["source"].startswith("出處："):
            problems.append(f"Force {fid} 最後要用灰色小字寫「出處：…」")
        if fid not in with_arrow:
            problems.append(f"Force {fid} 沒有射向衝突點的箭頭")
    for n, rs in record.items():
        if n in table and drawn.get(n, 0) != len(rs):
            problems.append(f"衝突 {n} 在察覺表有 {len(rs)} 個 Force，圖上畫了 {drawn.get(n, 0)} 個：每個 Force 一支箭頭")
    return problems


def plain(text: str) -> str:
    """比對附註與紀錄用：去掉標籤、斷行、反引號與空白。"""
    return re.sub(r"\s+", "", TAG.sub("", text.replace("\\n", "")).replace("`", ""))


def check_problem_notes(diagram, table, prior):
    """每組衝突一則 Problem 附註（便條紙，不另上底色），內文照衝突表的 Problem，以虛線連到這組衝突的衝突點或結構上的衝突點類別。"""
    problems = []
    by_conflict: dict[str, list[str]] = {}
    for pid, note in diagram["problem_notes"].items():
        by_conflict.setdefault(note["conflict"], []).append(pid)
    for n in sorted(table, key=int):
        if n not in by_conflict:
            problems.append(f"衝突 {n} 沒有 Problem 附註：加一則 note \"<b>Problem（衝突 {n}）</b>\\n<衝突表的 Problem>\" as P{n}，"
                            f"再以 `P{n} .. <衝突點附註或類別>` 連到衝突點")
        elif len(by_conflict[n]) > 1:
            problems.append(f"衝突 {n} 有 {len(by_conflict[n])} 則 Problem 附註（{'、'.join(by_conflict[n])}）：每組衝突只寫一則")
    force_targets: dict[str, set[str]] = {}
    for a in diagram["arrows"]:
        if a["src"] in diagram["forces"]:
            n = label_parts(diagram["forces"][a["src"]])["conflict"]
            force_targets.setdefault(n, set()).add(a["dst"])
    for pid, note in diagram["problem_notes"].items():
        n = note["conflict"]
        source = table.get(n) or prior["table"].get(n)
        if source is None:
            problems.append(f"Problem 附註 {pid} 標的衝突 {n} 不在這一輪或上一輪的衝突表")
            continue
        body = plain(re.sub(r"^.*?Problem（衝突 \d+）[^\\]*", "", note["text"], count=1))
        if body != plain(source[2]):
            problems.append(f"Problem 附註 {pid} 的內文要逐字照衝突表衝突 {n} 的 Problem（可以斷行），現在不同")
        if note["color"]:
            problems.append(f"Problem 附註 {pid} 是便條紙，不另上底色（現在是 {note['color']}）：紅底只給衝突點附註")
        if not note["links"]:
            problems.append(f"Problem 附註 {pid} 沒有以虛線連到衝突點：加一行 `{pid} .. <衝突點附註或類別>`")
        for target in note["links"]:
            if target not in force_targets.get(n, set()):
                problems.append(f"Problem 附註 {pid} 連到的 {target} 不是衝突 {n} 的 Force 射進的衝突點")
    return problems


def check_resolution_view(diagram, table, prior, produced):
    """化解檢視：上一輪的 Force 全部畫成綠色，射進新版上標著那個 C# 的 «C# 角色» 類別；「產生」寫出化解檢視。"""
    problems = []
    prior_forces = {fid: label_parts(label) for fid, label in diagram["forces"].items()
                    if label_parts(label)["conflict"] in prior["table"] and label_parts(label)["conflict"] not in table}
    wants_view = RESOLUTION_VIEW in produced
    if prior_forces and not wants_view:
        problems.append(f"圖上畫了上一輪的 Force（{'、'.join(sorted(prior_forces))}），「產生」要寫出「{RESOLUTION_VIEW}」")
    if not wants_view:
        return problems
    if not prior["table"]:
        problems.append(f"「產生」寫了{RESOLUTION_VIEW}，但上一輪沒有衝突：化解檢視畫的是上一輪的 Force")
        return problems
    counts: dict[str, int] = {}
    for parts in prior_forces.values():
        counts[parts["conflict"]] = counts.get(parts["conflict"], 0) + 1
    wanted: dict[str, int] = {}
    for row in prior["rows"]:
        if row["conflict"] in prior["table"]:
            wanted[row["conflict"]] = wanted.get(row["conflict"], 0) + 1
    for n in sorted(wanted, key=int):
        if counts.get(n, 0) != wanted[n]:
            problems.append(f"化解檢視：上一輪的衝突 {n} 有 {wanted[n]} 個 Force，圖上畫了 {counts.get(n, 0)} 個：上一輪的 Force 全部改綠色畫上")
    classes = diagram["model"]["classes"]
    for fid, parts in prior_forces.items():
        n = parts["conflict"]
        dsts = [a["dst"] for a in diagram["arrows"] if a["src"] == fid]
        for dst in dsts:
            if dst not in classes:
                problems.append(f"化解檢視的 Force {fid}（衝突 {n}）要射進新版的 «C{n} 角色» 類別，現在射進 {dst}")
            elif f"C{n}" not in classes[dst].get("cards", []):
                problems.append(f"化解檢視的 Force {fid}（衝突 {n}）射進的 {dst} 沒有標 «C{n} …»：射進套 C{n} 產生的角色類別")
    return problems






def scan_index(model: dict) -> dict:
    index = {}
    for name, cls in model["classes"].items():
        index[name] = cls["header_line"]
        for member, info in cls["members"].items():
            index[f"{name}.{member}"] = info["decl"]
    for relation in model["relations"]:
        if not relation["hidden"]:
            index[relation["key"]] = relation["text"]
    return index


def check_format(diagram, path: Path, base, base_path: Path, base_version, table, prior_table, plantuml):
    problems = []
    lines = diagram["lines"]
    if not lines or not lines[0].startswith("@startuml"):
        problems.append("第 1 行要是 @startuml <檔名>，註解寫在下面")
    name = lines[0][len("@startuml"):].strip() if lines else ""
    if name != path.stem:
        problems.append(f"@startuml 的名稱 {name or '（空）'} 要和檔名 {path.stem} 相同")
    match = re.fullmatch(r"ood-.+-v(\d+)-forces", path.stem)
    if not match:
        problems.append(f"檔名要是 ood-<主題>-v<n>-forces.puml，現在是 {path.name}")
    elif base_version is not None and int(match.group(1)) != base_version:
        problems.append(f"衝突圖畫在總版本 v{base_version} 上，檔名的版號要是 v{base_version}")
    text = "\n".join(lines)
    if "!pragma layout smetana" not in text:
        problems.append("要寫 !pragma layout smetana")
    if not re.search(r"^\s*allowmixing\s*$", text, re.MULTILINE):
        problems.append("Force 標籤用 rectangle，要寫 allowmixing")
    if not any(f"底圖：{base_path.name}" in h for h in diagram["model"]["header"]):
        problems.append(f"檔頭要有一則註解寫「底圖：{base_path.name}」")
    for a in diagram["arrows"]:
        if a["src"] in diagram["forces"]:
            if "down" not in a["arrow"] or re.search(r"left|right|up", a["arrow"]):
                problems.append(f"Force 的箭頭只用 down：{a['text']}")
            colors = re.findall(r"#(\w+)", a["arrow"])
            if not colors or any(c.lower() not in ("red", "green") for c in colors):
                problems.append(f"Force 的箭頭顏色只用 #red 或 #green：{a['text']}")
    # 底圖的關係照抄（方向也照抄，由後段的逐字比對負責）；方向限制只管 Force 箭頭與底圖沒有的可見線。
    # 沒有底圖時分不出哪些線是照抄的，就不檢查。
    if base is not None:
        base_keys = {r["key"] for r in base["relations"] if not r["hidden"]}
        for r in diagram["model"]["relations"]:
            if not r["hidden"] and r["key"] not in base_keys and re.search(r"left|right|up", r["arrow"]):
                problems.append(f"底圖沒有的線只用 down，左右順序用隱藏線固定：{r['text']}")
    for fid, label in diagram["forces"].items():
        parts = label_parts(label)
        bad = [c for c in parts["colors"] if c.lower() not in ("red", "green", "gray")]
        if bad:
            problems.append(f"Force {fid} 的顏色只用 red、green（出處用 gray），現在有 {'、'.join(bad)}")
        if parts["conflict"] in table or parts["conflict"] in prior_table:
            if parts["conflict"] in table:
                resolved = bool(RESOLVED_BY_B.search(table[parts["conflict"]][2]))
                why = "已由 Ⓑ 化解" if resolved else "尚未化解"
            else:
                resolved, why = True, "上一輪的衝突已由套用的 Form 化解（化解檢視）"
            want = "green" if resolved else "red"
            colors = {c.lower() for c in parts["colors"]} - {"gray"}
            arrow_colors = {c.lower() for a in diagram["arrows"] if a["src"] == fid for c in re.findall(r"#(\w+)", a["arrow"])}
            if colors - {want} or arrow_colors - {want}:
                problems.append(f"Force {fid}（衝突 {parts['conflict']}）要用{'綠' if resolved else '紅'}色：{why}")
    for pid, point in diagram["points"].items():
        if point["color"] != "#FFE4E4":
            problems.append(f"衝突點附註 {pid} 要用紅底 #FFE4E4，現在是 {point['color'] or '（沒有）'}")
    if base is not None:
        old, new = scan_index(base), scan_index(diagram["model"])
        for key in sorted(set(old) - set(new)):
            problems.append(f"底圖的 {key} 在衝突圖上不見了：類別、成員、關係都沿用底圖")
        for key in sorted(set(new) - set(old)):
            problems.append(f"衝突圖多了底圖沒有的 {key}：衝突圖不改圖，只標出衝突")
        targets = {a["dst"] for a in diagram["arrows"] if a["src"] in diagram["forces"]}
        for key in sorted(set(old) & set(new)):
            if key in targets and re.sub(r"\s*#\w+", "", old[key]) == re.sub(r"\s*#\w+", "", new[key]):
                continue
            if old[key] != new[key]:
                problems.append(f"{key} 和底圖寫法不同：底圖是「{old[key]}」，衝突圖是「{new[key]}」")
        point_ops = {link for p in diagram["points"].values() for link in p["links"]}
        for key in sorted(set(base["op_notes"]) - set(diagram["model"]["op_notes"]) - point_ops):
            problems.append(f"底圖 {key[0]}::{key[1]} 的行為附註不見了：不是衝突點的附註沿用底圖")
    problems += [f"認不得的行：{line}（請改成類別、成員、線、附註、Force 標籤或衝突點附註的寫法）"
                 for line in diagram["model"]["unparsed"]]
    problems += check_plantuml(path, plantuml)
    return problems


PLANTUML_EXTENSION_GLOBS = (".vscode/extensions/jebbs.plantuml-*/plantuml.jar", ".cursor/extensions/jebbs.plantuml-*/plantuml.jar")
UNVERIFIED = "未驗證"


def extension_version(jar: Path) -> tuple[int, ...]:
    match = re.search(r"jebbs\.plantuml-(\d+(?:\.\d+)*)", jar.parent.name)
    return tuple(int(n) for n in match.group(1).split(".")) if match else ()


def find_plantuml(explicit: str | None) -> tuple[list[str] | None, str]:
    """依序找 PlantUML：--plantuml-jar → 環境變數 PLANTUML_JAR → PATH 上的 plantuml → VS Code／Cursor 擴充套件
    jebbs.plantuml-* 附的 plantuml.jar（取版本最新）。回傳 (指令前綴, 來源說明)；找不到時指令前綴為 None。"""
    env = os.environ.get("PLANTUML_JAR")
    if explicit:
        target, source = explicit, "--plantuml-jar"
    elif env:
        target, source = env, "環境變數 PLANTUML_JAR"
    elif exe := shutil.which("plantuml"):
        return [exe], f"PATH 上的 {exe}"
    else:
        jars = [jar for pattern in PLANTUML_EXTENSION_GLOBS for jar in Path.home().glob(pattern) if jar.is_file()]
        if not jars:
            return None, ("找不到 PlantUML：請以 --plantuml-jar 或環境變數 PLANTUML_JAR 指定 plantuml.jar，"
                          "或把 plantuml 放上 PATH，或安裝 VS Code／Cursor 的 PlantUML 擴充套件（jebbs.plantuml）")
        target = str(max(jars, key=extension_version))
        source = "擴充套件附的 plantuml.jar"
    if not Path(target).is_file() and not shutil.which(target):
        return None, f"{source} 指到的 {target} 不存在：請改成 plantuml.jar 或 plantuml 執行檔的實際路徑"
    if not target.lower().endswith(".jar"):
        return [shutil.which(target) or target], f"{source}（{target}）"
    java = shutil.which("java")
    if java is None:
        return None, f"找不到 java：{source}（{target}）需要 Java 才能執行，請安裝 Java 或把 java 放上 PATH"
    return [java, "-jar", target], f"{source}（{target}）"


def check_plantuml(path: Path, plantuml: list[str] | None):
    if plantuml is None:
        return [f"{UNVERIFIED}：沒有 PlantUML 可以編譯衝突圖，這一項不算通過（見 warnings 的原因）"]
    with tempfile.TemporaryDirectory() as out_dir:
        completed = subprocess.run(plantuml + ["-charset", "UTF-8", "-tsvg", "-o", out_dir, str(path.resolve())],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
        svgs = list(Path(out_dir).glob("*.svg"))
        if completed.returncode != 0 or not svgs:
            return [f"PlantUML 編譯失敗：{(completed.stderr or completed.stdout).strip()[:500]}"]
        problems = []
        for svg in svgs:
            match = re.search(r'<svg[^>]*\bwidth="(\d+)px"', svg.read_text(encoding="utf-8", errors="replace"))
            if match and int(match.group(1)) > MAX_WIDTH:
                problems.append(f"{svg.stem} 寬 {match.group(1)} 像素，超過 {MAX_WIDTH}：Force 標籤拆行、調小 nodesep 或用隱藏線往下疊")
        return problems


# ===== 再看一次 =====
def spans(text: str) -> tuple[set[str], list[str]]:
    raw = [a or b for a, b in SPAN.findall(text)]
    idents = set()
    for item in raw:
        for token in IDENT.findall(item):
            idents.add(token)
            idents.update(token.split("."))
    return idents, raw


def check_rescan(round_, rows, scanned, recheck):
    problems = []
    texts = [" ".join(r["raw"]) for r in rows] + [" ".join(r) for name in ("沒有衝突的候選", BLOCKED)
                                                  for r in scan.table_rows(round_, name)]
    parsed = [spans(t) for t in texts]
    for target in scanned["row1"]:
        if not any(target["operation"] in ids or set(target["classes"]) <= ids for ids, _ in parsed):
            problems.append(f"掃描表第 1 列的目標 {target['id']}（{'、'.join(target['classes'])}，{'、'.join(target['cards'])}）沒有交代："
                            f"在察覺表或「沒有衝突的候選」寫出 `{target['operation']}`")
    for target in scanned["row4"]:
        if not any(any(target["id"] in s for s in raw) or {target["class"], target["operation"]} <= ids for ids, raw in parsed):
            problems.append(f"掃描表第 4 列的目標 {target['id']}（{'、'.join(target['cards'])}）沒有交代："
                            f"在察覺表或「沒有衝突的候選」寫出 `{target['id']}`")
    rechecked = scan.table_rows(round_, "重核既有的 Force")
    for item in recheck:
        if item["kind"] == "force":
            pattern = re.compile(rf"衝突 {item['conflict']}(?!\d)")
            row = next((r for r in rechecked if r and pattern.search(r[0])), None)
        else:
            row = next((r for r in rechecked if r and item["id"] in r[0]), None)
        changed = "、".join(f"S{n}" for n in item["changed"])
        if row is None:
            problems.append(f"第 {item['round']} 輪的「{item['id']}」出處含被改動的 {changed}，重核表沒有它")
        elif len(row) < 3 or not row[2].strip():
            problems.append(f"重核表的「{row[0]}」沒有寫重核結果")
    return problems


def check_record(rounds, target, base_path, base_version, diagram_path, table):
    problems = []
    numbers = [r["number"] for r in rounds]
    if numbers != list(range(1, len(rounds) + 1)):
        problems.append(f"紀錄的輪次要從第 1 輪連續往下，現在是 {'、'.join(map(str, numbers))}：舊的節不改寫，新的發現接續編號")
    expected_next, previous_version = 1, 0
    for r in rounds:
        if r["number"] > target["number"]:
            break
        tag = f"第 {r['number']} 輪"
        main_bullets = [b for b in r["bullets"] if b != "補記"]
        if main_bullets != BULLETS or (r["addenda"] and r["bullets"][:len(BULLETS)] != BULLETS):
            problems.append(f"{tag}的節首要依序寫 {'、'.join(BULLETS)}（補記寫在它們之後），"
                            f"現在是 {'、'.join(r['bullets']) or '（沒有）'}")
        if r.get("late_bullets"):
            problems.append(f"{tag}的 {'、'.join(r['late_bullets'])} 寫在小節裡：節首的項目（含補記）寫在第一個小節之前")
        for text in r["addenda"]:
            if not ADDENDUM.match(text):
                problems.append(f"{tag}的補記要寫成「- 補記：<Q#> 回答後補（YYYY-MM-DD）」，現在是「{text}」："
                                "補記只限本輪被需求問題擋住的候選")
        changed = r["values"].get("被改動的句子", "")
        has_changed = changed != "無"
        if r["number"] == 1 and has_changed:
            problems.append("第 1 輪的「被改動的句子」寫「無」：還沒有既有的 Force 要重核")
        if has_changed and not scan.changed_of(changed):
            problems.append(f"{tag}的「被改動的句子」要寫 S#，或寫「無」，現在是「{changed}」")
        expected_h3 = (["重核既有的 Force"] if has_changed else []) + ["察覺表", "衝突表", "沒有衝突的候選", BLOCKED, "本步的發現"]
        if r["h3"] != expected_h3:
            problems.append(f"{tag}的小節要依序是 {'、'.join(expected_h3)}，現在是 {'、'.join(r['h3'])}")
        for name in r["h3"]:
            rows = r["tables"].get(name, [])
            if name in TABLE_HEADERS and (not rows or rows[0] != TABLE_HEADERS[name]):
                problems.append(f"{tag}的「{name}」要保留表頭 | {' | '.join(TABLE_HEADERS[name])} |，沒有內容也不能省略")
        version = re.search(r"v(\d+)", r["values"].get("看的是", ""))
        if not version:
            problems.append(f"{tag}的「看的是」要寫總版本與檔名，例如「總版本 v<n> `ood-<主題>-v<n>.puml`」")
        else:
            if int(version.group(1)) < previous_version:
                problems.append(f"{tag}看的是 v{version.group(1)}，比前一輪的 v{previous_version} 舊：每一輪以最新的總版本為底")
            previous_version = int(version.group(1))
        conflicts = sorted({int(n) for n in conflicts_table(r)})
        if conflicts and conflicts != list(range(expected_next, expected_next + len(conflicts))):
            problems.append(f"{tag}的衝突編號要從 {expected_next} 接續往下，現在是 {'、'.join(map(str, conflicts))}")
        expected_next = max(conflicts + [expected_next - 1]) + 1
    values = target["values"]
    if base_path.name not in values.get("看的是", "") or (base_version is not None and f"v{base_version}" not in values.get("看的是", "")):
        problems.append(f"第 {target['number']} 輪的「看的是」要寫底圖 v{base_version} `{base_path.name}`")
    produced = values.get("產生", "")
    expected = diagram_path.name if diagram_path else None
    if table:
        if NO_DIAGRAM in produced or (expected and expected not in produced):
            problems.append(f"第 {target['number']} 輪有衝突，「產生」要寫「衝突圖 `{expected or 'ood-<主題>-v<n>-forces.puml'}`」")
    elif RESOLUTION_VIEW in produced:
        if not expected or expected not in produced:
            problems.append(f"第 {target['number']} 輪沒有衝突但畫了{RESOLUTION_VIEW}，「產生」要寫「{RESOLUTION_VIEW} "
                            f"`{expected or 'ood-<主題>-v<n>-forces.puml'}`（沒有衝突）」，並以 --diagram 傳入這張圖")
    elif produced != NO_DIAGRAM:
        problems.append(f"第 {target['number']} 輪沒有衝突，「產生」要寫「{NO_DIAGRAM}」；需求要求標示已化解的 Force 時寫"
                        f"「{RESOLUTION_VIEW} `ood-<主題>-v<n>-forces.puml`（沒有衝突）」")
    findings = findings_of(target)
    types = []
    for finding, kind in findings:
        types.append(kind)
        if kind not in FINDING_TYPES:
            problems.append(f"發現「{finding}」的發現類型「{kind}」不在代碼表上：只能寫 {'、'.join(FINDING_TYPES)} 其中一個代碼，"
                            "不寫下一步或去處（代碼對到哪一步由 ooad 決定）")
        if flow := FLOW_WORDS.search(finding):
            problems.append(f"發現「{finding}」寫了流程字樣「{flow.group(0)}」：發現欄只寫發現了什麼，下一步由 ooad 決定")
    blocked = scan.table_rows(target, BLOCKED)
    answered = addendum_questions(target)
    if not findings:
        problems.append("「本步的發現」沒有任何一列：每個發現寫一列，發現類型寫代碼表的代碼")
    elif table and "Ⓒ前-1" not in types:
        problems.append("衝突表有衝突，本步的發現要有一列發現類型 `Ⓒ前-1`「衝突表有衝突」")
    elif not table and "Ⓒ前-1" in types:
        problems.append("衝突表沒有衝突，發現類型不能是 `Ⓒ前-1`")
    if table and "Ⓒ前-3" in types:
        problems.append("衝突表有衝突，發現類型不能是 `Ⓒ前-3`「候選全部沒有衝突」")
    elif blocked and "Ⓒ前-3" in types:
        problems.append(f"還有{BLOCKED}，發現類型不能是 `Ⓒ前-3`「候選全部沒有衝突」：被擋住的候選還沒有結論")
    elif findings and not table and not blocked and "分流-7" not in types and "Ⓒ前-3" not in types \
            and (answered or "Ⓒ前-2" not in types):
        why = "補記後候選全部有了結論" if answered else "也沒有被擋住的候選或 `分流-7` 的發現"
        problems.append(f"衝突表沒有衝突，{why}：要有一列發現類型 `Ⓒ前-3`「候選全部沒有衝突」")
    if "Ⓒ前-2" in types and not blocked and not answered:
        problems.append(f"有 `Ⓒ前-2` 的發現，卻沒有{BLOCKED}也沒有補記：被需求問題擋住的候選寫進「{BLOCKED}」，"
                        "回答後在節首補記")
    blocked_findings = [f for f, kind in findings if kind == "Ⓒ前-2"]
    for q in sorted(answered):
        if not any(q in set(QUESTION_ID.findall(f)) for f in blocked_findings):
            problems.append(f"節首補記了 {q} 的回答，本步的發現卻沒有寫到 {q} 的 `Ⓒ前-2`：保留當時提出的需求問題")
    return problems


# ===== 其他輸入 =====
def parse_leftovers(path: Path, base_name: str) -> tuple[int, list[list[str]]] | None:
    """Ⓑ 精煉紀錄中，節首提到這張底圖的最後一輪的「留給 Ⓒ 的清單」。"""
    found, current, h3 = None, None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := re.match(r"^## 第 (\d+) 輪\s*$", line):
            current = {"number": int(match.group(1)), "head": [], "rows": []}
            h3 = None
            continue
        if current is None:
            continue
        if line.startswith("### "):
            h3 = line[4:].strip()
            continue
        if h3 is None:
            current["head"].append(line)
            if base_name in line and line.startswith(("- 看的是", "- 產生")):
                found = current
        elif h3 == "留給 Ⓒ 的清單" and line.startswith("|") and not set(line.strip()) <= set("|-: "):
            current["rows"].append(scan.cells_of(line))
    if found is None:
        return None
    return found["number"], found["rows"][1:]


def parse_design_requirements(path: Path) -> set[int]:
    numbers, inside = set(), False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            inside = "設計需求" in line
            continue
        if inside and line.startswith("|"):
            first = scan.cells_of(line)[0]
            numbers |= scan.sentence_numbers(scan.TOKEN.findall(first))
    return numbers


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 Ⓒ 前半的察覺紀錄與衝突圖。")
    parser.add_argument("record", help="察覺紀錄 ood-<主題>-forces.md")
    parser.add_argument("--base", required=True, help="受檢那一輪的底圖：總版本 ood-<主題>-v<n>.puml")
    parser.add_argument("--diagram", help="受檢那一輪的衝突圖 ood-<主題>-v<n>-forces.puml；那一輪有衝突，或「產生」寫了化解檢視時必填")
    parser.add_argument("--round", type=int, help="要檢查紀錄的第幾輪；預設最後一輪")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；底圖檔頭寫了新增的 C# 時必填")
    parser.add_argument("--refine-record", help="Ⓑ 的精煉紀錄 ood-<主題>-refine.md；有給時檢查「留給 Ⓒ 的清單」每一列都有結論")
    parser.add_argument("--ooa-record", help="OOA 紀錄；有給時檢查「設計需求 S#」都在 OOA 紀錄的設計需求裡")
    parser.add_argument("--plantuml-jar", help="plantuml.jar 或 plantuml 執行檔的路徑；未給時依序找環境變數 PLANTUML_JAR、PATH 上的 plantuml、"
                        "~/.vscode 或 ~/.cursor 擴充套件 jebbs.plantuml-* 附的 plantuml.jar（取版本最新）；都找不到時第 8 項標未驗證、不算通過")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="明確允許未驗證的編譯檢查不阻擋通過；輸出仍標未驗證。未給時任何未驗證都讓第 8 項不通過")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    for label, value in (("察覺紀錄", args.record), ("底圖", args.base), ("衝突圖", args.diagram), ("對照表", args.mapping),
                         ("精煉紀錄", args.refine_record), ("OOA 紀錄", args.ooa_record)):
        if value and not Path(value).is_file():
            print(f"錯誤：找不到{label} {value}，請確認路徑。", file=sys.stderr)
            return 1
    if not BASELINE.is_file():
        print(f"錯誤：找不到關鍵句型 {BASELINE}，skill 的 rules/baselines/ 不完整。", file=sys.stderr)
        return 1
    cards = parse_baseline(BASELINE)
    base_path = Path(args.base)
    base = scan.parse_blueprint(base_path)
    base_version, _ = scan.version_line(base)
    if base_version is None:
        print("錯誤：底圖檔頭沒有「' 總版本 v<n>：…」這一則註解。請傳入總版本藍圖 ood-<主題>-v<n>.puml。", file=sys.stderr)
        return 1
    rounds = scan.parse_record(Path(args.record))
    target = next((r for r in rounds if r["number"] == args.round), None) if args.round else (rounds[-1] if rounds else None)
    if target is None:
        print(f"錯誤：察覺紀錄沒有{'第 ' + str(args.round) + ' 輪' if args.round else '任何「## 第 n 輪」的節'}。", file=sys.stderr)
        return 1
    cards_new = scan.new_cards(base)
    mapping, error, warnings = scan.load_mapping(args.mapping, cards_new)
    if error:
        print(error, file=sys.stderr)
        return 1
    table = conflicts_table(target)
    diagram_path = Path(args.diagram) if args.diagram else None
    wants_view = RESOLUTION_VIEW in target["values"].get("產生", "")
    if (table or wants_view) and diagram_path is None:
        why = "有衝突" if table else f"的「產生」寫了{RESOLUTION_VIEW}"
        print(f"錯誤：第 {target['number']} 輪{why}，要以 --diagram 傳入衝突圖 ood-<主題>-v{base_version}-forces.puml。", file=sys.stderr)
        return 1
    rows = force_rows(target)
    resolve_cards(rows, cards)
    scanned = {"row1": scan.row1_targets(base, mapping, cards_new), "row4": scan.row4_targets(base, mapping, cards_new)}
    changed_text = target["values"].get("被改動的句子", "無")
    earlier = [r for r in rounds if r["number"] < target["number"]]
    recheck = scan.recheck_targets(earlier, scan.changed_of(changed_text)) if changed_text != "無" else []
    leftovers = parse_leftovers(Path(args.refine_record), base_path.name) if args.refine_record else None
    design_reqs = parse_design_requirements(Path(args.ooa_record)) if args.ooa_record else None
    previous = next((r for r in rounds if r["number"] == target["number"] - 1), None)
    prior = {"number": previous["number"] if previous else None,
             "table": conflicts_table(previous) if previous else {},
             "rows": force_rows(previous) if previous else []}
    diagram = parse_diagram(diagram_path) if diagram_path and (table or wants_view) else None
    skipped = ["這一輪沒有衝突，不畫衝突圖"] if diagram is None else None
    plantuml, plantuml_source = (None, "")
    if diagram is not None:
        plantuml, plantuml_source = find_plantuml(args.plantuml_jar)
        if plantuml is None:
            warnings = list(warnings) + [f"{UNVERIFIED}：{plantuml_source}"]
        else:
            print(f"PlantUML：{plantuml_source}", file=sys.stderr)
    checks = [
        (1, "Force 照關鍵句型逐字寫", check_verbatim(rows, cards)),
        (2, "每個 Force 有定位、分類、出處，分類與家族和句型所屬的卡一致", check_attributes(rows, cards)),
        (3, "每組衝突至少有兩個 Force", check_pairs(rows, table)),
        (4, "每個候選都有結論（被擋住的候選對到 Ⓒ前-2，只問需求），解方只寫模式名稱",
         check_conclusions(target, rows, table, cards, leftovers) + check_blocked(target, cards)),
        (5, "擴充性的出處是設計需求，衝突表寫出現在的設計為什麼做不到", check_extensibility(rows, table, design_reqs, base)),
        (6, "色條的標籤不當成 Force，用到一張卡就交代它的每一句", check_cards(rows, cards, target)),
        (7, "衝突點附註連到存在的操作並被箭頭射到，Force 標籤和察覺表一致，每組衝突一則 Problem 附註，化解檢視射進 «C# 角色»",
         None if diagram is None else check_points(diagram, table) + check_force_labels(diagram, rows, table, prior)
         + check_problem_notes(diagram, table, prior)
         + check_resolution_view(diagram, table, prior, target["values"].get("產生", ""))),
        (8, "衝突圖以底圖為底，格式正確、能編譯且寬度在 4096 以內",
         None if diagram is None else check_format(diagram, diagram_path, base, base_path, base_version, table, prior["table"],
                                                   plantuml)),
        (9, "掃描表第 1、4 列的目標與要重核的既有 Force 都有交代", check_rescan(target, rows, scanned, recheck)),
        (10, "紀錄的輪次、節首、小節、衝突編號與本步的發現", check_record(rounds, target, base_path, base_version, diagram_path, table)),
    ]
    result = []
    for no, name, problems in checks:
        if problems is None:
            result.append({"no": no, "check": name, "ok": True, "skipped": skipped[0], "problems": []})
        else:
            item = {"no": no, "check": name, "ok": not problems, "problems": problems}
            if no == 8 and plantuml is None:
                item["unverified"] = True
                if args.allow_unverified:
                    item["ok"] = not [p for p in problems if not p.startswith(UNVERIFIED)]
            result.append(item)
    for warning in warnings:
        print(warning, file=sys.stderr)
    unverified = [item["no"] for item in result if item.get("unverified")]
    if unverified:
        note = "（--allow-unverified：不阻擋通過）" if args.allow_unverified else \
            "（不算通過）"
        print(f"{UNVERIFIED}：第 {'、'.join(map(str, unverified))} 項的 PlantUML 編譯沒有執行{note}", file=sys.stderr)
    failed = [item for item in result if not item["ok"]]
    print(f"{len(result) - len(failed)}/{len(result)} 項通過", file=sys.stderr)
    print(json.dumps({"record": args.record, "round": target["number"], "base": args.base, "diagram": args.diagram,
                      "new_cards": sorted(cards_new, key=lambda c: int(c[1:])), "checks": result, "warnings": warnings,
                      "unverified": unverified, "allow_unverified": args.allow_unverified},
                     ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
