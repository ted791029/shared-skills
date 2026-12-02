# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 Ⓒ 後半改過的主圖與對照表（--base 是本輪開始時的最新一版快照，當作改之前）：«C# 角色» 都在 Form 裡、種類與顏色和卡上相同
（例外寫在對照表本輪「本輪改了什麼」的「和卡上不同」）、卡上的關係都畫出來、
抽象操作與預設行為照卡（兼任而成為另一張卡樣板方法的抽象操作可改為一般操作，「本輪改了什麼」要寫明）、Context 只認得抽象、
和快照相比的每個改動都被本輪的 C# 涵蓋且舊標籤都還在改後的圖上（標籤跟著線走，不要求留在原來那一條線；線的一端改指到別的類別、或兩端都還在而刪除的線，對照表或「本輪改了什麼」以反引號寫出那條線即算涵蓋）、抽象角色與 Context 的操作都有附註、附註提到的操作（名稱後接括號者）主圖上都有類別宣告、主圖的名稱不帶版本且檔頭不寫版次沿革、
對照表的識別字格式與涵蓋、對照表的輪次結構（沒有改圖的輪次不要求 C# 表；含節首的版號、「本輪改了什麼」每個 C# 一行、設計決定每列五欄都寫），
以及主圖每一行都認得且寫法各腳本讀得一致（例如單行類別沒寫 { } 會報錯）、PlantUML 語法正確（只做語法檢查，不轉檔、不量寬度：
看圖用的是 ood-architecture 每一輪產生的 Mermaid 圖，使用者補充，2026-12-01）。同一個 C# 有兩張卡都有同名角色時，依對照表裡該類別寫在哪張卡的表分辨，分辨不出來時報錯。
只比到受檢的那一輪：本輪的 C# 取自對照表第 n 輪的節，之後的節不看。Form 取自本 skill 的 rules/baselines/forms/。
找不到 PlantUML 時編譯檢查標未驗證、ok 為 false；加 --allow-unverified 時不阻擋 ok，輸出仍標未驗證。
每則問題括號裡的「<判準> Rule n」指向本 skill rules/ 底下的判準。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

FORMS_DIR = Path(__file__).resolve().parent.parent / "rules" / "baselines" / "forms"
MAPPING_COLUMNS = ["卡上角色", "領域元素", "和 Form 不同之處", "卡上沒有、為了需求保留的"]
FINDING_HEADING = "### 本步的發現"
FINDING_COLUMNS = ["發現", "發現類型"]
# 每一輪在本步的發現之前的兩張表（依據與發現判準 Rule 2、Rule 6）
EXTRA_TABLES = {"設計決定": ["要決定的事", "原文", "決定與理由", "另一種做法會改什麼", "回到哪一步"], "推論前提": ["前提", "用在哪裡"]}
# 設計決定的「回到哪一步」只能寫這五步之一（form-mapping 樣板；ooad 的審查摘要照這一欄找回頭路）
RETURN_STEPS = ("OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ")
# 本 skill 的發現類型代碼（取自 ooad 出口表的「發現」欄；依據與發現判準 Rule 3，改代碼時兩處一起改）
FINDING_CODES = {
    "Ⓒ後-1": "圖改完",
    "Ⓒ後-2": "套 Form 時要發明 OOA 沒有的領域概念",
    "分流-4": "套完後出處只有 OOA 的線或操作沒有任何類別使用",
    "分流-5": "覺得某處也該套模式，衝突表沒有它",
    "分流-7": "卡上的角色找不到對應，或兩張卡互相抵觸到沒辦法都照卡",
}
NO_NEW_VERSION_CODES = ("Ⓒ後-2", "分流-7")
NO_CHANGE = "沒有改圖"
CHANGES_HEADING = "本輪改了什麼"
MAIN_RE = re.compile(r"^ood-(.+)\.puml$")
SNAPSHOT_RE = re.compile(r"^v(\d+)-(起點|OOA|B|C後)-第(\d+)輪\.puml$")
GREEN, YELLOW, BLUE = "#CCFFCC", "#FFFFCC", "#CCFFFF"
# 樣板方法在 Form 裡的位置：Form 檔、角色、操作（套用判準 Rule 4 的兼任副作用）
TEMPLATE_FORM, TEMPLATE_ROLE, TEMPLATE_MEMBER = "template-method.puml", "AbstractClass", "templateMethod"

# ---------- 主圖解析：和 ood-refine 的 refine_scope.py 同一套寫法（各 skill 各帶一份） ----------

CLASS_HEADER = re.compile(r"^(abstract\s+class|class|interface|enum)\s+(\w+)\b(.*?)(\{)?\s*$")
STEREOTYPE = re.compile(r"<<(.+?)>>")
ARROW = (r"(?P<arrow>[<*o]?\|?(?:[-.]+\[[^\]]*\][-.]*|[-.]+(?:right|left|up|down)[-.]+|[-.]{2,}|-(?=>))"
         r"(?:(?:right|left|up|down)[-.]*)?\|?[>*o]?)")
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
CARD = re.compile(r"C\d+")
MEMBER_LINE = re.compile(r"^\s*(\w+)：")
BACKTICK = re.compile(r"`([^`]+)`")
COLOR = re.compile(r"#[0-9A-Fa-f]{6}\b")
ROLE_STEREO = re.compile(r"^((?:C\d+\s*[、,]\s*)*C\d+)\s+(.+)$")


# ---------- 寫法檢查：只收各 OOD skill 的腳本與 ood-architecture 的 gen_mermaid.py 都讀得到的寫法（各 skill 各帶一份，內容相同） ----------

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
    found = []
    for group in PAREN_GROUP.findall(text):
        found += TOKEN.findall(group)
    return found


def label_tokens(label: str) -> list[str]:
    match = re.search(r"\[([^\]]*)\]\s*$", label or "")
    return TOKEN.findall(match.group(1)) if match else []


def member_name(declaration: str) -> tuple[str, str]:
    text = re.sub(r"^\{(abstract|static)\}\s*", "", declaration.strip())
    text = text.lstrip("+-#~").strip()
    if "(" in text:
        return "operation", text.split("(", 1)[0].strip()
    return "attribute", re.split(r"[\s:=]", text, maxsplit=1)[0]


def relation_key(src: str, arrow: str, dst: str, m1: str | None, m2: str | None) -> str:
    return f'{src} "{m1 or ""}" {arrow} "{m2 or ""}" {dst}'


