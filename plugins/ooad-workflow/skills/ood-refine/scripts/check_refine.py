# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 Ⓑ 改過的主圖與精煉紀錄（--base 是本輪開始時的最新一版快照，當作改之前）：屬性私有、每個操作有行為附註、附註提到的操作（名稱後接括號者）主圖上都有類別宣告、
主圖的 @startuml 名稱與檔名相同且不帶版本、檔頭不寫版次沿革、檔頭的 R# 清單和紀錄一致、和快照相比的改動都被本輪的 R# 涵蓋、
雙向的 -- 關聯都已列進本輪「仍存在的耦合」並寫出理由、新增的類別名稱不含字表裡的模式字眼
（快照已有的類別名豁免；字表只涵蓋部分模式名稱與角色，其餘依邊界判準 Rule 3 判斷）、重跑時照 Form 的元素沒有被改動
且比對表交代範圍內的每個元素、紀錄的輪次連續且每輪的結構完整（節首的版號、待確認問題的狀態、設計決定的五個欄位）、
主圖每一行都認得且寫法各腳本讀得一致（例如單行類別沒寫 { } 會報錯）、PlantUML 語法正確（只做語法檢查，不轉檔、不量寬度：
看圖用的是 ood-architecture 每一輪產生的 Mermaid 圖，使用者補充，2026-12-01），以及本步的發現每一列的發現類型是代碼表的代碼、和紀錄裡的技術事實相符。
出處可以是需求原文的 S#（含 S#-P#、S#-L#）或 Q#（使用者的答案或需求預設），Q# 和 S# 一樣算數；
設計決定的「原文」也接受 Q#（使用者補充，2026-12-12）。
重跑的範圍與照 Form 畫的元素依 refine_scope.py 的判定（--scope-base 同 refine_scope.py 的 --base）。
找不到 PlantUML 時編譯檢查標未驗證、不算通過；加 --allow-unverified 可放行，輸出仍標未驗證。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import refine_scope as scope  # noqa: E402

# 邊界判準 Rule 3 的部分驗證：只列不容易和領域用語撞名的模式名稱與角色；State、Command 等常見的領域字不列，由 agent 依 Rule 判斷
MAIN_RE = re.compile(r"^ood-(.+)\.puml$")
SNAPSHOT_RE = re.compile(r"^v(\d+)-(起點|OOA|B|C後)-第(\d+)輪\.puml$")
PATTERN_WORDS = ("Strategy", "Observer", "Observable", "Factory", "Singleton", "Adapter", "Decorator", "Proxy", "Facade",
                 "Composite", "Template", "Handler", "Chain", "Visitor", "Builder", "Mediator", "Memento", "Context",
                 "Iterator", "Prototype", "Flyweight")
SECTION = re.compile(r"^## 第 (\d+) 輪\s*$")
H3 = re.compile(r"^### (.+?)\s*$")
BULLET = re.compile(r"^- (看的是|送回的原因|範圍|產生)：")
TABLE_HEADERS = {
    "比對表": ["元素（出處）", "比對", "結果"],
    "改動表": ["R#", "原則", "改動前", "改動後", "理由（症狀）"],
    "留給 Ⓒ 的清單": ["變化", "出處", "目前在模型中的位置"],
    "仍存在的耦合": ["耦合", "為什麼還在"],
    "待確認問題": ["#", "狀態", "說明"],
    "設計決定": ["要決定的事", "原文", "決定與理由", "另一種做法會改什麼", "回到哪一步"],
    "推論前提": ["前提", "用在哪裡"],
    "本步的發現": ["發現", "發現類型"],
}
REQUIRED_H3 = ["改動表", "留給 Ⓒ 的清單", "仍存在的耦合", "待確認問題", "設計決定", "推論前提", "本步的發現"]
# Q# 只收需求問題（提問判準 Rule 1）：要問與預設都還沒有使用者的回答，預設是需求預設（OOA 留下的與本步自己開的）；已解決後面可加括號寫怎麼解決
QUESTION_STATES = ("要問", "預設", "已解決")
OPEN_STATES = ("要問", "預設")
# 設計決定的「回到哪一步」只能是這幾步（樣板 refine-record.md；使用者補充，2026-12-02）
RETURN_STEPS = ("OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ")
OLD_DEFAULT_H3 = "預設"
# 發現類型代碼表（依據與發現判準 Rule 1）：只記發現，代碼的去處由 ooad 的出口表決定
FINDING_CODES = {
    "Ⓑ-1": "檢查通過",
    "Ⓑ-2": "要寫的元素需要 OOA 沒有的類別、屬性或繼承，或要寫的行為在需求原文與 Q#（使用者的答案或需求預設）都找不到出處"
            "（需求原文或 Q# 已寫、只差既有類別上的操作、參數或既有類別之間的線，依診斷表「承接需求」編 R#，不算 Ⓑ-2；"
            "Ⓓ 送回主體沒被滿足、依診斷判準 Rule 2 拆出的類別與抽象也不算）",
    "Ⓑ-3": "要改的元素是照 Form 畫的（不含重跑判準 Rule 2 只補行為附註的例外），理由是被改動的 S# 帶出的新變化",
    "Ⓑ-4": "待確認問題沒有原則能回答（只對要問的需求問題與需求預設（OOA 留下的與本步自己開的））",
    "Ⓑ-5": "要改的元素是照 Form 畫的，原因是違反設計原則（不論是 Ⓑ 自己看出、還是 Ⓓ 指出的依賴），或需求明寫的行為沒有元素承接、承接它必須改那個 C# 的元素",
    "分流-7": "卡住，以上都對不上",
}
ON_FORM = "落在照 Form 的"


