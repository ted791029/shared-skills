# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""列出 Ⓓ 要檢查的依賴：解析主圖 ood-<主題>.puml 的類別、線與附註，列出每條線的依賴方向（誰依賴誰），
以及行為附註裡提到別的類別、兩者之間還沒有線的依賴候選；給 --config 時，依架構設定檔的模組表另列跨模組的依賴、
Level 0 依賴插件的種類（kind，依賴判準 Rule 5：用到的一方照 Form 畫的 → form；要建立具體類別 → create；其餘 → use）、
模組之間的循環、插件之間依賴的被依賴類別是不是具體類別，以及每組模組配對的依賴者（pair_owner）。
判斷循環時，除了線，也看成員宣告裡的型別（屬性型別、操作的參數與回傳型別），例如抽象的操作回傳另一個模組的類別；
這種只寫在型別上的依賴只用來找循環（造成循環的列在 module_cycle_types），不列進其他依賴清單與 pair_owner。
依賴一律掃整張主圖（單向依賴要看全圖）；給 --base 時另列和那一版快照相比改過的類別（新增、刪除，或宣告、成員、線、附註有變），
更新時只重判這些類別（紀錄判準 Rule 1）。
照 Form 畫的元素依線的 C# 標籤、類別的 «C# 角色» 與 Ⓒ 後半對照表的「領域元素」欄判斷，解析方式與 ood-refine 的 refine_scope.py 相同（複製，不跨 skill 引用）。
主圖有認不得的行，或各腳本（含本 skill 的 gen_mermaid.py）讀法不一致的寫法（例如單行類別沒寫 { }）時，列出行號與改法並以 1 結束。"""

import argparse
import json
import re
import sys
from pathlib import Path

# ===== 以下的解析與 ood-refine/scripts/refine_scope.py 相同（複製）=====
CLASS_HEADER = re.compile(r"^(abstract\s+class|class|interface|enum)\s+(\w+)\b(.*?)(\{)?\s*$")
STEREOTYPE = re.compile(r"<<(.+?)>>")
ARROW = r"(?P<arrow>[<*o]?\|?(?:[-.]+\[[^\]]*\][-.]*|[-.]{2,}|-(?=>))(?:(?:right|left|up|down)[-.]*)?\|?[>*o]?)"
RELATION = re.compile(
    r'^(?P<src>\w+)\s*(?:"(?P<m1>[^"]*)")?\s*' + ARROW + r'\s*(?:"(?P<m2>[^"]*)")?\s*(?P<dst>\w+)\s*(?::\s*(?P<label>.*))?$'
)
NOTE_OP = re.compile(r"^note\s+(left|right|top|bottom)\s+of\s+(\w+)::(\w+)\s*(?::\s*(.*))?$")
NOTE_CLASS = re.compile(r"^note\s+(left|right|top|bottom)\s+of\s+(\w+)\s*(?::\s*(.*))?$")
NOTE_LINK = re.compile(r"^note\s+(?:(?:left|right|top|bottom)\s+)?on\s+link\s*(?::\s*(.*))?$")
NOTE_OTHER = re.compile(r"^note\b")
NOTE_FLOATING_BLOCK = re.compile(r"^note\s+as\s+\w+\s*$")
DIRECTIVE = re.compile(r"^(@startuml|@enduml|hide\b|show\b|skinparam\b|!|title\b|allowmixing\b|left to right|top to bottom|scale\b)")
PAREN_GROUP = re.compile(r"（([^（）]*)）")
TOKEN = re.compile(r"S\d+(?:[-–]S?\d+|-[PL]\d+)?|R\d+|C\d+|Q\d+")
RANGE = re.compile(r"^S(\d+)[-–]S?(\d+)$")
SENTENCE = re.compile(r"^S(\d+)")
CARD = re.compile(r"C\d+")
MEMBER_LINE = re.compile(r"^\s*(\w+)：")
BACKTICK = re.compile(r"`([^`]+)`")
ROUND_REF = re.compile(r"R\d+")


# ---------- 寫法檢查：只收各 OOD skill 的腳本與本 skill 的 gen_mermaid.py 都讀得到的寫法（各 skill 各帶一份，內容相同） ----------

STRICT_CLASS = re.compile(r"^(abstract\s+class|class|interface|enum)\s+[A-Za-z_]\w*(?:\s*<<[^>]*>>)*\s*(?:#[0-9A-Fa-f]{6})?\s*\{$")
CLASS_START = re.compile(r"^(abstract\s+class|class|interface|enum)\b")
STRICT_RELATION = re.compile(
    r'^[A-Za-z_]\w*\s+(?:"[^"]*"\s+)?\S*?(?:--|\.\.|-\[[^\]]*\]-)\S*\s+(?:"[^"]*"\s+)?[A-Za-z_]\w*\s*(?::\s*.*)?$')
SINGLE_LINE_NOTE = re.compile(r"^note\s+(?:(?:left|right|top|bottom)\s+(?:of\s+\w+(?:::\w+)?|on\s+link)|on\s+link)\s*:(?!:)\s*\S")


def syntax_errors(lines: list[str]) -> list[str]:
    """回傳主圖中各腳本讀法會不一致的寫法（每則寫出行號、原文與改法）；沒有時回傳空串列。"""
    errors, block, note = [], None, None
    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if note is not None:
            note = None if line == "end note" else note
            continue
        if block is not None:
            block = None if line == "}" else block
            continue
        if not line or line.startswith("'"):
            continue
        if CLASS_START.match(line):
            if STRICT_CLASS.match(line):
                block = number
            else:
                errors.append(f"第 {number} 行「{line}」：類別宣告要寫成「class 名稱 <<…>> #顏色 {{」，成員逐行寫，"
                              "最後一行只有「}」；沒有成員也要寫「{」與「}」兩行，不寫單行類別")
            continue
        if re.match(r"^note\s+as\s+\w+\s*$", line):
            errors.append(f"第 {number} 行「{line}」：不用浮動附註，附註要掛在類別、操作或線上（note … of 類別、note … of 類別::操作、note on link）")
            note = number
            continue
        if line.startswith("note"):
            single = bool(SINGLE_LINE_NOTE.match(line))
            spaced = bool(re.search(r"\s:\s", line)) or " as " in line
            if single and not spaced:
                errors.append(f"第 {number} 行「{line}」：單行附註的冒號前後都要有空白，寫成「note … of 類別 : 內容」")
            elif not single and not spaced:
                note = number
            continue
        if RELATION.match(line) and "[hidden]" not in line and not STRICT_RELATION.match(line):
            errors.append(f"第 {number} 行「{line}」：線要寫成「A \"多重性\" --> \"多重性\" B : 標籤」，箭頭前後留空白，"
                          "箭頭含 --、.. 或 -[顏色]-（不寫單一的 -> 或 .>）")
    if block is not None:
        errors.append(f"第 {block} 行開始的類別沒有以單獨一行的「}}」結束")
    if note is not None:
        errors.append(f"第 {note} 行開始的附註沒有以「end note」結束")
    return errors


def source_tokens(text: str) -> list[str]:
    """附註取最後的全形括號群組裡的出處；線的標籤取方括號裡的出處。"""
    found = []
    for group in PAREN_GROUP.findall(text):
        found += TOKEN.findall(group)
    return found


def label_tokens(label: str) -> list[str]:
    match = re.search(r"\[([^\]]*)\]\s*$", label or "")
    return TOKEN.findall(match.group(1)) if match else []


def sentence_numbers(tokens: list[str]) -> set[int]:
    numbers = set()
    for token in tokens:
        if match := RANGE.match(token):
            numbers.update(range(int(match.group(1)), int(match.group(2)) + 1))
        elif match := SENTENCE.match(token):
            numbers.add(int(match.group(1)))
    return numbers


def member_name(declaration: str) -> tuple[str, str]:
    """回傳（種類, 名稱）：含括號的是操作，其餘是屬性。"""
    text = re.sub(r"^\{(abstract|static)\}\s*", "", declaration.strip())
    text = text.lstrip("+-#~").strip()
    if "(" in text:
        return "operation", text.split("(", 1)[0].strip()
    return "attribute", re.split(r"[\s:=]", text, maxsplit=1)[0]


def visibility(declaration: str) -> str:
    text = re.sub(r"^\{(abstract|static)\}\s*", "", declaration.strip())
    return text[0] if text and text[0] in "+-#~" else ""


def relation_key(src: str, arrow: str, dst: str, m1: str | None, m2: str | None) -> str:
    return f'{src} "{m1 or ""}" {arrow} "{m2 or ""}" {dst}'


def is_hidden(arrow: str) -> bool:
    return "[hidden]" in arrow


def is_undirected(arrow: str) -> bool:
    core = re.sub(r"\[[^\]]*\]|right|left|up|down", "", arrow)
    return not any(ch in core for ch in "<>|*o")


def parse_blueprint(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    model = {"classes": {}, "relations": [], "op_notes": {}, "class_notes": {}, "header": [], "unparsed": [], "name": ""}
    current, note, i = None, None, 0
    for raw in lines:
        line = raw.strip()
        if line.startswith("@startuml"):
            model["name"] = line[len("@startuml"):].strip()
            continue
        if note is not None:
            if line == "end note":
                finish_note(model, note)
                note = None
            else:
                note["lines"].append(raw.rstrip())
            continue
        if current is not None:
            if line == "}":
                current = None
            elif line and not line.startswith("'") and line not in ("--", "=="):
                cls = model["classes"][current]
                if cls["kind"] == "enum":
                    cls["values"].append(line)
                else:
                    kind, name = member_name(line)
                    cls["members"][name] = {"kind": kind, "decl": line}
            continue
        if line.startswith("'"):
            model["header"].append(line[1:].strip())
            continue
        if match := CLASS_HEADER.match(line):
            keyword, name, rest, brace = match.groups()
            stereotypes = STEREOTYPE.findall(rest)
            model["classes"][name] = {
                "kind": "abstract class" if keyword.startswith("abstract") else keyword,
                "stereotypes": stereotypes,
                "cards": sorted({card for s in stereotypes for card in CARD.findall(s)}),
                "members": {}, "values": [], "header_line": line,
            }
            current = name if brace else None
            continue
        if match := NOTE_OP.match(line):
            note = {"type": "op", "target": (match.group(2), match.group(3)), "lines": []}
            if match.group(4):
                note["lines"].append(match.group(4))
                finish_note(model, note)
                note = None
            continue
        if match := NOTE_LINK.match(line):
            note = {"type": "link", "target": len(model["relations"]) - 1, "lines": []}
            if match.group(1):
                note["lines"].append(match.group(1))
                finish_note(model, note)
                note = None
            continue
        if match := NOTE_CLASS.match(line):
            note = {"type": "class", "target": match.group(2), "lines": []}
            if match.group(3):
                note["lines"].append(match.group(3))
                finish_note(model, note)
                note = None
            continue
        if NOTE_OTHER.match(line):
            if NOTE_FLOATING_BLOCK.match(line):
                note = {"type": "other", "target": None, "lines": []}
            continue
        if match := RELATION.match(line):
            if match.group("src") in ("hide", "skinparam", "title", "left", "top"):
                continue
            arrow = match.group("arrow")
            label = match.group("label") or ""
            model["relations"].append({
                "src": match.group("src"), "dst": match.group("dst"), "arrow": arrow,
                "m1": match.group("m1"), "m2": match.group("m2"), "label": label,
                "tokens": label_tokens(label), "hidden": is_hidden(arrow),
                "key": relation_key(match.group("src"), arrow, match.group("dst"), match.group("m1"), match.group("m2")),
                "text": line,
            })
            continue
        if line and not DIRECTIVE.match(line):
            model["unparsed"].append(line)
    model["errors"] = syntax_errors(lines) + [f"認不得的行「{line}」：改成類別、成員、線或附註的寫法" for line in model["unparsed"]]
    return model


def finish_note(model: dict, note: dict) -> None:
    text = "\n".join(note["lines"])
    if note["type"] == "op":
        model["op_notes"].setdefault(note["target"], []).append(text)
    elif note["type"] == "class":
        model["class_notes"].setdefault(note["target"], []).append(text)
    elif note["type"] == "link" and note["target"] >= 0:
        relation = model["relations"][note["target"]]
        relation["tokens"] = relation["tokens"] + source_tokens(text)
        relation["note"] = text


def class_note_members(text: str) -> tuple[dict[str, list[str]], list[str], dict[str, str]]:
    """類別附註：以「成員名：」開頭的行屬於該成員，接續行屬於上一個成員。
    成員自己的行沒有出處時，沿用整則附註的出處（寧可多列，不漏列）。"""
    owner, member_lines, class_lines = None, {}, []
    for line in text.splitlines():
        if match := MEMBER_LINE.match(line):
            owner = match.group(1)
            member_lines.setdefault(owner, []).append(line)
        elif owner:
            member_lines[owner].append(line)
        else:
            class_lines.append(line)
    whole = source_tokens(text)
    sources = {}
    texts = {}
    for name, own in member_lines.items():
        tokens = source_tokens("\n".join(own))
        sources[name] = tokens or whole
        texts[name] = "\n".join(line.strip() for line in own)
    return sources, source_tokens("\n".join(class_lines)), texts


def element_index(model: dict) -> dict[str, dict]:
    """把每個類別、屬性、操作、線編成 {id: {kind, sources, note}}。"""
    index = {}
    for name, cls in model["classes"].items():
        class_sources, note_texts = [], []
        member_sources, member_texts = {}, {}
        for text in model["class_notes"].get(name, []):
            sources, own, texts = class_note_members(text)
            class_sources += own
            note_texts.append(text)
            for member, tokens in sources.items():
                member_sources.setdefault(member, []).extend(tokens)
                member_texts[member] = texts[member]
        index[name] = {"kind": "class", "class": name, "sources": class_sources, "note": "\n".join(note_texts),
                       "decl": cls["header_line"]}
        all_notes = [(text, source_tokens(text)) for key, texts in model["op_notes"].items() if key[0] == name for text in texts]
        all_notes += [(text, source_tokens(text)) for text in model["class_notes"].get(name, [])]
        for member, info in cls["members"].items():
            element_id = f"{name}.{member}"
            if info["kind"] == "operation":
                notes = model["op_notes"].get((name, member), [])
                sources = [t for text in notes for t in source_tokens(text)] + member_sources.get(member, [])
                note = "\n".join(notes) or member_texts.get(member, "")
            else:
                pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(member)}(?![A-Za-z0-9_])")
                sources = [t for text, tokens in all_notes if pattern.search(text) for t in tokens]
                note = ""
            index[element_id] = {"kind": info["kind"], "class": name, "member": member, "sources": sources, "note": note,
                                 "decl": info["decl"]}
    for relation in model["relations"]:
        if relation["hidden"]:
            continue
        index[relation["key"]] = {"kind": "relation", "src": relation["src"], "dst": relation["dst"],
                                  "sources": relation["tokens"], "note": relation.get("note", ""), "text": relation["text"],
                                  "decl": relation["text"]}
    return index


def parse_mapping(path: Path) -> dict:
    """解析 Ⓒ 後半的對照表：卡上角色欄有值的列，領域元素欄的識別字是照 Form 畫的；卡上角色為「—」的列是卡上沒有的。"""
    form, extra, hints, cards = set(), set(), {}, {}
    card, columns = None, None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            heading = CARD.findall(line) if line.startswith(("**", "#")) else []
            if heading:
                card, columns = heading[0], None
            continue
        cells = [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if columns is None:
            if "卡上角色" in cells and "領域元素" in cells:
                columns = {name: cells.index(name) for name in cells}
            continue
        if set(line) <= set("|-: "):
            continue
        role = cells[columns["卡上角色"]]
        identifiers = [normalize_identifier(item) for item in BACKTICK.findall(cells[columns["領域元素"]])]
        notes = [cells[i] for name, i in columns.items() if name not in ("卡上角色", "領域元素") and i < len(cells) and cells[i] not in ("—", "")]
        for identifier in identifiers:
            (extra if role in ("—", "") else form).add(identifier)
            if card:
                cards.setdefault(identifier, set()).add(card)
            if notes:
                hints.setdefault(identifier, []).extend(notes)
    return {"form": form, "extra": extra - form, "hints": hints, "cards": cards}


def normalize_identifier(text: str) -> str:
    text = text.strip()
    if re.search(r"\s", text) and (match := RELATION.match(text)):
        return relation_key(match.group("src"), match.group("arrow"), match.group("dst"), match.group("m1"), match.group("m2"))
    return re.sub(r"\(.*\)$", "", text).strip()


def has_cards(model: dict) -> bool:
    return any(cls["cards"] for cls in model["classes"].values()) or any(
        CARD.fullmatch(token) for relation in model["relations"] for token in relation["tokens"])


def is_form(element_id: str, info: dict, model: dict, mapping: dict | None) -> list[str]:
    """回傳照 Form 的卡（C#）；空清單表示不是照 Form 畫的。只要在任何一張卡是角色就算照 Form。"""
    if mapping and element_id in mapping["extra"]:
        return []
    if info["kind"] == "relation":
        found = [t for t in info["sources"] if CARD.fullmatch(t)]
        if found:
            return sorted(set(found))
    if info["kind"] == "class" and model["classes"][element_id]["cards"]:
        return model["classes"][element_id]["cards"]
    if mapping and element_id in mapping["form"]:
        return sorted(mapping["cards"].get(element_id, {"C?"}))
    return []

