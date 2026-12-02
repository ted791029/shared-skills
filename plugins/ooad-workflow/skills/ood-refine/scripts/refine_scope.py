# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""列出 Ⓑ 本輪要診斷的元素：解析主圖 ood-<主題>.puml 的類別、屬性、操作、線與附註出處，
範圍是和 --base 快照（這一步上一次做完時的最新一版）相比改過的元素（新增、宣告或附註或出處有變；刪掉的元素列在 removed，
它所屬的類別或線兩端的類別列進範圍），加上送回的發現指到的 S#（--changed）與元素（--element）；
再依線的 C# 標籤、類別的 «C# 角色» 與 Ⓒ 後半對照表的「領域元素」欄，把範圍內照 Form 畫的元素分開列出。
沒有給 --base、--changed 與 --element 時，整張圖都是範圍（第 1 輪）。
圖上有認不得的行，或各腳本（含 ood-architecture 的 gen_mermaid.py）讀法不一致的寫法（例如單行類別沒寫 { }）時，列出行號與改法並以 1 結束。"""

import argparse
import json
import re
import sys
from pathlib import Path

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


LINE_TARGET = re.compile(r"^\s*(\w+)\s*(?:->|-)\s*(\w+)\s*$")   # A-B（建議，不含 shell 特殊符號）或舊寫法 A->B


def requested(element_id: str, info: dict, targets: list[str]) -> bool:
    for target in targets:
        if match := LINE_TARGET.match(target):
            if info["kind"] == "relation" and {info["src"], info["dst"]} == {match.group(1), match.group(2)}:
                return True
        elif element_id == target:
            return True
    return False


def element_owner(info: dict) -> list[str]:
    """元素所屬的類別：成員是它的類別，線是兩端的類別。"""
    if info["kind"] == "relation":
        return [info["src"], info["dst"]]
    return [info["class"]]


def diff_snapshot(base: dict, model: dict) -> tuple[set[str], list[dict]]:
    """和快照相比：回傳（改過的元素 id, 刪掉的元素）。改過＝新增，或宣告、附註、出處有變；
    成員、線或附註有變的類別本身也算改過；刪掉的元素所屬的類別（線是兩端）若還在圖上也算改過。"""
    old, new = element_index(base), element_index(model)
    changed = {element_id for element_id, info in new.items()
               if element_id not in old
               or (old[element_id].get("decl"), old[element_id].get("note"), old[element_id]["sources"])
               != (info.get("decl"), info.get("note"), info["sources"])}
    removed = [{"kind": info["kind"], "id": element_id} for element_id, info in old.items() if element_id not in new]
    owners = {owner for element_id in changed for owner in element_owner(new[element_id])}
    owners |= {owner for element_id, info in old.items() if element_id not in new for owner in element_owner(info)}
    changed |= {owner for owner in owners if owner in new}
    return changed, removed


def classify(model: dict, mapping: dict | None, changed: set[int] | None, targets: list[str],
             changed_ids: set[str] | None = None) -> dict:
    """changed：送回的發現指到的 S#；targets：送回的發現指到的元素；changed_ids：和快照相比改過的元素。三者都沒有時整張圖都是範圍。"""
    index = element_index(model)
    diagnose, form, requested_form = [], [], []
    for element_id, info in index.items():
        hit_changed = changed is not None and bool(sentence_numbers(info["sources"]) & changed)
        hit_target = requested(element_id, info, targets)
        hit_snapshot = changed_ids is not None and element_id in changed_ids
        if changed is None and not targets and changed_ids is None:
            in_scope = True
        else:
            in_scope = hit_changed or hit_target or hit_snapshot
        if not in_scope:
            continue
        cards = is_form(element_id, info, model, mapping)
        item = {"kind": info["kind"], "id": element_id, "sources": info["sources"]}
        if info.get("note"):
            item["note"] = info["note"]
        if mapping and mapping["hints"].get(element_id):
            item["hints"] = mapping["hints"][element_id]
        if cards:
            item["cards"] = cards
            form.append(item)
            if hit_target:
                requested_form.append(element_id)
        else:
            diagnose.append(item)
    return {"diagnose": diagnose, "form": form, "requested_form": requested_form}


