# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""第一次萃取時，由 OOA 分析紀錄（ooa-<主題>.md）的逐句紀錄在同一個資料夾組出主圖 ood-<主題>.puml 的骨架：
每句「④ 本句增量圖」的所有圖（draw_ooa.py 由點表與線表畫出；第一次萃取與各次重跑），依句號順序合併類別、列舉、成員與線；
重跑的捨棄列（✗，結果欄帶〔重跑 n：〕且寫「捨棄 `類別.成員`」或「捨棄 … S#-L#」）在主圖移除那些成員與出處，出處都被捨棄的線整條移除；
同一個類別的同名成員取最後一句的寫法，操作的回傳型別寫成「: 型別」；
同兩端、同種類的線：標籤的出處有重疊（補充列）時合成一條，否則依角色名分開，角色名相同（含都沒有）時合成一條；
列舉的值取自增量圖、「宣告為列舉，值 …」與「知識表：`列舉` +N 值 …」；型別為列舉的屬性畫出指向列舉的單向關聯（模型彙整判準 Rule 5）；
類別附註底稿：點表中結果以「`類別`」開頭、不限制操作的侷限與職責（路徑以「→ 侷限」或新格式的「1.5 侷限」結束，職責同），以及只有一個實例的類別；
行為附註底稿：只收宣告該操作的列與「`類別.操作` 的限制：」開頭的列，給 ooa 依模型彙整判準改寫成語意；宣告列的結果沒有「：說明」時以該點的原文當底稿
（舊格式取點表的原文欄，新格式取 ① 中帶同一編號的標記；點表、線表依表頭辨認新舊格式，由 merge_ooa.parse_blocks 解析）。
同兩端已有複合、聚合或關聯（含單向的 *-->、o-->）時，不再畫兩者之間的依賴（依賴已被升級成較強的關係）。
主圖已存在時不覆蓋（重跑直接修改主圖，主圖上可能已有 Ⓑ、Ⓒ 加的設計元素）；第一次萃取還沒存任何快照
（需求檔旁的 ood-<主題>-history/主圖/ 沒有 .puml）時，可加 --recompose 把既有主圖備份成 ood-<主題>.puml.bak 後重組。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 匯入同資料夾的 merge_ooa 時不在 skill 內留下 __pycache__
from merge_ooa import member_name, parse_blocks, parse_increments, row_sentence  # noqa: E402

TAGS_RE = re.compile(r"\[([^\]]*)\]\s*$")
RERUN_NOTE_RE = re.compile(r"^〔[^〕]*〕")
RECORD_RE = re.compile(r"^ooa-(.+)\.md$")
POINT_ID_RE = re.compile(r"^(?:S\d+-)?P\d+$")
OPERATION_RE = re.compile(r"^([+\-#~]?)\s*(\w+\s*\(.*\))\s*(?::\s*)?(\S.*)?$")
ENUM_LIST_RE = re.compile(r"`([A-Z]\w*)`\s*宣告為列舉[，,]\s*值\s*([A-Z][A-Z0-9_]*(?:\s*[、,，]\s*[A-Z][A-Z0-9_]*)*)")
ENUM_ADD_RE = re.compile(r"`([A-Z]\w*)`\s*\+\s*\d+\s*值\s*([A-Z][A-Z0-9_]*(?:\s*[、,，]\s*[A-Z][A-Z0-9_]*)*)")
CLASS_LEAD_RE = re.compile(r"^`([A-Za-z_]\w*)`(?!\.)\s*(.+)$")
SINGLE_RE = re.compile(r"只有一個實例")
# 以侷限或職責結束的路徑：舊格式「1.5 對「X」的描述 → 侷限」，新格式「1.5 侷限」（可帶括號說明）
LIMIT_OR_DUTY_PATH_RE = re.compile(r"(?:→|1\.5)\s*(侷限|職責)(?:（[^）]*）)?\s*$")
DEPENDENCY_ARROWS = {"..>", ".."}


def split_label(label: str) -> tuple[str, list[str]]:
    m = TAGS_RE.search(label)
    if not m:
        return label.strip(), []
    tags = [t.strip() for t in re.split(r"[、,]", m.group(1)) if t.strip()]
    return label[:m.start()].strip(), tags


def puml_member(text: str) -> str:
    """增量圖的成員寫法轉成主圖：屬性去掉可見度，操作加上「+」並把 Mermaid 的「) 型別」改成「): 型別」。"""
    text = text.strip()
    if "(" not in text:
        return text.lstrip("+-#~ ")
    m = OPERATION_RE.match(text)
    if not m:
        return text
    signature = f"+{m.group(2)}"
    return f"{signature}: {m.group(3).strip()}" if m.group(3) else signature