def cells(line: str) -> list[str]:
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def parse_record(path: Path) -> list[dict]:
    rounds, current, h3 = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := SECTION.match(line):
            current = {"number": int(match.group(1)), "bullets": [], "h3": [], "tables": {}}
            rounds.append(current)
            h3 = None
            continue
        if current is None:
            continue
        if match := BULLET.match(line):
            current["bullets"].append(match.group(1))
            current.setdefault("bullet_lines", {})[match.group(1)] = line
        elif match := H3.match(line):
            h3 = match.group(1)
            current["h3"].append(h3)
            current["tables"][h3] = []
        elif h3 and line.startswith("|"):
            if set(line.strip()) <= set("|-: "):
                continue
            current["tables"][h3].append(cells(line))
    return rounds


def table_rows(round_: dict, name: str) -> list[list[str]]:
    rows = round_["tables"].get(name, [])
    return rows[1:] if rows else []


def name_in(name: str, text: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text) is not None


def form_ids(model: dict, mapping: dict | None) -> dict[str, list[str]]:
    index = scope.element_index(model)
    return {element_id: cards for element_id, info in index.items()
            if (cards := scope.is_form(element_id, info, model, mapping))}


def body_refs(model: dict) -> set[str]:
    refs = set()
    for relation in model["relations"]:
        refs.update(t for t in relation["tokens"] if t.startswith("R"))
    for texts in list(model["op_notes"].values()) + list(model["class_notes"].values()):
        for text in texts:
            refs.update(t for t in scope.source_tokens(text) if t.startswith("R"))
    return refs


def header_refs(model: dict) -> dict[str, str]:
    found = {}
    for line in model["header"]:
        if match := re.match(r"^(R\d+)\s+(.*)$", line):
            found[match.group(1)] = line
    return found


def own_elements(base, model, round_number) -> set[str] | None:
    """Ⓑ 這一輪要負責的元素：第 1 輪是整張圖（None）；重跑只有和快照相比新增或改動的元素。"""
    if round_number == 1 or base is None:
        return None
    old, new = scope.element_index(base), scope.element_index(model)
    return {element_id for element_id, info in new.items()
            if element_id not in old or (old[element_id].get("decl"), old[element_id].get("note"), old[element_id]["sources"])
            != (info.get("decl"), info.get("note"), info["sources"])}


def owned(element_id, own) -> bool:
    return own is None or element_id in own


def check_private(model, forms, own):
    problems = []
    for name, cls in model["classes"].items():
        for member, info in cls["members"].items():
            element_id = f"{name}.{member}"
            if (info["kind"] == "attribute" and owned(element_id, own) and element_id not in forms
                    and scope.visibility(info["decl"]) != "-"):
                problems.append(f"{element_id} 不是私有：{info['decl']}，依診斷表「屬性不是私有的」改成 -")
    return problems


def check_notes(model, own):
    problems = []
    for name, cls in model["classes"].items():
        if cls["kind"] == "enum":
            continue
        class_note = "\n".join(model["class_notes"].get(name, []))
        for member, info in cls["members"].items():
            if info["kind"] != "operation" or not owned(f"{name}.{member}", own):
                continue
            if (name, member) in model["op_notes"] or re.search(rf"^\s*{re.escape(member)}：", class_note, re.MULTILINE):
                continue
            problems.append(f"{name}.{member} 沒有行為附註：依樣板 main-diagram.puml 每個操作一則，補上 note … of {name}::{member}")
    return problems


def is_word_prefix(token: str, ident: str) -> bool:
    return token == ident or (token.startswith(ident) and not re.match(r"[A-Za-z0-9_]", token[len(ident)]))


def mentions(cell: str, item: dict) -> bool:
    """比對表的元素欄是否明確寫出這個元素：成員寫 `類別.成員`，或分開寫 `類別` 與 `成員`；線寫整條線或它的 S#-L#。"""
    ticks = [t.strip() for t in scope.BACKTICK.findall(cell)]
    if item["kind"] == "relation":
        if any(scope.normalize_identifier(t) == item["id"] for t in ticks):
            return True
        return any(t in cell for t in item["sources"] if re.fullmatch(r"S\d+-L\d+", t))
    if item["kind"] == "class":
        return any(is_word_prefix(t, item["id"]) for t in ticks)
    cls, member = item["id"].split(".", 1)
    if any(is_word_prefix(t, item["id"]) for t in ticks):
        return True
    return any(is_word_prefix(t, cls) for t in ticks) and any(is_word_prefix(t, member) for t in ticks)


