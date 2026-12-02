# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 Ⓒ 前半的察覺紀錄與衝突圖（只比到受檢的那一輪）：Force 照關鍵句型逐字、定位與分類和句型所屬的卡一致、
每組衝突至少兩個 Force、每個候選都有結論、擴充性的出處是設計需求或增量擴充（有起點快照時）且衝突表寫出現在的設計做不到之處、
色條的標籤不當成句型且用到一張卡就交代它的每一句、每組衝突一張衝突圖（使用者補充，2026-12-01）：衝突點附註連到存在的操作並被箭頭射到、
Force 標籤和察覺表一致、同一個模式同色同側且有圖例、未化解用暖色且同一輪不重複、已化解用綠色、一則 Problem 便條、化解檢視射進主圖的 «C# 角色»、
類別與成員照主圖、檔名與位置照看的那一版與輪次、語法正確（只做 -syntax，不量寬度）、掃描表第 1、4 列的目標與要重核的既有 Force 都有交代，被擋住的候選每列對到一個 Ⓒ前-2 且只問需求、不問擴充與否，
預設的候選只收需求預設（擴充與否、超出原始規格不是預設，寫進沒有衝突的候選）並寫出 Q#、原文、預設、另一個答案會改什麼與回到哪一步，紀錄的輪次、節首（含補記）、小節、衝突編號與本步的發現，以及候選先分型再查卡：每列寫出型與看到什麼，Ⓑ 留給 Ⓒ 的每一列都分了型，第 1 輪試的卡都屬於選到的型，
以及每組衝突都有 Template Method 的結論：三句都列進同一組衝突，或照固定寫法寫一列為什麼填不出來。
目標與重核清單依 scan_targets.py 的判定（--base 與 scan_targets.py 相同：這一步上一次做完時看的那一版快照）；
主圖與衝突圖都以 scan_targets.py 的解析器讀取，主圖有讀不到的寫法時報錯結束。
PlantUML 依序找 --plantuml-jar、環境變數 PLANTUML_JAR、PATH 上的 plantuml、VS Code／Cursor 擴充套件附的 plantuml.jar；
都找不到時第 8 項標「未驗證」且不算通過；加 --allow-unverified 時仍標未驗證，但不阻擋通過。
傳入舊的衝突圖檔名 ood-<主題>-v<n>-forces(-<k>).puml 時報錯並指出這一輪該有的 ood-<主題>-history/局部圖/v<n>-C前-第<輪>輪-衝突<k>.puml。"""

import argparse
import difflib
import os
import re
import shutil
import subprocess
import sys
import json
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_targets as scan  # noqa: E402

BASELINE = Path(__file__).resolve().parent.parent / "rules" / "baselines" / "關鍵句型.md"
FAMILIES = ("創建型", "行為型", "結構型")
BULLETS = ["看的是", "候選來源", "被改動的句子", "產生"]
ADDENDUM = re.compile(r"^(Q\d+(?:\s*[、,，]\s*Q\d+)*)\s*回答後補（(\d{4}-\d{2}-\d{2})）$")
BLOCKED = "被擋住的候選"
PRESET = "預設的候選"
NO_CONFLICT = "沒有衝突的候選"
TYPING = "候選的分型"
NONE_FOUND = "無"
TEMPLATE_METHOD = "Template Method"
# 察覺判準 Rule 18：套上去會多出兩個以上同層具體類別的卡（Form 上有兩個以上的具體角色），衝突要另外交代 Template Method
MULTI_ROLE_CARDS = {"Strategy", "State", "Observer", "Command", "Chain of Responsibility", "Factory Method",
                    "Abstract Factory", "Composite", "Decorator"}
CONFLICT_REF = re.compile(r"^衝突 (\d+) 的")
TABLE_HEADERS = {
    "重核既有的 Force": ["既有的 Force 或候選", "出處含的被改動句子", "重核結果"],
    TYPING: ["候選", "型", "看到什麼"],
    "察覺表": ["衝突", "Force（照句型，〈〉為目前情境）", "定位", "分類", "出處"],
    "衝突表": ["衝突", "衝突點", "Problem", "解方（模式）"],
    "沒有衝突的候選": ["候選", "句型的哪個空格填不出來"],
    PRESET: ["Q#", "候選", "原文", "狀態", "預設", "另一個答案會改什麼", "回到哪一步"],
    BLOCKED: ["候選", "擋住的需求問題", "哪個空格"],
    "本步的發現": ["發現", "發現類型"],
}
FINDING_TYPES = ("Ⓒ前-1", "Ⓒ前-2", "Ⓒ前-3", "分流-1", "分流-4", "分流-7")
FLOW_WORDS = re.compile(r"下一步|Ⓒ 後半|ood-form|回 OOA|回 Ⓑ|回 Ⓒ|迴圈停止|接 Ⓓ|回報主流程|交給下一輪")
NO_DIAGRAM = "沒有衝突，不畫衝突圖"
RESOLUTION_VIEW = "化解檢視"
UNDECIDED = re.compile(r"下不了結論|還不能判斷|無法判斷|待使用者|等使用者|等.{0,6}回答|被\s*`?Q\d+`?\s*擋住|待確認")
# 察覺判準 Rule 10：以「現在的設計已做到」為理由時，要寫出做到它的元素與出處（C# 或 S#）；Ⓑ 的 R# 依 Rule 12 列為衝突，不算做到
ALREADY_DONE = re.compile(r"已(?:經)?做到")
SOURCE_TAG = re.compile(r"(?<![A-Za-z0-9])[SC]\d+")
MODEL_QUESTION = re.compile(r"填不填得上|填得上嗎|能不能當成|可不可以當成|能否當成|算不算|成不成立|是否成立|要不要套|該不該套|能不能套")
QUESTION_ID = re.compile(r"Q\d+")
# ooad 的迴圈紀錄只接受這五種「回到哪一步」
STEPS = ("OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ")
# 提問判準 Rule 1：擴充與否（設計需求沒有指名）、要不要超出原始規格是設計的事（B 類），不是問題也不是預設：
# 不擋住候選、不開 Q#，依察覺判準 Rule 9、14 寫進「沒有衝突的候選」並寫出理由（使用者補充，2026-12-02）
DESIGN_MATTER = re.compile(r"擴充|超出(?:原始)?規格|會不會(?:增加|變多)|是否(?:增加|變多)")
SPECULATION = re.compile(r"如果|假如|萬一|(?:之後|以後|未來|將來)(?:可能|也許|或許)")
# 察覺判準 Rule 11：擴充性的 Problem 要引用做不到之處的元素；這兩種寫法另有規定（Rule 12、Rule 9），不必引用
PROBLEM_EXEMPT = re.compile(r"已由 Ⓑ 的 R\d+ 化解|超出原始規格，經使用者同意")
RESOLVED_BY_B = re.compile(r"已由 Ⓑ 的 R\d+ 化解")
SENTENCE_LIST = r"S\d+(?:[–-](?:S?\d+|[PL]\d+))?(?:\s*[、,，]\s*S\d+(?:[–-](?:S?\d+|[PL]\d+))?)*"
DESIGN_REQ = re.compile(rf"設計需求\s*({SENTENCE_LIST})")
# 察覺判準 Rule 9：沒有設計需求、有起點快照時，擴充性的出處寫「增量擴充 舊 S#→新 S#（同一句話：「…」）」
INCREMENT = re.compile(rf"增量擴充\s*({SENTENCE_LIST})\s*(?:→|->)\s*({SENTENCE_LIST})")
ONE_SENTENCE = re.compile(r"同一句話\s*[：:]\s*「[^」]+」")
START_SNAPSHOT = "v1-起點-第0輪.puml"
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
            problems.append(f"{label} 沒有出處：寫出 S#、設計需求 S# 或主圖附註")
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
    seen_candidates = set()
    for row in scan.table_rows(round_, NO_CONFLICT):
        row = row + [""] * (2 - len(row))
        name = row[0].strip()
        if name and name in seen_candidates:
            problems.append(f"沒有衝突的候選「{name}」寫了不只一列：每個候選一列")
        seen_candidates.add(name)
        if name and not named_cards(name, cards) and "各句型" not in name:
            problems.append(f"沒有衝突的候選「{name}」要在候選欄的括號寫出試過的卡（關鍵句型的條目名；"
                            "OOA 知識表的列寫「各句型的「好比」」）")
        if not name or not row[1].strip():
            problems.append(f"沒有衝突的候選「{row[0]}」要寫出句型的哪個空格填不出來")
        elif not quoted_blank_ok(row[1], cards):
            problems.append(f"沒有衝突的候選「{row[0]}」：用「」逐字引出填不出來的那一段句型（空格寫成〈…〉），"
                            "或寫「同上」、寫明是第幾輪已判定的結論")
        elif not (SOURCE_TAG.search(row[1]) or row[1].strip().startswith("同上")
                  or re.search(r"第 \d+(?:[–-]\d+)? 輪", row[1])):
            problems.append(f"沒有衝突的候選「{row[0]}」：引用原文的 S#（以現在的設計已做到為理由時寫 C#），寫出為什麼填不出來")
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
        for name in (NO_CONFLICT, PRESET, BLOCKED):
            for row in scan.table_rows(round_, name):
                cited |= cited_numbers(" ".join(row))
        for item in items:
            wanted = cited_numbers(item[1] if len(item) > 1 else "")
            if wanted and not wanted & cited:
                problems.append(f"Ⓑ 第 {number} 輪留給 Ⓒ 的「{item[0]}」（{item[1]}）沒有結論：察覺表的出處、沒有衝突的候選、"
                                f"{PRESET}或{BLOCKED}要寫到它的 S#")
    return problems


def named_cards(candidate: str, cards: dict) -> set[str]:
    """候選欄括號裡寫的卡。"""
    named = set()
    for inner in re.findall(r"（([^（）]*)）", candidate):
        named |= {c.strip() for c in re.split(r"[、,，＋+]", inner) if c.strip() in cards}
    return named


def check_typing(round_, rows, cards, leftovers):
    """候選的分型（察覺判準 Rule 16、紀錄判準 Rule 4）：每列三欄都寫，型只寫三種家族；Ⓑ 留給 Ⓒ 的每一列都分了型；
    只寫有找到的候選；第 1 輪試過的卡都屬於選到的型。第 2 輪起的卡多由掃描表指定，不比對卡與型。"""
    problems = []
    if TYPING not in round_["h3"]:
        return [f"沒有「{TYPING}」：每個候選先分型，再只試那一型的卡（察覺判準 Rule 16）"]
    chosen, cited = set(), set()
    for row in scan.table_rows(round_, TYPING):
        name, family, fact = (c.strip() for c in (row + [""] * 3)[:3])
        if name == NONE_FOUND:
            problems.append(f"{TYPING}有一列候選寫「{NONE_FOUND}」：只寫有找到的候選，沒有候選的型不寫，刪掉這一列（紀錄判準 Rule 4）")
            continue
        if not (name and family and fact):
            problems.append(f"{TYPING}「{name}」三欄都要寫：候選、型、看到什麼")
        families = {f.strip() for f in re.split(r"[、,，]", family) if f.strip()}
        if unknown := sorted(families - set(FAMILIES)):
            problems.append(f"{TYPING}「{name}」的型只能寫 {'、'.join(FAMILIES)}，{'、'.join(unknown)} 不是")
        chosen |= families & set(FAMILIES)
        cited |= cited_numbers(f"{name} {fact}")
        if fact and not re.search(r"S\d+", fact):
            problems.append(f"{TYPING}「{name}」的看到什麼要附 S#")
    if leftovers is not None:
        number, items = leftovers
        for item in items:
            wanted = cited_numbers(item[1] if len(item) > 1 else "")
            if wanted and not wanted & cited:
                problems.append(f"Ⓑ 第 {number} 輪留給 Ⓒ 的「{item[0]}」（{item[1]}）沒有分型：在「{TYPING}」寫一列，附上它的 S#")
    if round_["number"] != 1:
        return problems
    tried: dict[str, set[str]] = {}
    for row in rows:
        if row["card"]:
            tried.setdefault(f"衝突 {row['conflict']}", set()).add(row["card"])
    for section, column in ((NO_CONFLICT, 0), (PRESET, 1), (BLOCKED, 0)):
        for row in scan.table_rows(round_, section):
            if len(row) > column:
                tried.setdefault(f"{section}「{row[column]}」", set()).update(named_cards(row[column], cards))
    for label, used in tried.items():
        for card in sorted(used):
            # 察覺判準 Rule 18：衝突另外試的 Template Method，不受分型限制
            if card == TEMPLATE_METHOD and (len(used) > 1 or CONFLICT_REF.match(label.partition("「")[2])):
                continue
            if (family := cards[card]["family"]) not in chosen:
                problems.append(f"{label}試了 {card}，{TYPING}卻沒有候選選{family}：先分型，只試那一型的卡")
    return problems


def check_template_method(round_, rows, table, cards):
    """Template Method（察覺判準 Rule 17、18）：列成 Force 時三句都要列；解方的卡會多出兩個以上同層的具體類別時，
    同一組衝突要列 Template Method，或在沒有衝突、預設、被擋住的候選照「衝突 <編號> 的 …（Template Method）」寫一列。"""
    problems = []
    sentences = cards[TEMPLATE_METHOD]["sentences"]
    listed: dict[str, set[int]] = {}
    for row in rows:
        if row["card"] == TEMPLATE_METHOD:
            listed.setdefault(row["conflict"], set()).update(i for name, i in row["matches"] if name == TEMPLATE_METHOD)
    for n, indexes in listed.items():
        if missing := [s["text"] for i, s in enumerate(sentences) if i not in indexes]:
            problems.append(f"衝突 {n} 的 Template Method 少了「{'」「'.join(missing)}」：三句都填得上才列成 Force，"
                            "只填得上一、兩句時三句都不列（察覺判準 Rule 17）")
    explained = set()
    for section, column in ((NO_CONFLICT, 0), (PRESET, 1), (BLOCKED, 0)):
        for row in scan.table_rows(round_, section):
            name = row[column].strip() if len(row) > column else ""
            if (match := CONFLICT_REF.match(name)) and TEMPLATE_METHOD in named_cards(name, cards):
                explained.add(match.group(1))
    for n, row in table.items():
        solution = re.sub(r"（[^（）]*）", "", row[3])
        patterns = {p.strip() for p in re.split(r"[、,，＋+]", solution) if p.strip()}
        in_conflict = TEMPLATE_METHOD in patterns or n in listed
        if patterns & MULTI_ROLE_CARDS and not in_conflict and n not in explained:
            problems.append(f"衝突 {n} 沒有 Template Method 的結論：三句都填得上就列進衝突 {n}、解方加上 {TEMPLATE_METHOD}；"
                            f"填不出來就在「{NO_CONFLICT}」寫一列，候選欄寫「衝突 {n} 的 <行為>（{TEMPLATE_METHOD}）」（察覺判準 Rule 18）")
        if in_conflict and n in explained:
            problems.append(f"衝突 {n} 的 Template Method 有兩個結論：已列進衝突，又寫成填不出來，只留一個（察覺判準 Rule 18）")
    return problems


def check_presets(round_, cards, rounds, known_ids):
    """預設的候選：只收需求預設（預設欄「」以外寫的是擴充與否或超出規格時，是設計的事）；七欄都寫；
    Q# 不和較早各輪、OOA 紀錄或精煉紀錄的 Q# 重複；原文附 S#；狀態寫「預設」；
    預設欄用「」引出因預設而填不出來的句型；回到哪一步只寫 OOA、Ⓑ、Ⓒ 前半、Ⓒ 後半、Ⓓ 其中之一。"""
    problems = []
    earlier = set()
    for r in rounds:
        if r["number"] < round_["number"]:
            earlier |= {row[0].strip() for row in scan.table_rows(r, PRESET) if row}
    seen = set()
    for row in scan.table_rows(round_, PRESET):
        row = row + [""] * (7 - len(row))
        qid, name, source, status, preset, other, back = (c.strip() for c in row[:7])
        if not all((qid, name, source, status, preset, other, back)):
            problems.append(f"{PRESET}「{name}」七欄都要寫：Q#、候選、原文、狀態、預設、另一個答案會改什麼、回到哪一步")
            continue
        if not re.fullmatch(r"Q\d+", qid.strip("`")):
            problems.append(f"{PRESET}「{name}」的 Q# 欄要寫一個 `Q#`（例如 Q5），現在是「{qid}」")
        else:
            qid = qid.strip("`")
            if qid in seen or qid in earlier:
                problems.append(f"{PRESET}「{name}」的 {qid} 重複：每筆預設一個 Q#，接續之前最大的 Q# 往下編")
            elif qid in known_ids:
                problems.append(f"{PRESET}「{name}」的 {qid} 已用在 OOA 紀錄或之前各步的紀錄：接續其中最大的 Q# 往下編")
            seen.add(qid)
        if word := DESIGN_MATTER.search(QUOTE.sub("", preset)):
            problems.append(f"{PRESET}「{name}」的預設是擴充與否或要不要超出規格（「{word.group(0)}」）：這是設計的事，不是預設，"
                            f"不開 Q#；依察覺判準 Rule 9、14 改寫進「{NO_CONFLICT}」並寫出理由（提問判準 Rule 1）")
        if not named_cards(name, cards):
            problems.append(f"{PRESET}「{name}」要在候選欄的括號寫出試過的卡（關鍵句型的條目名）")
        if not re.search(r"S\d+", source):
            problems.append(f"{PRESET}「{name}」的原文要附 S#")
        if status.strip("`") != "預設":
            problems.append(f"{PRESET}「{name}」的狀態寫「預設」；使用者回答後不在本輪改寫，推翻時依「回到哪一步」重看")
        if not quoted_blank_ok(preset, cards):
            problems.append(f"{PRESET}「{name}」的預設欄要用「」逐字引出因預設而判為填不出來的那一段句型（空格寫成〈…〉）")
        if "衝突" not in other:
            problems.append(f"{PRESET}「{name}」的「另一個答案會改什麼」要寫出另一個答案會多出哪一組衝突（哪些 Force、套哪個模式）")
        if back.strip("`") not in STEPS:
            problems.append(f"{PRESET}「{name}」的「回到哪一步」只能寫 {'、'.join(STEPS)} 其中之一（注意空格），"
                            f"不寫第幾輪，現在是「{back}」")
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
        if word := DESIGN_MATTER.search(question):
            problems.append(f"{BLOCKED}「{name}」的問題在問擴充與否或要不要超出規格（「{word.group(0)}」）：這是設計的事，"
                            f"不問、不開 Q#，依察覺判準 Rule 9、14 寫進「{NO_CONFLICT}」並寫出理由，不擋住候選")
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
        if word := DESIGN_MATTER.search(finding):
            problems.append(f"`Ⓒ前-2` 的發現「{finding[:40]}…」在問擴充與否或要不要超出規格（「{word.group(0)}」）："
                            f"這是設計的事，不問、不開 Q#，依察覺判準 Rule 9、14 寫進「{NO_CONFLICT}」，不寫 `Ⓒ前-2`")
        elif word := MODEL_QUESTION.search(finding):
            problems.append(f"`Ⓒ前-2` 的發現「{finding[:40]}…」問的是模型判斷（「{word.group(0)}」）：寫成需求問題")
        elif not QUESTION_ID.search(finding) and not ("？" in finding or "?" in finding):
            problems.append(f"`Ⓒ前-2` 的發現「{finding[:40]}…」要附上要問的需求問題（原文 S#、原文沒寫的、可選的答案），或寫出它的 Q#")
    return problems


def on_base(token: str, base: dict) -> bool:
    """token 是主圖上的類別，或主圖上某個類別的操作（類別.操作）。"""
    cls, _, op = token.partition(".")
    if cls not in base["classes"]:
        return False
    return not op or base["classes"][cls]["members"].get(op, {}).get("kind") == "operation"


def conflict_elements(n: str, rows, table, base) -> set[str]:
    """這組衝突的衝突點（衝突表的衝突點欄）與 Context（衝突點的類別、察覺表這組 Force 寫到的類別）在主圖上的元素。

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