def parse_blueprint(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    model = {"classes": {}, "relations": [], "op_notes": {}, "class_notes": {}, "header": [], "unparsed": [], "name": "",
             "raw": lines}
    current, note = None, None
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
            color = COLOR.search(rest)
            model["classes"][name] = {
                "kind": "abstract class" if keyword.startswith("abstract") else keyword,
                "stereotypes": stereotypes,
                "cards": sorted({card for s in stereotypes for card in CARD.findall(s)}),
                "members": {}, "values": [], "header_line": line,
                "color": color.group(0).upper() if color else "",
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
                "tokens": label_tokens(label), "hidden": "[hidden]" in arrow,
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


def class_note_members(text: str) -> tuple[dict, dict, list[str], dict]:
    """回傳（成員出處：沒有自己的出處時沿用整則附註, 成員自己行上的出處, 類別本身的出處, 成員的附註文字）。"""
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
    sources, own, texts = {}, {}, {}
    for name, lines in member_lines.items():
        tokens = source_tokens("\n".join(lines))
        own[name] = tokens
        sources[name] = tokens or whole
        texts[name] = "\n".join(line.strip() for line in lines)
    return sources, own, source_tokens("\n".join(class_lines)), texts


def element_index(model: dict) -> dict[str, dict]:
    """每個類別、屬性、操作、線編成 {id: {kind, sources, own, note, decl}}；own 是成員自己的出處（不沿用整則類別附註）。"""
    index = {}
    for name, cls in model["classes"].items():
        class_sources, note_texts, member_sources, member_own, member_texts = [], [], {}, {}, {}
        for text in model["class_notes"].get(name, []):
            sources, own, mine, texts = class_note_members(text)
            class_sources += mine
            note_texts.append(text)
            for member, tokens in sources.items():
                member_sources.setdefault(member, []).extend(tokens)
                member_own.setdefault(member, []).extend(own[member])
                member_texts[member] = texts[member]
        index[name] = {"kind": "class", "class": name, "sources": class_sources, "own": class_sources,
                       "note": "\n".join(note_texts), "decl": cls["header_line"]}
        all_notes = [(text, source_tokens(text)) for key, texts in model["op_notes"].items() if key[0] == name for text in texts]
        all_notes += [(text, source_tokens(text)) for text in model["class_notes"].get(name, [])]
        for member, info in cls["members"].items():
            element_id = f"{name}.{member}"
            if info["kind"] == "operation":
                notes = model["op_notes"].get((name, member), [])
                note_tokens = [t for text in notes for t in source_tokens(text)]
                sources = note_tokens + member_sources.get(member, [])
                own = note_tokens + member_own.get(member, [])
                note = "\n".join(notes) or member_texts.get(member, "")
            else:
                pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(member)}(?![A-Za-z0-9_])")
                sources = [t for text, tokens in all_notes if pattern.search(text) for t in tokens]
                own, note = sources, ""
            index[element_id] = {"kind": info["kind"], "class": name, "member": member, "sources": sources, "own": own,
                                 "note": note, "decl": info["decl"]}
    for relation in model["relations"]:
        if relation["hidden"]:
            continue
        index[relation["key"]] = {"kind": "relation", "src": relation["src"], "dst": relation["dst"],
                                  "sources": relation["tokens"], "own": relation["tokens"], "note": relation.get("note", ""),
                                  "decl": relation["text"], "relation": relation}
    return index


def normalize_identifier(text: str) -> str:
    text = text.strip()
    if re.search(r"\s", text) and (match := RELATION.match(text)):
        return relation_key(match.group("src"), match.group("arrow"), match.group("dst"), match.group("m1"), match.group("m2"))
    return re.sub(r"\(.*\)$", "", text).strip()


# ---------- 線的種類與方向 ----------

def canonical(arrow: str, src: str, dst: str, m1: str | None, m2: str | None) -> dict:
    """把一條線換成（種類, 起點, 終點, 起點多重性, 終點多重性, 線色）；繼承與實作的起點是子類別。"""
    color = re.search(r"#\w+", arrow)
    core = re.sub(r"\[[^\]]*\]|right|left|up|down", "", arrow)
    dashed = "." in core
    m1, m2 = m1 or "", m2 or ""
    if core.startswith("<|") or core.endswith("|>"):
        kind = "implements" if dashed else "extends"
        child, parent, mc, mp = (dst, src, m2, m1) if core.startswith("<|") else (src, dst, m1, m2)
        return {"kind": kind, "a": child, "b": parent, "ma": mc, "mb": mp, "color": color.group(0).lower() if color else ""}
    if core.startswith(("*", "o")) or core.endswith(("*", "o")):
        kind = "compose" if "*" in (core[0], core[-1]) else "aggregate"
        whole_left = core.startswith(("*", "o"))
        a, b, ma, mb = (src, dst, m1, m2) if whole_left else (dst, src, m2, m1)
        return {"kind": kind, "a": a, "b": b, "ma": ma, "mb": mb, "color": color.group(0).lower() if color else ""}
    if core.startswith("<") or core.endswith(">"):
        kind = "dependency" if dashed else "association"
        a, b, ma, mb = (dst, src, m2, m1) if core.startswith("<") else (src, dst, m1, m2)
        return {"kind": kind, "a": a, "b": b, "ma": ma, "mb": mb, "color": color.group(0).lower() if color else ""}
    kind = "link" if dashed else "undirected"
    return {"kind": kind, "a": src, "b": dst, "ma": m1, "mb": m2, "color": color.group(0).lower() if color else ""}


def label_stereotypes(label: str) -> set[str]:
    return set(STEREOTYPE.findall(label or ""))


# ---------- Form 解析 ----------

FORM_CLASS = re.compile(r'^(abstract\s+class|class|interface|actor)\s+(?:"([^"]+)"\s+as\s+(\w+)|(\w+))(.*?)(\{)?\s*$')


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def form_member(declaration: str) -> tuple[str, str, bool]:
    text = re.sub(r"</?color[^>]*>|<<[^>]*>>", "", declaration)
    abstract = "{abstract}" in text
    text = re.sub(r"\{(abstract|static)\}", "", text).strip().lstrip("+-#~").strip()
    if "(" in text:
        return "operation", text.split("(", 1)[0].strip(), abstract
    return "attribute", re.split(r"[\s:=]", text, maxsplit=1)[0], abstract


def parse_form(path: Path) -> dict:
    """解析一張卡的 Form：角色（同一組編號的具體類別合成一個角色）、成員、關係、顯示名與別名。"""
    classes, relations, op_notes = {}, [], {}
    alias_to_display, current, note, depth_package = {}, None, None, 0
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if note is not None:
            if line == "end note":
                if note["target"]:
                    op_notes[note["target"]] = "\n".join(note["lines"])
                note = None
            else:
                note["lines"].append(line)
            continue
        if current is not None:
            if line == "}":
                current = None
            elif line and not line.startswith("'"):
                kind, name, abstract = form_member(line)
                classes[current]["members"][name] = {"kind": kind, "abstract": abstract, "default": False}
            continue
        if not line or line.startswith("'") or line.startswith("rectangle "):
            continue
        if re.match(r"^package\b.*\{\s*$", line):
            depth_package += 1
            continue
        if line == "}" and depth_package:
            depth_package -= 1
            continue
        if match := FORM_CLASS.match(line):
            keyword, quoted, alias, plain, rest, brace = match.groups()
            display = quoted or plain
            key = alias or plain
            alias_to_display[key] = display
            color = COLOR.search(rest)
            kind = "abstract class" if keyword.startswith("abstract") else keyword
            classes[display] = {"kind": kind, "color": color.group(0).upper() if color else "",
                                "stereotypes": [s for s in STEREOTYPE.findall(rest) if s != "interface"],
                                "members": {}}
            current = display if brace else None
            continue
        if match := re.match(r"^note\s+(?:left|right|top|bottom)\s+of\s+(\w+)::(\w+)\s*$", line):
            note = {"target": (match.group(1), match.group(2)), "lines": []}
            continue
        if line.startswith("note "):
            if not re.match(r'^note\s+".*"\s+as\s+\w+$', line) and " : " not in line:
                note = {"target": None, "lines": []}
            continue
        if match := RELATION.match(line):
            src, dst = match.group("src"), match.group("dst")
            if "[hidden]" in match.group("arrow") or src not in alias_to_display or dst not in alias_to_display:
                continue
            relations.append((alias_to_display[src], match.group("arrow"), alias_to_display[dst],
                              match.group("m1"), match.group("m2"), match.group("label") or ""))
    for (alias, member), text in op_notes.items():
        display = alias_to_display.get(alias)
        if display and member in classes[display]["members"] and text.strip().startswith("預設行為："):
            classes[display]["members"][member]["default"] = True
    return build_roles(path.name, classes, relations)


def instance_groups(names: list[str]) -> list[list[str]]:
    """名稱長度相同、只差一個編號字元（A–Z 或 0–9）的類別是同一組。"""
    parent = {name: name for name in names}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if len(a) != len(b) or len(squash(a)) < 2:
                continue
            diff = [k for k in range(len(a)) if a[k] != b[k]]
            if len(diff) == 1 and re.match(r"[A-Z0-9]", a[diff[0]]) and re.match(r"[A-Z0-9]", b[diff[0]]):
                parent[find(a)] = find(b)
    groups = {}
    for name in names:
        groups.setdefault(find(name), []).append(name)
    return [sorted(g) for g in groups.values()]


def build_roles(file_name: str, classes: dict, relations: list) -> dict:
    by_kind_color = {}
    for display, info in classes.items():
        by_kind_color.setdefault((info["kind"], info["color"]), []).append(display)
    groups = [g for members in by_kind_color.values() for g in instance_groups(members)]
    singles = {squash(g[0]) for g in groups if len(g) == 1}
    role_of, roles = {}, {}
    for members in [groups]:
        for group in members:
            if len(group) == 1:
                role_id = group[0]
            else:
                a, b = group[0], group[1]
                k = next(i for i in range(len(a)) if a[i] != b[i])
                role_id = (a[:k] + a[k + 1:]).replace("  ", " ").strip()
                if squash(role_id) in singles:
                    role_id = "具體" + role_id
            first = classes[group[0]]
            merged = {}
            for display in group:
                for name, member in classes[display]["members"].items():
                    merged.setdefault(name, dict(member))
                    merged[name]["default"] = merged[name]["default"] or member["default"]
            roles[role_id] = {"id": role_id, "kind": first["kind"], "color": first["color"], "stereotypes": first["stereotypes"],
                              "members": merged, "instanced": len(group) > 1, "displays": group, "aliases": set(), "parent": None}
            for display in group:
                role_of[display] = role_id
    canon = []
    for src, arrow, dst, m1, m2, label in relations:
        rel = canonical(arrow, role_of[src], role_of[dst], m1, m2)
        rel["stereotypes"] = label_stereotypes(label)
        rel["text"] = f"{role_of[src]} {arrow} {role_of[dst]}"
        if rel["kind"] in ("extends", "implements") and roles[rel["a"]]["instanced"]:
            roles[rel["a"]]["parent"] = rel["b"]
        if not any(same_card_relation(rel, other) for other in canon):
            canon.append(rel)
    taken = {squash(role_id) for role_id in roles}
    for role_id, role in roles.items():
        role["aliases"].add(squash(role_id))
        if role["instanced"] and role["parent"] and "具體" + squash(role["parent"]) not in taken:
            role["aliases"].add("具體" + squash(role["parent"]))
    alias_map = {alias: role_id for role_id, role in roles.items() for alias in role["aliases"]}
    for role_id, role in roles.items():
        alias_map.setdefault(squash(role_id), role_id)
    return {"file": file_name, "roles": roles, "relations": canon, "alias": alias_map}


def same_card_relation(a: dict, b: dict) -> bool:
    keys = ("kind", "a", "b", "ma", "mb", "color")
    if all(a[k] == b[k] for k in keys):
        return True
    if a["kind"] in ("undirected", "link") and a["kind"] == b["kind"]:
        return (a["a"], a["b"], a["ma"], a["mb"]) == (b["b"], b["a"], b["mb"], b["ma"]) and a["color"] == b["color"]
    return False


def role_label(role: dict) -> str:
    return sorted(role["aliases"], key=len)[0] if role["aliases"] else role["id"]


# ---------- 對照表（紀錄）解析 ----------

SECTION = re.compile(r"^## 第 (\d+) 輪\s*$")
BULLET = re.compile(r"^- (看的是|衝突表|產生|修正)：(.*)$")
CARD_RANGE = re.compile(r"C(\d+)(?:\s*[–~-]\s*C?(\d+))?")


def corrected_cards(text: str) -> set[str]:
    """「修正」行要重套的 C#：只取括號說明之前的部分（說明裡提到的其他 C# 不算），C1–C3 展開成 C1 到 C3。"""
    head = re.split(r"[（(]", text, maxsplit=1)[0]
    found = set()
    for match in CARD_RANGE.finditer(head):
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        found.update(f"C{n}" for n in range(start, end + 1))
    return found


def split_cells(line: str) -> list[str]:
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def parse_record(path: Path) -> list[dict]:
    rounds, current, table, in_exit, in_changes = [], None, None, False, False
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if match := SECTION.match(line):
            current = {"number": int(match.group(1)), "bullets": [], "tables": [], "exit": None, "texts": [], "extra": {},
                       "h3": [], "changes": []}
            rounds.append(current)
            table, in_exit, extra, in_changes = None, False, None, False
            continue
        if current is None:
            continue
        if line.startswith("### "):
            table, extra = None, None
            current["h3"].append(line[4:].strip())
            in_changes = line[4:].strip() == CHANGES_HEADING
            in_exit = line == FINDING_HEADING
            if in_exit:
                current["exit"] = {"columns": None, "rows": []}
            elif line[4:].strip() in EXTRA_TABLES:
                extra = current["extra"].setdefault(line[4:].strip(), [])
            continue
        if extra is not None:
            if line.startswith("|") and not set(line) <= set("|-: "):
                extra.append(split_cells(line))
            continue
        if in_exit:
            if line.startswith("|"):
                cells = split_cells(line)
                if current["exit"]["columns"] is None:
                    current["exit"]["columns"] = cells
                elif not set(line) <= set("|-: "):
                    current["exit"]["rows"].append(cells)
            continue
        if in_changes and line.startswith("- "):
            current["changes"].append(line[2:].strip())
            continue
        if match := BULLET.match(line):
            current["bullets"].append((match.group(1), match.group(2)))
            continue
        if line.startswith("**") and CARD.search(line.split("**")[1] if line.count("**") >= 2 else line):
            heading = line.split("**")[1]
            table = {"card": CARD.findall(heading)[0], "heading": line,
                     "forms": re.findall(r"`([\w.-]+\.puml)`", line), "columns": None, "rows": []}
            current["tables"].append(table)
            continue
        if table is not None and line.startswith("|"):
            cells = split_cells(line)
            if table["columns"] is None:
                table["columns"] = cells
                continue
            if set(line) <= set("|-: "):
                continue
            table["rows"].append(dict(zip(table["columns"], cells + [""] * (len(table["columns"]) - len(cells)))))
            continue
        if line and table is None and not line.startswith("- "):
            current["texts"].append(line)
    return rounds


def row_extra(row: dict) -> bool:
    return row.get("卡上角色", "").strip() in ("—", "")


def row_documented(row: dict) -> bool:
    return any(row.get(col, "").strip() not in ("—", "") for col in MAPPING_COLUMNS[2:])


def row_domain(row: dict) -> list[str]:
    return [normalize_identifier(item) for item in BACKTICK.findall(row.get("領域元素", ""))]


# ---------- 檢查共用 ----------

def name_in(name: str, text: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text) is not None


def role_stereotypes(cls: dict) -> list[tuple[str, str]]:
    found = []
    for stereo in cls["stereotypes"]:
        if match := ROLE_STEREO.match(stereo.strip()):
            for card in CARD.findall(match.group(1)):
                found.append((card, squash(match.group(2))))
    return found


class Context:
    def __init__(self, model, base, rounds, target, forms):
        self.model, self.base, self.rounds, self.target, self.forms = model, base, rounds, target, forms
        self.seen = [r for r in rounds if r["number"] <= target["number"]]
        self.cur = sorted({t["card"] for t in target["tables"]}, key=lambda c: int(c[1:]))
        self.card_forms = {}
        for r in self.seen:
            for t in r["tables"]:
                self.card_forms.setdefault(t["card"], [])
                for f in t["forms"]:
                    if f in forms and forms[f] not in self.card_forms[t["card"]]:
                        self.card_forms[t["card"]].append(forms[f])
        self.index = element_index(model)
        self.base_index = element_index(base) if base else {}
        self.notes = target.get("changes", [])
        self.notes_text = "\n".join(self.notes)
        self.players = {}
        self.ambiguous = {}
        for name, cls in model["classes"].items():
            for card, alias in role_stereotypes(cls):
                for form, role_id in self.resolve_all(card, alias, name):
                    self.players.setdefault((card, form["file"], role_id), set()).add(name)
        self.rows = [(t, row) for t in target["tables"] for row in t["rows"]]
        self.listed = {i for _, row in self.rows for i in row_domain(row)}
        self.row_text = "\n".join(" ".join(row.values()) for _, row in self.rows)

    def resolve(self, card: str, alias: str):
        """«C# 角色» 的角色名在這個 C# 的某張卡上就回傳第一個對到的 (Form, 角色)；只用來判斷角色名對不對。"""
        found = self.resolve_all(card, alias)
        return found[0] if found else None

    def resolve_all(self, card: str, alias: str, class_name: str | None = None) -> list[tuple[dict, str]]:
        """回傳 class_name 標的 «card alias» 對到的 (Form, 角色)。同一個 C# 有兩張卡都有這個角色名時，
        依對照表裡 class_name 寫在哪張卡的表、卡上角色是這個角色的列來分辨（兩張表都寫就是兩張卡都擔任）；
        對照表分辨不出來時記進 self.ambiguous，不猜。"""
        found = [(form, form["alias"][squash(alias)]) for form in self.card_forms.get(card, []) if squash(alias) in form["alias"]]
        if len(found) <= 1 or class_name is None:
            return found if class_name is not None else found[:1]
        listed = [(form, role_id) for form, role_id in found if self.listed_as(class_name, card, form, role_id)]
        if not listed:
            self.ambiguous.setdefault((card, squash(alias)), {})[class_name] = [form["file"] for form, _ in found]
        return listed

    def listed_as(self, class_name: str, card: str, form: dict, role_id: str) -> bool:
        """對照表裡最近一次寫到這個 C# 的那一輪，form 那張卡的表有沒有一列的卡上角色是 role_id、領域元素有 class_name。"""
        rounds = [r for r in self.seen if any(t["card"] == card for t in r["tables"])]
        if not rounds:
            return False
        names = {squash(a) for a in form["roles"][role_id]["aliases"]} | {squash(role_id)}
        for table in rounds[-1]["tables"]:
            if table["card"] != card or form["file"] not in table["forms"]:
                continue
            for row in table["rows"]:
                items = {squash(item) for item in BACKTICK.findall(row.get("卡上角色", ""))}
                if items & names and class_name in row_domain(row):
                    return True
        return False

    def roles_of(self, class_name: str, card: str | None = None) -> list[tuple[str, dict, str]]:
        found = []
        cls = self.model["classes"].get(class_name)
        if not cls:
            return found
        for c, alias in role_stereotypes(cls):
            if card and c != card:
                continue
            found += [(c, form, role_id) for form, role_id in self.resolve_all(c, alias, class_name)]
        return found

    def plays(self, class_name: str, card: str, form: dict, role_id: str) -> bool:
        return class_name in self.players.get((card, form["file"], role_id), set())

    def header_says(self, name: str) -> bool:
        """對照表本輪「本輪改了什麼」有一行同時寫出 name 與「和卡上不同」。"""
        return any("和卡上不同" in line and name_in(name, line) for line in self.notes)

    def documented(self, identifier: str, names: list[str]) -> bool:
        for _, row in self.rows:
            if identifier in row_domain(row) and row_documented(row):
                return True
        return any("和卡上不同" in line and all(name_in(n, line) for n in names) for line in self.notes)


def card_relation_of(rel: dict, form: dict, a_roles: set[str], b_roles: set[str]) -> bool:
    return rel["a"] in a_roles and rel["b"] in b_roles


# ---------- 檢查項目 ----------

def check_roles(ctx: Context) -> list[str]:
    problems = []
    for name, cls in ctx.model["classes"].items():
        for card, alias in role_stereotypes(cls):
            if card not in ctx.cur:
                continue
            if not ctx.card_forms.get(card):
                problems.append(f"{name} 標了 «{card} {alias}»，但對照表第 {ctx.target['number']} 輪沒有寫出 {card} 的 Form 檔")
            elif not ctx.resolve(card, alias):
                names = "、".join(role_label(r) for f in ctx.card_forms[card] for r in f["roles"].values())
                problems.append(f"{name} 的 «{card} {alias}» 不是 {card} 的 Form 上的角色（命名與追溯判準 Rule 2）；卡上的角色有：{names}")
            elif name in ctx.ambiguous.get((card, squash(alias)), {}):
                files = "、".join(ctx.ambiguous[(card, squash(alias))][name])
                problems.append(f"{name} 標了 «{card} {alias}»，但 {card} 的 {files} 都有角色 {alias}，對照表分不出 {name} 是哪一張卡的 {alias}："
                                f"在對照表第 {ctx.target['number']} 輪 {card} 那張卡的表裡，把 {name} 寫在卡上角色為 `{alias}` 那一列的領域元素"
                                "（兩張卡都由它擔任時兩張表都寫）（對照表判準 Rule 3）")
    for card in ctx.cur:
        for form in ctx.card_forms.get(card, []):
            for role_id, role in form["roles"].items():
                if (card, form["file"], role_id) in ctx.players:
                    continue
                if any(squash(a) in {key[1] for key in ctx.ambiguous if key[0] == card} for a in role["aliases"] | {role_id}):
                    continue
                if any("沒用到" in line and any(name_in(a, squash(line)) for a in role["aliases"] | {squash(role_id)})
                       for line in ctx.notes):
                    continue
                problems.append(f"{card} 的 Form（{form['file']}）的角色 {role_label(role)} 沒有類別擔任：標上 «{card} {role_label(role)}»（命名與追溯判準 Rule 2），"
                                "或依套用判準 Rule 2 在對照表本輪「本輪改了什麼」的「卡上有但沒用到的」寫出它")
    return problems


def check_kinds(ctx: Context) -> list[str]:
    problems = []
    for name, cls in ctx.model["classes"].items():
        roles = ctx.roles_of(name)
        here = [r for r in roles if r[0] in ctx.cur]
        if not here:
            continue
        for card, form, role_id in here:
            role = form["roles"][role_id]
            if role["kind"] != "actor" and role["kind"] != cls["kind"] and not ctx.header_says(name):
                problems.append(f"{name} 擔任 {card} 的 {role_label(role)}，卡上是 {role['kind']}，主圖是 {cls['kind']}："
                                "照卡改（套用判準 Rule 1）；例外依主圖判準 Rule 2 寫在對照表本輪「本輪改了什麼」的「和卡上不同」")
            for stereo in role["stereotypes"]:
                if stereo not in cls["stereotypes"]:
                    problems.append(f"{name} 擔任 {card} 的 {role_label(role)}，卡上有 «{stereo}»，主圖沒有標（套用判準 Rule 1）")
        colors = {form["roles"][role_id]["color"] for _, form, role_id in roles if form["roles"][role_id]["color"]}
        if colors and cls["color"] not in colors and not ctx.header_says(name):
            problems.append(f"{name} 的顏色 {cls['color'] or '（沒有）'} 不是它所擔任角色在卡上的顏色 {'、'.join(sorted(colors))}（套用判準 Rule 1；例外依主圖判準 Rule 2）")
    return problems


def relation_info(ctx: Context, rel: dict) -> dict:
    out = canonical(rel["arrow"], rel["src"], rel["dst"], rel["m1"], rel["m2"])
    out.update({"key": rel["key"], "text": rel["text"], "stereotypes": label_stereotypes(rel["label"])})
    return out


def unused_elements(ctx: Context, card: str) -> set[str]:
    found = set()
    for table, row in ctx.rows:
        if table["card"] == card and not row_extra(row) and row.get("領域元素", "").strip() in ("—", ""):
            found.update(squash(i) for i in BACKTICK.findall(row["卡上角色"]))
    return found


def check_relations(ctx: Context) -> list[str]:
    problems = []
    relations = [relation_info(ctx, r) for r in ctx.model["relations"] if not r["hidden"]]
    for card in ctx.cur:
        unused = unused_elements(ctx, card)
        for form in ctx.card_forms.get(card, []):
            for crel in form["relations"]:
                a_players = ctx.players.get((card, form["file"], crel["a"]), set())
                b_players = ctx.players.get((card, form["file"], crel["b"]), set())
                text = f"{role_label(form['roles'][crel['a']])} {crel['kind']} {role_label(form['roles'][crel['b']])}"
                if not a_players or not b_players or any(card_text_is(form, u, crel) for u in unused):
                    continue
                candidates = [r for r in relations if same_ends(r, crel, a_players, b_players)]
                matched = [r for r in candidates if r["kind"] == crel["kind"]]
                others = [r for r in candidates if r["kind"] != crel["kind"]]
                for r in others:
                    if not ctx.documented(r["key"], [r["a"], r["b"]]):
                        problems.append(f"{r['text']} 對到 {card} 卡上的 {crel['text']}，但線的種類或方向不同"
                                        f"（卡上是 {crel['kind']}，主圖是 {r['kind']}）：照卡改（套用判準 Rule 1），或在對照表該列寫出和 Form 不同之處")
                ok = matched + [r for r in others if ctx.documented(r["key"], [r["a"], r["b"]])]
                inst_a, inst_b = form["roles"][crel["a"]]["instanced"], form["roles"][crel["b"]]["instanced"]
                need = sorted(a_players) if inst_a else sorted(b_players) if inst_b else []
                if need:
                    side = "a" if inst_a else "b"
                    for cls in need:
                        if not any(oriented(r, crel)[0 if side == "a" else 1] == cls for r in ok):
                            problems.append(f"{cls} 擔任 {card} 的 {role_label(form['roles'][crel[side]])}，"
                                            f"卻沒有卡上的線 {crel['text']}（套用判準 Rule 1）")
                elif not ok:
                    problems.append(f"{card} 卡上的線 {crel['text']}，在擔任兩端角色的 {'、'.join(sorted(a_players))} 與 "
                                    f"{'、'.join(sorted(b_players))} 之間沒有同種類、同方向的線（套用判準 Rule 1）")
                for r in matched:
                    ma, mb = oriented_mult(r, crel)
                    same = (ma, mb) == (crel["ma"], crel["mb"]) and r["color"] == crel["color"] and crel["stereotypes"] <= r["stereotypes"]
                    if not same and not ctx.documented(r["key"], [r["a"], r["b"]]):
                        problems.append(f"{r['text']} 的多重性、端名、線色或 stereotype 和卡上的 {crel['text']} 不同"
                                        f"（卡上 \"{crel['ma']}\"／\"{crel['mb']}\" {crel['color'] or '無色'}）：照卡改（套用判準 Rule 1），"
                                        "或在對照表該列寫出和 Form 不同之處")
    return problems


def card_text_is(form: dict, text: str, crel: dict) -> bool:
    match = RELATION.match(text)
    if not match:
        return False
    a = form["alias"].get(squash(match.group("src")))
    b = form["alias"].get(squash(match.group("dst")))
    if not a or not b:
        return False
    rel = canonical(match.group("arrow"), a, b, match.group("m1"), match.group("m2"))
    return rel["kind"] == crel["kind"] and {rel["a"], rel["b"]} == {crel["a"], crel["b"]}


def same_ends(r: dict, crel: dict, a_players: set, b_players: set) -> bool:
    if r["a"] in a_players and r["b"] in b_players:
        return True
    return r["kind"] in ("undirected", "link") and r["b"] in a_players and r["a"] in b_players


def oriented(r: dict, crel: dict) -> tuple[str, str]:
    return (r["a"], r["b"])


def oriented_mult(r: dict, crel: dict) -> tuple[str, str]:
    return r["ma"], r["mb"]


def template_method_cards(ctx: Context, identifier: str, class_name: str) -> list[str]:
    """identifier 在哪些 C# 是樣板方法：該 C# 最近一次的 Template Method 對照表把它寫在 AbstractClass.templateMethod 那一列，
    且主圖上它的類別擔任同一個 C# 的 AbstractClass。"""
    form = ctx.forms.get(TEMPLATE_FORM)
    if not form:
        return []
    latest = {t["card"]: r["number"] for r in ctx.seen for t in r["tables"]}
    found = []
    for r in ctx.seen:
        for t in r["tables"]:
            if (r["number"] != latest[t["card"]] or TEMPLATE_FORM not in t["forms"]
                    or not ctx.plays(class_name, t["card"], form, TEMPLATE_ROLE)):
                continue
            for row in t["rows"]:
                hits = [card_identifier([form], item) for item in BACKTICK.findall(row.get("卡上角色", ""))]
                if identifier in row_domain(row) and any(
                        hit and hit[1] == ("member", TEMPLATE_ROLE, TEMPLATE_MEMBER) for hit in hits):
                    found.append(t["card"])
    return found


def header_says_template(ctx: Context, identifier: str) -> bool:
    """對照表本輪「本輪改了什麼」有沒有同一句（以分號或句號分句）寫出 identifier 成為樣板方法後改為一般操作。"""
    return any(name_in(identifier, clause) and "樣板方法" in clause and "一般操作" in clause
               for line in ctx.notes for clause in re.split(r"[；;。]", line))


def check_abstract(ctx: Context) -> list[str]:
    problems = []
    for table, row in ctx.rows:
        if row_extra(row):
            continue
        card_members = []
        for item in BACKTICK.findall(row["卡上角色"]):
            if re.search(r"\s", item) and RELATION.match(item):
                continue
            text = re.sub(r"\(.*\)$", "", item.strip())
            if "." not in text:
                continue
            role_alias, member = text.rsplit(".", 1)
            for form in ctx.card_forms.get(table["card"], []):
                role_id = form["alias"].get(squash(role_alias))
                if role_id and member in form["roles"][role_id]["members"]:
                    card_members.append((form, role_id, form["roles"][role_id]["members"][member]))
        if not card_members:
            continue
        for identifier in row_domain(row):
            info = ctx.index.get(identifier)
            if not info or info["kind"] != "operation":
                continue
            cls = ctx.model["classes"][info["class"]]
            mine = [(form, m) for form, role_id, m in card_members if ctx.plays(info["class"], table["card"], form, role_id)]
            if not mine:
                continue
            decl_abstract = cls["kind"] == "interface" or info["decl"].strip().startswith("{abstract}")
            if len({m["abstract"] for _, m in mine}) > 1:
                problems.append(f"對照表 {table['card']} 有一列同時放了卡上的抽象與非抽象操作：拆成兩列")
                continue
            card_abstract = mine[0][1]["abstract"]
            if card_abstract != decl_abstract:
                # 例外只有一個方向：卡上抽象、主圖非抽象，且它是另一張卡（另一個 C# 或另一個 Form）的樣板方法
                template = card_abstract and any(
                    all((card, TEMPLATE_FORM) != (table["card"], form["file"]) for form, _ in mine)
                    for card in template_method_cards(ctx, identifier, info["class"]))
                if not template:
                    problems.append(f"{identifier} 對到卡上{'抽象' if card_abstract else '非抽象'}的操作，主圖卻是"
                                    f"{'抽象' if decl_abstract else '非抽象'}：照卡改（套用判準 Rule 1）")
                elif not header_says_template(ctx, identifier):
                    problems.append(f"{identifier} 對到卡上抽象的操作，又是另一張卡的樣板方法而畫成非抽象：兼任造成的副作用要寫進對照表本輪「本輪改了什麼」，"
                                    f"同一句寫出「{identifier} 成為樣板方法後改為一般操作」（套用判準 Rule 4）")
            if any(m["default"] for _, m in mine):
                notes = ctx.model["op_notes"].get((info["class"], info["member"]), [])
                if not notes or not notes[0].strip().startswith("預設行為："):
                    problems.append(f"{identifier} 對到卡上有預設行為的操作：行為附註要以「預設行為：」開頭（套用判準 Rule 1）")
    return problems


def concrete_classes(ctx: Context, card: str) -> set[str]:
    found = set()
    for (c, file_name, role_id), names in ctx.players.items():
        form = next((f for f in ctx.card_forms.get(c, []) if f["file"] == file_name), None)
        if c == card and form and (form["roles"][role_id]["instanced"] or form["roles"][role_id]["color"] == GREEN):
            found |= names
    return found


def check_context(ctx: Context) -> list[str]:
    problems = []
    relations = [relation_info(ctx, r) for r in ctx.model["relations"] if not r["hidden"]]
    for card in ctx.cur:
        concretes = concrete_classes(ctx, card)
        for form in ctx.card_forms.get(card, []):
            if "Context" not in form["roles"]:
                continue
            for context in sorted(ctx.players.get((card, form["file"], "Context"), set())):
                others = sorted(concretes - {context})
                cls = ctx.model["classes"][context]
                texts = [(f"{context}.{m}", info["decl"]) for m, info in cls["members"].items()]
                texts += [(f"{context}.{m} 的附註", "\n".join(t)) for (c, m), t in ctx.model["op_notes"].items() if c == context]
                texts += [(f"{context} 的類別附註", t) for t in ctx.model["class_notes"].get(context, [])]
                for where, text in texts:
                    for name in others:
                        if name_in(name, text):
                            problems.append(f"{card} 的 Context {context} 認得具體角色 {name}（{where}）："
                                            "見套用判準 Rule 3")
                for r in relations:
                    knows = r["a"] if r["kind"] not in ("undirected", "link") else None
                    ends = [r["b"]] if knows == context else ([r["a"], r["b"]] if knows is None and context in (r["a"], r["b"]) else [])
                    for other in ends:
                        if other == context or other not in others:
                            continue
                        if not card_allows(ctx, card, r, context, other):
                            problems.append(f"{card} 的 Context {context} 有一條線直接連到具體角色 {other}：{r['text']}（套用判準 Rule 3）")
    return problems


def card_allows(ctx: Context, card: str, r: dict, context: str, other: str) -> bool:
    for form in ctx.card_forms.get(card, []):
        context_roles = {role_id for _, f, role_id in ctx.roles_of(context, card) if f is form}
        other_roles = {role_id for _, f, role_id in ctx.roles_of(other, card) if f is form}
        for crel in form["relations"]:
            if crel["kind"] == r["kind"] and (
                    (r["a"] == context and crel["a"] in context_roles and crel["b"] in other_roles) or
                    (r["b"] == context and crel["b"] in context_roles and crel["a"] in other_roles)):
                return True
    return False


def newly_gained(ctx: Context, name: str) -> bool:
    new = ctx.model["classes"].get(name)
    if not new or not set(new["cards"]) & set(ctx.cur):
        return False
    old = ctx.base["classes"].get(name) if ctx.base else None
    return old is None or not set(old["cards"]) & set(ctx.cur)


def relation_mentioned(oc: dict, text: str) -> bool:
    """text 裡有一段反引號寫出同種類、同兩端的線（多重性與標籤不比）：對照表或「本輪改了什麼」寫明了這條線的刪除或改指向。"""
    for span in BACKTICK.findall(text):
        match = RELATION.match(span.replace("\\|", "|").strip())
        if not match:
            continue
        c = canonical(match.group("arrow"), match.group("src"), match.group("dst"), match.group("m1"), match.group("m2"))
        if c["kind"] == oc["kind"] and (c["a"], c["b"]) == (oc["a"], oc["b"]):
            return True
    return False


def check_diff(ctx: Context) -> list[str]:
    if ctx.base is None:
        return ["沒有改之前的圖：以 --base 傳入本輪開始時的最新一版快照"]
    cur, old, new = set(ctx.cur), ctx.base_index, ctx.index
    problems = []
    mentioned = ctx.notes_text + "\n" + ctx.row_text
    # 標籤跟著線走：舊標籤只要還出現在改後主圖的任何一條線或附註上就算保留，不要求留在原來那一條線
    kept_sources = set().union(*(set(v["sources"]) for v in new.values())) if new else set()
    removed_rel = {k: v for k, v in old.items() if k not in new and v["kind"] == "relation"}
    added_rel = {k: v for k, v in new.items() if k not in old and v["kind"] == "relation"}
    rewritten, redirected = set(), set()
    fields = ("kind", "a", "b", "ma", "mb", "color")
    for ok_, ov in removed_rel.items():
        oc = relation_info(ctx, ov["relation"])
        added = [(nk, nv, relation_info(ctx, nv["relation"])) for nk, nv in added_rel.items()]
        same = [(nk, nv, nc) for nk, nv, nc in added if {oc["a"], oc["b"]} == {nc["a"], nc["b"]}]
        for nk, nv, nc in same:
            if all(oc[k] == nc[k] for k in fields) and ov["sources"] == nv["sources"]:
                rewritten |= {ok_, nk}
        if same and set(ov["sources"]) - kept_sources:
            problems.append(f"改畫的線 {' 或 '.join(nv['decl'] for _, nv, _ in same)} 拿掉了舊線 {ov['decl']} 的標籤 "
                            f"{'、'.join(sorted(set(ov['sources']) - kept_sources))}，圖上別處也找不到：標籤跟著線走，"
                            "寫在改畫後的那條線或它搬去的線上（命名與追溯判準 Rule 3）")
        if same:
            continue
        # 線的一端改指到別的類別：同種類、一端相同，新線沿用舊線的出處，或對照表寫明了舊線
        moved = [(nk, nv) for nk, nv, nc in added if nc["kind"] == oc["kind"]
                 and ((nc["a"] == oc["a"]) != (nc["b"] == oc["b"]))
                 and ((ov["sources"] and set(ov["sources"]) & set(nv["sources"])) or relation_mentioned(oc, mentioned))]
        if moved:
            redirected.add(ok_)
            if set(ov["sources"]) - kept_sources:
                problems.append(f"改指向的線 {' 或 '.join(nv['decl'] for _, nv in moved)} 拿掉了舊線 {ov['decl']} 的標籤 "
                                f"{'、'.join(sorted(set(ov['sources']) - kept_sources))}，圖上別處也找不到：標籤跟著線走，"
                                "寫在改指向後的線上（命名與追溯判準 Rule 3）")

    def covered_new(element_id, info):
        if set(info["sources"]) & cur or element_id in ctx.listed:
            return True
        if info["kind"] == "class":
            return bool(set(ctx.model["classes"][element_id]["cards"]) & cur)
        if info["kind"] in ("attribute", "operation"):
            return newly_gained(ctx, info["class"])
        return False

    for element_id in sorted(set(new) - set(old) - rewritten):
        if not covered_new(element_id, new[element_id]):
            problems.append(f"新增的 {element_id} 沒有被本輪的 C#（{'、'.join(ctx.cur)}）涵蓋：標上本輪的 C#（命名與追溯判準 Rule 3），"
                            "或列進本輪的對照表；不是本輪衝突點的改動依依據與發現判準 Rule 1 處理")
    for element_id in sorted(set(new) & set(old)):
        o, n = old[element_id], new[element_id]
        if n["kind"] == "attribute" and o["decl"] == n["decl"]:
            continue
        if (o["decl"], o["note"], o["sources"]) == (n["decl"], n["note"], n["sources"]):
            continue
        if n["kind"] == "relation" and set(o["sources"]) - kept_sources:
            problems.append(f"{element_id} 拿掉了舊的標籤 {'、'.join(sorted(set(o['sources']) - kept_sources))}，圖上別處也找不到：標籤跟著線走，"
                            "寫在搬去的線上，再加本輪的 C#（命名與追溯判準 Rule 3）")
        if not covered_new(element_id, n):
            problems.append(f"改動的 {element_id} 沒有被本輪的 C#（{'、'.join(ctx.cur)}）涵蓋：出處加上本輪的 C#（命名與追溯判準 Rule 3），"
                            "或列進本輪的對照表；不是本輪衝突點的改動依依據與發現判準 Rule 1 處理")
    removed_classes = {k for k in set(old) - set(new) if old[k]["kind"] == "class" and name_in(k, mentioned)}
    for element_id in sorted(set(old) - set(new) - rewritten):
        info = old[element_id]
        if info["kind"] == "class":
            ok = element_id in removed_classes
        elif info["kind"] == "relation":
            # 改指向的線、或兩端都還在而對照表寫明刪除的線，都算涵蓋
            ok = (element_id in redirected
                  or any(newly_gained(ctx, end) or end in removed_classes for end in (info["src"], info["dst"]))
                  or relation_mentioned(relation_info(ctx, info["relation"]), mentioned))
        else:
            ok = (newly_gained(ctx, info["class"]) or info["class"] in removed_classes
                  or name_in(f"{info['class']}.{info['member']}", mentioned))
        if not ok:
            problems.append(f"刪除的 {element_id} 沒有被本輪的 C# 涵蓋（依據與發現判準 Rule 1）；"
                            "照 Form 拿掉的要寫進對照表「和 Form 不同之處」或「本輪改了什麼」")
    return problems


def check_notes(ctx: Context) -> list[str]:
    problems = []
    for name, cls in ctx.model["classes"].items():
        here = [r for r in ctx.roles_of(name) if r[0] in ctx.cur]
        if not here:
            continue
        all_roles = ctx.roles_of(name)
        concrete = any(f["roles"][rid]["instanced"] or f["roles"][rid]["color"] == GREEN for _, f, rid in all_roles)
        abstract_or_context = any(f["roles"][rid]["kind"] in ("interface", "abstract class") or rid == "Context"
                                  for _, f, rid in here)
        class_note = "\n".join(ctx.model["class_notes"].get(name, []))
        if concrete:
            if any(f["roles"][rid]["instanced"] or f["roles"][rid]["color"] == GREEN for _, f, rid in here) and not class_note:
                problems.append(f"具體類別 {name} 沒有類別附註：照 templates/main-diagram.puml 的具體角色類別附註，每個操作一行「操作名：行為」")
            continue
        if abstract_or_context:
            for member, info in cls["members"].items():
                if info["kind"] == "operation" and (name, member) not in ctx.model["op_notes"]:
                    problems.append(f"{name}.{member} 沒有行為附註：照 templates/main-diagram.puml，抽象角色與 Context 的每個操作各一則 note … of {name}::{member}")
    return problems


def check_format(ctx: Context, blueprint: Path) -> list[str]:
    """主圖判準 Rule 1：直接改主圖，@startuml 名稱與檔名相同、不帶版本，檔頭不寫版次沿革與各輪的 C# 段（改寫在對照表本輪一節）。"""
    problems = []
    model = ctx.model
    if "-history" in blueprint.parent.as_posix() or not MAIN_RE.match(blueprint.name):
        problems.append(f"{blueprint} 不是主圖：要檢查需求檔旁的 ood-<主題>.puml，快照只用 --base 傳入（主圖判準 Rule 1）")
    if model["name"] != blueprint.stem:
        problems.append(f"@startuml 的名稱「{model['name'] or '（空）'}」要和主圖檔名 {blueprint.stem} 相同，不帶版本或階段（主圖判準 Rule 1）")
    for line in model["header"]:
        if re.match(r"^總版本 v\d+", line) or "上一版：" in line:
            problems.append(f"檔頭「{line}」是版次沿革：主圖不寫版次沿革，刪掉這一行（主圖判準 Rule 1）")
        elif re.match(r"^C\d+\s", line) or "和卡上不同" in line:
            problems.append(f"檔頭「{line}」是某一輪的改動：寫進對照表本輪「本輪改了什麼」，從主圖拿掉（主圖判準 Rule 1、Rule 2）")
    for raw in model["raw"]:
        line = raw.strip()
        if re.match(r"^hide\s+(circle|.*stereotype)", line):
            problems.append(f"「{line}」會讓 interface 和抽象類別看不出差別：拿掉（主圖判準 Rule 3）")
    known = {t["card"] for r in ctx.seen for t in r["tables"]}
    used = {c for cls in model["classes"].values() for c in cls["cards"]}
    used |= {t for info in ctx.index.values() for t in info["sources"] if CARD.fullmatch(t)}
    for card in sorted(used - known, key=lambda c: int(c[1:])):
        problems.append(f"主圖用了 {card}，但對照表第 1–{ctx.target['number']} 輪都沒有它")
    problems += model["errors"]
    return problems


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
    """回傳 (問題, 未驗證的原因)；找不到 PlantUML 時問題為空、原因寫缺什麼與怎麼安裝。"""
    base_cmd, source = find_plantuml(jar)
    if base_cmd is None:
        return [], source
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


def protect_roles(form: dict, text: str) -> tuple[str, dict[str, str]]:
    """把 text 裡含空白或括號的角色名（例如 Decorator 卡的「配菜 (裝飾者)」）換成佔位識別字，
    讓 RELATION 的 \\w+ 與去掉結尾括號的步驟不會拆壞它；回傳 (換過的 text, 佔位 → 角色 id)。"""
    local = {}
    special = sorted((alias for alias in form["alias"] if not re.fullmatch(r"\w+", alias)), key=len, reverse=True)
    for i, alias in enumerate(special):
        pattern = r"\s*".join(re.escape(ch) for ch in alias)
        placeholder = f"ROLEPLACEHOLDER{i}"
        text, count = re.subn(pattern, placeholder, text)
        if count:
            local[placeholder] = form["alias"][alias]
    return text, local


def card_identifier(form_list: list[dict], item: str):
    """把卡上角色欄的一個識別字對到卡上的元素：回傳 (form, ('role', id) | ('member', id, name) | ('relation', rel)) 或 None。
    角色名含空白或括號時先以 protect_roles 換成佔位識別字再比對。"""
    original = item.strip()
    protected = [(form, *protect_roles(form, original)) for form in form_list]

    def lookup(form, local, name):
        return local.get(name.strip()) or form["alias"].get(squash(name))

    if re.search(r"\s", original):
        matched_relation = False
        for form, text, local in protected:
            match = RELATION.match(text)
            if not match:
                continue
            matched_relation = True
            a, b = lookup(form, local, match.group("src")), lookup(form, local, match.group("dst"))
            if not a or not b:
                continue
            rel = canonical(match.group("arrow"), a, b, match.group("m1"), match.group("m2"))
            for crel in form["relations"]:
                if crel["kind"] == rel["kind"] and (crel["a"], crel["b"]) in ((rel["a"], rel["b"]), (rel["b"], rel["a"])):
                    return form, ("relation", crel)
        if matched_relation:
            return None
    for form, text, local in protected:
        if text in local:
            return form, ("role", local[text])
    for form, text, local in protected:
        role_id = form["alias"].get(squash(re.sub(r"\(.*\)$", "", text).strip()))
        if role_id:
            return form, ("role", role_id)
    for form, text, local in protected:
        stripped = re.sub(r"\(.*\)$", "", text).strip()
        if "." not in stripped:
            continue
        role_alias, member = stripped.rsplit(".", 1)
        role_id = lookup(form, local, role_alias)
        if role_id and member in form["roles"][role_id]["members"]:
            return form, ("member", role_id, member)
    return None


def check_mapping(ctx: Context) -> list[str]:
    problems = []
    covered = {}
    for table, row in ctx.rows:
        forms = [ctx.forms[f] for f in table["forms"] if f in ctx.forms]
        cell = row.get("領域元素", "")
        rest = re.sub(r"`[^`]+`", "", cell).replace("、", "").strip()
        if rest not in ("", "—"):
            problems.append(f"{table['card']} 的「領域元素」欄只能放反引號包住的識別字，以「、」分隔：「{cell}」；說明移到後兩欄（對照表判準 Rule 2）")
        for item in BACKTICK.findall(cell):
            identifier = normalize_identifier(item)
            if identifier not in ctx.index:
                problems.append(f"{table['card']} 的領域元素 `{item}` 在主圖上找不到：類別寫類別名，成員寫 `類別.成員`，"
                                "線照主圖的寫法（不含標籤）（對照表判準 Rule 2）")
        if row_extra(row):
            continue
        role_cell = row.get("卡上角色", "")
        if not BACKTICK.findall(role_cell) or re.sub(r"`[^`]+`", "", role_cell).replace("、", "").strip():
            problems.append(f"{table['card']} 的「卡上角色」欄要寫反引號包住的卡上元素（角色、`角色.操作`、卡上的線），"
                            f"或寫 —（對照表判準 Rule 3）：「{role_cell}」")
        unused = row.get("領域元素", "").strip() in ("—", "")
        for item in BACKTICK.findall(role_cell):
            found = card_identifier(forms, item)
            if not found:
                problems.append(f"{table['card']} 的卡上角色 `{item}` 不在 {'、'.join(table['forms']) or '（沒有寫 Form 檔）'} 上（對照表判準 Rule 3）")
                continue
            form, element = found
            key = element_key(element)
            covered.setdefault((table["card"], form["file"]), set()).add(key)
            if unused:
                names = unused_names(form, element)
                if not any("沒用到" in line and any(name_in(n, line) or n in squash(line) for n in names)
                           for line in ctx.notes):
                    problems.append(f"{table['card']} 卡上的 `{item}` 沒有用到：對照表本輪「本輪改了什麼」的「卡上有但沒用到的」要寫出它（套用判準 Rule 2）")
    for card in ctx.cur:
        for form in ctx.card_forms.get(card, []):
            have = covered.get((card, form["file"]), set())
            for element in card_elements(form):
                if element_key(element) not in have:
                    problems.append(f"{card} 卡上（{form['file']}）的 {describe(form, element)} 在對照表沒有對應："
                                    "寫一列對到領域元素，沒用到的「領域元素」寫 —，並記進「本輪改了什麼」（對照表判準 Rule 3）")
    cur = set(ctx.cur)
    for element_id, info in ctx.index.items():
        if element_id in ctx.listed:
            continue
        old = ctx.base_index.get(element_id)
        if info["kind"] == "class":
            gained = set(ctx.model["classes"][element_id]["cards"]) & cur
            before = set(ctx.base["classes"][element_id]["cards"]) & cur if ctx.base and element_id in ctx.base["classes"] else set()
            flag = bool(gained - before)
        elif info["kind"] in ("attribute", "operation"):
            in_role_class = bool(set(ctx.model["classes"][info["class"]]["cards"]) & cur)
            flag = (old is None and (in_role_class or set(info["own"]) & cur)) or (
                old is not None and info["kind"] == "operation" and bool(set(info["own"]) & cur - set(old["own"])))
        else:
            flag = bool(set(info["own"]) & cur) and (old is None or bool(set(info["own"]) & cur - set(old["own"])))
        if flag:
            problems.append(f"{element_id} 是本輪帶 {'、'.join(sorted(cur & (set(info['own']) | set(ctx.model['classes'].get(element_id, {}).get('cards', [])) | set(ctx.model['classes'].get(info.get('class', ''), {}).get('cards', []))), key=lambda c: int(c[1:])))} 新增或改動的元素，"
                            "卻不在本輪的對照表（對照表判準 Rule 4）")
    return problems


def element_key(element) -> str:
    if element[0] == "relation":
        rel = element[1]
        return f"rel:{rel['kind']}:{rel['a']}:{rel['b']}:{rel['ma']}:{rel['mb']}"
    if element[0] == "member":
        return f"member:{element[1]}.{element[2]}"
    return f"role:{element[1]}"


def card_elements(form: dict) -> list:
    elements = [("role", role_id) for role_id in form["roles"]]
    for role_id, role in form["roles"].items():
        elements += [("member", role_id, name) for name, member in role["members"].items() if member["kind"] == "operation"]
    elements += [("relation", rel) for rel in form["relations"]]
    return elements


def describe(form: dict, element) -> str:
    if element[0] == "relation":
        return f"線 {element[1]['text']}"
    if element[0] == "member":
        return f"操作 `{role_label(form['roles'][element[1]])}.{element[2]}`"
    return f"角色 `{role_label(form['roles'][element[1]])}`"


def unused_names(form: dict, element) -> list[str]:
    if element[0] == "member":
        return [element[2]]
    if element[0] == "role":
        return sorted(form["roles"][element[1]]["aliases"]) or [element[1]]
    return [role_label(form["roles"][element[1]["a"]]), role_label(form["roles"][element[1]["b"]])]


def check_findings(r: dict) -> list[str]:
    """本步的發現：表頭固定、每列的發現類型是本 skill 的代碼，且和「產生」有沒有改圖相符。"""
    n = r["number"]
    codes_text = "、".join(FINDING_CODES)
    found = r["exit"]
    if found is None or not found["rows"]:
        return [f"第 {n} 輪沒有「{FINDING_HEADING}」或底下沒有任何一列：每個發現寫一列 | 發現 | 發現類型 |（依據與發現判準 Rule 3）"]
    problems = []
    if found["columns"] != FINDING_COLUMNS:
        problems.append(f"第 {n} 輪「本步的發現」的表頭要是 | {' | '.join(FINDING_COLUMNS)} |，"
                        f"現在是 | {' | '.join(found['columns'])} |（依據與發現判準 Rule 3）")
    codes = []
    for cells in found["rows"]:
        finding = cells[0] if cells else ""
        code = cells[1] if len(cells) > 1 else ""
        if not finding or finding == "—":
            problems.append(f"第 {n} 輪「本步的發現」有一列沒有寫發現：發現欄寫發現了什麼（依據與發現判準 Rule 3）")
        if code in FINDING_CODES:
            codes.append(code)
        elif code.strip("`") in FINDING_CODES:
            problems.append(f"第 {n} 輪的發現「{finding}」的發現類型不要加反引號：寫成 {code.strip('`')}（依據與發現判準 Rule 3）")
            codes.append(code.strip("`"))
        else:
            problems.append(f"第 {n} 輪的發現「{finding}」的發現類型「{code}」不是本 skill 的代碼：只能寫 {codes_text} "
                            "其中一個（依據與發現判準 Rule 3）")
    produced = dict(r["bullets"]).get("產生", "")
    if NO_CHANGE in produced:
        if "Ⓒ後-1" in codes:
            problems.append(f"第 {n} 輪的「產生」寫沒有改圖，發現卻有 Ⓒ後-1（圖改完）：沒有改主圖就不是圖改完（依據與發現判準 Rule 3）")
        if not any(c in codes for c in NO_NEW_VERSION_CODES):
            problems.append(f"第 {n} 輪沒有改圖，發現要有一列寫出原因，發現類型 {' 或 '.join(NO_NEW_VERSION_CODES)}（依據與發現判準 Rule 3）")
    elif produced:
        if "Ⓒ後-1" not in codes:
            problems.append(f"第 {n} 輪改了主圖，發現要有一列「圖改完」，發現類型 Ⓒ後-1（依據與發現判準 Rule 3）")
        for c in NO_NEW_VERSION_CODES:
            if c in codes:
                problems.append(f"第 {n} 輪有發現類型 {c}（{FINDING_CODES[c]}），這兩種發現時不改主圖（依據與發現判準 Rule 3）："
                                "把主圖還原成本輪開始時的快照，「產生」改寫「沒有改圖，不存快照」，或改正發現")
    return problems


def check_shared_roles(ctx: Context) -> list[str]:
    """一個類別擔任兩個以上 C# 的角色、其中有本輪的 C# 時，本輪對照表對到它的列要在「和 Form 不同之處」寫「兼任理由：…」（套用判準 Rule 4）。"""
    problems = []
    for name, cls in ctx.model["classes"].items():
        cards = {card for card, _ in role_stereotypes(cls)}
        current = cards & set(ctx.cur)
        if len(cards) < 2 or not current:
            continue
        rows = [row for table, row in ctx.rows if table["card"] in current and not row_extra(row) and f"`{name}`" in row.get("領域元素", "")]
        if rows and not any("兼任理由：" in row.get("和 Form 不同之處", "") for row in rows):
            problems.append(f"{name} 兼任 {'、'.join(sorted(cards, key=lambda c: int(c[1:])))} 的角色：本輪對照表對到它的列，"
                            "要在「和 Form 不同之處」寫「兼任理由：…」（套用判準 Rule 4）")
    return problems


def check_record(ctx: Context, rounds: list[dict], base_path: Path) -> list[str]:
    problems = []
    numbers = [r["number"] for r in ctx.seen]
    if numbers != list(range(1, len(ctx.seen) + 1)):
        problems.append(f"對照表的輪次要從第 1 輪連續往下，現在是 {'、'.join(map(str, numbers))}：舊的節不改寫，新的一輪接續編號（對照表判準 Rule 1）")
    seen_cards = []
    for r in ctx.seen:
        keys = [k for k, _ in r["bullets"]]
        if keys not in (["看的是", "衝突表", "產生"], ["看的是", "衝突表", "產生", "修正"]):
            problems.append(f"第 {r['number']} 輪的節首要依序寫 看的是、衝突表、產生（修正既有的 C# 時再加「修正」），現在是 {'、'.join(keys) or '（沒有）'}（對照表判準 Rule 1）")
        corrected = corrected_cards(dict(r["bullets"]).get("修正", ""))
        if "修正" in keys and not corrected:
            problems.append(f"第 {r['number']} 輪的「修正」要在括號說明之前寫出重套哪些 C#，例如「修正：C1（Ⓑ-5：…）」（對照表判準 Rule 1）")
        if not r["tables"] and NO_CHANGE not in dict(r["bullets"]).get("產生", ""):
            # 沒有改圖的輪次（例如只回報 Ⓒ後-2、分流-7）沒有套用模式，不要求 C# 表
            problems.append(f"第 {r['number']} 輪沒有任何 C# 的對照表：每個 C# 一張「**C# 模式：主題**（Form：`<模式>.puml`；衝突 #）」")
        problems += check_findings(r)
        round_cards = []
        for t in r["tables"]:
            if not t["forms"]:
                problems.append(f"第 {r['number']} 輪 {t['card']} 的標題沒有寫 Form 檔：（Form：`<模式>.puml`；衝突 #）")
            for f in t["forms"]:
                if f not in ctx.forms:
                    problems.append(f"第 {r['number']} 輪 {t['card']} 的 Form 檔 {f} 不在 rules/baselines/forms/")
            if t["columns"] != MAPPING_COLUMNS:
                problems.append(f"第 {r['number']} 輪 {t['card']} 的表頭要是 | {' | '.join(MAPPING_COLUMNS)} |")
            if t["card"] not in round_cards:
                round_cards.append(t["card"])
        earlier = {c for c in seen_cards}
        for card in round_cards:
            if card in corrected:
                if card not in earlier:
                    problems.append(f"第 {r['number']} 輪「修正」列了 {card}，但之前的輪次沒有套過它：修正只用在 Ⓑ-5、Ⓓ-6 送回或使用者指定、要重套既有的 C#（對照表判準 Rule 1）")
                continue
            if card in earlier:
                problems.append(f"第 {r['number']} 輪的 {card} 在之前的輪次用過了：C# 是衝突編號，跨輪接續，不重複（對照表判準 Rule 1）")
            elif earlier and int(card[1:]) < max(int(c[1:]) for c in earlier):
                problems.append(f"第 {r['number']} 輪的 {card} 比之前各輪的 C# 小：C# 跨輪接續編號（對照表判準 Rule 1）")
        seen_cards += round_cards
    for r in ctx.seen:
        problems += check_extra_tables(r)
    problems += check_round_versions(ctx.target, base_path)
    problems += check_changes(ctx)
    return problems


def check_round_versions(r: dict, base_path: Path) -> list[str]:
    """對照表判準 Rule 1：看的是寫本輪開始時最新一版的 v<n>；改了主圖時產生寫「存成 v<n+1>」，沒改圖時寫「沒有改圖，不存快照」。"""
    match = SNAPSHOT_RE.match(base_path.name)
    if not match:
        return [f"--base 的檔名 {base_path.name} 不是快照 v<n>-<步驟>-第<輪>輪.puml：傳入 ood-<主題>-history/主圖/ 裡本輪開始時的最新一版"]
    number = int(match.group(1))
    bullets = dict(r["bullets"])
    viewed, produced = bullets.get("看的是", ""), bullets.get("產生", "")
    problems = []
    if not re.search(rf"(?<![0-9])v{number}(?![0-9])", viewed):
        problems.append(f"第 {r['number']} 輪的「看的是」要寫本輪開始時的最新一版 v{number}，現在是「{viewed}」（對照表判準 Rule 1）")
    if NO_CHANGE not in produced and f"存成 v{number + 1}" not in produced:
        problems.append(f"第 {r['number']} 輪的「產生」改了主圖時寫「存成 v{number + 1}」，沒改圖時寫「{NO_CHANGE}，不存快照」，"
                        f"現在是「{produced}」（對照表判準 Rule 1）")
    return problems


def check_changes(ctx: Context) -> list[str]:
    """主圖判準 Rule 1 與 form-mapping 樣板：改了主圖的一輪有「### 本輪改了什麼」，本輪每個 C# 一行以 C# 開頭寫改了什麼，之前各輪的 C# 不重寫。"""
    r = ctx.target
    if NO_CHANGE in dict(r["bullets"]).get("產生", ""):
        return []
    if CHANGES_HEADING not in r["h3"]:
        return [f"第 {r['number']} 輪沒有「### {CHANGES_HEADING}」：節首之後每個 C# 一行寫改了什麼（主圖判準 Rule 1）"]
    problems = []
    listed = {m.group(1) for line in r["changes"] if (m := re.match(r"^(C\d+)\s", line))}
    for card in ctx.cur:
        if card not in listed:
            problems.append(f"第 {r['number']} 輪「{CHANGES_HEADING}」沒有 {card} 的一行「{card} 模式：衝突 → 改了什麼」（主圖判準 Rule 1）")
    for card in sorted(listed - set(ctx.cur), key=lambda c: int(c[1:])):
        problems.append(f"第 {r['number']} 輪「{CHANGES_HEADING}」列了 {card}，但它不是本輪對照表的 C#：之前各輪的 C# 不重寫（主圖判準 Rule 1）")
    return problems


def check_extra_tables(r: dict) -> list[str]:
    """每一輪在本步的發現之前依序有「設計決定」「推論前提」兩張表（沒有內容也保留表頭）；設計決定的每一列五個欄位都要寫，
    「回到哪一步」是五步之一。"""
    problems = []
    tail = [h for h in r["h3"] if h in EXTRA_TABLES or h == FINDING_HEADING[4:]]
    if tail != ["設計決定", "推論前提", FINDING_HEADING[4:]]:
        hint = ("；「### 預設」已改成「### 設計決定」：找不到依據的角色對應不開 Q#，每個決定寫一列 要決定的事、原文、決定與理由、"
                "另一種做法會改什麼、回到哪一步") if "預設" in r["h3"] else ""
        problems.append(f"第 {r['number']} 輪的小節要依序有 設計決定、推論前提、本步的發現，現在是 {'、'.join(tail) or '（沒有）'}"
                        f"（依據與發現判準 Rule 2、Rule 6；沒有內容也保留表頭）{hint}")
    for name, columns in EXTRA_TABLES.items():
        rows = r["extra"].get(name)
        if rows is not None and (not rows or rows[0] != columns):
            problems.append(f"第 {r['number']} 輪的「{name}」要保留表頭 | {' | '.join(columns)} |")
    for row in (r["extra"].get("設計決定") or [])[1:]:
        if len(row) < 5:
            problems.append(f"第 {r['number']} 輪設計決定的列少了欄位：| {' | '.join(row)} |；要寫 要決定的事、原文、決定與理由、"
                            "另一種做法會改什麼、回到哪一步（依據與發現判準 Rule 2）")
            continue
        subject, source, decision, other, back = row[:5]
        label_of = subject.strip() or "（沒有寫要決定的事）"
        if re.fullmatch(r"Q\d+", subject.strip()):
            problems.append(f"第 {r['number']} 輪設計決定「{subject}」寫成 Q#：設計的事不開 Q#，「要決定的事」寫想做的改動與元素（依據與發現判準 Rule 2）")
        for label, value in (("要決定的事", subject), ("原文", source), ("決定與理由", decision), ("另一種做法會改什麼", other)):
            if value.strip() in ("", "—"):
                problems.append(f"第 {r['number']} 輪設計決定「{label_of}」的「{label}」沒有寫；原文沒有相關需求句時寫「無」（依據與發現判準 Rule 2）")
        if back.strip() not in RETURN_STEPS:
            problems.append(f"第 {r['number']} 輪設計決定「{label_of}」的「回到哪一步」要寫 {'、'.join(RETURN_STEPS)} 之一，現在是「{back}」"
                            "（依據與發現判準 Rule 2）")
    return problems


def load_forms() -> dict[str, dict]:
    return {path.name: parse_form(path) for path in sorted(FORMS_DIR.glob("*.puml"))}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 Ⓒ 後半改過的主圖與對照表。")
    parser.add_argument("diagram", help="主圖 ood-<主題>.puml（需求檔旁，不是快照）")
    parser.add_argument("--base", required=True, help="改之前：本輪開始時的最新一版快照 ood-<主題>-history/主圖/v<n>-<步驟>-第<輪>輪.puml")
    parser.add_argument("--mapping", required=True, help="對照表 ood-<主題>-form.md")
    parser.add_argument("--round", type=int, help="要檢查對照表的第幾輪；預設最後一輪。回頭重檢較早一輪時，主圖傳那一輪存的快照、--base 傳它的上一版")
    parser.add_argument("--plantuml-jar", help="plantuml.jar（或 plantuml 執行檔）的路徑；未給時依序找環境變數 PLANTUML_JAR、"
                        "PATH 上的 plantuml、~/.vscode 或 ~/.cursor 擴充套件 jebbs.plantuml-* 附的 plantuml.jar（取版本最新），都找不到時編譯檢查標未驗證且不通過")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="明確允許未驗證的 PlantUML 編譯檢查不阻擋 ok；輸出仍標未驗證；"
                             "未給時未驗證讓 ok 為 false")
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
    for label, value in (("主圖", args.diagram), ("快照", args.base), ("對照表", args.mapping)):
        if not Path(value).is_file():
            print(f"錯誤：找不到{label} {value}，請確認路徑（以專案根目錄為基準）。", file=sys.stderr)
            return 1
    if not FORMS_DIR.is_dir():
        print(f"錯誤：找不到 Form 資料夾 {FORMS_DIR}；本腳本要放在 skill 的 scripts/ 底下。", file=sys.stderr)
        return 1
    blueprint, base_path = Path(args.diagram), Path(args.base)
    rounds = parse_record(Path(args.mapping))
    if not rounds:
        print("錯誤：對照表沒有任何「## 第 n 輪」的節。", file=sys.stderr)
        return 1
    target = next((r for r in rounds if r["number"] == args.round), None) if args.round else rounds[-1]
    if target is None:
        print(f"錯誤：對照表沒有第 {args.round} 輪；現有 {'、'.join(str(r['number']) for r in rounds)}。", file=sys.stderr)
        return 1
    forms = load_forms()
    ctx = Context(parse_blueprint(blueprint), parse_blueprint(base_path), rounds, target, forms)
    compile_problems, unverified_reason = check_plantuml(blueprint, args.plantuml_jar)
    unverified = ["plantuml"] if unverified_reason else []
    if unverified and not args.allow_unverified:
        compile_problems.append(f"未驗證（PlantUML 編譯沒有執行，不算通過）：{unverified_reason}")
    checks = [
        (1, "每個 «C# 角色» 都在該模式的 Form 裡，Form 的每個角色都有類別擔任或列在「本輪改了什麼」", check_roles(ctx)),
        (2, "擔任角色的類別，種類、stereotype、顏色和卡上相同（例外在對照表「本輪改了什麼」寫「和卡上不同」）", check_kinds(ctx)),
        (3, "卡上的每條關係都畫出來，種類、方向、多重性、端名、線色相同", check_relations(ctx)),
        (4, "卡上抽象的操作對到抽象（成為另一張卡的樣板方法且「本輪改了什麼」寫明者可為一般操作）；有預設行為的附註以「預設行為：」開頭",
         check_abstract(ctx)),
        (5, "Context 只認得抽象：關係、簽名、附註不出現同一個 C# 的具體角色", check_context(ctx)),
        (6, "和快照相比的每個改動都被本輪的 C# 涵蓋，舊的標籤保留", check_diff(ctx)),
        (7, "抽象角色與 Context 的每個操作都有附註，具體類別都有類別附註", check_notes(ctx)),
        (8, "主圖的名稱不帶版本、檔頭不寫版次沿革與各輪的 C# 段；寫法各腳本讀得一致；PlantUML 語法正確",
         check_format(ctx, blueprint) + compile_problems),
        (9, "對照表的識別字照格式且都在主圖上；卡上每個元素都有對應；本輪帶 C# 的新元素都在對照表；跨 C# 兼任的列寫出兼任理由", check_mapping(ctx) + check_shared_roles(ctx)),
        (10, "對照表的輪次連續、C# 跨輪接續、每輪的節首完整且版號和快照相符、「本輪改了什麼」每個 C# 一行、本步的發現都寫本 skill 的代碼且和有沒有改圖相符",
         check_record(ctx, rounds, base_path)),
        (11, "附註提到的操作（名稱後接括號者）主圖上都有類別宣告", check_note_calls(ctx.model)),
    ]
    result = [{"no": no, "check": name, "ok": not problems, "problems": list(dict.fromkeys(problems))}
              for no, name, problems in checks]
    failed = [item for item in result if not item["ok"]]
    print(f"第 {target['number']} 輪（{'、'.join(ctx.cur)}）：{len(result) - len(failed)}/{len(result)} 項通過", file=sys.stderr)
    if unverified:
        note = ("（--allow-unverified：不阻擋 ok）" if args.allow_unverified
                else "（不算通過）")
        print(f"未驗證：PlantUML 編譯沒有執行{note}：{unverified_reason}", file=sys.stderr)
    print(json.dumps({"ok": not failed, "diagram": str(blueprint), "base": str(base_path), "mapping": args.mapping,
                      "round": target["number"], "cards": ctx.cur, "checks": result,
                      "unverified": unverified, "allow_unverified": args.allow_unverified}, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