def check_main(model: dict, diagram: Path) -> list[str]:
    """寫圖判準 Rule 1：直接改主圖，@startuml 名稱與檔名相同、不帶版本，檔頭不寫版次沿革（版號只在快照上）。"""
    problems = []
    if "-history" in diagram.parent.as_posix() or not MAIN_RE.match(diagram.name):
        problems.append(f"{diagram} 不是主圖：要檢查需求檔旁的 ood-<主題>.puml，快照只用 --base 傳入")
    if model["name"] != diagram.stem:
        problems.append(f"@startuml 的名稱「{model['name'] or '（空）'}」要和主圖檔名 {diagram.stem} 相同，不帶版本或階段")
    for line in model["header"]:
        if re.match(r"^總版本 v\d+", line) or "上一版：" in line:
            problems.append(f"檔頭「{line}」是版次沿革：主圖不寫版次沿革（寫圖判準 Rule 1），版號只在快照上，刪掉這一行")
    return problems


def snapshot_version(path: Path | None) -> int | None:
    match = SNAPSHOT_RE.match(path.name) if path else None
    return int(match.group(1)) if match else None


def check_record_versions(round_, base_path: Path | None, scope_base_path: Path | None) -> list[str]:
    """紀錄判準 Rule 1：看的是寫本輪開始時最新一版的 v<n>；重跑接著寫「比對 v<k>」；
    有新的 R# 時產生寫「存成 v<n+1>」，沒有時不寫「存成」。"""
    problems = []
    lines = round_.get("bullet_lines", {})
    viewed, produced = lines.get("看的是", ""), lines.get("產生", "")
    number = snapshot_version(base_path)
    if base_path is not None and number is None:
        return [f"--base 的檔名 {base_path.name} 不是快照 v<n>-<步驟>-第<輪>輪.puml：傳入 ood-<主題>-history/主圖/ 裡本輪開始時的最新一版"]
    if number is not None:
        if not re.search(rf"(?<![0-9])v{number}(?![0-9])", viewed):
            problems.append(f"第 {round_['number']} 輪「看的是」要寫本輪開始時的最新一版 v{number}（紀錄判準 Rule 1），現在是「{viewed}」")
        has_refs = any(row and re.fullmatch(r"R\d+", row[0]) for row in table_rows(round_, "改動表"))
        if has_refs and f"存成 v{number + 1}" not in produced:
            problems.append(f"第 {round_['number']} 輪有新的 R#：「產生」要寫「存成 v{number + 1}」（紀錄判準 Rule 1），現在是「{produced}」")
        if not has_refs and "存成" in produced:
            problems.append(f"第 {round_['number']} 輪沒有新的 R#、不存快照：「產生」寫「沒有新的 R#，主圖不變，不存快照」，現在是「{produced}」")
    compared = snapshot_version(scope_base_path)
    if round_["number"] > 1 and compared is not None and not re.search(rf"比對 v{compared}(?![0-9])", viewed):
        problems.append(f"第 {round_['number']} 輪是重跑：「看的是」要接著寫「比對 v{compared}」（--scope-base 那一版，紀錄判準 Rule 1），現在是「{viewed}」")
    return problems


def check_refs(base, model, rounds, round_):
    problems = []
    header = set(header_refs(model))
    if base is not None:
        new_header = header - set(header_refs(base))
        this_round = {row[0] for row in table_rows(round_, "改動表") if row and re.fullmatch(r"R\d+", row[0])}
        known = set(header_refs(base)) | body_refs(base)
        for ref in sorted(this_round - new_header, key=lambda x: int(x[1:])):
            problems.append(f"{ref} 是本輪改動表的一列，但主圖的檔頭沒有接續列出它（寫圖判準 Rule 1）")
        for ref in sorted(new_header - this_round, key=lambda x: int(x[1:])):
            problems.append(f"{ref} 是主圖檔頭本輪新增的 R#，但本輪的改動表沒有這一列（寫圖判準 Rule 1）")
        for ref in sorted(body_refs(model) - known - this_round, key=lambda x: int(x[1:])):
            problems.append(f"{ref} 用在圖上，但本輪的改動表與快照都沒有它")
        return problems
    body = body_refs(model)
    record = {row[0] for r in rounds if r["number"] <= round_["number"]
              for row in table_rows(r, "改動表") if row and re.fullmatch(r"R\d+", row[0])}
    for ref in sorted(body - header, key=lambda x: int(x[1:])):
        problems.append(f"{ref} 用在圖上，但檔頭的 R# 清單沒有它")
    for ref in sorted(header - record, key=lambda x: int(x[1:])):
        problems.append(f"{ref} 在檔頭清單上，但精煉紀錄的改動表沒有這一列")
    for ref in sorted(record - header, key=lambda x: int(x[1:])):
        problems.append(f"{ref} 在精煉紀錄的改動表上，但檔頭的 R# 清單沒有它")
    return problems


