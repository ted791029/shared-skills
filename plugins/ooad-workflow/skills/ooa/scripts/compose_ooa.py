# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""第一次萃取時，由 OOA 分析紀錄（ooa-<主題>.md）的逐句紀錄在同一個資料夾組出主圖 ood-<主題>.puml 的骨架：
每句「④ 本句增量圖」取最後一張圖（重跑時後面的圖取代前面的），依句號順序合併類別、列舉、成員與線；
同一個類別的同名成員取最後一句的寫法，同兩端、同種類的線合成一條，標籤合併各句的出處；
每個操作一則行為附註底稿：列出點表結果欄寫到該 `類別.操作` 的每一列與它的句號，給 ooa 依模型彙整判準改寫成語意。
類別附註與附註文字的改寫不在本腳本範圍。主圖已存在時不覆蓋（重跑直接修改主圖，主圖上可能已有 Ⓑ、Ⓒ 加的設計元素）。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 匯入同資料夾的 merge_ooa 時不在 skill 內留下 __pycache__
from merge_ooa import member_name, parse_blocks, parse_increments, row_sentence  # noqa: E402

TAGS_RE = re.compile(r"\[([^\]]*)\]\s*$")
DECL_ONLY_RE = re.compile(r"^`[^`]+`[\s。，、]*$")
RERUN_NOTE_RE = re.compile(r"^〔[^〕]*〕")
RECORD_RE = re.compile(r"^ooa-(.+)\.md$")


def split_label(label: str) -> tuple[str, list[str]]:
    m = TAGS_RE.search(label)
    if not m:
        return label.strip(), []
    tags = [t.strip() for t in re.split(r"[、,]", m.group(1)) if t.strip()]
    return label[:m.start()].strip(), tags


def compose(lines: list[str]) -> dict:
    classes: dict[str, dict[str, str]] = {}
    enums: set[str] = set()
    relations: dict[tuple, dict] = {}
    for sid, block in parse_increments(lines).items():
        for name, members in block["classes"].items():
            entry = classes.setdefault(name, {})
            for text in members:
                key = member_name(text) or text
                entry[key] = text
        enums |= block["enums"]
        for rel in block["relations"]:
            key = (rel["left"], rel["arrow"], rel["right"])
            text, tags = split_label(rel["label"])
            entry = relations.setdefault(key, {"left_mult": None, "right_mult": None, "text": "", "tags": []})
            entry["left_mult"] = rel["left_mult"] or entry["left_mult"]
            entry["right_mult"] = rel["right_mult"] or entry["right_mult"]
            entry["text"] = entry["text"] or text
            entry["tags"] += [t for t in tags if t not in entry["tags"]]
    notes: dict[str, list[str]] = {}
    for name, members in classes.items():
        if name in enums:
            continue
        for key, text in members.items():
            if "(" in text:
                notes[f"{name}.{key}"] = []
    for block in parse_blocks(lines):
        for _, cells in block["points"]:
            if len(cells) != 4 or not re.match(r"^(?:S\d+-)?P\d+$", cells[0]):
                continue
            sid, result = row_sentence(block, cells[0]), RERUN_NOTE_RE.sub("", cells[3]).strip()
            for op in notes:
                if re.search(rf"`{re.escape(op)}[`(:]", result):
                    draft = cells[1].strip() if DECL_ONLY_RE.match(result) else result
                    line = f"{draft}（{sid}）"
                    if line not in notes[op]:
                        notes[op].append(line)
    return {"classes": classes, "enums": enums, "relations": relations, "notes": notes}


def render(topic: str, model: dict) -> str:
    out = [f"@startuml ood-{topic}", "hide empty members", "skinparam classAttributeIconSize 0", ""]
    for name, members in model["classes"].items():
        if name in model["enums"]:
            continue
        out.append(f"class {name} {{")
        attrs = [t for t in members.values() if "(" not in t]
        ops = [t for t in members.values() if "(" in t]
        out += [f"  {t.lstrip('+-#~ ')}" for t in attrs] + [f"  {t}" for t in ops]
        out.append("}")
    for name in model["enums"]:
        out.append(f"enum {name} {{")
        out += [f"  {t}" for t in model["classes"].get(name, [])]
        out.append("}")
    out.append("")
    for (left, arrow, right), rel in model["relations"].items():
        lm = f' "{rel["left_mult"]}"' if rel["left_mult"] else ""
        rm = f'"{rel["right_mult"]}" ' if rel["right_mult"] else ""
        tags = f"[{'、'.join(rel['tags'])}]" if rel["tags"] else ""
        label = " ".join(p for p in (rel["text"], tags) if p)
        out.append(f"{left}{lm} {arrow} {rm}{right}" + (f" : {label}" if label else ""))
    out.append("")
    out.append("' 以下行為附註是 compose_ooa.py 產生的底稿：依模型彙整判準改寫成語意，每行附句號")
    for op, rows in model["notes"].items():
        cls, name = op.split(".", 1)
        out.append(f"note left of {cls}::{name}")
        out += [f"  {r}" for r in rows] or ["  （點表沒有寫到這個操作的列，依模型彙整判準補寫）"]
        out.append("end note")
    out.append("@enduml")
    return "\n".join(out) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="由 OOA 分析紀錄的逐句增量圖組出主圖 ood-<主題>.puml 的類別、成員、線與行為附註底稿（只用在第一次萃取）。")
    parser.add_argument("record", help="OOA 分析紀錄 ooa-<主題>.md，例如 docs/ooa-rpg.md；主圖寫在同一個資料夾的 ood-rpg.puml")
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
    if puml.exists():
        print(f"錯誤：主圖 {puml} 已存在。組圖只用在第一次萃取；重跑時直接修改 {puml.name}（保留 Ⓑ、Ⓒ 加的設計元素），"
              "第一次萃取要重新組圖時請先刪除它。", file=sys.stderr)
        return 1
    model = compose(record.read_text(encoding="utf-8").splitlines())
    if not model["classes"]:
        print(f"錯誤：{record.name} 的逐句紀錄沒有任何「④ 本句增量圖」的 mermaid 圖，無法組出主圖。確認各句都有本句增量圖。", file=sys.stderr)
        return 1
    puml.write_text(render(topic, model), encoding="utf-8")
    print(json.dumps({"ok": True, "puml": str(puml), "classes": len(model["classes"]) - len(model["enums"]),
                      "enums": sorted(model["enums"]), "relations": len(model["relations"]),
                      "notes_drafted": sum(1 for rows in model["notes"].values() if rows),
                      "operations_without_rows": [op for op, rows in model["notes"].items() if not rows]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