def parse_changed(text: str | None) -> set[int] | None:
    if not text:
        return None
    tokens = [token.strip() for token in re.split(r"[,、\s]+", text) if token.strip()]
    numbers = sentence_numbers(tokens)
    if len(numbers) == 0:
        raise ValueError(text)
    return numbers


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="列出 Ⓑ 本輪要診斷的元素，並把照 Form 畫的元素分開列出。")
    parser.add_argument("diagram", help="主圖 ood-<主題>.puml")
    parser.add_argument("--base", help="重跑時比對的快照：這一步上一次做完時的最新一版 ood-<主題>-history/主圖/v<n>-<步驟>-第<輪>輪.puml"
                        "（上一次存了快照就是那一版，沒存就是上一次看的那一版）；第 1 輪不給")
    parser.add_argument("--changed", help="送回的發現指到的 S#，以逗號分隔，例如 S3,S7")
    parser.add_argument("--element", action="append", default=[], help="送回的發現指到的元素（例如 Ⓓ 指出的依賴）：類別、類別.成員，或 A-B 表示兩個類別之間的線"
                        "（不含 > 等 shell 特殊符號；舊寫法 A->B 仍可用，但要加引號）；可重複")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；主圖有 C# 標記時必填")
    return parser.parse_args()


def load_diagram(path: Path, label: str) -> dict | None:
    """讀圖並檢查寫法；有問題時印出改法並回傳 None。"""
    if not path.is_file():
        print(f"錯誤：找不到{label} {path}，請確認路徑。", file=sys.stderr)
        return None
    model = parse_blueprint(path)
    if model["errors"]:
        print(f"錯誤：{label} {path} 有各腳本讀法不一致的寫法，照下列改法修正後再執行：", file=sys.stderr)
        for error in model["errors"]:
            print(f"  {error}", file=sys.stderr)
        return None
    return model


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    diagram = Path(args.diagram)
    if diagram.is_file() and "-history" in diagram.parent.as_posix():
        print(f"錯誤：{diagram} 是快照，不是主圖。第一個參數傳需求檔旁的 ood-<主題>.puml，快照用 --base 傳入。", file=sys.stderr)
        return 1
    try:
        changed = parse_changed(args.changed)
    except ValueError:
        print(f"錯誤：--changed 要寫 S#，例如 S3,S7；收到 {args.changed}。", file=sys.stderr)
        return 1
    model = load_diagram(diagram, "主圖")
    if model is None:
        return 1
    changed_ids, removed = None, []
    if args.base:
        base = load_diagram(Path(args.base), "快照")
        if base is None:
            return 1
        changed_ids, removed = diff_snapshot(base, model)
    mapping = None
    if args.mapping:
        mapping_path = Path(args.mapping)
        if not mapping_path.is_file():
            print(f"錯誤：找不到對照表 {mapping_path}。請傳入 Ⓒ 後半的 ood-<主題>-form.md。", file=sys.stderr)
            return 1
        mapping = parse_mapping(mapping_path)
    elif has_cards(model) and (changed is not None or args.element or changed_ids is not None):
        print("錯誤：主圖有 C# 標記，但沒有給 --mapping。重跑時必須傳入 Ⓒ 後半的對照表，才分得出照 Form 畫的成員。", file=sys.stderr)
        return 1
    result = classify(model, mapping, changed, args.element, changed_ids)
    whole = changed is None and not args.element and changed_ids is None
    print(f"範圍內 {len(result['diagnose'])} 個要診斷、{len(result['form'])} 個照 Form 畫的元素"
          + ("" if changed_ids is None else f"；和快照相比改過 {len(changed_ids)} 個、刪掉 {len(removed)} 個"), file=sys.stderr)
    output = {
        "diagram": str(diagram),
        "base": args.base,
        "scope": "整張圖" if whole else "和快照相比改過的元素與送回的發現指到的 S#、元素",
        "snapshot_changed": sorted(changed_ids) if changed_ids is not None else [],
        "removed": removed,
        "changed": sorted(changed) if changed else [],
        "elements": args.element,
        **result,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