def check_diff(base, model, round_, forms):
    if base is None:
        return []
    refs = {row[0] for row in table_rows(round_, "改動表") if row}
    header = header_refs(model)
    coverage_rows = [" ".join(row) for row in table_rows(round_, "改動表")] + [header[r] for r in refs if r in header]
    coverage = "\n".join(coverage_rows)
    old, new = scope.element_index(base), scope.element_index(model)
    problems = []

    def touched_by_refs(element_id, info):
        if set(info["sources"]) & refs:
            return True
        if info["kind"] == "class":
            for other_id, other in new.items():
                same_class = other.get("class") == element_id and other_id != element_id
                relation = other["kind"] == "relation" and element_id in (other["src"], other["dst"])
                if (same_class or relation) and set(other["sources"]) & refs:
                    return True
        return False

    for element_id in sorted(set(new) - set(old)):
        info = new[element_id]
        name = info.get("member") or (element_id if info["kind"] == "class" else None)
        if element_id in forms or touched_by_refs(element_id, info) or (name and name_in(name, coverage)):
            continue
        problems.append(f"和快照相比新增的 {element_id} 沒有被本輪的 R# 涵蓋：依診斷判準 Rule 1 編 R#，"
                        "不是 Ⓑ 本輪該加的就從主圖拿掉（OOA 補的元素在快照裡已經有）")
    removed_classes = {element_id for element_id in set(old) - set(new)
                       if old[element_id]["kind"] == "class" and name_in(element_id, coverage)}
    for element_id in sorted(set(old) - set(new)):
        info = old[element_id]
        if info["kind"] == "relation" and {info["src"], info["dst"]} & removed_classes:
            continue
        if info["kind"] == "relation":
            tokens = [t for t in info["sources"] if "-L" in t or "-P" in t]
            meaning = re.sub(r"\[[^\]]*\]", "", base_label(base, element_id)).strip()
            same_row = any(name_in(info["src"], row) and name_in(info["dst"], row) and (not meaning or meaning in row)
                           for row in coverage_rows)
            if any(t in coverage for t in tokens) or same_row:
                continue
        else:
            name = info.get("member") or element_id
            if name_in(name, coverage):
                continue
        problems.append(f"和快照相比刪除的 {element_id} 沒有被本輪的 R# 涵蓋：在改動表的改動前寫出它，"
                        "或把它放回主圖")
    return problems


def base_label(model, key):
    for relation in model["relations"]:
        if relation["key"] == key:
            return relation["label"]
    return ""


def listed_coupling(relation: dict, rows: list[list[str]]) -> bool:
    """這條雙向關聯是否列在「仍存在的耦合」且寫了理由：耦合欄寫出整條線、兩端相同的 `A -- B`，或它的 S#-L#。"""
    item = {"kind": "relation", "id": relation["key"], "sources": relation["tokens"]}
    ends = {relation["src"], relation["dst"]}
    for row in rows:
        if len(row) < 2 or not row[0] or not row[1]:
            continue
        if mentions(row[0], item):
            return True
        for tick in scope.BACKTICK.findall(row[0]):
            match = scope.RELATION.match(tick.strip())
            if match and {match.group("src"), match.group("dst")} == ends and scope.is_undirected(match.group("arrow")):
                return True
    return False


def check_bidirectional(model, forms, own, round_):
    """邊界判準 Rule 2：寫不出反方向的唯一理由時不拿掉任何一個方向，改列進「仍存在的耦合」；已列進且寫了理由的不判失敗。"""
    rows = table_rows(round_, "仍存在的耦合")
    return [f"雙向關聯 {r['text']}：依邊界判準 Rule 2，寫得出反方向的唯一理由就照診斷表「雙向關聯」列的手法改並編 R#；"
            "寫不出時不拿掉任何方向，依紀錄判準 Rule 4 列進本輪「仍存在的耦合」並寫出理由"
            for r in model["relations"]
            if not r["hidden"] and scope.is_undirected(r["arrow"]) and r["key"] not in forms and r["src"] != r["dst"]
            and owned(r["key"], own) and not listed_coupling(r, rows)]


def check_pattern_names(model, forms, base):
    """邊界判準 Rule 3 只管新增的類別：快照（本輪開始時的最新一版）已有的類別名豁免。"""
    existing = set(base["classes"]) if base else set()
    return [f"新增的類別 {name} 含模式字眼 {word}：依邊界判準 Rule 3 改用領域用語"
            for name in model["classes"] if name not in forms and name not in existing
            for word in PATTERN_WORDS if word in name]


