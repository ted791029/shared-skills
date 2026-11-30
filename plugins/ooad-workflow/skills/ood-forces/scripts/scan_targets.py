# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""列出 Ⓒ 前半「再看一次」時掃描表第 1、4 列的目標，以及要重核的既有 Force：
底圖檔頭第一則「總版本 v<n>：…」寫的 C# 是上一版新增的；第 1 列是擔任這些 C# 的同層具體類別（同一個父類別）
覆寫父類別的同一個操作，並排列出它們的行為附註；第 4 列是出處含這些 C#、內容有「建立」「新的」的行為附註。
C# 依類別的 «C# 角色»、附註的出處與 Ⓒ 後半對照表的「領域元素」欄判斷。給 --record 與 --changed 時，
另列出較早各輪察覺表中出處含被改動 S# 的 Force，以及「沒有衝突的候選」中寫到被改動 S# 的候選。
腳本只列目標，不判斷有沒有 Force。認不得的行列在 warnings。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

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
SKINPARAM_BLOCK = re.compile(r"^skinparam\b.*\{\s*$")
PAREN_GROUP = re.compile(r"（([^（）]*)）")
TOKEN = re.compile(r"S\d+(?:[-–]S?\d+|-[PL]\d+)?|R\d+|C\d+(?:[-–]C?\d+)?|Q\d+")
RANGE = re.compile(r"^S(\d+)[-–]S?(\d+)$")
SENTENCE = re.compile(r"^S(\d+)")
CARD = re.compile(r"C\d+")
CARD_TOKEN = re.compile(r"C(\d+)(?:[-–]C?(\d+))?")
MEMBER_LINE = re.compile(r"^\s*(\w+)：")
BACKTICK = re.compile(r"`([^`]+)`")
VERSION_LINE = re.compile(r"^總版本 v(\d+)：(.*)$")
CREATION_WORDS = ("建立", "新的")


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


def card_numbers(text: str) -> set[str]:
    """把 C1、C6–C9 這類寫法展開成 {"C1", "C6", "C7", "C8", "C9"}。"""
    cards = set()
    for match in CARD_TOKEN.finditer(text):
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        cards.update(f"C{n}" for n in range(start, end + 1))
    return cards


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
    """解析類別圖的類別、成員、線與附註；skinparam 區塊與指令略過，其餘認不得的行放進 unparsed。"""
    model = {"classes": {}, "relations": [], "op_notes": {}, "class_notes": {}, "header": [], "unparsed": [], "name": ""}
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
        if SKINPARAM_BLOCK.match(line):
            skin = True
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
            continue
        if line and not DIRECTIVE.match(line):
            model["unparsed"].append(line)
    return model


def parse_blueprint(path: Path) -> dict:
    return parse_lines(path.read_text(encoding="utf-8").splitlines())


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


def class_note_members(text: str) -> tuple[dict[str, list[str]], dict[str, str]]:
    """類別附註：以「成員名：」開頭的行屬於該成員，接續行屬於上一個成員。
    成員自己的行沒有出處時，沿用整則附註的出處（寧可多列，不漏列）。"""
    owner, member_lines = None, {}
    for line in text.splitlines():
        if match := MEMBER_LINE.match(line):
            owner = match.group(1)
            member_lines.setdefault(owner, []).append(line)
        elif owner:
            member_lines[owner].append(line)
    whole = source_tokens(text)
    sources, texts = {}, {}
    for name, own in member_lines.items():
        tokens = source_tokens("\n".join(own))
        sources[name] = tokens or whole
        texts[name] = "\n".join(line.strip() for line in own)
    return sources, texts


def operation_notes(model: dict) -> dict[str, dict]:
    """每個操作的行為附註：{類別.操作: {class, member, text, sources}}；操作附註與類別附註的成員行都算。"""
    notes = {}
    for (cls, member), texts in model["op_notes"].items():
        text = "\n".join(texts)
        notes[f"{cls}.{member}"] = {"class": cls, "member": member, "text": text, "sources": source_tokens(text)}
    for cls, texts in model["class_notes"].items():
        for text in texts:
            sources, member_texts = class_note_members(text)
            for member, tokens in sources.items():
                if member in model["classes"].get(cls, {}).get("members", {}) or not model["classes"].get(cls):
                    notes.setdefault(f"{cls}.{member}", {"class": cls, "member": member,
                                                         "text": member_texts[member], "sources": tokens})
    return notes


def parse_mapping(path: Path) -> dict:
    """解析 Ⓒ 後半的對照表：卡上角色欄有值的列，領域元素欄的識別字是照 Form 畫的，對到該節標題的 C#。"""
    cards: dict[str, set[str]] = {}
    tables = 0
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
                tables += 1
            continue
        if set(line) <= set("|-: ") or not card:
            continue
        role = cells[columns["卡上角色"]]
        if role in ("—", ""):
            continue
        for item in BACKTICK.findall(cells[columns["領域元素"]]):
            cards.setdefault(normalize_identifier(item), set()).add(card)
    return {"cards": cards, "tables": tables}


