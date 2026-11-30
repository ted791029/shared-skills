# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 Ⓓ 的架構設定檔、模型檔、檢視檔與架構紀錄的一輪：藍圖的每個類別分進一個模組（紀錄的變因表、模組的結果和設定檔一致）、
Level 0 不依賴插件（依賴了就要在本步的發現依依賴判準 Rule 5 寫發現類型）、插件之間沒有循環且被依賴的具體類別不是可增可刪、每條關聯只在模型檔的一段、
每張檢視引進的關聯兩端都有引進且本模組的附註在模組框裡、模型檔和藍圖逐字相同（多出的只有 [Ⓓ] 灰色虛線）且和產生器的輸出相同、
每張檢視能編譯且寬度在 4096 像素以內（轉檔只到暫存目錄），以及紀錄的輪次連續、每輪結構完整、本步的發現每列都是本 skill 發現類型的代碼且和技術事實相符。
依賴方向、照 Form 畫的判斷與 Level 0 依賴插件的發現類型依 list_dependencies.py；檢視與模型檔的期望內容依 gen_architecture.py。
找不到 PlantUML 時編譯檢查標未驗證、不算通過；只有給 --allow-unverified 時才不阻擋（輸出仍標未驗證）。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_architecture as gen  # noqa: E402
import list_dependencies as ld  # noqa: E402

SECTION = re.compile(r"^## 第 (\d+) 輪\s*$")
H3 = re.compile(r"^### (.+?)\s*$")
BULLET = re.compile(r"^- (看的是|重做的原因|產生)：(.*)$")
VERSION = re.compile(r"-v(\d+)\.puml")
TABLE_HEADERS = {
    "變因表": ["類別", "因什麼而變（出處）", "① 設計需求哪一項會增刪它或它的同類", "② 核心裡誰認得它", "變化方式", "模組"],
    "移除判斷點": ["刪除（需求會刪的類別）", "其他要改的程式碼", "結果"],
    "插件之間的依賴": ["插件之間的依賴", "被依賴的類別穩定嗎？", "方向", "結果"],
    "方針模擬": ["設計需求", "主體", "模組", "新增或刪除的類別", "要改的既有類別"],
    "仍存在的耦合": ["耦合", "為什麼還在"],
    "模組的結果": ["模組", "類別"],
    "本步的發現": ["發現", "發現類型"],
}
REQUIRED_H3 = ["變因表", "移除判斷點", "插件之間的依賴", "單向依賴", "方針模擬", "仍存在的耦合", "模組的結果", "本步的發現"]
VARIANCE = ("可增可刪", "只增", "不變")
RESULTS = ("通過", "沒通過")
USER_AGREED = "經使用者同意"  # 紀錄判準 Rule 4：出處欄最後寫「超出原始規格，經使用者同意」
# 本 skill 的發現類型代碼取自 rules/baselines/發現類型.md 的第一欄（依據與發現判準 Rule 1）；代碼 → 下一步只在 ooad 的出口表
FINDING_TYPES = Path(__file__).resolve().parent.parent / "rules" / "baselines" / "發現類型.md"


def load_codes(path: Path) -> tuple[str, ...]:
    """讀基準檔條目表的第一欄（略過表頭與分隔線）。"""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("|")]
    return tuple(line.strip().strip("|").split("|")[0].strip() for line in lines[2:])


# 設計需求的主體沒有被滿足（依據與發現判準 Rule 3）
SUBJECT_FAIL = "Ⓓ-6"
PASSED = "Ⓓ-1"
# 插件之間的依賴沒通過：不是同一個變化 → Ⓓ-4；兩條路都走不通 → 分流-7（依賴判準 Rule 3）
PLUGIN_FAIL = ("Ⓓ-4", "分流-7")
MAX_WIDTH = 4096
INCLUDE = re.compile(r"^!includesub\s+(.+?)!([CDNR])_(\w+)\s*$")


def cells(line: str) -> list[str]:
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def ticks(text: str) -> list[str]:
    return [t.strip() for t in ld.BACKTICK.findall(text)]


# ===== 紀錄 =====

def parse_record(path: Path) -> list[dict]:
    rounds, current, h3 = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := SECTION.match(line):
            current = {"number": int(match.group(1)), "bullets": [], "values": {}, "h3": [], "tables": {}, "lines": {}}
            rounds.append(current)
            h3 = None
            continue
        if current is None:
            continue
        if h3 is None and (match := BULLET.match(line)):
            current["bullets"].append(match.group(1))
            current["values"][match.group(1)] = match.group(2)
        elif match := H3.match(line):
            h3 = match.group(1)
            current["h3"].append(h3)
            current["tables"][h3] = []
            current["lines"][h3] = []
        elif h3 and line.startswith("|"):
            if set(line.strip()) <= set("|-: "):
                continue
            current["tables"][h3].append(cells(line))
        elif h3 and line.strip():
            current["lines"][h3].append(line.strip())
    for r in rounds:
        match = VERSION.search(r["values"].get("看的是", ""))
        r["version"] = int(match.group(1)) if match else None
    return rounds