def check_rerun(base, model, round_, base_mapping, changed, targets, scope_base):
    if round_["number"] == 1:
        return []
    if changed is None and not targets and scope_base is None:
        return ["重跑要和 refine_scope.py 傳一樣的範圍：以 --scope-base 傳入這一步上一次做完時的最新一版快照，"
                "或以 --changed、--element 傳入送回的發現指到的 S# 與元素"]
    problems = []
    base_forms = form_ids(base, base_mapping)
    new_index = scope.element_index(model)
    for element_id in base_forms:
        if element_id not in new_index:
            problems.append(f"照 Form 畫的 {element_id} 被刪掉了：依重跑判準 Rule 2 不改圖，"
                            f"比對表寫「不改，{ON_FORM} C#」，並依該 Rule 的表記發現類型或列進仍存在的耦合")
            continue
        if new_index[element_id]["kind"] == "class":
            if base["classes"][element_id]["header_line"] != model["classes"][element_id]["header_line"]:
                problems.append(f"照 Form 畫的類別 {element_id} 的種類或 stereotype 被改了：依重跑判準 Rule 2 不改照 Form 的元素")
        elif new_index[element_id]["kind"] in ("attribute", "operation"):
            cls, member = element_id.split(".", 1)
            if base["classes"][cls]["members"][member]["decl"] != model["classes"][cls]["members"][member]["decl"]:
                problems.append(f"照 Form 畫的 {element_id} 的宣告被改了：依重跑判準 Rule 2 不改照 Form 的元素")
    changed_ids = scope.diff_snapshot(scope_base, base)[0] if scope_base is not None else None
    result = scope.classify(base, base_mapping, changed, targets, changed_ids)
    rows = table_rows(round_, "比對表")

    def mentioned(item, required_result):
        return any(mentions(row[0], item) and (not required_result or required_result in row[-1]) for row in rows if row)

    for item in result["form"]:
        if item["id"] in result["requested_form"]:
            if not mentioned(item, ON_FORM):
                problems.append(f"Ⓓ 指出的 {item['id']} 是照 Form（{'、'.join(item['cards'])}）畫的："
                                f"比對表的結果要寫「不改，{ON_FORM} {item['cards'][0]}」")
        elif not mentioned(item, "不比對"):
            problems.append(f"比對表沒有列出照 Form 的 {item['id']}：依紀錄判準 Rule 2 寫一列「照 Form（{'、'.join(item['cards'])}），不比對」")
    for item in result["diagnose"]:
        if not mentioned(item, False):
            problems.append(f"比對表沒有 {item['id']} 的比對結果：依紀錄判準 Rule 2 每個範圍內的元素一列，元素欄要寫出 `類別.成員` 或整條線")
    return problems


def check_record(rounds):
    problems = []
    if not rounds:
        return ["精煉紀錄沒有任何「## 第 n 輪」的節"]
    numbers = [r["number"] for r in rounds]
    if numbers != list(range(1, len(rounds) + 1)):
        problems.append(f"紀錄的輪次要從第 1 輪連續往下（樣板 refine-record.md 每一輪一節），現在是 {'、'.join(map(str, numbers))}：舊的節不改寫，新的一輪接續編號")
    for r in rounds:
        rerun = r["number"] > 1
        expected_bullets = ["看的是", "送回的原因", "範圍", "產生"] if rerun else ["看的是", "範圍", "產生"]
        if r["bullets"] != expected_bullets:
            problems.append(f"第 {r['number']} 輪的節首要依樣板與紀錄判準 Rule 1 依序寫 {'、'.join(expected_bullets)}，現在是 {'、'.join(r['bullets']) or '（沒有）'}")
        expected_h3 = (["比對表"] if rerun else []) + REQUIRED_H3
        if r["h3"] != expected_h3:
            problems.append(f"第 {r['number']} 輪的小節要依序是 {'、'.join(expected_h3)}，現在是 {'、'.join(r['h3'])}")
        for name in r["h3"]:
            rows = r["tables"].get(name, [])
            if name in TABLE_HEADERS and (not rows or rows[0] != TABLE_HEADERS[name]):
                problems.append(f"第 {r['number']} 輪的「{name}」要保留表頭 | {' | '.join(TABLE_HEADERS[name])} |，沒有內容也不能省略")
        problems += check_questions(r)
    return problems