def normalize_identifier(text: str) -> str:
    text = text.strip()
    if re.search(r"\s", text) and (match := RELATION.match(text)):
        return relation_key(match.group("src"), match.group("arrow"), match.group("dst"), match.group("m1"), match.group("m2"))
    return re.sub(r"\(.*\)$", "", text).strip()


def version_line(model: dict) -> tuple[int | None, str]:
    for line in model["header"]:
        if match := VERSION_LINE.match(line):
            return int(match.group(1)), match.group(2)
    return None, ""


def new_cards(model: dict) -> set[str]:
    """底圖檔頭第一則「總版本 v<n>：…」寫的 C#，就是上一版新增的。"""
    _, rest = version_line(model)
    return card_numbers(rest)


def has_cards(model: dict) -> bool:
    return any(cls["cards"] for cls in model["classes"].values()) or any(
        CARD.fullmatch(token) for relation in model["relations"] for token in relation["tokens"])


def parents(model: dict) -> dict[str, set[str]]:
    """{子類別: {父類別}}：<|-- 與 <|.. 左邊是父類別，--|> 與 ..|> 右邊是父類別。"""
    found: dict[str, set[str]] = {}
    for relation in model["relations"]:
        if relation["hidden"]:
            continue
        arrow = relation["arrow"]
        if arrow.startswith("<|"):
            found.setdefault(relation["dst"], set()).add(relation["src"])
        elif arrow.endswith("|>"):
            found.setdefault(relation["src"], set()).add(relation["dst"])
    return found


def class_cards(name: str, model: dict, mapping: dict) -> set[str]:
    return set(model["classes"][name]["cards"]) | mapping["cards"].get(name, set())


def member_cards(element_id: str, note: dict | None, mapping: dict) -> set[str]:
    cards = mapping["cards"].get(element_id, set())
    if note:
        cards = cards | {t for t in note["sources"] if CARD.fullmatch(t)}
    return cards


def class_members(name: str, model: dict, notes: dict) -> set[str]:
    cls = model["classes"][name]
    declared = {m for m, info in cls["members"].items() if info["kind"] == "operation"}
    noted = {info["member"] for info in notes.values() if info["class"] == name}
    return declared | noted


def row1_targets(model: dict, mapping: dict, cards: set[str]) -> list[dict]:
    """第 1 列：擔任新 C# 的同層具體類別，覆寫父類別同一個操作時，把各自的行為附註並排列出。"""
    notes = operation_notes(model)
    by_parent: dict[str, list[str]] = {}
    for child, ps in parents(model).items():
        cls = model["classes"].get(child)
        if not cls or cls["kind"] != "class" or not class_cards(child, model, mapping) & cards:
            continue
        for parent in ps:
            by_parent.setdefault(parent, []).append(child)
    targets = []
    for parent, children in sorted(by_parent.items()):
        if parent not in model["classes"]:
            continue
        parent_ops = {m for m, info in model["classes"][parent]["members"].items() if info["kind"] == "operation"}
        for operation in sorted(parent_ops):
            having = sorted(child for child in children if operation in class_members(child, model, notes))
            if len(having) < 2:
                continue
            targets.append({
                "row": 1, "id": f"{parent}.{operation}", "parent": parent, "operation": operation, "classes": having,
                "cards": sorted(set().union(*(class_cards(c, model, mapping) & cards for c in having)), key=lambda c: int(c[1:])),
                "notes": {child: notes.get(f"{child}.{operation}", {}).get("text", "（沒有行為附註）") for child in having},
            })
    return targets


def row4_targets(model: dict, mapping: dict, cards: set[str]) -> list[dict]:
    """第 4 列：出處含新 C#、內容有「建立」「新的」的行為附註。"""
    targets = []
    for element_id, note in sorted(operation_notes(model).items()):
        hit = member_cards(element_id, note, mapping) & cards
        if hit and any(word in note["text"] for word in CREATION_WORDS):
            targets.append({"row": 4, "id": element_id, "class": note["class"], "operation": note["member"],
                            "cards": sorted(hit, key=lambda c: int(c[1:])), "note": note["text"]})
    return targets


# ===== 察覺紀錄 =====
SECTION = re.compile(r"^## 第 (\d+) 輪\s*$")
H3 = re.compile(r"^### (.+?)\s*$")
BULLET = re.compile(r"^- (看的是|候選來源|被改動的句子|產生|補記)：(.*)$")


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


def changed_of(text: str) -> set[int]:
    return sentence_numbers(TOKEN.findall(text or ""))


