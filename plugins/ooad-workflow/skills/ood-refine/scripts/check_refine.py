# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 Ⓑ 的設計藍圖與精煉紀錄：屬性私有、每個操作有行為附註、檔頭的版次沿革與 R# 清單和紀錄一致（只比到受檢的那一輪）、
和底圖相比的改動都被本輪的 R# 或 OOA 的改動涵蓋、雙向的 -- 關聯都已列進本輪「仍存在的耦合」並寫出理由、新增的類別名稱不含字表裡的模式字眼
（底圖已有的類別名豁免；字表只涵蓋部分模式名稱與角色，其餘依邊界判準 Rule 3 判斷）、重跑時照 Form 的元素沒有被改動
且比對表交代範圍內的每個元素與每個 OOA 新元素、紀錄的輪次連續且每輪的結構完整、藍圖每一行都認得、PlantUML 能編譯
且寬度在 4096 像素以內（轉檔只到暫存目錄），以及本步的發現每一列的發現類型是代碼表的代碼、和紀錄裡的技術事實相符。照 Form 畫的元素與 OOA 新元素依 refine_scope.py 的判定。
找不到 PlantUML 時編譯檢查標未驗證、不算通過；加 --allow-unverified 可放行，輸出仍標未驗證。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import refine_scope as scope  # noqa: E402

# 邊界判準 Rule 3 的部分驗證：只列不容易和領域用語撞名的模式名稱與角色；State、Command 等常見的領域字不列，由 agent 依 Rule 判斷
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
    "本步的發現": ["發現", "發現類型"],
}
REQUIRED_H3 = ["改動表", "留給 Ⓒ 的清單", "仍存在的耦合", "待確認問題", "本步的發現"]
# 發現類型代碼表（依據與發現判準 Rule 1）：只記發現，代碼的去處由 ooad 的出口表決定
FINDING_CODES = {
    "Ⓑ-1": "檢查通過",
    "Ⓑ-2": "要寫的元素或行為，在 OOA 紀錄裡找不到出處 S#",
    "Ⓑ-3": "要改的元素是照 Form 畫的，理由是被改動的 S# 帶出的新變化或 Ⓓ 指出的依賴",
    "Ⓑ-4": "待確認問題沒有原則能回答",
    "Ⓑ-5": "要改的元素是照 Form 畫的，違反設計原則的原因是那個 C# 的套法",
    "分流-7": "卡住，以上都對不上",
}
ON_FORM = "落在照 Form 的"
MAX_WIDTH = 4096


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
            if match.group(1) == "產生":
                current["produced"] = line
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
    """Ⓑ 這一輪要負責的元素：第 1 輪是整張圖（None）；重跑只有和底圖相比新增或改動的元素。"""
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
            problems.append(f"{name}.{member} 沒有行為附註：依樣板 design-blueprint.puml 每個操作一則，補上 note … of {name}::{member}")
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


def same_line(item: dict, info: dict) -> bool:
    """兩條線是同一條 OOA 線：兩端相同，而且共用同一個 S#-L#（帶進新版時改了箭頭或多重性也認得）。"""
    if info["kind"] != "relation":
        return False
    src, rest = item["id"].split(" ", 1)
    ends = {src, rest.rsplit(" ", 1)[-1]}
    lines = {t for t in item["sources"] if re.fullmatch(r"S\d+-L\d+", t)}
    return {info["src"], info["dst"]} == ends and bool(lines & set(info["sources"]))


def present(item: dict, index: dict) -> bool:
    if item["id"] in index:
        return True
    return item["kind"] == "relation" and any(same_line(item, info) for info in index.values())


def same_file(a: Path, b: Path | None) -> bool:
    if b is None:
        return False
    return a.resolve() == b.resolve() or a.read_bytes() == b.read_bytes()