def check_questions(round_):
    """待確認問題只收需求問題，狀態只用 要問、預設（需求預設：OOA 留下的與本步自己開的）、已解決（提問判準 Rule 1）；
    設計的事不開 Q#，依診斷判準 Rule 1 寫成「設計決定」，每一列五個欄位都要寫（樣板 refine-record.md）；
    「原文」寫相關需求的 S# 或 Q#（使用者的答案或需求預設），沒有就寫「無」。"""
    problems = []
    for row in table_rows(round_, "待確認問題"):
        if len(row) >= 2 and not row[1].startswith(QUESTION_STATES):
            problems.append(f"第 {round_['number']} 輪待確認問題 {row[0]} 的狀態是「{row[1]}」：只寫 要問、預設（需求預設：OOA 留下的與本步自己開的）"
                            "或 已解決（已解決可加括號寫怎麼解決）")
    if OLD_DEFAULT_H3 in round_["h3"]:
        problems.append(f"第 {round_['number']} 輪還有「### 預設」節：這一節已改成「### 設計決定」（樣板 refine-record.md），"
                        f"表頭 | {' | '.join(TABLE_HEADERS['設計決定'])} |；設計的事不開 Q#，依診斷判準 Rule 1 寫成設計決定，"
                        "需求預設（OOA 留下的與本步自己開的）只留在待確認問題")
    for row in table_rows(round_, "設計決定"):
        if not any(row):
            continue
        if len(row) != len(TABLE_HEADERS["設計決定"]):
            problems.append(f"第 {round_['number']} 輪設計決定「{row[0]}」有 {len(row)} 欄：依樣板 refine-record.md 寫五欄 "
                            f"| {' | '.join(TABLE_HEADERS['設計決定'])} |")
            continue
        subject, source, decision, other, back = row
        label = subject or "（空）"
        if re.fullmatch(r"Q\d+", subject):
            problems.append(f"第 {round_['number']} 輪設計決定的「要決定的事」寫了 {subject}：設計的事不開 Q#（提問判準 Rule 1），"
                            "改寫想做的改動與元素")
        for name, value in (("要決定的事", subject), ("決定與理由", decision), ("另一種做法會改什麼", other)):
            if value in ("", "—"):
                problems.append(f"第 {round_['number']} 輪設計決定「{label}」的「{name}」沒有寫（診斷判準 Rule 1、樣板 refine-record.md）")
        if source != "無" and not re.search(r"[SQ]\d+", source):
            problems.append(f"第 {round_['number']} 輪設計決定「{label}」的「原文」要寫相關需求原文與 S#，或使用者的答案、需求預設的 Q#，"
                            f"沒有就寫「無」，現在是「{source}」")
        if back not in RETURN_STEPS:
            problems.append(f"第 {round_['number']} 輪設計決定「{label}」的「回到哪一步」只能是 {'、'.join(RETURN_STEPS)} 其中一個，現在是「{back}」")
    return problems


def check_findings(round_, previous=None):
    """本步的發現：至少一列，發現類型都在代碼表裡，且和比對表、待確認問題相符。

    待確認問題中還沒有回答的 Q#，只有這一輪新出現、或狀態和上一輪（previous）不同的才要求 Ⓑ-4；
    沿用上一輪、狀態沒變的預設不必每輪重報（依據與發現判準 Rule 1）。這一輪的修改讓沿用的預設影響變了時
    agent 可以照樣寫 Ⓑ-4，腳本不擋，也不判斷。

    比對表有落在照 Form 的列時不要求一定有 Ⓑ-3／Ⓑ-5：卡上的 Form 本身就長這樣時不記發現類型，
    改列進「仍存在的耦合」（重跑判準 Rule 2）。反過來，有 Ⓑ-3／Ⓑ-5 時比對表必須寫出落在哪個 C#。
    """
    rows = [row for row in table_rows(round_, "本步的發現") if row and any(row)]
    if not rows:
        return [f"第 {round_['number']} 輪的「本步的發現」沒有任何一列：依依據與發現判準 Rule 1 每個發現寫一列，發現類型寫代碼（{'、'.join(FINDING_CODES)}）"]
    problems = []
    codes = set()
    for row in rows:
        code = row[-1] if len(row) >= 2 else ""
        if code not in FINDING_CODES:
            problems.append(f"發現「{row[0]}」的發現類型是「{code}」，不是依據與發現判準 Rule 1 代碼表的代碼：只寫 {'、'.join(FINDING_CODES)} 其中一個，"
                            "不寫下一步或去處")
            continue
        codes.add(code)
    on_form = [row for row in table_rows(round_, "比對表") if row and ON_FORM in row[-1]]
    for code in sorted(codes & {"Ⓑ-3", "Ⓑ-5"}):
        if not on_form:
            problems.append(f"本步的發現有 {code}，但比對表沒有任何一列的結果寫「不改，{ON_FORM} C#」：依重跑判準 Rule 2 寫出是哪個元素落在哪個 C#")
    open_questions = [row[0] for row in table_rows(round_, "待確認問題") if len(row) >= 2 and row[1].startswith(OPEN_STATES)]
    states = {row[0]: row[1] for row in table_rows(round_, "待確認問題") if len(row) >= 2}
    before = {row[0]: row[1] for row in table_rows(previous, "待確認問題") if len(row) >= 2} if previous else {}
    carried = {q for q in open_questions if q in before and before[q] == states[q]}
    reported = set().union(*[question_ids(row[0]) for row in rows if row[-1] == "Ⓑ-4"])
    missing = [q for q in open_questions if q not in reported and q not in carried]
    if missing:
        problems.append(f"待確認問題 {'、'.join(missing)} 是這一輪新出現或狀態改變、還沒有使用者的回答（要問，或 OOA 留下的、本步自己開的需求預設）："
                        "依依據與發現判準 Rule 1，本步的發現要有一列 Ⓑ-4 寫出這些 Q#（例如「Q1 沒有原則能回答」）；"
                        "沿用上一輪、狀態沒變的預設不必重報")
    if "Ⓑ-4" in codes and not open_questions:
        problems.append("本步的發現有 Ⓑ-4，但待確認問題沒有狀態為要問或預設的 Q#：依依據與發現判準 Rule 1，已解決的問題與設計決定不寫 Ⓑ-4")
    return problems