def recheck_targets(rounds: list[dict], changed: set[int]) -> list[dict]:
    """較早各輪中出處含被改動 S# 的 Force（以衝突為單位）與寫到被改動 S# 的沒有衝突的候選。"""
    targets, seen = [], set()
    for r in rounds:
        for row in table_rows(r, "察覺表"):
            if len(row) < 5:
                continue
            hit = sentence_numbers(TOKEN.findall(row[4])) & changed
            key = f"衝突 {row[0]}"
            if hit and key not in seen:
                seen.add(key)
                targets.append({"kind": "force", "id": key, "round": r["number"], "conflict": row[0],
                                "changed": sorted(hit)})
            elif hit:
                item = next(t for t in targets if t["id"] == key)
                item["changed"] = sorted(set(item["changed"]) | hit)
        for row in table_rows(r, "沒有衝突的候選"):
            hit = sentence_numbers(TOKEN.findall(" ".join(row))) & changed
            if hit and row and row[0] not in seen:
                seen.add(row[0])
                targets.append({"kind": "candidate", "id": row[0], "round": r["number"], "changed": sorted(hit)})
    return targets


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="列出掃描表第 1、4 列的目標，以及要重核的既有 Force。")
    parser.add_argument("base", help="這一輪的底圖：最新的總版本 ood-<主題>-v<n>.puml")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；底圖檔頭寫了新增的 C# 時必填")
    parser.add_argument("--record", help="察覺紀錄 ood-<主題>-forces.md（只放較早的輪次）；給 --changed 時必填")
    parser.add_argument("--changed", help="OOA 被改動的 S#，以逗號分隔，例如 S3,S7")
    return parser.parse_args()


def load_mapping(value: str | None, cards: set[str]) -> tuple[dict | None, str | None, list[str]]:
    """回傳（對照表, 錯誤訊息, 警告）。"""
    if not cards:
        return ({"cards": {}, "tables": 0} if not value else parse_mapping(Path(value))), None, []
    if not value:
        return None, ("錯誤：底圖檔頭寫了新增的 " + "、".join(sorted(cards, key=lambda c: int(c[1:])))
                      + "，但沒有給 --mapping。請傳入 Ⓒ 後半的對照表 ood-<主題>-form.md，才分得出照 Form 畫的成員。"), []
    path = Path(value)
    if not path.is_file():
        return None, f"錯誤：找不到對照表 {path}。請傳入 Ⓒ 後半的 ood-<主題>-form.md。", []
    mapping = parse_mapping(path)
    warnings = []
    if mapping["tables"] == 0:
        warnings.append(f"對照表 {path.name} 沒有「| 卡上角色 | 領域元素 | …」的表頭：只依藍圖上的 C# 標記判斷，可能漏列目標")
    return mapping, None, warnings


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    base = Path(args.base)
    if not base.is_file():
        print(f"錯誤：找不到底圖 {base}。請傳入最新的總版本 ood-<主題>-v<n>.puml 的路徑。", file=sys.stderr)
        return 1
    model = parse_blueprint(base)
    version, _ = version_line(model)
    if version is None:
        print("錯誤：底圖檔頭沒有「' 總版本 v<n>：…」這一則註解，分不出上一版新增了哪些 C#。"
              "請確認傳入的是總版本藍圖（ood-<主題>-v<n>.puml）。", file=sys.stderr)
        return 1
    cards = new_cards(model)
    mapping, error, warnings = load_mapping(args.mapping, cards)
    if error:
        print(error, file=sys.stderr)
        return 1
    recheck = []
    if args.changed:
        changed = changed_of(args.changed)
        if not changed:
            print(f"錯誤：--changed 要寫 S#，例如 S3,S7；收到 {args.changed}。", file=sys.stderr)
            return 1
        if not args.record or not Path(args.record).is_file():
            print(f"錯誤：找不到察覺紀錄 {args.record}。給 --changed 時要以 --record 傳入 ood-<主題>-forces.md，"
                  "才列得出要重核的既有 Force。", file=sys.stderr)
            return 1
        recheck = recheck_targets(parse_record(Path(args.record)), changed)
    warnings += [f"底圖有認不得的行，目標可能漏列，請確認 PlantUML 寫法：{line}" for line in model["unparsed"]]
    for warning in warnings:
        print(warning, file=sys.stderr)
    row1, row4 = row1_targets(model, mapping, cards), row4_targets(model, mapping, cards)
    print(f"上一版新增 {len(cards)} 個 C#：第 1 列 {len(row1)} 個目標、第 4 列 {len(row4)} 個目標、"
          f"要重核 {len(recheck)} 項", file=sys.stderr)
    print(json.dumps({
        "base": str(base), "version": version,
        "new_cards": sorted(cards, key=lambda c: int(c[1:])),
        "row1": row1, "row4": row4, "recheck": recheck, "warnings": warnings,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