# ===== 以上與 refine_scope.py 相同 =====

LEVEL0_FORM = "form"
LEVEL0_CREATE = "create"
LEVEL0_USE = "use"
CREATE_WORDS = ("建立", "<<create>>", "«create»")
CONCRETE_KINDS = ("class",)
# 檔名約定（ooad 版本判準）：主圖不帶版號；快照在 ood-<主題>-history/主圖/；Ⓓ 的產出在 ood-<主題>-history/局部圖/
MAIN_RE = re.compile(r"^ood-(.+)\.puml$")
MAIN_VERSIONED = re.compile(r"^ood-.+-v\d+\.puml$")
SNAPSHOT_RE = re.compile(r"^v(\d+)-(起點|OOA|B|C後|D|修)-第(\d+)輪\.puml$")
LOCAL_RE = re.compile(r"^v(\d+)-(C前|D)-第(\d+)輪-(.+)$")
# 每一輪 Ⓓ 一個資料夾 局部圖/v<n>-D-第<輪>輪/：architecture.json、模組/總覽.mmd、模組/<Level 資料夾>/<模組 name>.mmd；
# 發布到需求檔旁時 模組/ 照搬（gen_mermaid.py --publish、domain-design 的 sync_domain.py 同一套）
ROUND_DIR_RE = re.compile(r"^v(\d+)-D-第(\d+)輪$")
CONFIG_NAME = "architecture.json"
MODULE_DIR = "模組"
OVERVIEW_NAME = "總覽.mmd"
# 模組圖依 Level 分資料夾，Level 由模組 title 開頭的「Level <n>」決定；資料夾名取自思路圖Ⓓ 的四層
LEVEL_DIRS = {0: "L0-核心概念", 1: "L1-插件", 2: "L2-門面", 3: "L3-應用"}
LEVEL_TITLE_RE = re.compile(r"^Level ([0-3])(?![0-9])")
BAD_NAME_RE = re.compile(r'[\\/:*?"<>|：]')