def previous_round(rounds, target):
    """紀錄中排在 target 前面的那一輪；target 是第一輪時回傳 None。"""
    index = rounds.index(target)
    return rounds[index - 1] if index > 0 else None


def question_ids(text: str) -> set[str]:
    """發現欄寫到的 Q#：Q1、Q2 各算一個，Q1–Q3 展開成 Q1 到 Q3。"""
    found = set()
    for match in re.finditer(r"Q(\d+)(?:\s*[–~-]\s*Q?(\d+))?", text):
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        found.update(f"Q{n}" for n in range(start, end + 1))
    return found


def check_compile(blueprint: Path, jar: str | None, model: dict, allow_unverified: bool) -> tuple[list[str], str | None]:
    """回傳 (問題, 未驗證的原因)。未驗證時：沒給 --allow-unverified 算一個問題；給了就不算問題，但仍回報原因。"""
    problems, unverified = check_plantuml(blueprint, jar)
    if unverified and not allow_unverified:
        problems = [f"{unverified}；不算通過"]
    return model["errors"] + problems, unverified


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



def check_plantuml(blueprint: Path, jar: str | None) -> tuple[list[str], str | None]:
    base_cmd, source = find_plantuml(jar)
    if base_cmd is None:
        return [], f"未驗證（PlantUML 編譯沒有執行，不算通過）：{source}"
    print(f"PlantUML：{source}", file=sys.stderr)
    return check_syntax_only(base_cmd, blueprint), None