def check_increment(rows, start: Path) -> list[str]:
    """增量擴充的擴充性 Force（察覺判準 Rule 7、9、17）：有起點快照、舊 S# 在起點快照上而新 S# 不在、寫出同一句話、
    不用在 Template Method、同一組衝突或同一個變化只留一張卡。"""
    problems = []
    start_numbers = cited_numbers(start.read_text(encoding="utf-8")) if start.is_file() else None
    by_conflict: dict[str, set[str]] = {}
    by_change: dict[tuple, dict[str, set[str]]] = {}
    for row in rows:
        if not split_class(row["class"])[0].startswith("擴充性"):
            continue
        found = INCREMENT.findall(row["source"])
        if not found:
            continue
        label = f"衝突 {row['conflict']} 的增量擴充"
        if start_numbers is None:
            problems.append(f"{label}不能用：歷史的主圖資料夾沒有起點快照 {START_SNAPSHOT}，擴充性只能以設計需求為依據；"
                            f"沒有設計需求就寫進「{NO_CONFLICT}」（察覺判準 Rule 9）")
            continue
        if not ONE_SENTENCE.search(row["source"]):
            problems.append(f"{label}的出處沒有寫同一句話：寫成「增量擴充 舊 S#→新 S#（同一句話：「…」）」（察覺判準 Rule 9）")
        if row["card"] == TEMPLATE_METHOD and not DESIGN_REQ.search(row["source"]):
            problems.append(f"{label}用在 {TEMPLATE_METHOD}：它的第三句只認設計需求，三句都改寫進「{NO_CONFLICT}」的一列（察覺判準 Rule 17）")
        for old, new in found:
            old_numbers, new_numbers = cited_numbers(old), cited_numbers(new)
            if absent := sorted(old_numbers - start_numbers):
                problems.append(f"{label}寫的舊做法 {'、'.join(f'S{n}' for n in absent)} 不在起點快照上：箭頭左邊寫起點快照標的 S#")
            if present := sorted(new_numbers & start_numbers):
                problems.append(f"{label}寫的新做法 {'、'.join(f'S{n}' for n in present)} 已經在起點快照上：箭頭右邊寫這次的需求句")
            if row["card"] and not DESIGN_REQ.search(row["source"]):
                by_conflict.setdefault(row["conflict"], set()).add(row["card"])
                change = (frozenset(old_numbers), frozenset(new_numbers))
                by_change.setdefault(change, {}).setdefault(row["card"], set()).add(row["conflict"])
    for n, used in by_conflict.items():
        if len(used) > 1:
            problems.append(f"衝突 {n} 以增量擴充留了 {'、'.join(sorted(used))}：一個變化只留一張卡，其他張寫進「{NO_CONFLICT}」（察覺判準 Rule 7）")
    for used in by_change.values():
        conflicts = set().union(*used.values())
        if len(used) > 1 and len(conflicts) > 1:
            problems.append(f"衝突 {'、'.join(sorted(conflicts, key=int))} 以同一個增量擴充留了 {'、'.join(sorted(used))}："
                            f"一個變化只留一張卡，其他張寫進「{NO_CONFLICT}」（察覺判準 Rule 7）")
    return problems