def rows(round_: dict, name: str) -> list[list[str]]:
    table = round_["tables"].get(name, [])
    return table[1:] if table else []


def mentions_all(text: str, names: list[str]) -> bool:
    return all(ld.word_in(name, text) for name in names)


def finding_rows(round_: dict) -> list[list[str]]:
    return [row for row in rows(round_, "本步的發現") if len(row) >= 2]


def finding_covers(round_: dict, names: list[str], codes: tuple[str, ...]) -> bool:
    """本步的發現有一列在發現欄寫出這些名稱、發現類型是其中一個代碼。"""
    return any(mentions_all(row[0], names) and row[1] in codes for row in finding_rows(round_))


def variance_table(round_: dict) -> tuple[dict[str, list[tuple[str, str, str, str]]], list[str]]:
    """回傳 {類別: [(變化方式, 模組, ① 設計需求, 因什麼而變（出處）)]} 與問題。"""
    found, problems = {}, []
    for row in rows(round_, "變因表"):
        if len(row) < 6:
            problems.append(f"變因表的列少了欄位：| {' | '.join(row)} |")
            continue
        for name in ticks(row[0]):
            found.setdefault(name, []).append((row[4], row[5], row[2], row[1]))
    return found, problems


# ===== 模型檔與檢視檔 =====