def check_version(model, blueprint: Path, base, base_path: Path | None, round_):
    """版次沿革：檔頭第一則是「總版本 v<n>：由 Ⓑ 初步精煉產生。上一版：…」，@startuml 名稱的版號相同；
    第 1 輪的上一版寫 OOA 類別圖；重跑另存的新版，上一版是底圖檔名、版號是底圖 +1。重跑沒有另存新版時不檢查。"""
    if round_["number"] > 1 and same_file(blueprint, base_path):
        return []
    first = model["header"][0] if model["header"] else ""
    match = re.match(r"^總版本 v(\d+)：由 Ⓑ 初步精煉產生。上一版：(.+)$", first)
    if not match:
        return [f"檔頭第一則註解要依樣板寫「總版本 v<n>：由 Ⓑ 初步精煉產生。上一版：…」，現在是「{first}」"]
    number, previous = int(match.group(1)), match.group(2)
    problems = []
    name_version = re.search(r"-v(\d+)$", model["name"])
    if not name_version or int(name_version.group(1)) != number:
        problems.append(f"@startuml 的名稱 {model['name'] or '（空）'} 和檔頭的版號 v{number} 不一致")
    if re.fullmatch(r"ood-.+-v\d+", blueprint.stem) and blueprint.stem != model["name"]:
        problems.append(f"@startuml 的名稱 {model['name']} 和檔名 {blueprint.stem} 不一致")
    if round_["number"] == 1:
        if not previous.startswith("無，底圖是 OOA 類別圖"):
            problems.append(f"第 1 輪的上一版不符寫圖判準 Rule 1：要寫「無，底圖是 OOA 類別圖 <檔名>」，現在是「{previous}」")
        elif base_path and re.fullmatch(r"ooa-.+", base_path.stem) and base_path.name not in previous:
            problems.append(f"上一版寫的 OOA 類別圖不是 {base_path.name}")
        return problems
    if base_path and re.fullmatch(r"ood-.+-v\d+", base_path.stem) and previous.strip() != base_path.name:
        problems.append(f"重跑另存的新版不符寫圖判準 Rule 1：上一版要寫底圖的檔名 {base_path.name}，現在是「{previous}」")
    base_version = re.search(r"總版本 v(\d+)", base["header"][0]) if base and base["header"] else None
    if base_version and number != int(base_version.group(1)) + 1:
        problems.append(f"新版的版號要是底圖 v{base_version.group(1)} 加 1，現在是 v{number}")
    return problems


def check_refs(base, model, rounds, round_):
    problems = []
    header = set(header_refs(model))
    if round_["number"] > 1 and base is not None:
        new_header = header - set(header_refs(base))
        this_round = {row[0] for row in table_rows(round_, "改動表") if row and re.fullmatch(r"R\d+", row[0])}
        known = set(header_refs(base)) | body_refs(base)
        for ref in sorted(this_round - new_header, key=lambda x: int(x[1:])):
            problems.append(f"{ref} 是本輪改動表的一列，但新版的檔頭沒有接續列出它（寫圖判準 Rule 2）")
        for ref in sorted(new_header - this_round, key=lambda x: int(x[1:])):
            problems.append(f"{ref} 是新版檔頭新增的 R#，但本輪的改動表沒有這一列（寫圖判準 Rule 2）")
        for ref in sorted(body_refs(model) - known - this_round, key=lambda x: int(x[1:])):
            problems.append(f"{ref} 用在圖上，但本輪的改動表與底圖都沒有它")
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


def check_diff(base, model, round_, forms, ooa_new_items, ooa_ids, changed):
    if base is None:
        return []
    rerun = round_["number"] > 1
    ooa_new_ids = {item["id"] for item in ooa_new_items}
    ooa_new_relations = [item for item in ooa_new_items if item["kind"] == "relation"]
    comparison = table_rows(round_, "比對表")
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
        if rerun and (element_id in ooa_new_ids or any(same_line(item, info) for item in ooa_new_relations)):
            continue
        problems.append(f"新增的 {element_id} 沒有被本輪的 R# 涵蓋，也不是 OOA 新抽出的元素：依診斷判準 Rule 1 編 R#，"
                        "或依重跑判準 Rule 3 交代 OOA 新元素（要在 OOA 類別圖與追溯索引找得到）")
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
        item = {"kind": info["kind"], "id": element_id, "sources": info["sources"]}
        if (rerun and changed and element_id not in ooa_ids
                and scope.sentence_numbers(info["sources"]) & changed
                and any(row and mentions(row[0], item) and "OOA 已刪除" in row[-1] for row in comparison)):
            continue
        problems.append(f"刪除的 {element_id} 沒有被本輪的 R# 涵蓋：在改動表的改動前寫出它；"
                        "若是 OOA 刪掉的，依重跑判準 Rule 3 在比對表寫一列「OOA 已刪除」")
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
    """邊界判準 Rule 3 只管新增的類別：底圖（第 1 輪是 OOA 類別圖，重跑是上一版）已有的類別名豁免。"""
    existing = set(base["classes"]) if base else set()
    return [f"新增的類別 {name} 含模式字眼 {word}：依邊界判準 Rule 3 改用領域用語"
            for name in model["classes"] if name not in forms and name not in existing
            for word in PATTERN_WORDS if word in name]