def merge_relation(entries: list[dict], rel: dict, text: str, tags: list[str]) -> None:
    target = next((e for e in entries if set(e["tags"]) & set(tags)), None)
    if target is None:
        if rel["arrow"] in DEPENDENCY_ARROWS:
            target = entries[0] if entries else None
        else:
            target = next((e for e in entries if e["text"] == text), None)
    if target is None:
        target = {"left_mult": None, "right_mult": None, "text": text, "tags": []}
        entries.append(target)
    target["left_mult"] = rel["left_mult"] or target["left_mult"]
    target["right_mult"] = rel["right_mult"] or target["right_mult"]
    if rel["arrow"] in DEPENDENCY_ARROWS and text:
        have = [p for p in target["text"].split("、") if p]
        target["text"] = "、".join(have + [p for p in text.split("、") if p and p not in have])
    elif not target["text"]:
        target["text"] = text
    target["tags"] += [t for t in tags if t not in target["tags"]]


def point_rows(lines: list[str]):
    """依句號順序產生 (句號, 點的出處標籤, 原文, 判斷路徑, 去掉重跑標記的結果)；新格式的原文取自 ① 中帶同一編號的標記。"""
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or not POINT_ID_RE.match(cells[0]):
                continue
            sid = row_sentence(block, cells[0])
            tag = cells[0] if cells[0].startswith("S") else f"{sid}-{cells[0]}"
            yield sid, tag, cells[1].strip(), cells[2], RERUN_NOTE_RE.sub("", cells[3]).strip()


def enum_values(lines: list[str], increments: dict, enums: set[str]) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {name: [] for name in enums}

    def add(name: str, items: list[str]) -> None:
        if name in values:
            values[name] += [v for v in items if v not in values[name]]

    for block in increments.values():
        for name in block["enums"]:
            add(name, [t.strip() for t in block["classes"].get(name, [])])
    for line in lines:
        for pattern in (ENUM_LIST_RE, ENUM_ADD_RE):
            for name, listed in pattern.findall(line):
                add(name, [v.strip() for v in re.split(r"[、,，]", listed) if v.strip()])
    return values


def compose(lines: list[str]) -> dict:
    classes: dict[str, dict[str, str]] = {}
    enums: set[str] = set()
    relations: dict[tuple, list[dict]] = {}
    increments = parse_increments(lines)
    for block in increments.values():
        for name, members in block["classes"].items():
            entry = classes.setdefault(name, {})
            if name in block["enums"]:
                continue
            for text in members:
                key = member_name(text) or text
                entry[key] = puml_member(text)
        enums |= block["enums"]
        for rel in block["relations"]:
            text, tags = split_label(rel["label"])
            merge_relation(relations.setdefault((rel["left"], rel["arrow"], rel["right"]), []), rel, text, tags)
    rows = list(point_rows(lines))
    # 先宣告為列舉、較晚的句子又開成「類別 `X`」或在增量圖給它成員：已升級成類別，不再畫成列舉（ooa-sentence 類別判準 Rule 5）
    enum_since: dict[str, int] = {}
    for sid, block in increments.items():
        for name in block["enums"]:
            enum_since.setdefault(name, int(sid[1:]))
    upgraded = {cls for sid, _, _, _, result in rows for cls in re.findall(r"類別\s*`([A-Za-z_]\w*)`", result)
                if cls in enum_since and int(sid[1:]) > enum_since[cls]}
    upgraded |= {name for sid, block in increments.items() for name, members in block["classes"].items()
                 if name in enum_since and int(sid[1:]) > enum_since[name] and name not in block["enums"] and members}
    enums -= upgraded
    single = {cls for _, _, _, _, result in rows for cls in re.findall(r"`([A-Za-z_]\w*)`", result) if SINGLE_RE.search(result)}
    enum_links = []
    for name, members in classes.items():
        if name in enums:
            continue
        for key, text in members.items():
            if "(" in text or ":" not in text:
                continue
            raw = text.split(":", 1)[1].split("=")[0].strip()
            enum = raw.replace("[*]", "").strip()
            if enum not in enums:
                continue
            source = next((tag for _, tag, _, _, result in rows if re.search(rf"`{name}\.{key}\s*:", result)), "S?-P?")
            enum_links.append((name, "0..1" if name in single else "*", "*" if "[*]" in raw else "1", enum, key, source))
    class_notes: dict[str, list[tuple[str, str]]] = {}
    for sid, _, _, path, result in rows:
        m = CLASS_LEAD_RE.match(result)
        if m and m.group(1) in classes and LIMIT_OR_DUTY_PATH_RE.search(path):
            class_notes.setdefault(m.group(1), []).append((sid, f"{m.group(1)} {m.group(2)}".replace("`", "")))
    for cls in sorted(single & set(classes)):
        sid = next((s for s, _, _, _, result in rows if f"`{cls}`" in result and SINGLE_RE.search(result)), "")
        class_notes.setdefault(cls, []).insert(0, (sid, "只有一個實例"))
    notes: dict[str, list[str]] = {}
    for name, members in classes.items():
        if name in enums:
            continue
        for key, text in members.items():
            if "(" in text:
                notes[f"{name}.{key}"] = []
    for sid, _, source, _, result in rows:
        for op in notes:
            cls, name = op.split(".", 1)
            decl = re.match(rf"^`{cls}\.{name}\s*\([^`]*`(.*)$", result)
            limit = re.match(rf"^`{cls}\.{name}(?:\([^`]*\))?`\s*的限制：(.+)$", result)
            if limit:
                draft = limit.group(1)
            elif decl:
                rest = decl.group(1).strip()
                draft = rest[1:] if rest.startswith("：") else source
            else:
                continue
            line = f"{draft.replace('`', '').strip()}（{sid}）"
            if line not in notes[op]:
                notes[op].append(line)
    discarded = apply_discards(lines, classes, relations)
    dropped = drop_upgraded_dependencies(relations)
    return {"classes": classes, "enums": enums, "enums_upgraded": sorted(upgraded), "enum_values": enum_values(lines, increments, enums),
            "relations": relations, "dropped_dependencies": dropped, "discarded": discarded, "enum_links": enum_links, "class_notes": class_notes, "notes": notes}