def config_round(path: Path) -> tuple[int, int] | None:
    """設定檔屬於哪一輪：局部圖/v<n>-D-第<輪>輪/architecture.json 回傳 (n, 輪)；不是這個排法時回傳 None。"""
    match = ROUND_DIR_RE.match(path.parent.name)
    if path.name == CONFIG_NAME and match:
        return int(match.group(1)), int(match.group(2))
    return None


def module_level(module: dict) -> int | None:
    match = LEVEL_TITLE_RE.match(str(module.get("title", "")))
    return int(match.group(1)) if match else None


def module_diagram_path(module: dict) -> str:
    """模組圖相對於本輪資料夾（或需求檔旁）的路徑：模組/<Level 資料夾>/<name>.mmd；先以 layout_problems 確認沒有問題。"""
    return f"{MODULE_DIR}/{LEVEL_DIRS[module_level(module)]}/{str(module['name']).strip()}.mmd"


def layout_problems(modules: list[dict]) -> list[str]:
    """模組圖的排法要用到的欄位（設定檔骨架的 title 與 name）：title 以 Level 0～3 開頭；name 是可當檔名的短名稱，同一個 Level 不重名；不再有 views。"""
    problems, seen = [], {}
    for module in modules:
        where = f"模組 {module.get('id')}"
        if module_level(module) is None:
            problems.append(f"{where} 的 title「{module.get('title', '')}」要以「Level 0」「Level 1」「Level 2」「Level 3」之一開頭：模組圖依它放進 "
                            f"{'、'.join(LEVEL_DIRS.values())}（依分模組判準決定 Level）")
        name = module.get("name")
        if not isinstance(name, str) or not name.strip():
            problems.append(f"{where} 沒有 name：照設定檔骨架寫 title 裡 Level 與括號之間的名稱，模組圖以它為檔名")
        elif BAD_NAME_RE.search(name) or name != name.strip():
            problems.append(f"{where} 的 name「{name}」不能當檔名：不可含 \\ / : * ? \" < > | 與全形「：」（改寫成「-」），前後不留空白")
        elif module_level(module) is not None:
            key = (module_level(module), name.strip())
            if key in seen:
                problems.append(f"{where} 的 name「{name}」和模組 {seen[key]} 重複：同一個 Level 的模組圖會是同一個檔案，換一個名稱")
            seen.setdefault(key, module.get("id"))
        if "views" in module:
            problems.append(f"{where} 還有 views：模組圖不再分區畫視圖，拿掉 views")
    return problems


