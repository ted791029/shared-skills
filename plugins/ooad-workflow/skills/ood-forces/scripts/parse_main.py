# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""解析主圖（需求檔旁的 ood-<主題>.puml）與察覺紀錄，供 check_forces.py、gen_forces_diagram.py 匯入使用。
主圖有讀不到的寫法（例如類別宣告沒寫 { }）時列進 unparsed，由匯入的腳本報錯結束，不放行。"""

import re
from pathlib import Path

CLASS_HEADER = re.compile(r"^(abstract\s+class|class|interface|enum)\s+(\w+)\b(.*?)\s*(\{\s*\}|\{)?\s*$")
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
SKINPARAM_BLOCK = re.compile(r"^skinparam\b.*\{\s*$")
PAREN_GROUP = re.compile(r"（([^（）]*)）")
TOKEN = re.compile(r"S\d+(?:[-–]S?\d+|-[PL]\d+)?|R\d+|C\d+(?:[-–]C?\d+)?|Q\d+")
RANGE = re.compile(r"^S(\d+)[-–]S?(\d+)$")
SENTENCE = re.compile(r"^S(\d+)")
CARD = re.compile(r"C\d+")
MAIN_RE = re.compile(r"^ood-(.+)\.puml$")
SEEN_VERSION = re.compile(r"(?<![A-Za-z0-9])v(\d+)(?!\d)")


def source_tokens(text: str) -> list[str]:
    """附註取全形括號群組裡的出處；線的標籤取方括號裡的出處。"""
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


def relation_key(src: str, arrow: str, dst: str, m1: str | None, m2: str | None) -> str:
    return f'{src} "{m1 or ""}" {arrow} "{m2 or ""}" {dst}'


def is_hidden(arrow: str) -> bool:
    return "[hidden]" in arrow


def parse_lines(lines: list[str]) -> dict:
    """解析類別圖的類別、成員、線與附註；skinparam 區塊與指令略過，其餘認不得的行放進 unparsed。
    blocks 依原順序記下每個元素的原始行（類別、線、附註），讓產生衝突圖時能照搬主圖的寫法。
    類別宣告一律要寫 { }（有成員時多行，沒有成員時寫在同一行），沒寫的也放進 unparsed：
    本 skill 的腳本都用這個解析器，讀不到的寫法一律報錯，不各自放行。"""
    model = {"classes": {}, "relations": [], "op_notes": {}, "class_notes": {}, "header": [], "unparsed": [], "name": "",
             "blocks": []}
    current, note, skin = None, None, False
    for raw in lines:
        line = raw.strip()
        if skin:
            skin = line != "}"
            continue
        if line.startswith("@startuml"):
            model["name"] = line[len("@startuml"):].strip()
            continue
        if note is not None:
            note["raw"].append(raw.rstrip())
            if line == "end note":
                finish_note(model, note)
                note = None
            else:
                note["lines"].append(raw.rstrip())
            continue
        if current is not None:
            model["classes"][current]["block"].append(raw.rstrip())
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
        if SKINPARAM_BLOCK.match(line):
            skin = True
            continue
        if match := CLASS_HEADER.match(line):
            keyword, name, rest, brace = match.groups()
            if brace is None:
                model["unparsed"].append(line)
                continue
            stereotypes = STEREOTYPE.findall(rest)
            model["classes"][name] = {
                "kind": "abstract class" if keyword.startswith("abstract") else keyword,
                "stereotypes": stereotypes,
                "cards": sorted({card for s in stereotypes for card in CARD.findall(s)}),
                "members": {}, "values": [], "header_line": line, "block": [raw.rstrip()],
            }
            model["blocks"].append({"kind": "class", "target": name})
            current = name if brace == "{" else None
            continue
        if match := NOTE_OP.match(line):
            note = {"type": "op", "target": (match.group(2), match.group(3)), "lines": [], "raw": [raw.rstrip()]}
            if match.group(4):
                note["lines"].append(match.group(4))
                finish_note(model, note)
                note = None
            continue
        if match := NOTE_LINK.match(line):
            note = {"type": "link", "target": len(model["relations"]) - 1, "lines": [], "raw": [raw.rstrip()]}
            if match.group(1):
                note["lines"].append(match.group(1))
                finish_note(model, note)
                note = None
            continue
        if match := NOTE_CLASS.match(line):
            note = {"type": "class", "target": match.group(2), "lines": [], "raw": [raw.rstrip()]}
            if match.group(3):
                note["lines"].append(match.group(3))
                finish_note(model, note)
                note = None
            continue
        if NOTE_OTHER.match(line):
            if NOTE_FLOATING_BLOCK.match(line):
                note = {"type": "other", "target": None, "lines": [], "raw": [raw.rstrip()]}
            else:
                model["unparsed"].append(line)
            continue
        if match := RELATION.match(line):
            arrow = match.group("arrow")
            label = match.group("label") or ""
            model["relations"].append({
                "src": match.group("src"), "dst": match.group("dst"), "arrow": arrow,
                "m1": match.group("m1"), "m2": match.group("m2"), "label": label,
                "tokens": label_tokens(label), "hidden": is_hidden(arrow),
                "key": relation_key(match.group("src"), arrow, match.group("dst"), match.group("m1"), match.group("m2")),
                "text": line,
            })
            model["blocks"].append({"kind": "relation", "target": len(model["relations"]) - 1, "raw": [raw.rstrip()]})
            continue
        if line and not DIRECTIVE.match(line):
            model["unparsed"].append(line)
    if current is not None:
        model["unparsed"].append(f"{model['classes'][current]['header_line']}（到檔尾都沒有對應的 }}）")
    if note is not None:
        model["unparsed"].append(f"{note['raw'][0].strip()}（到檔尾都沒有 end note）")
    return model


def unparsed_messages(model: dict) -> list[str]:
    """把認不得的行寫成可修正的訊息；類別宣告沒寫 { } 時指明要怎麼改。"""
    messages = []
    for line in model["unparsed"]:
        if CLASS_HEADER.match(line) or re.match(r"^(abstract\s+class|abstract|class|interface|enum)\b", line):
            messages.append(f"類別宣告的寫法讀不到：{line}。類別一律寫 {{ }}：有成員時多行，"
                            "沒有成員時寫成 `class X { }`；成員不寫在宣告的同一行")
        else:
            messages.append(f"認不得的行：{line}（請改成類別、成員、線、附註的寫法）")
    return messages


def parse_blueprint(path: Path) -> dict:
    return parse_lines(path.read_text(encoding="utf-8").splitlines())


def finish_note(model: dict, note: dict) -> None:
    text = "\n".join(note["lines"])
    model["blocks"].append({"kind": f"note_{note['type']}", "target": note["target"], "raw": note["raw"]})
    if note["type"] == "op":
        model["op_notes"].setdefault(note["target"], []).append(text)
    elif note["type"] == "class":
        model["class_notes"].setdefault(note["target"], []).append(text)
    elif note["type"] == "link" and note["target"] >= 0:
        relation = model["relations"][note["target"]]
        relation["tokens"] = relation["tokens"] + source_tokens(text)
        relation["note"] = text


def main_topic(path: Path) -> str | None:
    """主圖 ood-<主題>.puml 的主題；路徑在 -history 資料夾裡（快照、局部圖）時不是主圖。"""
    if any(part.endswith("-history") for part in path.parts[:-1]):
        return None
    match = MAIN_RE.match(path.name)
    return match.group(1) if match else None


# ===== 察覺紀錄 =====
SECTION = re.compile(r"^## 第 (\d+) 輪\s*$")
H3 = re.compile(r"^### (.+?)\s*$")
BULLET = re.compile(r"^- (看的是|候選來源|產生|補記)：(.*)$")


def cells_of(line: str) -> list[str]:
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def parse_record(path: Path) -> list[dict]:
    """察覺紀錄：每個「## 第 n 輪」一節，記下節首的項目、小節順序與每張表（第一列是表頭）。
    「補記」可以有好幾行，全部收在 addenda；寫在小節裡的節首項目收在 late_bullets。"""
    rounds, current, h3 = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := SECTION.match(line):
            current = {"number": int(match.group(1)), "bullets": [], "values": {}, "addenda": [], "late_bullets": [],
                       "h3": [], "tables": {}}
            rounds.append(current)
            h3 = None
            continue
        if current is None:
            continue
        if match := BULLET.match(line):
            current["bullets"].append(match.group(1))
            if match.group(1) == "補記":
                current["addenda"].append(match.group(2).strip())
            else:
                current["values"][match.group(1)] = match.group(2).strip()
            if h3 is not None:
                current["late_bullets"].append(match.group(1))
        elif match := H3.match(line):
            h3 = match.group(1)
            current["h3"].append(h3)
            current["tables"][h3] = []
        elif h3 and line.startswith("|"):
            if set(line.strip()) <= set("|-: "):
                continue
            current["tables"][h3].append(cells_of(line))
    return rounds


def table_rows(round_: dict, name: str) -> list[list[str]]:
    rows = round_["tables"].get(name, [])
    return rows[1:] if rows else []