def check_rerun(base, model, round_, base_mapping, changed, targets, ooa_new_items):
    if round_["number"] == 1:
        return []
    if base is None:
        return ["重跑的紀錄要以 --base 傳入底圖（最新的總版本）"]
    if changed is None and not targets:
        return ["重跑要以 --changed 傳入被改動的 S#，或以 --element 傳入 Ⓓ 指出的元素"]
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
    result = scope.classify(base, base_mapping, changed, targets)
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
    for item in ooa_new_items:
        candidates = [row for row in rows if row and mentions(row[0], item)]
        row = next((row for row in candidates if "帶進新版" in row[-1]), candidates[0] if candidates else None)
        if row is None:
            problems.append(f"比對表沒有交代 OOA 新元素 {item['id']}：依重跑判準 Rule 3 寫「帶進新版」，或「已由 … 承接，不帶進新版」")
        elif "不帶進新版" in row[-1]:
            if present(item, new_index):
                problems.append(f"比對表寫 OOA 新元素 {item['id']}「不帶進新版」，新版卻有它")
        elif "帶進新版" in row[-1]:
            if not present(item, new_index):
                problems.append(f"比對表寫 OOA 新元素 {item['id']}「帶進新版」，新版卻沒有它")
        else:
            problems.append(f"OOA 新元素 {item['id']} 的結果要寫「帶進新版」或「不帶進新版」，現在是「{row[-1]}」")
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
    return problems