def check_extensibility(rows, table, design_reqs, base, start):
    problems = check_increment(rows, start)
    need_problem = set()
    for row in rows:
        main, _ = split_class(row["class"])
        if not main.startswith("擴充性"):
            continue
        need_problem.add(row["conflict"])
        cited = DESIGN_REQ.findall(row["source"])
        if not cited and not INCREMENT.search(row["source"]):
            either = "，或「增量擴充 舊 S#→新 S#（同一句話：「…」）」" if start.is_file() else ""
            problems.append(f"衝突 {row['conflict']} 的擴充性 Force 出處要寫「設計需求 S#」{either}，現在是「{row['source']}」")
            continue
        if cited and design_reqs is not None:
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
                "衝突點欄與察覺表都沒有寫到主圖上的元素，先在衝突點欄寫出 `類別.操作`"
            got = f"現在引用的是 {'、'.join(f'`{t}`' for t in sorted(cited))}，" if cited else "現在沒有以反引號引用任何元素，"
            problems.append(f"衝突 {n} 的 Problem 要寫出現在的設計做不到之處：以反引號引用至少一個這組衝突的衝突點或 Context "
                            f"在主圖上的元素（類別、`類別.操作`，或衝突點的操作名），並寫出擴充時那裡要怎麼改；{got}{hint}。"
                            "已由 Ⓑ 化解寫「已由 Ⓑ 的 R# 化解」，需求已滿足卻經使用者同意保留時寫「超出原始規格，經使用者同意」")
    for n, row in sorted(table.items(), key=lambda item: int(item[0] or 0)):
        if len(row) > 2 and (word := SPECULATION.search(row[2])):
            problems.append(f"衝突 {n} 的 Problem 有推測的「{word.group(0)}」：Problem 由本衝突的 Forces 推出，"
                            "寫出它們在衝突點上怎麼拉扯，不寫 Forces 沒有帶進來的推測")
    return problems