def check_syntax_only(base_cmd: list[str], blueprint: Path) -> list[str]:
    """只做 PlantUML 的語法檢查（-checkonly），不轉檔、不量寬度；有錯時再以 -syntax 取得出錯的行。"""
    completed = subprocess.run([*base_cmd, "-charset", "UTF-8", "-checkonly", str(blueprint.resolve())],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
    if completed.returncode == 0:
        return []
    detail = subprocess.run([*base_cmd, "-charset", "UTF-8", "-syntax"], input=blueprint.read_text(encoding="utf-8"),
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [line.strip() for line in detail.stdout.splitlines() if line.strip()]
    if len(lines) >= 2 and lines[0] == "ERROR" and lines[1].isdigit():
        return [f"PlantUML 語法錯誤：從 @startuml 算起第 {int(lines[1]) + 1} 行附近，{' '.join(lines[2:]) or '請用 PlantUML 預覽查看'}"]
    return [f"PlantUML 語法錯誤：{(completed.stderr or completed.stdout).strip()[:500]}"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 Ⓑ 改過的主圖與精煉紀錄。")
    parser.add_argument("diagram", help="主圖 ood-<主題>.puml（需求檔旁，不是快照）")
    parser.add_argument("--record", required=True, help="精煉紀錄 ood-<主題>-refine.md")
    parser.add_argument("--base", required=True, help="改之前：本輪開始時的最新一版快照 ood-<主題>-history/主圖/v<n>-<步驟>-第<輪>輪.puml")
    parser.add_argument("--round", type=int, help="要檢查紀錄的第幾輪；預設最後一輪")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；圖上有 C# 標記時必填")
    parser.add_argument("--scope-base", help="重跑時列範圍用的快照，和 refine_scope.py 的 --base 相同（這一步上一次做完時的最新一版）")
    parser.add_argument("--changed", help="重跑時送回的發現指到的 S#，以逗號分隔；和 refine_scope.py 相同")
    parser.add_argument("--element", action="append", default=[], help="重跑時送回的發現指到的元素：類別、類別.成員或 A-B（兩個類別之間的線；舊寫法 A->B 要加引號）；可重複；和 refine_scope.py 相同")
    parser.add_argument("--plantuml-jar", help="plantuml.jar（或 plantuml 執行檔）的路徑；未給時依序找環境變數 PLANTUML_JAR、"
                        "PATH 上的 plantuml、~/.vscode 或 ~/.cursor 擴充套件 jebbs.plantuml-* 附的 plantuml.jar（取版本最新），都找不到時編譯檢查標未驗證且不通過")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="明確允許未驗證的 PlantUML 編譯檢查不阻擋通過；輸出仍標未驗證。未給時未驗證算不通過。")
    return parser.parse_args()


NOTE_CALL = re.compile(r"(?<![\w])([A-Za-z_]\w*)\(")


def check_note_calls(model) -> list[str]:
    """附註呼叫的操作（`名稱(`）必須是主圖上某個類別宣告的操作：刪掉操作或搬走責任時，提到它的附註要一起改。"""
    operations = {member for cls in model["classes"].values() for member, info in cls["members"].items()
                  if info["kind"] == "operation"}
    sources = [(f"{c}::{m} 的行為附註", t) for (c, m), texts in model["op_notes"].items() for t in texts]
    sources += [(f"{c} 的類別附註", t) for c, texts in model["class_notes"].items() for t in texts]
    problems = []
    for label, text in sources:
        for name in dict.fromkeys(NOTE_CALL.findall(text)):
            if name not in operations and name not in ("IF", "FOR"):
                problems.append(f"{label}提到 {name}()，主圖上沒有任何類別有這個操作：補上操作，或把附註改成圖上已有的操作")
    return problems


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    for label, value in (("主圖", args.diagram), ("精煉紀錄", args.record), ("快照", args.base),
                         ("範圍用的快照", args.scope_base), ("對照表", args.mapping)):
        if value and not Path(value).is_file():
            print(f"錯誤：找不到{label} {value}，請確認路徑。", file=sys.stderr)
            return 1
    try:
        changed = scope.parse_changed(args.changed)
    except ValueError:
        print(f"錯誤：--changed 要寫 S#，例如 S3,S7；收到 {args.changed}。", file=sys.stderr)
        return 1
    diagram = Path(args.diagram)
    model = scope.parse_blueprint(diagram)
    base_path = Path(args.base)
    base = scope.parse_blueprint(base_path)
    scope_base_path = Path(args.scope_base) if args.scope_base else None
    scope_base = scope.parse_blueprint(scope_base_path) if scope_base_path else None
    mapping = scope.parse_mapping(Path(args.mapping)) if args.mapping else None
    if mapping is None and (scope.has_cards(base) or scope.has_cards(model)):
        print("錯誤：圖上有 C# 標記，但沒有給 --mapping。請傳入 Ⓒ 後半的對照表，才分得出照 Form 畫的元素。", file=sys.stderr)
        return 1
    rounds = parse_record(Path(args.record))
    target = next((r for r in rounds if r["number"] == args.round), None) if args.round else (rounds[-1] if rounds else None)
    if target is None:
        print(f"錯誤：精煉紀錄沒有第 {args.round} 輪。", file=sys.stderr)
        return 1
    forms = form_ids(model, mapping)
    own = own_elements(base, model, target["number"])
    compile_problems, unverified = check_compile(diagram, args.plantuml_jar, model, args.allow_unverified)
    checks = [
        (1, "屬性都是私有", check_private(model, forms, own)),
        (2, "每個操作都有行為附註", check_notes(model, own)),
        (3, "主圖的名稱不帶版本、檔頭不寫版次沿革，R# 清單和紀錄一致",
         check_main(model, diagram) + check_refs(base, model, rounds, target)),
        (4, "和快照相比的新增、刪除都被本輪的 R# 涵蓋", check_diff(base, model, target, forms)),
        (5, "雙向的 -- 關聯都已列進本輪「仍存在的耦合」並寫出理由（照 Form 的豁免）", check_bidirectional(model, forms, own, target)),
        (6, "新增的類別名稱不含模式字眼（快照已有的類別與照 Form 的豁免）", check_pattern_names(model, forms, base)),
        (7, "重跑時照 Form 的元素沒被改動，比對表交代範圍內的每個元素",
         check_rerun(base, model, target, mapping, changed, args.element, scope_base)),
        (8, "紀錄的輪次連續，每輪的節首與小節完整，受檢那一輪的節首版號和快照相符",
         check_record(rounds) + check_record_versions(target, base_path, scope_base_path)),
        (9, "主圖每一行都認得、寫法各腳本讀得一致，PlantUML 語法正確", compile_problems),
        (10, "本步的發現每一列的發現類型是代碼表的代碼，且和技術事實相符", check_findings(target, previous_round(rounds, target))),
        (11, "附註提到的操作（名稱後接括號者）主圖上都有類別宣告", check_note_calls(model)),    ]
    result = [{"no": no, "check": name, "ok": not problems, "problems": problems} for no, name, problems in checks]
    if unverified:
        result[8]["unverified"] = unverified
    failed = [item for item in result if not item["ok"]]
    print(f"{len(result) - len(failed)}/{len(result)} 項通過", file=sys.stderr)
    if unverified:
        note = ("（--allow-unverified：經使用者同意略過，不阻擋通過）" if args.allow_unverified
                else "（不算通過）")
        print(f"未驗證：plantuml 編譯檢查沒有執行{note}", file=sys.stderr)
    print(json.dumps({"diagram": str(diagram), "base": args.base, "record": args.record, "round": target["number"],
                      "unverified": ["plantuml"] if unverified else [], "allow_unverified": args.allow_unverified,
                      "checks": result}, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
