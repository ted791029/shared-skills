# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""列出 Ⓑ 本輪要診斷的元素：解析類別圖（OOA 類別圖或總版本藍圖）的類別、屬性、操作、線與附註出處，
依被改動的 S#（或指定的元素）界定範圍，再依線的 C# 標籤、類別的 «C# 角色» 與 Ⓒ 後半對照表的「領域元素」欄，
把照 Form 畫的元素分開列出；給 --changed 時，另依 OOA 類別圖與 OOA 紀錄的追溯索引列出 OOA 新抽出、底圖還沒有的元素（ooa_new）。
沒有給 --changed 與 --element 時，整張圖都是範圍（第 1 輪）。認不得的行列在 warnings。"""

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


def requested(element_id: str, info: dict, targets: list[str]) -> bool:
    for target in targets:
        if "->" in target:
            a, b = [part.strip() for part in target.split("->", 1)]
            if info["kind"] == "relation" and {info["src"], info["dst"]} == {a, b}:
                return True
        elif element_id == target:
            return True
    return False


def classify(model: dict, mapping: dict | None, changed: set[int] | None, targets: list[str]) -> dict:
    index = element_index(model)
    diagnose, form, requested_form = [], [], []
    for element_id, info in index.items():
        hit_changed = changed is not None and bool(sentence_numbers(info["sources"]) & changed)
        hit_target = requested(element_id, info, targets)
        if changed is None and not targets:
            in_scope = True
        else:
            in_scope = hit_changed or hit_target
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


def parse_trace_index(path: Path, ooa_model: dict) -> dict[str, list[str]]:
    """讀 OOA 紀錄的「## 追溯索引」：每列的反引號元素對到 OOA 圖上的類別或成員，出處取該列出處欄的所有 S#（含括號裡的補充句）。
    只寫成員名、沒寫類別時，對到 OOA 圖上所有有這個成員的類別；線不從這裡取，沿用圖上的 [S#-L#]。"""
    sources: dict[str, list[str]] = {}
    in_index, columns = False, None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("## "):
            in_index, columns = line == "## 追溯索引", None
            continue
        if not in_index or not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip("|"))]
        if columns is None:
            columns = cells
            continue
        if set(line) <= set("|-: ") or len(cells) < 2:
            continue
        tokens = TOKEN.findall(cells[-1])
        for item in BACKTICK.findall(cells[0]):
            for element_id in trace_targets(item, ooa_model):
                sources.setdefault(element_id, []).extend(tokens)
    return sources


def trace_targets(item: str, ooa_model: dict) -> list[str]:
    name = re.sub(r"\(.*\)$", "", item.strip()).strip()
    if "." in name:
        return [name]
    if name in ooa_model["classes"]:
        return [name]
    return [f"{cls}.{name}" for cls, info in ooa_model["classes"].items() if name in info["members"]]


def ooa_index(ooa_model: dict, trace: dict[str, list[str]]) -> dict[str, dict]:
    index = element_index(ooa_model)
    for element_id, tokens in trace.items():
        if element_id in index:
            index[element_id]["sources"] = index[element_id]["sources"] + tokens
    return index


def ooa_new(ooa: dict[str, dict], base: dict[str, dict], changed: set[int]) -> list[dict]:
    """OOA 新元素：OOA 上出處含被改動 S#、底圖上沒有同名元素（類別、類別.成員，或同兩端、同箭頭、同多重性的線）。"""
    found = []
    for element_id, info in ooa.items():
        if element_id in base or not sentence_numbers(info["sources"]) & changed:
            continue
        item = {"kind": info["kind"], "id": element_id, "sources": info["sources"]}
        if info.get("note"):
            item["note"] = info["note"]
        found.append(item)
    return found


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
    parser.add_argument("base", help="底圖：第 1 輪是 OOA 類別圖 ooa-<主題>.puml，重跑是最新的總版本 ood-<主題>-v<n>.puml")
    parser.add_argument("--changed", help="被改動的 S#，以逗號分隔，例如 S3,S7；不給且不給 --element 時整張圖都是範圍")
    parser.add_argument("--element", action="append", default=[], help="Ⓓ 指出的元素：類別、類別.成員，或 A->B 表示兩個類別之間的線；可重複")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；底圖有 C# 標記時必填")
    parser.add_argument("--ooa", help="OOA 類別圖 ooa-<主題>.puml；給 --changed 時必填，用來列出 OOA 新元素")
    parser.add_argument("--ooa-record", help="OOA 紀錄 ooa-<主題>.md；給 --changed 時必填，OOA 元素的出處取它的追溯索引")
    return parser.parse_args()


def load_ooa(ooa_path: str | None, record_path: str | None) -> tuple[dict | None, str | None]:
    """回傳（OOA 元素索引, 錯誤訊息）。"""
    for label, value in (("OOA 類別圖", ooa_path), ("OOA 紀錄", record_path)):
        if not value or not Path(value).is_file():
            return None, f"錯誤：找不到{label} {value}。給 --changed 時必須同時傳入 --ooa 與 --ooa-record，才列得出 OOA 新抽出的元素。"
    ooa_model = parse_blueprint(Path(ooa_path))
    return ooa_index(ooa_model, parse_trace_index(Path(record_path), ooa_model)), None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    base = Path(args.base)
    if not base.is_file():
        print(f"錯誤：找不到底圖 {base}。請傳入 OOA 類別圖或最新的總版本 .puml 的路徑。", file=sys.stderr)
        return 1
    try:
        changed = parse_changed(args.changed)
    except ValueError:
        print(f"錯誤：--changed 要寫 S#，例如 S3,S7；收到 {args.changed}。", file=sys.stderr)
        return 1
    model = parse_blueprint(base)
    mapping = None
    if args.mapping:
        mapping_path = Path(args.mapping)
        if not mapping_path.is_file():
            print(f"錯誤：找不到對照表 {mapping_path}。請傳入 Ⓒ 後半的 ood-<主題>-form.md。", file=sys.stderr)
            return 1
        mapping = parse_mapping(mapping_path)
    elif has_cards(model) and (changed is not None or args.element):
        print("錯誤：底圖有 C# 標記，但沒有給 --mapping。重跑時必須傳入 Ⓒ 後半的對照表，才分得出照 Form 畫的成員。", file=sys.stderr)
        return 1
    result = classify(model, mapping, changed, args.element)
    result["ooa_new"] = []
    if changed is not None:
        ooa, error = load_ooa(args.ooa, args.ooa_record)
        if error:
            print(error, file=sys.stderr)
            return 1
        result["ooa_new"] = ooa_new(ooa, element_index(model), changed)
    warnings = [f"底圖有認不得的行，範圍可能漏列，請確認 PlantUML 寫法：{line}" for line in model["unparsed"]]
    for warning in warnings:
        print(warning, file=sys.stderr)
    print(f"範圍內 {len(result['diagnose'])} 個要診斷、{len(result['form'])} 個照 Form 畫的元素、"
          f"{len(result['ooa_new'])} 個 OOA 新元素", file=sys.stderr)
    output = {
        "base": str(base),
        "scope": "整張圖" if changed is None and not args.element else "被改動的 S# 與指定的元素",
        "changed": sorted(changed) if changed else [],
        "elements": args.element,
        **result,
        "warnings": warnings,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