def apply_discards(lines: list[str], classes: dict[str, dict[str, str]], relations: dict[tuple, list[dict]]) -> list[str]:
    """重跑的捨棄列：結果欄「〔重跑 n：…〕捨棄 …」從「捨棄」到第一個「；」為止（括號內的說明不算），
    寫到的 `類別.成員` 從主圖移除，寫到的 S#-L# 從線的出處移除，出處都被移除的線整條刪掉。"""
    removed = []
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or cells[0] != "✗" or not RERUN_NOTE_RE.match(cells[3].strip()):
                continue
            m = re.search(r"捨棄([^；]*)", RERUN_NOTE_RE.sub("", cells[3].strip()))
            if not m:
                continue
            segment = re.sub(r"（[^）]*）", "", m.group(1))
            for cls, member in re.findall(r"`([A-Za-z_]\w*)\.([A-Za-z_]\w*)`", segment):
                if classes.get(cls, {}).pop(member, None) is not None:
                    removed.append(f"{cls}.{member}（{block['sid']}）")
            for tag in re.findall(r"S\d+-L\d+", segment):
                for key, entries in list(relations.items()):
                    for rel in list(entries):
                        if tag in rel["tags"]:
                            rel["tags"].remove(tag)
                            if not rel["tags"]:
                                entries.remove(rel)
                                removed.append(f"{key[0]} {key[1]} {key[2]} [{tag}]（{block['sid']}）")
                    if not entries:
                        relations.pop(key)
    return removed


def drop_upgraded_dependencies(relations: dict[tuple, list[dict]]) -> list[str]:
    """同兩端（不論方向）已有依賴以外的線時，刪掉兩者之間的依賴，回傳刪掉的線。"""
    structural = {frozenset((left, right)) for (left, arrow, right), entries in relations.items() if arrow not in DEPENDENCY_ARROWS and entries}
    dropped = []
    for (left, arrow, right) in list(relations):
        if arrow in DEPENDENCY_ARROWS and frozenset((left, right)) in structural:
            for rel in relations.pop((left, arrow, right)):
                dropped.append(f"{left} {arrow} {right}" + (f" : {rel['text']}" if rel["text"] else "") + (f" [{'、'.join(rel['tags'])}]" if rel["tags"] else ""))
    return dropped