def check_findings(round_):
    """本步的發現：至少一列，發現類型都在代碼表裡，且和比對表、待確認問題相符。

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
    open_questions = [row[0] for row in table_rows(round_, "待確認問題") if len(row) >= 2 and "未解決" in row[1]]
    reported = set().union(*[question_ids(row[0]) for row in rows if row[-1] == "Ⓑ-4"])
    missing = [q for q in open_questions if q not in reported]
    if missing:
        problems.append(f"待確認問題 {'、'.join(missing)} 未解決：依依據與發現判準 Rule 1，本步的發現要有一列 Ⓑ-4 寫出這些 Q#（例如「Q1 沒有原則能回答」）")
    if "Ⓑ-4" in codes and not open_questions:
        problems.append("本步的發現有 Ⓑ-4，但待確認問題沒有「未解決」的 Q#：依依據與發現判準 Rule 1，關閉的問題不寫 Ⓑ-4")
    return problems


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
    unparsed = [f"認不得的行：{line}（範圍與差異比對可能漏掉元素，請改成類別、成員、線或附註的寫法）" for line in model["unparsed"]]
    problems, unverified = check_plantuml(blueprint, jar)
    if unverified and not allow_unverified:
        problems = [f"{unverified}；不算通過"]
    return unparsed + problems, unverified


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
    with tempfile.TemporaryDirectory() as out_dir:
        completed = subprocess.run([*base_cmd, "-charset", "UTF-8", "-tsvg", "-o", out_dir, str(blueprint.resolve())],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
        svgs = list(Path(out_dir).glob("*.svg"))
        if completed.returncode != 0 or not svgs:
            return [f"PlantUML 編譯失敗：{(completed.stderr or completed.stdout).strip()[:500]}"], None
        problems = []
        for svg in svgs:
            match = re.search(r'<svg[^>]*\bwidth="(\d+)px"', svg.read_text(encoding="utf-8", errors="replace"))
            if match and int(match.group(1)) > MAX_WIDTH:
                problems.append(f"{svg.stem} 寬 {match.group(1)} 像素，超過 {MAX_WIDTH}：參數寫成 (…)、長附註拆行或用隱藏線往下疊")
        return problems, None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 Ⓑ 的設計藍圖與精煉紀錄。")
    parser.add_argument("blueprint", help="這一輪產生的總版本 ood-<主題>-v<n>.puml；重跑沒有另存新版時傳入底圖本身")
    parser.add_argument("--record", required=True, help="精煉紀錄 ood-<主題>-refine.md")
    parser.add_argument("--base", help="底圖：第 1 輪是 OOA 類別圖，重跑是最新的總版本")
    parser.add_argument("--round", type=int, help="要檢查紀錄的第幾輪；預設最後一輪")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；底圖有 C# 標記時必填")
    parser.add_argument("--changed", help="重跑時被改動的 S#，以逗號分隔")
    parser.add_argument("--element", action="append", default=[], help="重跑時 Ⓓ 指出的元素：類別、類別.成員或 A->B；可重複")
    parser.add_argument("--ooa", help="OOA 類別圖 ooa-<主題>.puml；重跑且給 --changed 時必填")
    parser.add_argument("--ooa-record", help="OOA 紀錄 ooa-<主題>.md；重跑且給 --changed 時必填，OOA 元素的出處取它的追溯索引")
    parser.add_argument("--plantuml-jar", help="plantuml.jar（或 plantuml 執行檔）的路徑；未給時依序找環境變數 PLANTUML_JAR、"
                        "PATH 上的 plantuml、~/.vscode 或 ~/.cursor 擴充套件 jebbs.plantuml-* 附的 plantuml.jar（取版本最新），都找不到時編譯檢查標未驗證且不通過")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="明確允許未驗證的 PlantUML 編譯檢查不阻擋通過；輸出仍標未驗證。未給時未驗證算不通過。")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    for label, value in (("藍圖", args.blueprint), ("精煉紀錄", args.record), ("底圖", args.base), ("對照表", args.mapping)):
        if value and not Path(value).is_file():
            print(f"錯誤：找不到{label} {value}，請確認路徑。", file=sys.stderr)
            return 1
    try:
        changed = scope.parse_changed(args.changed)
    except ValueError:
        print(f"錯誤：--changed 要寫 S#，例如 S3,S7；收到 {args.changed}。", file=sys.stderr)
        return 1
    blueprint = Path(args.blueprint)
    model = scope.parse_blueprint(blueprint)
    base = scope.parse_blueprint(Path(args.base)) if args.base else None
    mapping = scope.parse_mapping(Path(args.mapping)) if args.mapping else None
    if mapping is None and ((base and scope.has_cards(base)) or scope.has_cards(model)):
        print("錯誤：圖上有 C# 標記，但沒有給 --mapping。請傳入 Ⓒ 後半的對照表，才分得出照 Form 畫的元素。", file=sys.stderr)
        return 1
    rounds = scope_rounds = parse_record(Path(args.record))
    target = next((r for r in rounds if r["number"] == args.round), None) if args.round else (rounds[-1] if rounds else None)
    if target is None:
        print(f"錯誤：精煉紀錄沒有第 {args.round} 輪。", file=sys.stderr)
        return 1
    ooa_new_items, ooa_ids = [], set()
    if target["number"] > 1 and changed is not None:
        ooa, error = scope.load_ooa(args.ooa, args.ooa_record)
        if error:
            print(error, file=sys.stderr)
            return 1
        ooa_new_items = scope.ooa_new(ooa, scope.element_index(base), changed) if base else []
        ooa_ids = set(ooa)
    forms = form_ids(model, mapping)
    own = own_elements(base, model, target["number"])
    base_path = Path(args.base) if args.base else None
    compile_problems, unverified = check_compile(blueprint, args.plantuml_jar, model, args.allow_unverified)
    checks = [
        (1, "屬性都是私有", check_private(model, forms, own)),
        (2, "每個操作都有行為附註", check_notes(model, own)),
        (3, "檔頭的版次沿革與 R# 清單和紀錄一致",
         check_version(model, blueprint, base, base_path, target) + check_refs(base, model, scope_rounds, target)),
        (4, "和底圖相比的新增、刪除都被本輪的 R# 或 OOA 的改動涵蓋",
         check_diff(base, model, target, forms, ooa_new_items, ooa_ids, changed)),
        (5, "雙向的 -- 關聯都已列進本輪「仍存在的耦合」並寫出理由（照 Form 的豁免）", check_bidirectional(model, forms, own, target)),
        (6, "新增的類別名稱不含模式字眼（底圖已有的類別與照 Form 的豁免）", check_pattern_names(model, forms, base)),
        (7, "重跑時照 Form 的元素沒被改動，比對表交代範圍內的每個元素與每個 OOA 新元素",
         check_rerun(base, model, target, mapping, changed, args.element, ooa_new_items)),
        (8, "紀錄的輪次連續，每輪的節首與小節完整", check_record(rounds)),
        (9, "藍圖每一行都認得，PlantUML 能編譯且寬度在 4096 以內", compile_problems),
        (10, "本步的發現每一列的發現類型是代碼表的代碼，且和技術事實相符", check_findings(target)),
    ]
    result = [{"no": no, "check": name, "ok": not problems, "problems": problems} for no, name, problems in checks]
    if unverified:
        result[8]["unverified"] = unverified
    failed = [item for item in result if not item["ok"]]
    print(f"{len(result) - len(failed)}/{len(result)} 項通過", file=sys.stderr)
    if unverified:
        note = ("（--allow-unverified：經使用者同意略過，不阻擋通過）" if args.allow_unverified
                else "（不算通過）")
        print(f"未驗證：plantuml 編譯檢查沒有執行{note}", file=sys.stderr)
    print(json.dumps({"blueprint": str(blueprint), "record": args.record, "round": target["number"],
                      "unverified": ["plantuml"] if unverified else [], "allow_unverified": args.allow_unverified,
                      "checks": result}, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