def concluded_sentences(round_: dict, cards: dict) -> set[tuple[str, int]]:
    """「沒有衝突的候選」與「被擋住的候選」以「」引出的句型片段，對到的 (卡, 第幾句)：那一句已經寫了結論或被擋住。"""
    found = set()
    for name in (NO_CONFLICT, PRESET, BLOCKED):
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
    return problems


# ===== 衝突圖 =====
import gen_forces_diagram as gen  # noqa: E402

FORCE_RECT = re.compile(r'^rectangle\s+"(.*)"\s+<<force>>\s+as\s+(\w+)\s*$')
POINT_NOTE = re.compile(r'^note\s+"(.*)"\s+as\s+(\w+)\s*(#\w+)?\s*$')
POINT_LINK = re.compile(r"^(\w+)\s*\.\.\s*(\w+)::(\w+)\s*$")
ARROW_LINE = re.compile(r"^(\w+)\s*(\S*->|\S*-)\s*(\w+)\s*$")
PROBLEM_TITLE = re.compile(r"^\s*(?:<[^>]*>)*\s*Problem（衝突 (\d+)）")
PROBLEM_LINK = re.compile(r"^(\w+)\s*\.\.\s*(\w+)\s*$")
LEGEND_LINE = re.compile(r"^<color:(#\w+)>■</color>\s*(.+?)：(.+?)(（已化解）)?$")
DIAGRAM_NAME = re.compile(r"^v(\d+)-C前-第(\d+)輪-衝突(\d+)$")
OLD_DIAGRAM_NAME = re.compile(r"^ood-.+-v\d+-forces(?:-\d+)?$")
DIRECTIONS = ("down", "up", "left", "right")