class InputError(Exception):
    pass


def word_in(name: str, text: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text) is not None


def arrow_core(arrow: str) -> str:
    return re.sub(r"\[[^\]]*\]|right|left|up|down", "", arrow)


def dependency_pairs(relation: dict) -> list[tuple[str, str]]:
    """回傳（依賴者, 被依賴者）。箭頭、實作或繼承的三角形指向被依賴者；組合、聚合的菱形在依賴者那一端；沒有方向的線兩邊互相依賴。"""
    src, dst = relation["src"], relation["dst"]
    if src == dst:
        return []
    core = arrow_core(relation["arrow"])
    pairs = set()
    if core.endswith(">"):
        pairs.add((src, dst))
    if core.startswith("<"):
        pairs.add((dst, src))
    if core[:1] in ("*", "o"):
        pairs.add((src, dst))
    if core[-1:] in ("*", "o"):
        pairs.add((dst, src))
    if not pairs:
        pairs = {(src, dst), (dst, src)}
    return sorted(pairs)


def parse_relation_line(text: str) -> dict | None:
    line = text.strip()
    match = RELATION.match(line)
    if not match:
        return None
    arrow = match.group("arrow")
    label = match.group("label") or ""
    return {"src": match.group("src"), "dst": match.group("dst"), "arrow": arrow, "m1": match.group("m1"),
            "m2": match.group("m2"), "label": label, "tokens": label_tokens(label), "hidden": is_hidden(arrow),
            "key": relation_key(match.group("src"), arrow, match.group("dst"), match.group("m1"), match.group("m2")),
            "text": line}