def render(topic: str, model: dict) -> str:
    out = [f"@startuml ood-{topic}", "hide empty members", "skinparam classAttributeIconSize 0", ""]
    for name, members in model["classes"].items():
        if name in model["enums"]:
            continue
        out.append(f"class {name} {{")
        out += [f"  {t}" for t in members.values() if "(" not in t] + [f"  {t}" for t in members.values() if "(" in t]
        out.append("}")
    for name in sorted(model["enums"]):
        out.append(f"enum {name} {{")
        out += [f"  {v}" for v in model["enum_values"].get(name, [])]
        out.append("}")
    out.append("")
    for (left, arrow, right), entries in model["relations"].items():
        for rel in entries:
            lm = f' "{rel["left_mult"]}"' if rel["left_mult"] else ""
            rm = f'"{rel["right_mult"]}" ' if rel["right_mult"] else ""
            tags = f"[{'、'.join(rel['tags'])}]" if rel["tags"] else ""
            label = " ".join(p for p in (rel["text"], tags) if p)
            out.append(f"{left}{lm} {arrow} {rm}{right}" + (f" : {label}" if label else ""))
    for owner, m, n, enum, attr, source in model["enum_links"]:
        out.append(f'{owner} "{m}" --> "{n}" {enum} : {attr} [{source}]')
    out.append("")
    out.append("' 以下行為附註是 compose_ooa.py 產生的底稿：依模型彙整判準改寫成語意，每行附句號")
    for op, rows in model["notes"].items():
        cls, name = op.split(".", 1)
        out.append(f"note left of {cls}::{name}")
        out += [f"  {r}" for r in rows] or ["  （點表沒有寫到這個操作的列，依模型彙整判準補寫）"]
        out.append("end note")
    if model["class_notes"]:
        out.append("")
        out.append("' 以下類別附註是 compose_ooa.py 產生的底稿：依模型彙整判準 Rule 3、Rule 6 改寫")
        for cls, items in model["class_notes"].items():
            texts = "；".join(t for _, t in items)
            sources = "、".join(dict.fromkeys(s for s, _ in items if s))
            out.append(f"note top of {cls} : {texts}（{sources}）")
    out.append("@enduml")
    return "\n".join(out) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="由 OOA 分析紀錄的逐句增量圖與點表組出主圖 ood-<主題>.puml 的類別、成員、線、指向列舉的線、類別附註與行為附註底稿（只用在第一次萃取）。")
    parser.add_argument("record", help="OOA 分析紀錄 ooa-<主題>.md，例如 docs/ooa-rpg.md；主圖寫在同一個資料夾的 ood-rpg.puml")
    parser.add_argument("--recompose", action="store_true",
                        help="主圖已存在、但還沒存任何快照時，先把它備份成 ood-<主題>.puml.bak 再重組（第一次萃取修正紀錄後要重組時用）；"
                             "已存過快照時照舊拒絕")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    record = Path(args.record)
    if not record.exists():
        print(f"錯誤：找不到 {record}。先依 merge_ooa.py 合併片段檔，再組主圖。", file=sys.stderr)
        return 1
    m = RECORD_RE.match(record.name)
    if not m:
        print(f"錯誤：{record.name} 不是 ooa-<主題>.md。傳入 OOA 分析紀錄，例如 docs/ooa-rpg.md，主圖才能命名為 ood-<主題>.puml。", file=sys.stderr)
        return 1
    topic = m.group(1)
    puml = record.with_name(f"ood-{topic}.puml")
    backup = None
    if puml.exists():
        history = record.parent / f"ood-{topic}-history" / "主圖"
        snapshots = sorted(history.glob("*.puml")) if history.is_dir() else []
        if snapshots or not args.recompose:
            reason = (f"已存過快照（{snapshots[-1].name}），主圖可能已有 Ⓑ、Ⓒ 加的設計元素；直接修改 {puml.name}"
                      if snapshots else f"第一次萃取要依改過的紀錄重組時加 --recompose（會先備份成 {puml.name}.bak）")
            print(f"錯誤：主圖 {puml} 已存在。組圖只用在第一次萃取；{reason}。", file=sys.stderr)
            return 1
        backup = puml.with_name(puml.name + ".bak")
        backup.write_bytes(puml.read_bytes())
    model = compose(record.read_text(encoding="utf-8").splitlines())
    if not model["classes"]:
        print(f"錯誤：{record.name} 的逐句紀錄沒有任何「④ 本句增量圖」的 mermaid 圖，無法組出主圖。先以 draw_ooa.py 由點表與線表畫出增量圖。", file=sys.stderr)
        return 1
    puml.write_text(render(topic, model), encoding="utf-8")
    print(json.dumps({"ok": True, "puml": str(puml), "backup": str(backup) if backup else None,
                      "dropped_dependencies": model["dropped_dependencies"], "classes": len(model["classes"]) - len(model["enums"]),
                      "enums": {name: len(model["enum_values"].get(name, [])) for name in sorted(model["enums"])},
                      "enums_without_values": sorted(n for n in model["enums"] if not model["enum_values"].get(n)),
                      "enums_upgraded": model["enums_upgraded"],
                      "relations": sum(len(e) for e in model["relations"].values()),
                      "enum_links": len(model["enum_links"]),
                      "enum_links_without_source": [f"{o}.{a}" for o, _, _, _, a, s in model["enum_links"] if s == "S?-P?"],
                      "class_notes_drafted": len(model["class_notes"]),
                      "notes_drafted": sum(1 for rows in model["notes"].values() if rows),
                      "operations_without_rows": [op for op, rows in model["notes"].items() if not rows],
                      "discarded": model["discarded"],
                      "next_command": f'uv run "{(Path(__file__).resolve().parent / "check_ooa.py").as_posix()}" "{record.as_posix()}"'
                                      "（依模型彙整判準補完附註之後）"},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