def parse_diagram(path: Path) -> dict:
    """讀一張衝突圖：Force 標籤、衝突點附註、Problem 附註、箭頭、圖例；其餘交給 scan_targets 的解析器。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    forces, points, problem_notes, legend = {}, {}, {}, []
    in_legend = False
    body = []
    for raw in lines:
        line = raw.strip()
        if re.match(r"^legend\b", line):
            in_legend = True
            continue
        if in_legend:
            if line == "endlegend":
                in_legend = False
            elif match := LEGEND_LINE.match(line):
                legend.append({"color": match.group(1).upper(), "pattern": match.group(2).strip(),
                               "categories": match.group(3), "resolved": bool(match.group(4))})
            elif line and not line.startswith("'"):
                legend.append({"color": None, "pattern": None, "raw": line})
            continue
        body.append(raw)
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
    rest, arrows = [], []
    for raw in body:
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
                pass
            elif match := ARROW_LINE.match(line):
                arrows.append({"src": match.group(1), "arrow": match.group(2), "dst": match.group(3), "text": line})
            else:
                rest.append(raw)
            continue
        rest.append(raw)
    match = DIAGRAM_NAME.match(path.stem)
    return {"path": path, "lines": lines, "forces": forces, "points": points, "problem_notes": problem_notes,
            "arrows": arrows, "legend": legend, "model": scan.parse_lines(rest),
            "conflict": match.group(3) if match else None}


def label_parts(label: str) -> dict:
    """Force 標籤：第一行「<模式>｜<分類>」，接著是 Force 內文，最後灰色小字的出處。"""
    segments = label.split("\\n")
    colors = COLOR_TAG.findall(label)
    header = TAG.sub("", segments[0]).strip()
    body = [TAG.sub("", s).strip() for s in segments[1:] if "<color:gray>" not in s]
    source = [TAG.sub("", s).strip() for s in segments[1:] if "<color:gray>" in s]
    match = re.match(r"^(.+?)｜(.+)$", header)
    return {"pattern": match.group(1).strip() if match else None, "class": match.group(2).strip() if match else None,
            "header": header, "body": "".join(body), "source": " ".join(source),
            "colors": [c.upper() for c in colors if c.lower() != "gray"]}


def plain(text: str) -> str:
    """比對附註、標籤與紀錄用：去掉標籤、斷行、反引號、跳脫用的 ~ 與空白。"""
    return re.sub(r"\s+", "", TAG.sub("", text.replace("\\n", "")).replace("`", "").replace("~", ""))


def arrow_color(a: dict) -> str | None:
    match = re.search(r"\[(#\w+)", a["arrow"])
    return match.group(1).upper() if match else None


def arrow_direction(a: dict) -> str | None:
    return next((d for d in DIRECTIONS if d in a["arrow"]), None)


def check_points(diagram, n):
    """行為上的衝突點：附註第一行標「✕ 衝突點 n」，連到圖上的操作，被 Force 射到。"""
    problems = []
    model = diagram["model"]
    hit = {a["dst"] for a in diagram["arrows"] if a["src"] in diagram["forces"]}
    for pid, point in diagram["points"].items():
        title = re.search(r"✕ 衝突點 (\d+)：([^<\\]*)", point["text"])
        if not title:
            problems.append(f"附註 {pid} 的第一行要標「✕ 衝突點 {n}：類別.操作」")
            continue
        if title.group(1) != n:
            problems.append(f"附註 {pid} 標的是衝突 {title.group(1)}，這張圖是衝突 {n}：每組衝突一張")
        if not point["links"]:
            problems.append(f"衝突點 {pid} 沒有以虛線連到操作：加一行 `{pid} .. 類別::操作`")
        for cls, op in point["links"]:
            if model["classes"].get(cls, {}).get("members", {}).get(op, {}).get("kind") != "operation":
                problems.append(f"衝突點 {pid} 連到的 {cls}::{op} 不是圖上存在的操作")
            elif op not in title.group(2):
                problems.append(f"衝突點 {pid} 的標題「{title.group(2).strip()}」要寫出它連到的操作 {op}")
        if point["color"] != "#FFE4E4":
            problems.append(f"衝突點附註 {pid} 要用粉紅底 #FFE4E4，現在是 {point['color'] or '（沒有）'}")
        if pid not in hit:
            problems.append(f"衝突點 {pid} 沒有被任何 Force 的箭頭射到")
    for a in diagram["arrows"]:
        if a["src"] in diagram["forces"] and a["dst"] not in diagram["points"] and a["dst"] not in model["classes"]:
            problems.append(f"Force 的箭頭 {a['text']} 要射進衝突點附註或類別")
    if not hit:
        problems.append(f"衝突 {n} 在圖上沒有衝突點：行為上的衝突畫成粉紅附註，結構上的衝突讓箭頭射進類別")
    return problems


def check_force_labels(diagram, n, rows, patterns):
    """每個 Force 一個標籤：「模式｜分類」、內文逐字照察覺表、出處，並有射向衝突點的箭頭；模式是解方欄的其中一個。"""
    problems = []
    record = [r for r in rows if r["conflict"] == n]
    with_arrow = {a["src"] for a in diagram["arrows"]}
    for fid, label in diagram["forces"].items():
        parts = label_parts(label)
        if parts["pattern"] is None:
            problems.append(f"Force {fid} 的第一行要是粗體「<模式>｜<分類>」，現在是「{parts['header']}」")
            continue
        if parts["pattern"] not in patterns:
            problems.append(f"Force {fid} 標的模式 {parts['pattern']} 不在衝突 {n} 的解方（{'、'.join(patterns)}）")
        body = plain(parts["body"])
        same = [r for r in record if plain(r["force"]) == body]
        if not same:
            problems.append(f"Force {fid} 的內文和察覺表衝突 {n} 的任何一個 Force 都不同：內文照察覺表的句型寫")
        elif not any(split_class(r["class"])[0] == parts["class"] for r in same):
            problems.append(f"Force {fid} 的分類「{parts['class']}」和察覺表的「{split_class(same[0]['class'])[0]}」不同")
        if not parts["source"].startswith("出處："):
            problems.append(f"Force {fid} 最後要用灰色小字寫「出處：…」")
        if fid not in with_arrow:
            problems.append(f"Force {fid} 沒有射向衝突點的箭頭")
    if len(diagram["forces"]) != len(record):
        problems.append(f"衝突 {n} 在察覺表有 {len(record)} 個 Force，圖上畫了 {len(diagram['forces'])} 個：每個 Force 一個標籤、一支箭頭")
    return problems


def diagram_groups(diagram) -> dict[str, dict]:
    """依 Force 標籤的模式分組：每組的標籤顏色、箭頭顏色與箭頭方向。"""
    groups: dict[str, dict] = {}
    for fid, label in diagram["forces"].items():
        parts = label_parts(label)
        if parts["pattern"] is None:
            continue
        g = groups.setdefault(parts["pattern"], {"colors": set(), "directions": set(), "forces": []})
        g["forces"].append(fid)
        g["colors"].update(parts["colors"])
        for a in diagram["arrows"]:
            if a["src"] == fid:
                g["colors"].add(arrow_color(a))
                g["directions"].add(arrow_direction(a))
    return groups


def check_groups(diagram, n, resolved):
    """同一個模式同色、同側；不同模式不同色；未化解用暖色，已化解用綠色；圖例每組一行，顏色和模式對得上。"""
    problems = []
    groups = diagram_groups(diagram)
    seen: dict[str, str] = {}
    for pattern, g in groups.items():
        if len(g["colors"]) != 1:
            problems.append(f"{pattern} 這一組的標籤與箭頭要同一個顏色，現在有 {'、'.join(sorted(str(c) for c in g['colors']))}")
            continue
        color = next(iter(g["colors"]))
        g["color"] = color
        if len(g["directions"]) != 1:
            problems.append(f"{pattern} 這一組的 Force 要放在衝突點的同一側（箭頭同一個方向），現在有 "
                            f"{'、'.join(sorted(str(d) for d in g['directions']))}")
        if resolved and color != gen.RESOLVED:
            problems.append(f"衝突 {n} 已化解，{pattern} 這一組要用綠色 {gen.RESOLVED}，現在是 {color}")
        elif not resolved and color not in gen.PALETTE:
            problems.append(f"衝突 {n} 尚未化解，{pattern} 這一組要用暖色（{'、'.join(gen.PALETTE)}），現在是 {color}")
        if color in seen and not resolved:
            problems.append(f"{seen[color]} 與 {pattern} 用了同一個顏色 {color}：不同模式的組不同色")
        seen.setdefault(color, pattern)
    legend = {e["pattern"]: e for e in diagram["legend"] if e.get("pattern")}
    if not diagram["legend"]:
        problems.append("左上角要有圖例（legend top left），每組一行「■ 模式：Force 分類」")
    for raw in [e["raw"] for e in diagram["legend"] if not e.get("pattern")]:
        problems.append(f"圖例的「{raw}」要寫成「<color:#顏色>■</color> 模式：分類＋分類」")
    for pattern, g in groups.items():
        entry = legend.get(pattern)
        if entry is None:
            problems.append(f"圖例沒有 {pattern} 這一組")
        elif g.get("color") and entry["color"] != g["color"]:
            problems.append(f"圖例 {pattern} 的顏色 {entry['color']} 和圖上這一組的 {g['color']} 不同")
    for pattern in set(legend) - set(groups):
        problems.append(f"圖例列了 {pattern}，圖上卻沒有這一組的 Force")
    return problems


def check_problem_note(diagram, n, problem_text):
    """一則 Problem 附註（黃色便條），內文照衝突表的 Problem，連到這組衝突的衝突點。"""
    problems = []
    notes = {pid: note for pid, note in diagram["problem_notes"].items() if note["conflict"] == n}
    others = set(diagram["problem_notes"]) - set(notes)
    if others:
        problems.append(f"圖上有其他衝突的 Problem 附註（{'、'.join(sorted(others))}）：每張圖只畫這組衝突")
    if not notes:
        problems.append(f"衝突 {n} 沒有 Problem 附註：加一則 note \"<b>Problem（衝突 {n}）</b>\\n<衝突表的 Problem>\" as P{n} #FFF9C4，"
                        f"再以 `P{n} .. <衝突點附註或類別>` 連到衝突點")
        return problems
    if len(notes) > 1:
        problems.append(f"衝突 {n} 有 {len(notes)} 則 Problem 附註：只寫一則")
    targets = {a["dst"] for a in diagram["arrows"] if a["src"] in diagram["forces"]}
    for pid, note in notes.items():
        body = plain(re.sub(r"^.*?Problem（衝突 \d+）[^\\]*", "", note["text"], count=1))
        if body != plain(problem_text):
            problems.append(f"Problem 附註 {pid} 的內文要逐字照衝突表衝突 {n} 的 Problem（可以斷行），現在不同")
        if note["color"] != "#FFF9C4":
            problems.append(f"Problem 附註 {pid} 是黃色便條 #FFF9C4，現在是 {note['color'] or '（沒有）'}")
        if not note["links"]:
            problems.append(f"Problem 附註 {pid} 沒有以虛線連到衝突點：加一行 `{pid} .. <衝突點附註或類別>`")
        for target in note["links"]:
            if target not in targets:
                problems.append(f"Problem 附註 {pid} 連到的 {target} 不是 Force 射進的衝突點")
    return problems


def check_view_targets(diagram, n):
    """化解檢視：Force 射進主圖上標著 C<n> 的 «C# 角色» 類別。"""
    problems = []
    classes = diagram["model"]["classes"]
    for a in diagram["arrows"]:
        if a["src"] not in diagram["forces"]:
            continue
        if a["dst"] not in classes:
            problems.append(f"化解檢視的 Force {a['src']}（衝突 {n}）要射進主圖的 «C{n} 角色» 類別，現在射進 {a['dst']}")
        elif f"C{n}" not in classes[a["dst"]].get("cards", []):
            problems.append(f"化解檢視的 Force {a['src']}（衝突 {n}）射進的 {a['dst']} 沒有標 «C{n} …»：射進套 C{n} 產生的角色類別")
    return problems