def module_name(title: str) -> str:
    """紀錄裡的模組名稱：設定檔 title 去掉第一個全形括號之後的部分。"""
    return title.split("（", 1)[0].strip()


def load_config(path: Path) -> dict:
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise InputError(f"錯誤：設定檔 {path} 不是合法的 JSON：{error}。") from error
    modules = cfg.get("modules")
    if not modules:
        raise InputError(f"錯誤：設定檔 {path} 沒有 modules。標題以「Level 0」開頭的模組是核心概念模組（每個設計需求的主體一個），其餘是插件。")
    mod_of, duplicated = {}, []
    for module in modules:
        for name in module.get("classes", []):
            if name in mod_of:
                duplicated.append(name)
            mod_of[name] = module["id"]
    extras = []
    for line in cfg.get("extra_relations", []):
        relation = parse_relation_line(line)
        if relation is None:
            raise InputError(f"錯誤：extra_relations 有讀不出兩端的線：{line}。寫成 `被依賴者 <.[#gray]. 依賴者 : 意思 [Ⓓ]`。")
        relation["extra"] = True
        extras.append(relation)
    level0s = [m["id"] for m in modules if m.get("title", "").startswith("Level 0")] or [modules[0]["id"]]
    return {"raw": cfg, "path": path, "modules": modules, "order": [m["id"] for m in modules],
            "level0": level0s[0], "level0s": level0s, "mod_of": mod_of, "duplicated": duplicated, "extras": extras,
            "names": {m["id"]: module_name(m["title"]) for m in modules}}