def parse_segments(text: str) -> tuple[dict[str, list[str]], list[str]]:
    """回傳 {段名: 行} 與段外的非註解行。"""
    segments, outside, current = {}, [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("!startsub "):
            current = stripped.split(None, 1)[1]
            segments[current] = []
        elif stripped == "!endsub":
            current = None
        elif current is not None:
            segments[current].append(line)
        elif stripped and not stripped.startswith("'"):
            outside.append(line)
    return segments, outside


def relation_lines(lines: list[str]) -> list[str]:
    """關聯段裡的線（略過 note on link 的內容）。"""
    found, in_note = [], False
    for line in lines:
        stripped = line.strip()
        if in_note:
            in_note = stripped != "end note"
            continue
        if stripped.startswith("note"):
            in_note = not re.search(r":\s*\S", stripped)
            continue
        if stripped:
            found.append(stripped)
    return found


def parse_views(text: str) -> list[dict]:
    blocks, current = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("@startuml"):
            current = {"name": line[len("@startuml"):].strip(), "lines": []}
            blocks.append(current)
        elif line == "@enduml":
            current = None
        elif current is not None:
            current["lines"].append(line)
    return blocks


def view_includes(block: dict) -> list[dict]:
    found, package = [], None
    for line in block["lines"]:
        if match := re.match(r'^package\s+".*"\s+as\s+(\w+)\b.*\{\s*$', line):
            package = match.group(1)
            continue
        if line == "}":
            package = None
            continue
        if match := INCLUDE.match(line):
            found.append({"file": match.group(1), "kind": match.group(2), "name": match.group(3), "package": package})
    return found


def blueprint_content(path: Path) -> list[str]:
    """藍圖裡會搬進模型檔的行：去掉註解、空行、@startuml 與指令、隱藏線。"""
    keep = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith(("'", "@", "!", "skinparam", "hide", "title")) or "-[hidden]" in stripped:
            continue
        keep.append(line)
    return keep


# ===== 各項檢查 =====

def check_modules(analysis, config, round_, use_record):
    problems = []
    for name in analysis["unassigned"]:
        problems.append(f"藍圖的類別 {name} 沒有分進任何模組：加進設定檔某個模組的 classes")
    for name in analysis["not_in_blueprint"]:
        problems.append(f"設定檔的模組表有藍圖沒有的類別 {name}：拿掉，或確認 blueprint 是最新的總版本")
    for name in sorted(set(analysis["duplicated"])):
        problems.append(f"類別 {name} 被分到兩個模組：每個類別只能在一個模組")
    if not use_record:
        return problems
    names, mod_of = config["names"], config["mod_of"]
    table, table_problems = variance_table(round_)
    problems += table_problems
    for item in analysis["classes"]:
        name = item["name"]
        entries = table.get(name, [])
        if len(entries) != 1:
            problems.append(f"變因表要有 {name} 的一列，現在有 {len(entries)} 列（紀錄判準 Rule 3）")
            continue
        expected = names.get(mod_of.get(name, ""), "")
        if entries[0][1] != expected:
            problems.append(f"變因表裡 {name} 的模組寫「{entries[0][1]}」，設定檔是「{expected}」（紀錄判準 Rule 3）")
    for name in sorted(set(table) - {c["name"] for c in analysis["classes"]}):
        problems.append(f"變因表列了藍圖沒有的類別 {name}")
    result_rows = [row for row in rows(round_, "模組的結果") if row and not row[0].startswith("Client")]
    listed = {row[0]: set(ticks(row[1])) if len(row) > 1 else set() for row in result_rows}
    for module in config["modules"]:
        name = names[module["id"]]
        if name not in listed:
            problems.append(f"模組的結果沒有「{name}」這一列（紀錄判準 Rule 3）")
        elif listed[name] != set(module["classes"]):
            diff = sorted(listed[name] ^ set(module["classes"]))
            problems.append(f"模組的結果裡「{name}」的類別和設定檔不一致：{'、'.join(diff)}（紀錄判準 Rule 3）")
    for name in sorted(set(listed) - set(names.values())):
        problems.append(f"模組的結果有設定檔沒有的模組「{name}」")
    return problems


def check_level0(analysis, round_, use_record, mapping_given, model):
    problems = []
    deps = analysis["level0_to_plugin"]
    if not mapping_given and ld.has_cards(model) and any(dep["finding_type"] == ld.LEVEL0_USE for dep in deps):
        problems.append("Level 0 依賴插件、只是用到具體類別，藍圖又有 C# 標記：以 --mapping 傳入 Ⓒ 後半的對照表，才判得出用到的一方是不是照 Form 畫的")
    for dep in deps:
        names = [dep["client"], dep["supplier"]]
        if use_record and finding_covers(round_, names, (dep["finding_type"],)):
            continue
        problems.append(f"Level 0 的 {dep['client']} 依賴插件 {dep['supplier_module']} 的 {dep['supplier']}（{dep['line']}）："
                        f"{dep['reason']}，本步的發現沒有寫出這兩個類別、發現類型 {dep['finding_type']} 的一列（依賴判準 Rule 5）")
    return problems


def check_plugins(analysis, config, round_, use_record):
    problems = []
    names = config["names"]
    for cycle in analysis["module_cycles"]:
        labels = [names[m] for m in cycle]
        if all(m in config["level0s"] for m in cycle):
            codes, rule = (SUBJECT_FAIL, "分流-7"), "依據與發現判準 Rule 3"  # Level 0 之間：主體之間的依賴指向不被使用的一方
        else:
            codes, rule = PLUGIN_FAIL, "依賴判準 Rule 3"
        if use_record and finding_covers(round_, labels, codes):
            continue
        problems.append(f"模組之間有循環：{' ↔ '.join(labels)}，本步的發現沒有寫出這些模組名稱、發現類型 {' 或 '.join(codes)} 的一列（{rule}）")
    if not use_record:
        return problems
    table, _ = variance_table(round_)
    variance = {name: entries[0][0] for name, entries in table.items() if entries}
    for name, entries in sorted(table.items()):
        module = config["mod_of"].get(name)
        if not entries or module is None or module in config["level0s"]:
            continue
        reason, source = entries[0][2], entries[0][3]
        if USER_AGREED in source:
            continue  # 紀錄判準 Rule 4：使用者同意後分出的模組，① 可以沒有 S#／Q#
        if reason.startswith("無") or not re.search(r"[SQ]\d+", reason):
            problems.append(f"{name} 分在 Level 0 以外的 {names[module]}，變因表的 ① 卻沒有寫出設計需求的 S# 或使用者回答的 Q#，"
                            f"出處欄也沒有「{USER_AGREED}」（分模組判準 Rule 2、紀錄判準 Rule 4）")
    for dep in analysis["plugin_to_plugin"]:
        if dep["supplier_concrete"] and variance.get(dep["supplier"]) == "可增可刪":
            if not finding_covers(round_, [dep["client"], dep["supplier"]], PLUGIN_FAIL):
                problems.append(f"插件之間的依賴 {dep['client']} → {dep['supplier']}：被依賴的是可增可刪的具體類別，"
                                "本步的發現沒有寫出這兩個類別、發現類型 Ⓓ-4 或 分流-7 的一列（依賴判準 Rule 2、Rule 3）")
        covered = [row for row in rows(round_, "插件之間的依賴") if row and mentions_all(row[0], [dep["client"], dep["supplier"]])]
        if not covered:
            problems.append(f"插件之間的依賴表沒有第一欄寫出 {dep['client']} 與 {dep['supplier']} 的一列（依賴判準 Rule 2）")
    for row in rows(round_, "插件之間的依賴"):
        if row and row[-1] not in RESULTS:
            problems.append(f"插件之間的依賴的結果要寫「通過」或「沒通過」，現在是「{row[-1]}」")
    by_module = {}
    for name, value in variance.items():
        if value not in VARIANCE:
            problems.append(f"變因表裡 {name} 的變化方式要寫 {'、'.join(VARIANCE)} 之一，現在是「{value}」（分模組判準 Rule 4）")
        if name in config["mod_of"]:
            by_module.setdefault(config["mod_of"][name], set()).add(value)
    for module, values in by_module.items():
        if module in config["level0s"] and values != {"不變"}:
            problems.append(f"Level 0 的類別變化方式都要是「不變」，現在有 {'、'.join(sorted(values))}（分模組判準 Rule 2、Rule 4）")
        elif len(values) > 1:
            problems.append(f"{names[module]} 裡的類別變化方式不同（{'、'.join(sorted(values))}）（分模組判準 Rule 5）")
    removable = sorted(name for name, value in variance.items() if value == "可增可刪")
    removal = [row for row in rows(round_, "移除判斷點") if row]
    for name in removable:
        if not any(ld.word_in(name, row[0]) for row in removal):
            problems.append(f"移除判斷點沒有列出可增可刪的 {name}（依賴判準 Rule 1）")
    for row in removal:
        if row[-1] not in RESULTS:
            problems.append(f"移除判斷點的結果要寫「通過」或「沒通過」，現在是「{row[-1]}」")
    return problems


def check_segments(model, config, segments, outside, blueprint_unparsed):
    problems = [f"藍圖有認不得的行：{line}（請改成類別、成員、線或附註的寫法）" for line in blueprint_unparsed]
    mod_of, order = config["mod_of"], config["order"]
    expected_relations = Counter(r["text"] for r in model["relations"] if not r["hidden"])
    extras = Counter(line.strip() for line in config["raw"].get("extra_relations", []))
    found = Counter()
    for name, lines in segments.items():
        if not name.startswith("R_"):
            continue
        for text in relation_lines(lines):
            relation = ld.parse_relation_line(text)
            if relation is None:
                problems.append(f"關聯段 {name} 有認不得的行：{text}")
                continue
            found[text] += 1
            a, b = mod_of.get(relation["src"]), mod_of.get(relation["dst"])
            if a and b and f"R_{ld.pair_key(a, b, order)}" != name:
                problems.append(f"{text} 的兩端在 {a}、{b}，卻放在 {name}")
    for text, count in (expected_relations + extras).items():
        if found[text] != count:
            problems.append(f"關聯 {text} 在模型檔的關聯段出現 {found[text]} 次，要剛好 {count} 次")
    for text in sorted(set(found) - set(expected_relations) - set(extras)):
        problems.append(f"模型檔的關聯 {text} 不在藍圖上，也不在設定檔的 extra_relations")
    for line in outside:
        problems.append(f"模型檔有段外的行：{line}（每一行都要在 !startsub … !endsub 裡）")
    return problems


def check_views(views_text, config, analysis, segments, prefix):
    problems = []
    blocks = {b["name"]: b for b in parse_views(views_text)}
    owner = analysis["pair_owner"]
    if f"{prefix}-overview" not in blocks:
        problems.append(f"檢視檔沒有總覽 @startuml {prefix}-overview")
    else:
        overview = "\n".join(blocks[f"{prefix}-overview"]["lines"])
        for module in config["modules"]:
            if not re.search(rf'package\s+".*"\s+as\s+{re.escape(module["id"])}\b', overview):
                problems.append(f"總覽沒有模組框 {module['id']}")
    used_r = Counter()
    for module in config["modules"]:
        mid = module["id"]
        block = blocks.get(f"{prefix}-{mid}")
        if block is None:
            problems.append(f"檢視檔沒有 {mid} 的那一張 @startuml {prefix}-{mid}")
            continue
        includes = view_includes(block)
        included = {(i["kind"], i["name"]) for i in includes}
        shown = {i["name"] for i in includes if i["kind"] in "CD"}
        for name in module["classes"]:
            if ("C", name) not in included:
                problems.append(f"{mid} 那一張沒有引進本模組的 C_{name}")
            if f"N_{name}" in segments:
                notes = [i for i in includes if i["kind"] == "N" and i["name"] == name]
                if not notes:
                    problems.append(f"{mid} 那一張沒有引進本模組的附註 N_{name}")
                elif any(i["package"] != mid for i in notes):
                    problems.append(f"{mid} 那一張的 N_{name} 不在本模組的模組框裡：附註要寫在模組框的大括號裡面")
        for item in includes:
            if item["kind"] == "C" and config["mod_of"].get(item["name"]) != mid:
                problems.append(f"{mid} 那一張引進了別的模組的完整定義 C_{item['name']}：鄰近模組只引進 D_")
            if item["kind"] in "CDN" and f"{item['kind']}_{item['name']}" not in segments:
                problems.append(f"{mid} 那一張引進了模型檔沒有的段 {item['kind']}_{item['name']}")
            if item["kind"] != "R":
                continue
            key = item["name"]
            used_r[key] += 1
            if key not in owner:
                problems.append(f"R_{key} 畫在 {mid} 那一張，但依目前的模組表，這組模組配對之間沒有依賴：重跑 gen_architecture.py")
            elif owner[key] is None and mid not in key.split("_"):
                problems.append(f"R_{key} 畫在 {mid} 那一張，但這組是循環配對，只畫在兩端模組的那兩張（架構圖判準 Rule 5）")
            elif owner[key] is not None and owner[key] != mid:
                problems.append(f"R_{key} 畫在 {mid} 那一張，但依賴者是 {owner[key]}（架構圖判準 Rule 5）")
            for text in relation_lines(segments.get(f"R_{key}", [])):
                relation = ld.parse_relation_line(text)
                if relation is None:
                    continue
                for end in (relation["src"], relation["dst"]):
                    if end not in shown:
                        problems.append(f"{mid} 那一張的 R_{key} 用到 {end}，卻沒有引進它的 C_ 或 D_：PlantUML 會自動生出空的類別")
    for name in segments:
        if not name.startswith("R_"):
            continue
        key = name[2:]
        cycle = key in owner and owner[key] is None and len(set(key.split("_"))) == 2
        expected = 2 if cycle else 1
        if used_r[key] != expected:
            where = "兩端模組各 1 張（循環配對）" if cycle else "1 張"
            problems.append(f"{name} 被 {used_r[key]} 張模組檢視引進，要剛好 {where}")
    return problems


def check_verbatim(blueprint_path, segments, config):
    problems = []
    expected = Counter(blueprint_content(blueprint_path))
    actual = Counter()
    for name, lines in segments.items():
        if name.startswith("D_"):
            continue
        actual.update(line for line in lines if line.strip())
    for line, count in (expected - actual).items():
        problems.append(f"藍圖的這一行沒有照搬進模型檔（少 {count} 次）：{line.strip()}")
    for line, count in (actual - expected).items():
        stripped = line.strip()
        if "[Ⓓ]" not in stripped:
            problems.append(f"模型檔多出藍圖沒有的行：{stripped}（Ⓓ 新畫的線要標 [Ⓓ]）")
        elif ".[#gray]." not in stripped:
            problems.append(f"Ⓓ 新畫的線要是灰色虛線 .[#gray].：{stripped}")
    for line in config["raw"].get("extra_relations", []):
        if "[Ⓓ]" not in line:
            problems.append(f"extra_relations 的線要標 [Ⓓ]：{line}")
    for name, lines in segments.items():
        if name.startswith("D_"):
            cls = name[2:]
            full = segments.get(f"C_{cls}", [""])[0].strip().rstrip("{").rstrip()
            if [line.strip() for line in lines] != [full]:
                problems.append(f"{name} 要只有一行宣告，和 C_{cls} 的第一行（去掉大括號）相同")
    return problems


def note_warnings(analysis):
    """附註提到別的插件（或 Level 0 的附註提到插件）的類別、兩者之間又沒有線：可能是只寫在附註裡的依賴，也可能只是說明（例如「由外部給定」），只提醒不判失敗。"""
    found = []
    for item in analysis["note_candidates"]:
        if item.get("needs_line"):
            found.append(f"{', '.join(item['where'])} 的附註提到 {item['supplier_module']} 的 {item['supplier']}，"
                         f"兩者之間沒有線：是不是只寫在附註裡的依賴，依架構圖判準 Rule 2 判斷")
    return found


def check_generated(built, model_text, views_text):
    problems = []
    if isinstance(built, str):
        problems.append(built)
    elif built is not None:
        if built["model_text"].splitlines() != model_text.splitlines():
            problems.append("模型檔和產生器依目前的設定檔產生的內容不同：重跑 gen_architecture.py，不要直接改模型檔")
        if built["views_text"].splitlines() != views_text.splitlines():
            problems.append("檢視檔和產生器依目前的設定檔產生的內容不同：重跑 gen_architecture.py，不要直接改檢視檔")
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



def check_plantuml(views_path: Path, jar: str | None, block_count: int) -> tuple[list[str], str | None]:
    """回傳 (問題, 未驗證的原因)；找到 PlantUML 並編譯完時未驗證的原因為 None。"""
    base_cmd, source = find_plantuml(jar)
    if base_cmd is None:
        return [], f"未驗證：{source}，PlantUML 編譯檢查沒有執行。"
    return compile_views(views_path, base_cmd, source, block_count), None


def compile_views(views_path: Path, base_cmd: list[str], source: str, block_count: int) -> list[str]:
    print(f"PlantUML：{source}", file=sys.stderr)
    with tempfile.TemporaryDirectory() as out_dir:
        completed = subprocess.run([*base_cmd, "-charset", "UTF-8", "-tsvg", "-o", out_dir, str(views_path.resolve())],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
        svgs = list(Path(out_dir).glob("*.svg"))
        if completed.returncode != 0 or len(svgs) != block_count:
            return [f"PlantUML 編譯失敗（產生 {len(svgs)} 張，應有 {block_count} 張）：{(completed.stderr or completed.stdout).strip()[:500]}"]
        problems = []
        for svg in svgs:
            text = svg.read_text(encoding="utf-8", errors="replace")
            if "Syntax Error" in text or "An error has occured" in text:
                problems.append(f"{svg.stem} 有語法錯誤，請用 PlantUML 預覽查看")
            match = re.search(r'<svg[^>]*\bwidth="(\d+)px"', text)
            if match and int(match.group(1)) > MAX_WIDTH:
                problems.append(f"{svg.stem} 寬 {match.group(1)} 像素，超過 {MAX_WIDTH}（架構圖判準 Rule 4）")
        return problems


def check_names(config, cfg_path: Path):
    problems = []
    raw = config["raw"]
    stem = Path(raw.get("blueprint", "")).stem
    if not re.fullmatch(r"ood-.+-v\d+", stem):
        return [f"blueprint 要是總版本 ood-<主題>-v<n>.puml，現在是 {raw.get('blueprint')}"]
    expected = {"model_out": f"{stem}-architecture-model.iuml", "views_out": f"{stem}-architecture.puml",
                "view_prefix": f"{stem}-architecture"}
    for key, value in expected.items():
        if raw.get(key) != value:
            problems.append(f"{key} 要是 {value}（架構檔掛在總版本 v<n> 上），現在是 {raw.get(key)}")
    if cfg_path.name != f"{stem}-architecture.json":
        problems.append(f"設定檔要命名為 {stem}-architecture.json，現在是 {cfg_path.name}")
    return problems


def check_requirements(target, design_reqs):
    """OOA 設計需求表的每個 S# 都要在本輪方針模擬的「設計需求」欄出現。"""
    if design_reqs is None:
        return []
    listed = set()
    for row in rows(target, "方針模擬"):
        if row:
            listed |= {int(n) for n in re.findall(r"S(\d+)", row[0])}
            for a, b in re.findall(r"S(\d+)[–-]S?(\d+)", row[0]):
                listed |= set(range(int(a), int(b) + 1))
    missing = sorted(design_reqs - listed)
    if missing:
        return [f"第 {target['number']} 輪的方針模擬沒有 {'、'.join(f'S{n}' for n in missing)}（依賴判準 Rule 7）"]
    return []


def parse_design_requirements(path: Path) -> set[int]:
    """OOA 紀錄「設計需求」一節的表格第一欄的 S#。"""
    found, inside = set(), False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            inside = "設計需求" in line
            continue
        if inside and line.startswith("|"):
            first = cells(line)[0] if cells(line) else ""
            found |= {int(n) for n in re.findall(r"^S(\d+)$", first.strip())}
    return found


def check_record(rounds, target, config, cfg_path, analysis, use_record, codes):
    problems = []
    if not rounds:
        return ["架構紀錄沒有任何「## 第 n 輪」的節"]
    numbers = [r["number"] for r in rounds]
    if numbers != list(range(1, len(rounds) + 1)):
        problems.append(f"紀錄的輪次要從第 1 輪連續往下，現在是 {'、'.join(map(str, numbers))}（紀錄判準 Rule 1）")
    previous = None
    for r in rounds:
        expected = ["看的是", "重做的原因", "產生"] if r["number"] > 1 else ["看的是", "產生"]
        if r["bullets"] != expected:
            problems.append(f"第 {r['number']} 輪的節首要依序寫 {'、'.join(expected)}，現在是 {'、'.join(r['bullets']) or '（沒有）'}（紀錄判準 Rule 2）")
        if r["version"] is None:
            problems.append(f"第 {r['number']} 輪的「看的是」要寫總版本的檔名 ood-<主題>-v<n>.puml")
        elif previous is not None and r["version"] < previous:
            problems.append(f"第 {r['number']} 輪看的是 v{r['version']}，比上一輪的 v{previous} 舊：Ⓓ 只對最新的總版本重做")
        previous = r["version"] if r["version"] is not None else previous
        if r["h3"] != REQUIRED_H3:
            problems.append(f"第 {r['number']} 輪的小節要依序是 {'、'.join(REQUIRED_H3)}，現在是 {'、'.join(r['h3'])}")
        for name, header in TABLE_HEADERS.items():
            table = r["tables"].get(name, [])
            if name in r["h3"] and (not table or table[0] != header):
                problems.append(f"第 {r['number']} 輪的「{name}」要保留表頭 | {' | '.join(header)} |，沒有內容也不能省略")
        for row in finding_rows(r):
            if row[1] not in codes:
                problems.append(f"第 {r['number']} 輪的發現類型「{row[1]}」不是本 skill 的代碼：只能寫 {'、'.join(codes)} 之一（依據與發現判準 Rule 1）")
        if not finding_rows(r):
            problems.append(f"第 {r['number']} 輪的「本步的發現」沒有任何一列（依據與發現判準 Rule 1）")
        if "單向依賴" in r["h3"] and not r["lines"].get("單向依賴"):
            problems.append(f"第 {r['number']} 輪的「單向依賴」沒有內容：寫出 Level 0 有沒有依賴插件、主體之間的方向、插件之間的方向")
        if "方針模擬" in r["h3"] and not rows(r, "方針模擬"):
            problems.append(f"第 {r['number']} 輪的「方針模擬」沒有任何一列（依賴判準 Rule 7）")
    if not use_record:
        return problems
    raw = config["raw"]
    seen = target["values"].get("看的是", "")
    if raw.get("blueprint", "") not in seen:
        problems.append(f"第 {target['number']} 輪的「看的是」沒有寫設定檔的藍圖 {raw.get('blueprint')}")
    produced = target["values"].get("產生", "")
    for name in (raw.get("model_out", ""), raw.get("views_out", ""), cfg_path.name):
        if name not in produced:
            problems.append(f"第 {target['number']} 輪的「產生」沒有寫 {name}")
    if any(row[1] == PASSED for row in finding_rows(target)):
        reasons = []
        if analysis["level0_to_plugin"]:
            reasons.append("Level 0 依賴插件")
        if analysis["module_cycles"]:
            reasons.append("模組之間有循環")
        if any(row and row[-1] == "沒通過" for name in ("移除判斷點", "插件之間的依賴") for row in rows(target, name)):
            reasons.append("移除判斷點或插件之間的依賴有「沒通過」")
        if any(len(row) >= 5 and not row[4].startswith("沒有") for row in rows(target, "方針模擬")):
            reasons.append("方針模擬有要改的既有類別")
        if any(row[1] == SUBJECT_FAIL for row in finding_rows(target)):
            reasons.append(f"同一輪有 {SUBJECT_FAIL}（設計需求的主體沒有被滿足）")
        if reasons:
            problems.append(f"第 {target['number']} 輪回報 {PASSED}（判斷點都通過、方針模擬沒有要改的既有類別），但{'、'.join(reasons)}："
                            f"拿掉 {PASSED}，改寫成對應的發現類型（依據與發現判準 Rule 1、rules/baselines/發現類型.md）")
    return problems


# ===== 主程式 =====

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 Ⓓ 的架構設定檔、模型檔、檢視檔與架構紀錄的一輪。")
    parser.add_argument("config", help="這一輪的架構設定檔 ood-<主題>-v<n>-architecture.json（藍圖、模型檔、檢視檔由它找到）")
    parser.add_argument("--record", required=True, help="架構紀錄 ood-<主題>-architecture.md")
    parser.add_argument("--round", type=int, help="要檢查紀錄的第幾輪；預設最後一輪。回頭重檢較早一輪時，傳入那一輪的設定檔")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；Level 0 依賴插件、藍圖又有 C# 標記時必填")
    parser.add_argument("--ooa", help="OOA 紀錄 ooa-<主題>.md；有給時檢查設計需求表的每個 S# 都在本輪的方針模擬")
    parser.add_argument("--plantuml-jar", help="plantuml.jar（或 plantuml 執行檔）的路徑；未給時依序找環境變數 PLANTUML_JAR、"
                        "PATH 上的 plantuml、~/.vscode 或 ~/.cursor 擴充套件 jebbs.plantuml-* 附的 plantuml.jar（取版本最新），都找不到時編譯檢查標未驗證且不通過")
    parser.add_argument("--allow-unverified", action="store_true",
                        help="明確允許未驗證的 PlantUML 編譯檢查不阻擋 ok；輸出仍標未驗證。未給時未驗證讓 ok 為 false")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    if not FINDING_TYPES.is_file():
        print(f"錯誤：找不到發現類型的基準檔 {FINDING_TYPES}：本腳本要和 skill 的 rules/baselines/ 一起放在 ood-architecture 資料夾裡。", file=sys.stderr)
        return 1
    codes = load_codes(FINDING_TYPES)
    cfg_path = Path(args.config).resolve()
    for label, value in (("設定檔", args.config), ("架構紀錄", args.record), ("對照表", args.mapping), ("OOA 紀錄", args.ooa)):
        if value and not Path(value).is_file():
            print(f"錯誤：找不到{label} {value}，請確認路徑。", file=sys.stderr)
            return 1
    try:
        config = ld.load_config(cfg_path)
    except ld.InputError as error:
        print(str(error), file=sys.stderr)
        return 1
    raw = config["raw"]
    missing = [key for key in gen.REQUIRED if key not in raw]
    if missing:
        print(f"錯誤：設定檔缺少欄位 {missing}。欄位的寫法見 templates/architecture-config.json。", file=sys.stderr)
        return 1
    base = (cfg_path.parent / raw["base"]).resolve()
    blueprint_path, model_path, views_path = base / raw["blueprint"], base / raw["model_out"], base / raw["views_out"]
    for label, path in (("藍圖", blueprint_path), ("模型檔", model_path), ("檢視檔", views_path)):
        if not path.is_file():
            print(f"錯誤：找不到{label} {path}。藍圖要在設定檔的 base 底下；模型檔與檢視檔請先用 gen_architecture.py 產生。", file=sys.stderr)
            return 1
    rounds = parse_record(Path(args.record))
    target = next((r for r in rounds if r["number"] == args.round), None) if args.round else (rounds[-1] if rounds else None)
    if target is None:
        print(f"錯誤：架構紀錄沒有第 {args.round or 1} 輪。", file=sys.stderr)
        return 1
    warnings = []
    later_same = [r["number"] for r in rounds if r["number"] > target["number"] and r["version"] == target["version"]]
    use_record = not later_same
    if later_same:
        warnings.append(f"第 {target['number']} 輪和第 {later_same[-1]} 輪看的是同一版 v{target['version']}，架構檔與設定檔已由第 "
                        f"{later_same[-1]} 輪重新產生：第 {target['number']} 輪只檢查紀錄的結構，不和架構檔比對")
    model = ld.parse_blueprint(blueprint_path)
    mapping = ld.parse_mapping(Path(args.mapping)) if args.mapping else None
    analysis = ld.analyze(model, config, mapping)
    model_text = model_path.read_text(encoding="utf-8")
    views_text = views_path.read_text(encoding="utf-8")
    segments, outside = parse_segments(model_text)
    try:
        built = gen.build(cfg_path)
        if "owner_error" in built:
            built = f"產生器無法依設定檔產生：pair_owner 和實際的模組配對不一致 {built['owner_error']}"
        elif built["skipped"]:
            built = f"產生器無法依設定檔產生：藍圖有沒有分類的行 {built['skipped']}"
    except gen.ConfigError as error:
        built = f"產生器無法依設定檔產生：{error}"
    warnings += note_warnings(analysis)
    block_count = len(parse_views(views_text))
    plantuml_problems, unverified_reason = check_plantuml(views_path, args.plantuml_jar, block_count)
    checks = [
        (1, "藍圖的每個類別分進一個模組，紀錄的變因表、模組的結果和設定檔一致", check_modules(analysis, config, target, use_record)),
        (2, "Level 0 不依賴插件；依賴了就在本步的發現依依賴判準 Rule 5 寫發現類型", check_level0(analysis, target, use_record, mapping is not None, model)),
        (3, "插件之間沒有循環，被依賴的具體類別不是可增可刪；同一模組的變化方式相同",
         check_plugins(analysis, config, target, use_record)),
        (4, "每條關聯只出現在一段，藍圖的每條關聯都在模型檔", check_segments(model, config, segments, outside, model["unparsed"])),
        (5, "每張檢視引進的關聯兩端都有 C_ 或 D_，本模組的 N_ 在模組框裡，只畫往外的依賴",
         check_views(views_text, config, analysis, segments, raw["view_prefix"])),
        (6, "模型檔和藍圖逐字相同，多出的只有 [Ⓓ] 灰色虛線；模型檔、檢視檔和產生器的輸出相同",
         check_verbatim(blueprint_path, segments, config) + check_generated(built, model_text, views_text)),
        (7, "每張檢視都能編譯，寬度在 4096 以內", plantuml_problems),
        (8, "紀錄的輪次連續、每輪結構完整、發現類型是本 skill 的代碼且和技術事實相符；檔名掛在總版本上",
         check_record(rounds, target, config, cfg_path, analysis, use_record, codes) + check_names(config, cfg_path)
         + check_requirements(target, parse_design_requirements(Path(args.ooa)) if args.ooa else None)),
    ]
    result = [{"no": no, "check": name, "ok": not problems, "problems": problems} for no, name, problems in checks]
    unverified = []
    if unverified_reason:
        unverified.append("plantuml")
        result[6].update(ok=False, status="unverified", reason=unverified_reason)
    failed = [item for item in result if not item["ok"] and item.get("status") != "unverified"]
    ok = not failed and (not unverified or args.allow_unverified)
    for warning in warnings:
        print(warning, file=sys.stderr)
    passed = len([item for item in result if item["ok"]])
    print(f"{passed}/{len(result)} 項通過", file=sys.stderr)
    if unverified:
        note = "（--allow-unverified：不阻擋 ok）" if args.allow_unverified else "（不算通過）"
        print(f"{unverified_reason}{note}", file=sys.stderr)
    print(json.dumps({"config": str(cfg_path), "record": args.record, "round": target["number"], "ok": ok, "checks": result,
                      "unverified": unverified, "allow_unverified": args.allow_unverified, "warnings": warnings},
                     ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