def check_contents(diagrams, rows, table, prior):
    """第 7 項：每張衝突圖的衝突點、Force 標籤、分組顏色、圖例、Problem 與化解檢視；同一輪不同組的暖色不重複。"""
    problems = []
    used: dict[str, tuple[str, str]] = {}
    unresolved_groups = 0
    for d in diagrams:
        n = d["conflict"]
        tag = f"{d['path'].name}："
        if n in table:
            row, source_rows, view = table[n], rows, False
        elif n in prior["table"]:
            row, source_rows, view = prior["table"][n], prior["rows"], True
        else:
            problems.append(f"{tag}衝突 {n} 不在這一輪的衝突表，也不在上一輪的衝突表（化解檢視）")
            continue
        patterns = [p.strip() for p in re.split(r"[、,，]", re.sub(r"（.*?）|\(.*?\)", "", row[3])) if p.strip()]
        resolved = view or bool(RESOLVED_BY_B.search(row[2]))
        found = (check_force_labels(d, n, source_rows, patterns) + check_groups(d, n, resolved)
                 + check_problem_note(d, n, row[2]) + (check_view_targets(d, n) if view else check_points(d, n)))
        problems += [tag + p for p in found]
        if not resolved:
            for pattern, g in diagram_groups(d).items():
                unresolved_groups += 1
                color = next(iter(g["colors"])) if len(g["colors"]) == 1 else None
                owner = used.get(color)
                if color and owner and owner[0] != n and unresolved_groups <= len(gen.PALETTE):
                    problems.append(f"{tag}{pattern} 的顏色 {color} 和{owner[1]}相同：同一輪內不同組不重複")
                if color:
                    used.setdefault(color, (n, f"衝突 {n} 的 {pattern}"))
    return problems


def check_format(d, base, ctx, plantuml):
    """第 8 項：檔名、位置與 @startuml、檔頭、類別與成員照主圖（結構上的衝突點畫整個類別）、語法。"""
    problems = []
    path, lines = d["path"], d["lines"]
    if not lines or not lines[0].startswith("@startuml"):
        problems.append("第 1 行要是 @startuml <檔名>，註解寫在下面")
    name = lines[0][len("@startuml"):].strip() if lines else ""
    if name != path.stem:
        problems.append(f"@startuml 的名稱 {name or '（空）'} 要和檔名 {path.stem} 相同")
    match = DIAGRAM_NAME.match(path.stem)
    if not match:
        problems.append(f"檔名要是 v<n>-C前-第<輪>輪-衝突<衝突編號>.puml，現在是 {path.name}")
    else:
        if int(match.group(1)) != ctx["version"]:
            problems.append(f"這一輪看的是 v{ctx['version']}，檔名開頭要是 v{ctx['version']}，現在是 v{match.group(1)}")
        if int(match.group(2)) != ctx["round"]:
            problems.append(f"受檢的是第 {ctx['round']} 輪，檔名要寫「第{ctx['round']}輪」，現在是「第{match.group(2)}輪」")
    if path.resolve().parent != ctx["local_dir"].resolve():
        problems.append(f"衝突圖要放在主圖旁的 {ctx['local_rel']}，現在在 {path.parent}：以 gen_forces_diagram.py 重新產生")
    text = "\n".join(lines)
    if "!pragma layout smetana" not in text:
        problems.append("要寫 !pragma layout smetana")
    if not re.search(r"^\s*allowmixing\s*$", text, re.MULTILINE):
        problems.append("Force 標籤用 rectangle，要寫 allowmixing")
    model = d["model"]
    if not any(f"主圖：{ctx['main'].name}" in h for h in model["header"]):
        problems.append(f"檔頭要有一則註解寫「主圖：{ctx['main'].name}」")
    targets = {a["dst"] for a in d["arrows"] if a["src"] in d["forces"]}
    for cls, info in model["classes"].items():
        if cls not in base["classes"]:
            problems.append(f"類別 {cls} 不在主圖上：衝突圖只畫主圖上的類別")
            continue
        base_members = base["classes"][cls]["members"]
        for member, m in info["members"].items():
            if member not in base_members:
                problems.append(f"{cls}.{member} 不在主圖上")
            elif re.sub(r"\s+", "", m["decl"]) != re.sub(r"\s+", "", base_members[member]["decl"]):
                problems.append(f"{cls}.{member} 和主圖寫法不同：主圖是「{base_members[member]['decl']}」，衝突圖是「{m['decl']}」")
        if cls in targets:
            missing = sorted(set(base_members) - set(info["members"]))
            if missing:
                problems.append(f"結構上的衝突點 {cls} 要畫出主圖上的整個類別，少了 {'、'.join(missing)}")
    problems += [f"衝突圖的{message}" for message in scan.unparsed_messages(model)]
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
    """只做語法檢查：以 -syntax 從 stdin 讀圖，不轉檔、不量寬度。錯誤時輸出 ERROR、行號（從 0 起算）與訊息。"""
    if plantuml is None:
        return [f"{UNVERIFIED}：沒有 PlantUML 可以檢查衝突圖的語法，這一項不算通過（見 warnings 的原因）"]
    completed = subprocess.run(plantuml + ["-charset", "UTF-8", "-syntax"], input=path.read_bytes(), capture_output=True)
    out = completed.stdout.decode("utf-8", errors="replace").splitlines()
    if completed.returncode == 0 and out and out[0].strip() != "ERROR":
        return []
    if out and out[0].strip() == "ERROR" and len(out) > 1 and out[1].strip().isdigit():
        n = int(out[1].strip())
        lines = path.read_text(encoding="utf-8").splitlines()
        where = f"第 {n + 1} 行「{lines[n].strip()}」" if n < len(lines) else f"第 {n + 1} 行"
        return [f"PlantUML 語法錯誤：{where}（{' '.join(l.strip() for l in out[2:]) or '語法錯誤'}）"]
    detail = (completed.stderr.decode("utf-8", errors="replace") or "\n".join(out)).strip()[:500]
    return [f"PlantUML 語法檢查失敗：{detail}"]