def all_relations(model: dict, config: dict | None) -> list[dict]:
    relations = [dict(r, extra=False) for r in model["relations"] if not r["hidden"]]
    if config:
        relations += config["extras"]
    return relations


def dependencies(model: dict, config: dict | None) -> list[dict]:
    found = []
    for relation in all_relations(model, config):
        for client, supplier in dependency_pairs(relation):
            found.append({"client": client, "supplier": supplier, "line": relation["text"],
                          "drawn_by": "Ⓓ" if relation["extra"] else "主圖", "relation": relation})
    return found


def type_dependencies(model: dict) -> list[dict]:
    """成員宣告的型別（屬性型別、操作的參數與回傳型別）提到的其他類別。"""
    found = []
    for client, cls in model["classes"].items():
        for name, info in cls["members"].items():
            types = info["decl"].split(name, 1)[-1]  # 去掉成員名稱，只看它後面的型別
            found += [{"client": client, "supplier": other, "member": f"{client}.{name}", "decl": info["decl"]}
                      for other in model["classes"] if other != client and word_in(other, types)]
    return found


def note_texts(model: dict) -> list[tuple[str, str, str]]:
    """回傳（類別, 操作或空字串, 附註內容）。"""
    texts = [(cls, op, text) for (cls, op), items in model["op_notes"].items() for text in items]
    texts += [(cls, "", text) for cls, items in model["class_notes"].items() for text in items]
    return texts


def note_candidates(model: dict, relations: list[dict]) -> list[dict]:
    """附註提到另一個類別，而兩者之間沒有任何線（不論方向）：可能是只寫在附註裡的依賴（建立、比對型別）。"""
    linked = {frozenset((r["src"], r["dst"])) for r in relations}
    found = {}
    for cls, op, text in note_texts(model):
        for other in model["classes"]:
            if other == cls or frozenset((cls, other)) in linked:
                continue
            lines = [line.strip() for line in text.splitlines() if word_in(other, line)]
            if lines:
                item = found.setdefault((cls, other), {"client": cls, "supplier": other, "where": [], "text": []})
                item["where"].append(f"{cls}::{op}" if op else cls)
                item["text"] += lines
    return list(found.values())


def form_cards_for(dep: dict, model: dict, mapping: dict | None) -> list[str]:
    """用到具體類別的一方是不是照 Form 畫的（依賴判準 Rule 5）。線本身有 C# 標籤或列在對照表；Ⓓ 新畫的線看標籤提到的成員，沒提到成員時看類別。"""
    relation, client = dep["relation"], dep["client"]
    index_info = {"kind": "relation", "sources": relation["tokens"], "src": relation["src"], "dst": relation["dst"]}
    cards = is_form(relation["key"], index_info, model, mapping)
    if cards or not relation["extra"]:
        return cards
    cls = model["classes"].get(client)
    if cls is None:
        return []
    members = [m for m in cls["members"] if word_in(m, relation["label"])]
    for member in members:
        element_id = f"{client}.{member}"
        info = {"kind": cls["members"][member]["kind"], "sources": []}
        if found := is_form(element_id, info, model, mapping):
            return found
    if members:
        return []
    return is_form(client, {"kind": "class", "sources": []}, model, mapping)


def level0_kind(dep: dict, model: dict, mapping: dict | None) -> tuple[str, str, list[str]]:
    cards = form_cards_for(dep, model, mapping)
    if cards:
        return LEVEL0_FORM, f"用到的一方是照 Form（{'、'.join(cards)}）畫的", cards
    if any(word in dep["relation"]["label"] for word in CREATE_WORDS):
        return LEVEL0_CREATE, "Level 0 要建立插件的具體類別", []
    return LEVEL0_USE, "只是用到具體類別，用到的一方不是照 Form 畫的（依賴反轉）", []


def module_cycles(edges: set[tuple[str, str]], order: list[str]) -> list[list[str]]:
    """強連通元件中超過一個模組的，就是循環。Level 0 依賴插件另由 level0_to_plugin 列出，不算進循環；Level 0 之間的依賴算進循環。"""
    graph = {m: sorted({b for a, b in edges if a == m}, key=order.index) for m in order}
    index, low, stack, on_stack, result, counter = {}, {}, [], set(), [], [0]

    def visit(node):
        index[node] = low[node] = counter[0]
        counter[0] += 1
        stack.append(node)
        on_stack.add(node)
        for nxt in graph[node]:
            if nxt not in index:
                visit(nxt)
                low[node] = min(low[node], low[nxt])
            elif nxt in on_stack:
                low[node] = min(low[node], index[nxt])
        if low[node] == index[node]:
            component = []
            while True:
                item = stack.pop()
                on_stack.discard(item)
                component.append(item)
                if item == node:
                    break
            if len(component) > 1:
                result.append(sorted(component, key=order.index))

    for node in order:
        if node not in index:
            visit(node)
    return result