def expected_diagrams(ctx: dict, table: dict, prior: dict, wants_view: bool) -> list[str]:
    """這一輪該有的衝突圖檔名：衝突表每組衝突一張；化解檢視時，上一輪每組不是由 Ⓑ 化解的衝突一張。"""
    stem = f"v{ctx['version']}-C前-第{ctx['round']}輪-衝突"
    names = [f"{stem}{n}.puml" for n in sorted(table, key=int)]
    if wants_view:
        names += [f"{stem}{n}.puml" for n in sorted(prior["table"], key=int)
                  if not RESOLVED_BY_B.search(prior["table"][n][2])]
    return names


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
    texts = [" ".join(r["raw"]) for r in rows] + [" ".join(r) for name in (NO_CONFLICT, PRESET, BLOCKED)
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


def check_record(rounds, target, ctx, expected, table):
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
        # 較早各輪可能寫在有「候選的分型」之前：舊的節不改寫，沒有這一小節也放行
        typed = [TYPING] if r["number"] == target["number"] or TYPING in r["h3"] else []
        expected_h3 = (["重核既有的 Force"] if has_changed else []) + typed \
            + ["察覺表", "衝突表", NO_CONFLICT, PRESET, BLOCKED, "本步的發現"]
        if r["h3"] != expected_h3:
            problems.append(f"{tag}的小節要依序是 {'、'.join(expected_h3)}，現在是 {'、'.join(r['h3'])}")
        for name in r["h3"]:
            rows = r["tables"].get(name, [])
            if name in TABLE_HEADERS and (not rows or rows[0] != TABLE_HEADERS[name]):
                problems.append(f"{tag}的「{name}」要保留表頭 | {' | '.join(TABLE_HEADERS[name])} |，沒有內容也不能省略")
        version = scan.SEEN_VERSION.search(r["values"].get("看的是", ""))
        if not version:
            problems.append(f"{tag}的「看的是」要寫看的那一版快照的版號，例如「v<n>」；第 2 輪起再寫「；比對 v<k>」")
        else:
            if int(version.group(1)) < previous_version:
                problems.append(f"{tag}看的是 v{version.group(1)}，比前一輪的 v{previous_version} 舊：每一輪看開始時最新的一版快照")
            if r["number"] == target["number"] - 1:
                ctx["previous_seen"] = int(version.group(1))
            previous_version = int(version.group(1))
        conflicts = sorted({int(n) for n in conflicts_table(r)})
        if conflicts and conflicts != list(range(expected_next, expected_next + len(conflicts))):
            problems.append(f"{tag}的衝突編號要從 {expected_next} 接續往下，現在是 {'、'.join(map(str, conflicts))}")
        expected_next = max(conflicts + [expected_next - 1]) + 1
    values = target["values"]
    tag = f"第 {target['number']} 輪"
    seen = values.get("看的是", "")
    first = scan.SEEN_VERSION.search(seen)
    if not first or int(first.group(1)) != ctx["version"]:
        problems.append(f"{tag}的「看的是」要先寫這一輪看的那一版 v{ctx['version']}")
    if re.search(r"總版本|ood-[^`\s]*-v\d+\.puml", seen):
        problems.append(f"{tag}的「看的是」寫了舊的總版本藍圖：只寫看的那一版快照的版號 v{ctx['version']}")
    compared = re.search(r"比對\s*v(\d+)", seen)
    if target["number"] >= 2:
        if not compared:
            problems.append(f"{tag}的「看的是」要在版號後寫「；比對 v<k>」（和 --base 相同，第 {target['number'] - 1} 輪看的那一版）")
        else:
            k = int(compared.group(1))
            if ctx["base_version"] is not None and k != ctx["base_version"]:
                problems.append(f"{tag}寫了比對 v{k}，--base 卻是 v{ctx['base_version']}：兩者要是同一版")
            if ctx.get("previous_seen") is not None and k != ctx["previous_seen"]:
                problems.append(f"{tag}寫了比對 v{k}，第 {target['number'] - 1} 輪看的是 v{ctx['previous_seen']}："
                                "比對的是這一步上一次做完時看的那一版")
    elif compared:
        problems.append(f"{tag}是第 1 輪，沒有比對：拿掉「比對 v{compared.group(1)}」")
    produced = values.get("產生", "")
    listed = "、".join(f"`{ctx['local_rel']}/{name}`" for name in expected)
    example = f"`{ctx['local_rel']}/v{ctx['version']}-C前-第{ctx['round']}輪-衝突<k>.puml`"
    if re.search(r"-v\d+-forces(?:-\d+)?\.puml", produced):
        problems.append(f"{tag}的「產生」寫了舊的衝突圖檔名：改寫成 {listed or example}")
    missing = [name for name in expected if name not in produced]
    if table:
        if NO_DIAGRAM in produced or missing:
            problems.append(f"{tag}有衝突，「產生」要寫「衝突圖 {listed}」（每組衝突一張），"
                            f"現在少了 {'、'.join(missing) or NO_DIAGRAM + ' 的字樣要拿掉'}")
    elif RESOLUTION_VIEW in produced:
        if missing or not expected:
            problems.append(f"{tag}沒有衝突但畫了{RESOLUTION_VIEW}，「產生」要寫「{RESOLUTION_VIEW} {listed or example}"
                            "（沒有衝突）」，上一輪每組套用了 Form 的衝突一張")
    elif produced != NO_DIAGRAM:
        problems.append(f"{tag}沒有衝突，「產生」要寫「{NO_DIAGRAM}」；需求要求標示已化解的 Force 時寫"
                        f"「{RESOLUTION_VIEW} {example}（沒有衝突）」")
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
    elif "Ⓒ前-3" in types and ("分流-4" in types or "分流-7" in types):
        problems.append("有 `分流-4` 或 `分流-7` 的發現，發現類型不能再寫 `Ⓒ前-3`「候選全部沒有衝突」：那個候選還要回上游處理")
    elif findings and not table and not blocked and "分流-4" not in types and "分流-7" not in types and "Ⓒ前-3" not in types \
            and (answered or "Ⓒ前-2" not in types):
        why = "補記後候選全部有了結論" if answered else "也沒有被擋住的候選或 `分流-4`、`分流-7` 的發現"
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
def parse_leftovers(path: Path, version: int) -> tuple[int, list[list[str]]] | None:
    """Ⓑ 精煉紀錄中，節首的「看的是」「產生」「存成」寫到這一輪看的那一版 v<n> 的最後一輪的「留給 Ⓒ 的清單」。"""
    seen = re.compile(rf"(?<![A-Za-z0-9])v{version}(?!\d)")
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
            if seen.search(line) and line.startswith(("- 看的是", "- 產生", "- 存成")):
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
    parser.add_argument("--main", required=True, help="主圖：需求檔旁的 ood-<主題>.puml")
    parser.add_argument("--version", type=int, required=True, help="受檢那一輪看的那一版快照的版號 n")
    parser.add_argument("--base", help="和 scan_targets.py 相同：這一步上一次做完時看的那一版快照 "
                        "ood-<主題>-history/主圖/v<k>-<步驟>-第<輪>輪.puml；第 2 輪起必填，第 1 輪不給")
    parser.add_argument("--diagram", nargs="+", help="受檢那一輪的每張衝突圖 ood-<主題>-history/局部圖/v<n>-C前-第<輪>輪-衝突<k>.puml；"
                        "那一輪有衝突，或「產生」寫了化解檢視時必填，每組衝突一張")
    parser.add_argument("--round", type=int, help="要檢查紀錄的第幾輪；預設最後一輪")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；和 --base 相比主圖多了 C# 時必填")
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
    for label, value in (("察覺紀錄", args.record), ("主圖", args.main), ("對照表", args.mapping),
                         ("精煉紀錄", args.refine_record), ("OOA 紀錄", args.ooa_record),
                         *(("衝突圖", d) for d in (args.diagram or []))):
        if value and not Path(value).is_file():
            print(f"錯誤：找不到{label} {value}，請確認路徑。", file=sys.stderr)
            return 1
    if not BASELINE.is_file():
        print(f"錯誤：找不到關鍵句型 {BASELINE}，skill 的 rules/baselines/ 不完整。", file=sys.stderr)
        return 1
    cards = parse_baseline(BASELINE)
    main_path = Path(args.main)
    topic = scan.main_topic(main_path)
    if topic is None:
        print(f"錯誤：{main_path} 不是主圖。請以 --main 傳入需求檔旁的 ood-<主題>.puml（不是 -history 裡的快照或局部圖）。", file=sys.stderr)
        return 1
    base = scan.parse_blueprint(main_path)
    if base["unparsed"]:
        for message in scan.unparsed_messages(base):
            print(f"錯誤：主圖 {main_path.name} 的{message}", file=sys.stderr)
        print("主圖有讀不到的寫法，三支腳本都不會放行；請修正主圖（交回改它的步驟）後重跑。", file=sys.stderr)
        return 1
    rounds = scan.parse_record(Path(args.record))
    target = next((r for r in rounds if r["number"] == args.round), None) if args.round else (rounds[-1] if rounds else None)
    if target is None:
        print(f"錯誤：察覺紀錄沒有{'第 ' + str(args.round) + ' 輪' if args.round else '任何「## 第 n 輪」的節'}。", file=sys.stderr)
        return 1
    if target["number"] >= 2 and not args.base:
        print(f"錯誤：受檢的是第 {target['number']} 輪，要以 --base 傳入第 {target['number'] - 1} 輪看的那一版快照"
              "（和 scan_targets.py 的 --base 相同），才分得出本輪新增或修正的 C#。", file=sys.stderr)
        return 1
    snapshot, base_version, error = scan.load_base(args.base)
    if error:
        print(error, file=sys.stderr)
        return 1
    cards_new, card_sources, warnings = scan.new_cards(base, snapshot, base_version,
                                                       Path(args.mapping) if args.mapping else None)
    mapping, error, more = scan.load_mapping(args.mapping, set(card_sources["snapshot"]) if snapshot else set())
    if error:
        print(error, file=sys.stderr)
        return 1
    warnings += more
    local_rel = f"ood-{topic}-history/局部圖"
    ctx = {"main": main_path, "version": args.version, "round": target["number"], "base_version": base_version,
           "local_dir": main_path.parent / f"ood-{topic}-history" / "局部圖", "local_rel": local_rel}
    table = conflicts_table(target)
    rows = force_rows(target)
    resolve_cards(rows, cards)
    scanned = {"row1": scan.row1_targets(base, mapping, cards_new), "row4": scan.row4_targets(base, mapping, cards_new)}
    changed_text = target["values"].get("被改動的句子", "無")
    earlier = [r for r in rounds if r["number"] < target["number"]]
    recheck = scan.recheck_targets(earlier, scan.changed_of(changed_text)) if changed_text != "無" else []
    leftovers = parse_leftovers(Path(args.refine_record), args.version) if args.refine_record else None
    design_reqs = parse_design_requirements(Path(args.ooa_record)) if args.ooa_record else None
    known_ids = set()
    for value in (args.ooa_record, args.refine_record):
        if value:
            known_ids |= set(QUESTION_ID.findall(Path(value).read_text(encoding="utf-8")))
    previous = next((r for r in rounds if r["number"] == target["number"] - 1), None)
    prior = {"number": previous["number"] if previous else None,
             "table": conflicts_table(previous) if previous else {},
             "rows": force_rows(previous) if previous else []}
    wants_view = RESOLUTION_VIEW in target["values"].get("產生", "")
    expected = expected_diagrams(ctx, table, prior, wants_view)
    given = [Path(d) for d in (args.diagram or [])]
    old_names = [d.name for d in given if OLD_DIAGRAM_NAME.match(d.stem)]
    if old_names:
        print(f"錯誤：{'、'.join(old_names)} 是舊的衝突圖檔名；這一輪要傳入 {local_rel}/ 裡的 {'、'.join(expected) or '（不用傳）'}。"
              "請以 gen_forces_diagram.py 重新產生。", file=sys.stderr)
        return 1
    missing = [name for name in expected if name not in {d.name for d in given}]
    if missing:
        why = "有衝突" if table else f"的「產生」寫了{RESOLUTION_VIEW}"
        print(f"錯誤：第 {target['number']} 輪{why}，--diagram 要傳入每組衝突一張的衝突圖，少了 {'、'.join(missing)}。", file=sys.stderr)
        return 1
    extra = [d.name for d in given if d.name not in expected]
    if extra:
        print(f"錯誤：第 {target['number']} 輪不需要 {'、'.join(extra)}：這一輪該有的衝突圖是 {'、'.join(expected) or '（沒有）'}。", file=sys.stderr)
        return 1
    diagrams = [parse_diagram(d) for d in given]
    skipped = ["這一輪沒有衝突，不畫衝突圖"] if not diagrams else None
    plantuml, plantuml_source = (None, "")
    if diagrams:
        plantuml, plantuml_source = find_plantuml(args.plantuml_jar)
        if plantuml is None:
            warnings = list(warnings) + [f"{UNVERIFIED}：{plantuml_source}"]
        else:
            print(f"PlantUML：{plantuml_source}", file=sys.stderr)
    checks = [
        (1, "Force 照關鍵句型逐字寫", check_verbatim(rows, cards)),
        (2, "每個 Force 有定位、分類、出處，分類與家族和句型所屬的卡一致", check_attributes(rows, cards)),
        (3, "每組衝突至少有兩個 Force", check_pairs(rows, table)),
        (4, "每個候選都有結論（沒有衝突的候選每項一列、引出空格與原文；預設的候選只收需求預設、有 Q# 且欄位齊全；被擋住的候選對到 Ⓒ前-2，只問需求），解方只寫模式名稱",
         check_conclusions(target, rows, table, cards, leftovers) + check_presets(target, cards, rounds, known_ids)
         + check_blocked(target, cards)),
        (5, "擴充性的出處是設計需求或增量擴充，衝突表寫出現在的設計為什麼做不到",
         check_extensibility(rows, table, design_reqs, base, ctx["local_dir"].parent / "主圖" / START_SNAPSHOT)),
        (6, "色條的標籤不當成 Force，用到一張卡就交代它的每一句", check_cards(rows, cards, target)),
        (7, "每組衝突一張：衝突點附註連到存在的操作並被箭頭射到，Force 標籤和察覺表一致，同一個模式同色同側、圖例，"
            "未化解用暖色且同一輪不重複、已化解用綠色，一則 Problem 便條，化解檢視射進 «C# 角色»",
         None if not diagrams else check_contents(diagrams, rows, table, prior)),
        (8, "衝突圖的檔名與位置、檔頭、類別與成員照主圖（結構上的衝突點畫整個類別），語法正確",
         None if not diagrams else [f"{d['path'].name}：{p}" for d in diagrams
                                    for p in check_format(d, base, ctx, plantuml)]),
        (9, "掃描表第 1、4 列的目標與要重核的既有 Force 都有交代", check_rescan(target, rows, scanned, recheck)),
        (10, "紀錄的輪次、節首、小節、衝突編號與本步的發現", check_record(rounds, target, ctx, expected, table)),
        (11, "候選先分型再查卡：每列寫出型與看到什麼，第 1 輪試的卡都屬於選到的型",
         check_typing(target, rows, cards, leftovers)),
        (12, "每組衝突都有 Template Method 的結論：三句都列進同一組，或寫一列為什麼填不出來",
         check_template_method(target, rows, table, cards)),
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
    print(json.dumps({"record": args.record, "round": target["number"], "main": args.main, "version": args.version,
                      "base": args.base, "diagram": args.diagram,
                      "new_cards": sorted(cards_new, key=lambda c: int(c[1:])), "checks": result, "warnings": warnings,
                      "unverified": unverified, "allow_unverified": args.allow_unverified},
                     ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