def pair_key(a: str, b: str, order: list[str]) -> str:
    x, y = sorted([a, b], key=order.index)
    return f"{x}_{y}"


def analyze(model: dict, config: dict | None, mapping: dict | None) -> dict:
    relations = all_relations(model, config)
    deps = dependencies(model, config)
    result = {
        "classes": [{"name": name, "kind": cls["kind"], "cards": cls["cards"]} for name, cls in model["classes"].items()],
        "dependencies": [{k: d[k] for k in ("client", "supplier", "line", "drawn_by")} for d in deps],
        "note_candidates": note_candidates(model, relations),
    }
    if not config:
        return result
    mod_of, order, cores = config["mod_of"], config["order"], set(config["level0s"])
    main_classes = set(model["classes"])
    result["unassigned"] = sorted(main_classes - set(mod_of))
    result["not_in_main"] = sorted(set(mod_of) - main_classes)
    result["duplicated"] = config["duplicated"]
    for item in result["classes"]:
        item["module"] = mod_of.get(item["name"])
    cross, level0_deps, core_deps, plugin_deps, edges, dependents = [], [], [], [], set(), {}
    for dep in deps:
        a, b = mod_of.get(dep["client"]), mod_of.get(dep["supplier"])
        if a is None or b is None:
            continue
        dependents.setdefault(pair_key(a, b, order), set()).add(a)
        if a == b:
            continue
        if a not in cores or b in cores:
            edges.add((a, b))
        row = {"client": dep["client"], "client_module": a, "supplier": dep["supplier"], "supplier_module": b,
               "line": dep["line"], "drawn_by": dep["drawn_by"]}
        cross.append(row)
        if a in cores and b in cores:
            core_deps.append(row)
        elif a in cores:
            kind, reason, cards = level0_kind(dep, model, mapping)
            level0_deps.append(dict(row, kind=kind, reason=reason, cards=cards))
        elif b not in cores:
            kind = model["classes"].get(dep["supplier"], {}).get("kind", "")
            plugin_deps.append(dict(row, supplier_kind=kind, supplier_concrete=kind in CONCRETE_KINDS))
    type_deps = []
    for dep in type_dependencies(model):
        a, b = mod_of.get(dep["client"]), mod_of.get(dep["supplier"])
        if a is None or b is None or a == b or (a in cores and b not in cores):
            continue
        type_deps.append({"client_module": a, "supplier_module": b, **dep})
    cycles = module_cycles(edges | {(d["client_module"], d["supplier_module"]) for d in type_deps}, order)
    cycle_types = [d for d in type_deps if (d["client_module"], d["supplier_module"]) not in edges
                   and any({d["client_module"], d["supplier_module"]} <= set(cycle) for cycle in cycles)]
    for item in result["note_candidates"]:
        a, b = mod_of.get(item["client"]), mod_of.get(item["supplier"])
        item["client_module"], item["supplier_module"] = a, b
        item["needs_line"] = a is not None and b is not None and a != b and (a in cores or b not in cores)
    owner = {}
    for key, clients in dependents.items():
        first, second = key.split("_")
        if first == second:
            owner[key] = first
        elif len(clients) == 1:
            owner[key] = next(iter(clients))
        else:
            plugins = sorted(clients - cores)
            owner[key] = plugins[0] if clients & cores and len(plugins) == 1 else None
    result.update({
        "cross_module": cross,
        "level0_to_plugin": level0_deps,
        "level0_to_level0": core_deps,
        "plugin_to_plugin": plugin_deps,
        "module_cycles": cycles,
        "module_cycle_types": cycle_types,
        "pair_owner": {k: owner[k] for k in sorted(owner, key=lambda k: (order.index(k.split("_")[0]), order.index(k.split("_")[1])))},
    })
    return result


def class_signature(model: dict, name: str) -> dict[str, list[str]]:
    """一個類別比對用的內容：宣告、成員、碰到它的線（含線上的附註）、它的類別附註與操作附註。"""
    cls = model["classes"][name]
    lines = [r["text"] + ("\n" + r["note"] if r.get("note") else "") for r in model["relations"]
             if not r["hidden"] and name in (r["src"], r["dst"])]
    notes = model["class_notes"].get(name, []) + [t for (c, _), items in model["op_notes"].items() if c == name for t in items]
    return {"宣告": [cls["header_line"]], "成員": sorted(info["decl"] for info in cls["members"].values()) + cls["values"],
            "線": sorted(lines), "附註": sorted(notes)}


def changed_classes(model: dict, base: dict) -> dict:
    """和 --base 那一版快照相比改過的類別：新增、刪除，或宣告、成員、線、附註有變。刪除的類別不在主圖上，碰到它的類別因線有變列進 changed。"""
    added = [name for name in model["classes"] if name not in base["classes"]]
    removed = [name for name in base["classes"] if name not in model["classes"]]
    changed = []
    for name in model["classes"]:
        if name in base["classes"]:
            now, before = class_signature(model, name), class_signature(base, name)
            what = [part for part in now if now[part] != before[part]]
            if what:
                changed.append({"name": name, "what": what})
    return {"added": added, "removed": removed, "changed": changed,
            "classes": sorted(added + [item["name"] for item in changed])}


def load_inputs(main_path: str, config_path: str | None, mapping_path: str | None) -> tuple[dict, dict | None, dict | None]:
    path = Path(main_path)
    if not path.is_file():
        raise InputError(f"錯誤：找不到主圖 {path}。請傳入需求檔旁的 ood-<主題>.puml 的路徑。")
    model = parse_blueprint(path)
    if model["errors"]:
        raise InputError(f"錯誤：主圖 {path} 有各腳本讀法不一致的寫法，照下列改法修正後再執行（直接改主圖）：\n  "
                         + "\n  ".join(model["errors"]))
    config = None
    if config_path:
        cpath = Path(config_path)
        if not cpath.is_file():
            raise InputError(f"錯誤：找不到設定檔 {cpath}。請傳入 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json 的路徑。")
        config = load_config(cpath)
    mapping = None
    if mapping_path:
        mpath = Path(mapping_path)
        if not mpath.is_file():
            raise InputError(f"錯誤：找不到對照表 {mpath}。請傳入 Ⓒ 後半的 ood-<主題>-form.md。")
        mapping = parse_mapping(mpath)
    return model, config, mapping


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="列出 Ⓓ 要檢查的依賴：線的依賴方向、附註裡的依賴候選；給 --config 時另列跨模組依賴、Level 0 依賴插件的種類與模組之間的循環（含只寫在參數、回傳型別上的依賴）；給 --base 時另列和那一版快照相比改過的類別。")
    parser.add_argument("main", help="主圖 ood-<主題>.puml（需求檔旁）")
    parser.add_argument("--config", help="架構設定檔 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json；給了才分模組列出跨模組的依賴")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；判斷用到的一方是不是照 Form 畫的，主圖有 C# 標記時建議傳入")
    parser.add_argument("--base", help="更新時給：Ⓓ 上一次看的那一版快照（增量的第 1 輪是起點快照）ood-<主題>-history/主圖/v<k>-<步驟>-第<輪>輪.puml；"
                                       "另列和它相比改過的類別（changed_since_base）。從需求文字開始的第 1 輪不給")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    try:
        model, config, mapping = load_inputs(args.main, args.config, args.mapping)
    except InputError as error:
        print(str(error), file=sys.stderr)
        return 1
    warnings = []
    if MAIN_VERSIONED.match(Path(args.main).name):
        warnings.append(f"{Path(args.main).name} 帶有版號：主圖是不帶版本的 ood-<主題>.puml，快照在 ood-<主題>-history/主圖/")
    changed = None
    if args.base:
        base_path = Path(args.base)
        if not base_path.is_file():
            print(f"錯誤：找不到 --base 快照 {base_path}。請傳入 Ⓓ 上一次看的那一版 ood-<主題>-history/主圖/v<k>-<步驟>-第<輪>輪.puml；"
                  "從需求文字開始的第 1 輪不給 --base。", file=sys.stderr)
            return 1
        if not SNAPSHOT_RE.match(base_path.name):
            warnings.append(f"--base {base_path.name} 不是快照的檔名 v<n>-<起點|OOA|B|C後|D|修>-第<輪>輪.puml：確認傳的是 ood-<主題>-history/主圖/ 裡的那一版")
        changed = {"base": str(base_path), **changed_classes(model, parse_blueprint(base_path))}
        if not changed["classes"] and not changed["removed"]:
            warnings.append("主圖和 --base 相同，沒有改過的類別：範圍依更新的原因定")
    result = analyze(model, config, mapping)
    if config and mapping is None and has_cards(model) and result["level0_to_plugin"]:
        warnings.append("主圖有 C# 標記，但沒有給 --mapping：Level 0 依賴插件的種類只依線的標籤與類別的 «C#» 判斷，請傳入對照表再列一次")
    for warning in warnings:
        print(warning, file=sys.stderr)
    summary = f"{len(result['classes'])} 個類別、{len(result['dependencies'])} 條依賴、{len(result['note_candidates'])} 個附註裡的依賴候選"
    if changed is not None:
        summary += f"；和 --base 相比改過 {len(changed['classes'])} 個類別、刪除 {len(changed['removed'])} 個"
    print(summary, file=sys.stderr)
    output = {"main": args.main, "config": args.config, **result}
    if changed is not None:
        output["changed_since_base"] = changed
    print(json.dumps({**output, "warnings": warnings}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
