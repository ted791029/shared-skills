# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 Ⓓ 的架構設定檔與架構紀錄的一輪：主圖的每個類別分進一個模組（紀錄的變因表、模組的結果和設定檔一致）、
Level 0 不依賴插件、插件之間沒有循環且被依賴的具體類別不是可增可刪、設定檔的 pair_owner 照依賴檢查的輸出、
extra_relations 是標 [Ⓓ] 的灰色虛線且兩端都是主圖上的類別，以及受檢那一輪的結構、設計決定每列五欄都寫且「回到哪一步」是五步之一、
「產生」寫本輪的資料夾、「直接修」的 R# 和主圖相對看的那一版快照新增的 R# 一致。
依賴沒通過時應該已直接改好主圖；還留在主圖上的，要在本輪「設計決定」的「要決定的事」，或「仍存在的耦合」以「沒修好」開頭的列寫出兩端的名稱才放行。
設定檔放在 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json（v<n> 是 Ⓓ 開始時看的那一版快照，直接修後仍不變），
每個模組的 title 以 Level 0～3 開頭、name 可當檔名且同一個 Level 不重名、沒有 views（規則定義在 list_dependencies.py）。
第 2 輪起範圍外的列可以寫「沿用第 <n> 輪」：檢查沿用的輪次與原列存在、原列通過、範圍內（--base 比對出改過的類別、節首「範圍」列的類別）的類別沒有沿用。
較早各輪只核對輪次與看的版號，不檢查結構。依賴一律掃整張主圖。
方針模擬的「要改的既有類別」以「沒有」開頭（例如「沒有（<建立方> 要改，見設計決定）」）算沒有要改的既有類別。
模組圖由本 skill 的 gen_mermaid.py 在檢查通過後產生，本腳本不檢查圖的內容。
依賴方向、照 Form 畫的判斷、pair_owner 與 Level 0 依賴插件的種類依 list_dependencies.py。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import list_dependencies as ld  # noqa: E402

SECTION = re.compile(r"^## 第 (\d+) 輪\s*$")
H3 = re.compile(r"^### (.+?)\s*$")
BULLET = re.compile(r"^- (看的是|比對|更新的原因|範圍|產生)：(.*)$")
VERSION = re.compile(r"\bv(\d+)\b")
# 範圍外的列寫「沿用第 <n> 輪」（紀錄判準 Rule 1）；模組的結果與直接修每輪寫完整
CARRY = re.compile(r"沿用第\s*(\d+)\s*輪")
CARRY_TABLES = ("變因表", "移除判斷點", "插件之間的依賴", "方針模擬", "仍存在的耦合")
WHOLE_TABLES = ("模組的結果", "直接修")
TABLE_HEADERS = {
    "變因表": ["類別", "因什麼而變（出處）", "① 設計需求哪一項會增刪它或它的同類", "② 核心裡誰認得它", "變化方式", "模組"],
    "移除判斷點": ["刪除（需求會刪的類別）", "其他要改的程式碼", "結果"],
    "插件之間的依賴": ["插件之間的依賴", "被依賴的類別穩定嗎？", "方向", "結果"],
    "方針模擬": ["設計需求", "主體", "模組", "新增或刪除的類別", "要改的既有類別"],
    "仍存在的耦合": ["耦合", "為什麼還在"],
    "設計決定": ["要決定的事", "原文", "決定與理由", "另一種做法會改什麼", "回到哪一步"],
    "模組的結果": ["模組", "類別"],
    "直接修": ["R#", "問題", "怎麼修", "依據"],
}
REQUIRED_H3 = ["變因表", "移除判斷點", "插件之間的依賴", "單向依賴", "方針模擬", "仍存在的耦合", "直接修", "設計決定", "模組的結果"]
# 設計決定的「回到哪一步」只能寫這五步之一（分模組判準 Rule 2、architecture-record 樣板；ooad 的審查摘要照這一欄找回頭路）
RETURN_STEPS = ("OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ")
VARIANCE = ("可增可刪", "只增", "不變")
RESULTS = ("通過", "沒通過")
USER_AGREED = "經使用者同意"  # 紀錄判準 Rule 4：出處欄最後寫「超出原始規格，經使用者同意」
UNFIXED = "沒修好"  # 依賴判準 Rule 3：修不掉的依賴寫在「仍存在的耦合」，「為什麼還在」以「沒修好」開頭
REQUIRED = ("base", "main", "modules", "pair_owner", "overview")
RETIRED = ("model_out", "views_out", "view_prefix", "title_prefix", "overview_title", "model_header", "views_header")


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


def decision_covers(round_: dict, names: list[str]) -> bool:
    """本輪設計決定有一列在「要決定的事」寫出這些名稱。"""
    return any(row and mentions_all(row[0], names) for row in rows(round_, "設計決定"))


def unfixed_rows(round_: dict) -> list[list[str]]:
    return [row for row in rows(round_, "仍存在的耦合") if len(row) > 1 and row[1].startswith(UNFIXED)]


def explained(round_: dict, names: list[str]) -> bool:
    """留在主圖上的問題有交代：設計決定，或「仍存在的耦合」裡以「沒修好」開頭的一列，寫出這些名稱。"""
    return decision_covers(round_, names) or any(mentions_all(row[0], names) for row in unfixed_rows(round_))


def explained_any(round_: dict, names: list[str]) -> bool:
    return any(explained(round_, [name]) for name in names)


HOW_TO_EXPLAIN = f"在「設計決定」的「要決定的事」，或「仍存在的耦合」以「{UNFIXED}」開頭的一列寫出名稱"


def carried_from(row: list[str]) -> int | None:
    """列的第一欄以外寫了「沿用第 <n> 輪」時回傳 n。"""
    for cell in row[1:]:
        if match := CARRY.search(cell):
            return int(match.group(1))
    return None


def row_key(text: str) -> frozenset:
    """對列用的鍵：第一欄的反引號名稱；沒有時用 S#／Q#；都沒有時用整欄文字。"""
    names = ticks(text)
    if names:
        return frozenset(names)
    tokens = re.findall(r"[SQ]\d+", text)
    return frozenset(tokens) if tokens else frozenset([text.strip()])


def find_original(by_no: dict, number: int, table: str, first_cell: str) -> tuple[int, list[str]] | None:
    """在第 number 輪的表找第一欄對得上的列（先找第一欄完全相同的，再找名稱包含它的）；那一列也是沿用時往更早的輪找。
    回傳（做出判斷的輪次, 列）。"""
    round_ = by_no.get(number)
    if round_ is None:
        return None
    key = row_key(first_cell)
    candidates = [row for row in rows(round_, table) if row]
    exact = [row for row in candidates if row[0].strip() == first_cell.strip()]
    for row in exact + [row for row in candidates if key <= row_key(row[0])]:
        earlier = carried_from(row)
        if earlier is not None and earlier < number:
            return find_original(by_no, earlier, table, first_cell)
        return number, row
    return None


def variance_table(round_: dict, by_no: dict | None = None) -> tuple[dict[str, list[tuple[str, str, str, str]]], list[str]]:
    """回傳 {類別: [(變化方式, 模組, ① 設計需求, 因什麼而變（出處）)]} 與問題；沿用列的 ① 與出處取自做出判斷的那一輪。"""
    found, problems = {}, []
    for row in rows(round_, "變因表"):
        if len(row) < 6:
            problems.append(f"變因表的列少了欄位：| {' | '.join(row)} |")
            continue
        earlier = carried_from(row)
        for name in ticks(row[0]):
            reason, source = row[2], row[1]
            if earlier is not None and by_no and (original := find_original(by_no, earlier, "變因表", f"`{name}`")):
                reason, source = original[1][2], original[1][1]
            found.setdefault(name, []).append((row[4], row[5], reason, source))
    return found, problems


# 沿用列對照的原列要「通過」：上一輪沒通過的列要重判（紀錄判準 Rule 1）
PASSES = {"移除判斷點": lambda row: row[-1] == "通過", "插件之間的依賴": lambda row: row[-1] == "通過",
          "方針模擬": lambda row: len(row) >= 5 and row[4].startswith("沒有")}


def check_carried(rounds: list[dict], target: dict, changed: list[str] | None) -> list[str]:
    """沿用列：只在第 2 輪起、沿用較早且存在的輪次；原列找得到、沒通過的不能沿用；範圍內的類別不能沿用。"""
    problems, by_no, number = [], {r["number"]: r for r in rounds}, target["number"]
    scope = set(ticks(target["values"].get("範圍", ""))) | set(changed or [])
    for table in WHOLE_TABLES:
        if any(row and carried_from(row) is not None for row in rows(target, table)):
            problems.append(f"第 {number} 輪的「{table}」要每輪寫完整，不寫「沿用第 <n> 輪」（紀錄判準 Rule 1）")
    for table in CARRY_TABLES:
        for row in rows(target, table):
            earlier = carried_from(row) if row else None
            if earlier is None:
                continue
            if earlier >= number or earlier not in by_no:
                problems.append(f"第 {number} 輪「{table}」的「{row[0]}」寫沿用第 {earlier} 輪：只能沿用本輪之前、紀錄裡有的輪次；第 1 輪全做（紀錄判準 Rule 1）")
                continue
            if table == "變因表":
                inside = sorted(set(ticks(row[0])) & scope)
                if inside:
                    problems.append(f"第 {number} 輪變因表沿用了範圍內的 {'、'.join(inside)}：改過的類別要重判（紀錄判準 Rule 1）")
                for name in ticks(row[0]):
                    original = find_original(by_no, earlier, table, f"`{name}`")
                    if original is None:
                        problems.append(f"第 {number} 輪變因表沿用第 {earlier} 輪的 {name}，第 {earlier} 輪沒有它的列：新增的類別要重判（紀錄判準 Rule 1）")
                    elif len(row) >= 6 and len(original[1]) >= 6 and original[1][4] != row[4]:
                        problems.append(f"第 {number} 輪變因表沿用的 {name} 變化方式寫「{row[4]}」，第 {original[0]} 輪是「{original[1][4]}」：沿用就照抄，要改就重判")
                continue
            original = find_original(by_no, earlier, table, row[0])
            if original is None:
                problems.append(f"第 {number} 輪「{table}」沿用第 {earlier} 輪的「{row[0]}」，第 {earlier} 輪找不到第一欄對得上的列：第一欄照抄原列，或在本輪重判")
            elif table in PASSES and not PASSES[table](original[1]):
                problems.append(f"第 {number} 輪「{table}」沿用第 {original[0]} 輪的「{row[0]}」，那一列沒通過：上一輪沒通過的列要重判，不能沿用（紀錄判準 Rule 1）")
    return problems


# ===== 模型檔與檢視檔 =====

def check_modules(analysis, config, round_, use_record, by_no):
    problems = []
    for name in analysis["unassigned"]:
        problems.append(f"主圖的類別 {name} 沒有分進任何模組：加進設定檔某個模組的 classes")
    for name in analysis["not_in_main"]:
        problems.append(f"設定檔的模組表有主圖沒有的類別 {name}：拿掉，或確認 main 指的是主圖 ood-<主題>.puml")
    for name in sorted(set(analysis["duplicated"])):
        problems.append(f"類別 {name} 被分到兩個模組：每個類別只能在一個模組")
    if not use_record:
        return problems
    names, mod_of = config["names"], config["mod_of"]
    table, table_problems = variance_table(round_, by_no)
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
        problems.append(f"變因表列了主圖沒有的類別 {name}")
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
    if not mapping_given and ld.has_cards(model) and any(dep["kind"] == ld.LEVEL0_USE for dep in deps):
        problems.append("Level 0 依賴插件、只是用到具體類別，主圖又有 C# 標記：以 --mapping 傳入 Ⓒ 後半的對照表，才判得出用到的一方是不是照 Form 畫的")
    for dep in deps:
        names = [dep["client"], dep["supplier"]]
        if use_record and explained(round_, names):
            continue
        how = (f"設計需求沒有指名 {dep['client']} 要維持不修改時，寫成設計決定「保留 {dep['client']} 建立 {dep['supplier']}」；有指名時直接改主圖"
               if dep["kind"] == ld.LEVEL0_CREATE else "直接改主圖（依賴反轉）")
        problems.append(f"Level 0 的 {dep['client']} 依賴插件 {dep['supplier_module']} 的 {dep['supplier']}（{dep['line']}）：{dep['reason']}。"
                        f"{how}；修不掉時{HOW_TO_EXPLAIN}（依賴判準 Rule 5）")
    return problems


def check_plugins(analysis, config, round_, use_record, by_no):
    problems = []
    names = config["names"]
    for cycle in analysis["module_cycles"]:
        labels = [names[m] for m in cycle]
        if use_record and explained(round_, labels):
            continue
        types = [d for d in analysis["module_cycle_types"] if {d["client_module"], d["supplier_module"]} <= set(cycle)]
        where = "（線上沒畫、只寫在型別上的依賴：" + "、".join(f"`{d['member']}` 用到 {d['supplier']}" for d in types) + "）" if types else ""
        problems.append(f"模組之間有循環：{' ↔ '.join(labels)}{where}，直接改主圖或合併模組；修不掉時{HOW_TO_EXPLAIN}（依賴判準 Rule 3）")
    if not use_record:
        return problems
    table, _ = variance_table(round_, by_no)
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
            if not explained(round_, [dep["client"], dep["supplier"]]):
                problems.append(f"插件之間的依賴 {dep['client']} → {dep['supplier']}：被依賴的是可增可刪的具體類別，"
                                f"直接改主圖或合併模組；修不掉時{HOW_TO_EXPLAIN}（依賴判準 Rule 2、Rule 3）")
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
            problems.append(f"{names[module]} 裡的類別變化方式不同（{'、'.join(sorted(values))}）（分模組判準 Rule 3）")
    removable = sorted(name for name, value in variance.items() if value == "可增可刪")
    removal = [row for row in rows(round_, "移除判斷點") if row]
    for name in removable:
        if not any(ld.word_in(name, row[0]) for row in removal):
            problems.append(f"移除判斷點沒有列出可增可刪的 {name}（依賴判準 Rule 1）")
    for row in removal:
        if row[-1] not in RESULTS:
            problems.append(f"移除判斷點的結果要寫「通過」或「沒通過」，現在是「{row[-1]}」")
    return problems


def note_warnings(analysis):
    """附註提到別的插件（或 Level 0 的附註提到插件）的類別、兩者之間又沒有線：可能是只寫在附註裡的依賴，也可能只是說明（例如「由外部給定」），只提醒不判失敗。"""
    found = []
    for item in analysis["note_candidates"]:
        if item.get("needs_line"):
            found.append(f"{', '.join(item['where'])} 的附註提到 {item['supplier_module']} 的 {item['supplier']}，"
                         f"兩者之間沒有線：是不是只寫在附註裡的依賴，依架構圖判準 Rule 2 判斷")
    return found


def check_names(config, cfg_path: Path, target: dict, snapshot: Path | None):
    """主圖不帶版號；設定檔放在 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json；v<n> 有快照（架構圖判準 Rule 1）；
    模組的 title 與 name 排得出模組圖的檔名（設定檔骨架）。"""
    problems = []
    raw = config["raw"]
    main_name = Path(raw.get("main", "")).name
    topic = ld.MAIN_RE.match(main_name)
    if not topic or ld.MAIN_VERSIONED.match(main_name):
        problems.append(f"main 要是主圖 ood-<主題>.puml（不帶版號），現在是 {raw.get('main')}")
    found = ld.config_round(cfg_path)
    if found is None:
        problems.append(f"設定檔要放在 局部圖/v<n>-D-第<輪>輪/architecture.json（每一輪 Ⓓ 一個資料夾，v<n> 是 Ⓓ 看的那一版快照），"
                        f"現在是 {cfg_path.parent.name}/{cfg_path.name}")
    else:
        if found[1] != target["number"]:
            problems.append(f"設定檔在第 {found[1]} 輪的資料夾，檢查的卻是紀錄的第 {target['number']} 輪：傳入那一輪的設定檔，或用 --round 指定")
        if snapshot is None:
            problems.append(f"找不到看的那一版快照 主圖/v{found[0]}-<步驟>-第<輪>輪.puml：資料夾名的 v<n> 要是 Ⓓ 開始時的最新一版快照")
    local = cfg_path.parent.parent
    if topic and (local.name != "局部圖" or local.parent.name != f"ood-{topic.group(1)}-history"):
        problems.append(f"本輪資料夾要放在需求檔旁的 ood-{topic.group(1)}-history/局部圖/，現在在 {local}")
    retired = [key for key in RETIRED if key in raw] + [f"{m['id']}.{key}" for m in raw.get("modules", [])
                                                        for key in ("nodesep", "layout") if key in m]
    if retired:
        problems.append(f"設定檔還有只給模型檔與檢視檔用的欄位 {'、'.join(retired)}：Ⓓ 不再產生它們，拿掉這些欄位")
    problems += ld.layout_problems(raw.get("modules", []))
    return problems


def check_config(config, analysis, model):
    """pair_owner 照 list_dependencies.py 的輸出逐組寫（架構圖判準 Rule 4）；extra_relations 是標 [Ⓓ] 的灰色虛線，兩端都在主圖（架構圖判準 Rule 2）。"""
    problems = []
    written = config["raw"].get("pair_owner") or {}
    wanted = analysis["pair_owner"]
    for key in sorted(set(written) | set(wanted)):
        if key not in wanted:
            problems.append(f"pair_owner 的 {key} 這組模組之間沒有依賴：拿掉這一組（依 list_dependencies.py --config 的輸出寫）")
        elif key not in written:
            problems.append(f"pair_owner 少了 {key}：照 list_dependencies.py --config 的輸出寫 {wanted[key]!r}")
        elif written[key] != wanted[key]:
            problems.append(f"pair_owner 的 {key} 要照依賴檢查的輸出寫 {wanted[key]!r}，現在是 {written[key]!r}（架構圖判準 Rule 4）")
    for line in config["raw"].get("extra_relations", []):
        if "[Ⓓ]" not in line:
            problems.append(f"extra_relations 的線要標 [Ⓓ]：{line}")
        if ".[#gray]." not in line:
            problems.append(f"extra_relations 的線要是灰色虛線 .[#gray].：{line}")
    for relation in config["extras"]:
        missing = [c for c in (relation["src"], relation["dst"]) if c not in model["classes"]]
        if missing:
            problems.append(f"extra_relations 的「{relation['text']}」用到主圖沒有的類別 {'、'.join(missing)}")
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


def check_unfixed_rows(target) -> list[str]:
    """寫成沒通過、或方針模擬有要改的既有類別的列，都要在設計決定或「沒修好」的耦合有交代。"""
    problems, n = [], target["number"]
    for name in ("移除判斷點", "插件之間的依賴"):
        for row in rows(target, name):
            if row and row[-1] == "沒通過" and not explained_any(target, ticks(" ".join(row[:2]))):
                problems.append(f"第 {n} 輪「{name}」的「{row[0]}」沒通過：直接改主圖或合併模組後重判；修不掉時{HOW_TO_EXPLAIN}（依賴判準 Rule 3）")
    for row in rows(target, "方針模擬"):
        if len(row) >= 5 and not row[4].startswith("沒有") and carried_from(row) is None and not explained_any(target, ticks(row[4])):
            problems.append(f"第 {n} 輪方針模擬的「{row[0]}」要改既有類別（{row[4]}）：直接改主圖後重判；修不掉時{HOW_TO_EXPLAIN}（依賴判準 Rule 3）")
    return problems


def check_fixes(target, main_text: str, before_text: str | None) -> list[str]:
    """直接修：四欄都寫；主圖比看的那一版快照多出來的 R# 和表一致。"""
    problems, n = [], target["number"]
    fixes = [row for row in rows(target, "直接修") if row]
    for row in fixes:
        if len(row) < 4 or any(c in ("", "—") for c in row[:4]) or not re.fullmatch(r"R\d+", row[0]):
            problems.append(f"第 {n} 輪「直接修」的列 | {' | '.join(row)} | 要寫滿 R#、問題、怎麼修、依據")
    if before_text is None:
        return problems
    refs = lambda text: set(re.findall(r"\bR\d+\b", text))
    used, added, listed = refs(before_text), refs(main_text) - refs(before_text), {row[0] for row in fixes}
    for ref in sorted(listed - added):
        if ref in used:
            problems.append(f"第 {n} 輪「直接修」的 {ref} 在看的那一版快照上已經用過：接續最大的 R# 往下編")
        elif not any("刪" in row[2] for row in fixes if row[0] == ref and len(row) > 2):
            problems.append(f"第 {n} 輪「直接修」的 {ref} 在主圖上找不到：改到的附註或線標上 {ref} 與依據（只刪除元素時在「怎麼修」寫「刪掉 …」）")
    for ref in sorted(added - listed):
        problems.append(f"主圖上本輪新增的 {ref} 沒有寫進第 {n} 輪「直接修」")
    if main_text != before_text and not fixes:
        problems.append(f"主圖和看的那一版快照不同，第 {n} 輪「直接修」卻沒有任何一列：Ⓓ 改了主圖就寫一列；不是 Ⓓ 改的，先存成快照再以最新一版重跑")
    return problems


def check_record(rounds, target, config, cfg_path, use_record, base_version):
    problems = []
    if not rounds:
        return ["架構紀錄沒有任何「## 第 n 輪」的節"]
    numbers = [r["number"] for r in rounds]
    if numbers != list(range(1, len(rounds) + 1)):
        problems.append(f"紀錄的輪次要從第 1 輪連續往下，現在是 {'、'.join(map(str, numbers))}（紀錄判準 Rule 1）")
    previous = None
    for r in rounds:
        full = ["看的是", "比對", "更新的原因", "範圍", "產生"]
        allowed = [full] if r["number"] > 1 else [["看的是", "產生"], full]  # 增量的第 1 輪和起點快照比對
        if r is target and r["bullets"] not in allowed:
            problems.append(f"第 {r['number']} 輪的節首要依序寫 {'、'.join(allowed[0])}，現在是 {'、'.join(r['bullets']) or '（沒有）'}（紀錄判準 Rule 2）")
        if r["version"] is None:
            problems.append(f"第 {r['number']} 輪的「看的是」要寫看的那一版 v<n> 與快照 ood-<主題>-history/主圖/v<n>-<步驟>-第<輪>輪.puml（紀錄判準 Rule 2）")
        elif previous is not None and r["version"] < previous:
            problems.append(f"第 {r['number']} 輪看的是 v{r['version']}，比上一輪的 v{previous} 舊：Ⓓ 只看最新一版快照")
        if r["number"] > 1 and "比對" in r["values"]:
            match = VERSION.search(r["values"]["比對"])
            if previous is not None and (not match or int(match.group(1)) != previous):
                problems.append(f"第 {r['number']} 輪的「比對」要寫 Ⓓ 上一次看的那一版 v{previous}（紀錄判準 Rule 2），現在是「{r['values']['比對']}」")
            elif r is target and base_version is not None and match and int(match.group(1)) != base_version:
                problems.append(f"第 {r['number']} 輪的「比對」寫 v{match.group(1)}，--base 卻是 v{base_version}：--base 傳「比對」那一版的快照")
        previous = r["version"] if r["version"] is not None else previous
        if r is not target:
            continue  # 較早的節不改寫，結構只檢查受檢的那一輪
        if r["h3"] != REQUIRED_H3:
            problems.append(f"第 {r['number']} 輪的小節要依序是 {'、'.join(REQUIRED_H3)}，現在是 {'、'.join(r['h3'])}（templates/architecture-record.md）")
        for name, header in TABLE_HEADERS.items():
            table = r["tables"].get(name, [])
            if name in r["h3"] and (not table or table[0] != header):
                problems.append(f"第 {r['number']} 輪的「{name}」要保留表頭 | {' | '.join(header)} |，沒有內容也不能省略")
        if "單向依賴" in r["h3"] and not r["lines"].get("單向依賴"):
            problems.append(f"第 {r['number']} 輪的「單向依賴」沒有內容：寫出 Level 0 有沒有依賴插件、主體之間的方向、插件之間的方向")
        if "方針模擬" in r["h3"] and not rows(r, "方針模擬"):
            problems.append(f"第 {r['number']} 輪的「方針模擬」沒有任何一列（依賴判準 Rule 7）")
        for row in rows(r, "設計決定"):
            if len(row) < 5:
                problems.append(f"第 {r['number']} 輪設計決定的列少了欄位：| {' | '.join(row)} |；要寫 要決定的事、原文、決定與理由、另一種做法會改什麼、回到哪一步")
                continue
            subject, source, decision, other, back = row[:5]
            label_of = subject.strip() or "（沒有寫要決定的事）"
            if re.fullmatch(r"Q\d+", subject.strip()):
                problems.append(f"第 {r['number']} 輪設計決定「{subject}」寫成 Q#：設計的事不開 Q#，「要決定的事」寫想做的改動與元素（分模組判準 Rule 2）")
            for label, value in (("要決定的事", subject), ("原文", source), ("決定與理由", decision), ("另一種做法會改什麼", other)):
                if value.strip() in ("", "—"):
                    problems.append(f"第 {r['number']} 輪設計決定「{label_of}」的「{label}」沒有寫；原文沒有相關需求句時寫「無」（分模組判準 Rule 2）")
            if back.strip() not in RETURN_STEPS:
                problems.append(f"第 {r['number']} 輪設計決定「{label_of}」的「回到哪一步」要寫 {'、'.join(RETURN_STEPS)} 之一，現在是「{back}」")
    if not use_record:
        return problems
    found = ld.config_round(cfg_path)
    if found and target["version"] is not None and found[0] != target["version"]:
        problems.append(f"第 {target['number']} 輪的「看的是」寫 v{target['version']}，本輪資料夾卻是 v{found[0]}：兩者都寫 Ⓓ 開始時的最新一版快照")
    produced = target["values"].get("產生", "")
    if found and f"v{found[0]}-D-第{found[1]}輪/" not in produced:
        problems.append(f"第 {target['number']} 輪的「產生」要寫本輪的資料夾 `v{found[0]}-D-第{found[1]}輪/`（紀錄判準 Rule 2）")
    if re.search(r"-architecture-model\.iuml|-architecture\.puml", produced):
        problems.append(f"第 {target['number']} 輪的「產生」寫了模型檔或檢視檔：Ⓓ 不再產生它們，只寫設定檔與模組圖（紀錄判準 Rule 2）")
    return problems


# ===== 主程式 =====

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 Ⓓ 的架構設定檔與架構紀錄的一輪。")
    parser.add_argument("config", help="這一輪的架構設定檔 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json（主圖由它的 base 與 main 找到）")
    parser.add_argument("--record", required=True, help="架構紀錄 ood-<主題>-architecture.md")
    parser.add_argument("--round", type=int, help="要檢查紀錄的第幾輪；預設最後一輪。回頭重檢較早一輪時，傳入那一輪的設定檔")
    parser.add_argument("--mapping", help="Ⓒ 後半的對照表 ood-<主題>-form.md；Level 0 依賴插件、主圖又有 C# 標記時必填")
    parser.add_argument("--ooa", help="OOA 紀錄 ooa-<主題>.md；有給時檢查設計需求表的每個 S# 都在本輪的方針模擬")
    parser.add_argument("--base", help="第 2 輪起可給：「比對」那一版快照 ood-<主題>-history/主圖/v<k>-<步驟>-第<輪>輪.puml；"
                                       "給了時檢查和它相比改過的類別在變因表都沒有沿用")
    return parser.parse_args()


def find_snapshot(cfg_path: Path, after: bool = False) -> Path | None:
    """資料夾名的 v<n> 對到的快照 ood-<主題>-history/主圖/v<n>-<步驟>-第<輪>輪.puml；after 時找 Ⓓ 直接修後存的 v<n+1>-D-第<輪>輪.puml。"""
    round_ = ld.config_round(cfg_path)
    folder = cfg_path.parent.parent.parent / "主圖"
    if not round_ or not folder.is_dir():
        return None
    wanted = round_[0] + (1 if after else 0)
    found = [p for p in sorted(folder.iterdir()) if (m := ld.SNAPSHOT_RE.match(p.name)) and int(m.group(1)) == wanted
             and (not after or m.group(2) == "D")]
    return found[-1] if found else None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    cfg_path = Path(args.config).resolve()
    for label, value in (("設定檔", args.config), ("架構紀錄", args.record), ("對照表", args.mapping), ("OOA 紀錄", args.ooa),
                         ("--base 快照", args.base)):
        if value and not Path(value).is_file():
            print(f"錯誤：找不到{label} {value}，請確認路徑。", file=sys.stderr)
            return 1
    try:
        config = ld.load_config(cfg_path)
    except ld.InputError as error:
        print(str(error), file=sys.stderr)
        return 1
    raw = config["raw"]
    if "blueprint" in raw and "main" not in raw:
        print("錯誤：設定檔的 blueprint 欄已改名為 main，寫主圖 ood-<主題>.puml；base 寫從本輪資料夾回到需求檔所在資料夾的 \"../../..\"。"
              "欄位的寫法見 templates/architecture-config.json。", file=sys.stderr)
        return 1
    missing = [key for key in REQUIRED if key not in raw]
    if missing:
        print(f"錯誤：設定檔缺少欄位 {missing}。欄位的寫法見 templates/architecture-config.json。", file=sys.stderr)
        return 1
    main_path = (cfg_path.parent / raw["base"]).resolve() / raw["main"]
    if not main_path.is_file():
        print(f"錯誤：找不到主圖 {main_path}。設定檔的 base 要從本輪資料夾回到需求檔所在資料夾（\"../../..\"），main 寫 ood-<主題>.puml。", file=sys.stderr)
        return 1
    rounds = parse_record(Path(args.record))
    target = next((r for r in rounds if r["number"] == args.round), None) if args.round else (rounds[-1] if rounds else None)
    if target is None:
        print(f"錯誤：架構紀錄沒有第 {args.round or 1} 輪。", file=sys.stderr)
        return 1
    by_no = {r["number"]: r for r in rounds}
    warnings = []
    later_same = [r["number"] for r in rounds if r["number"] > target["number"] and r["version"] == target["version"]]
    use_record = not later_same
    if later_same:
        warnings.append(f"第 {target['number']} 輪和第 {later_same[-1]} 輪看的是同一版 v{target['version']}，設定檔已由第 "
                        f"{later_same[-1]} 輪重寫：第 {target['number']} 輪只檢查紀錄的結構，不和設定檔比對")
    snapshot = find_snapshot(cfg_path)
    model = ld.parse_blueprint(main_path)
    main_text = main_path.read_text(encoding="utf-8")
    before_text = snapshot.read_text(encoding="utf-8") if snapshot is not None else None
    if target is not rounds[-1] and snapshot is not None:
        seen = find_snapshot(cfg_path, after=True) or snapshot  # 回頭重檢較早一輪：主圖之後改過，改看那一輪做完時的快照
        if seen.read_text(encoding="utf-8") != main_text:
            model, main_text = ld.parse_blueprint(seen), seen.read_text(encoding="utf-8")
            warnings.append(f"主圖在 {seen.name} 之後改過：第 {target['number']} 輪改以快照 {seen.name} 檢查")
    changed = None
    base_version = None
    if args.base:
        base_path = Path(args.base)
        changed = ld.changed_classes(model, ld.parse_blueprint(base_path))["classes"]
        match = ld.SNAPSHOT_RE.match(base_path.name)
        base_version = int(match.group(1)) if match else None
    mapping = ld.parse_mapping(Path(args.mapping)) if args.mapping else None
    analysis = ld.analyze(model, config, mapping)
    warnings += note_warnings(analysis)
    checks = [
        (1, "主圖的每個類別分進一個模組，紀錄的變因表、模組的結果和設定檔一致", check_modules(analysis, config, target, use_record, by_no)),
        (2, "Level 0 不依賴插件；留下的依賴在設計決定或「沒修好」的耦合有交代", check_level0(analysis, target, use_record, mapping is not None, model)),
        (3, "插件之間沒有循環，被依賴的具體類別不是可增可刪；同一模組的變化方式相同",
         check_plugins(analysis, config, target, use_record, by_no)),
        (4, "pair_owner 照依賴檢查的輸出；extra_relations 是標 [Ⓓ] 的灰色虛線，兩端都在主圖", check_config(config, analysis, model)),
        (5, "紀錄的輪次連續、受檢的一輪結構完整、「產生」寫本輪資料夾、沒通過的列有交代、「直接修」和主圖的 R# 一致；設定檔放在本輪資料夾、資料夾名掛在看的那一版快照上，模組的 title 與 name 排得出檔名",
         check_record(rounds, target, config, cfg_path, use_record, base_version) + check_unfixed_rows(target)
         + check_fixes(target, main_text, before_text) + check_names(config, cfg_path, target, snapshot)
         + check_requirements(target, parse_design_requirements(Path(args.ooa)) if args.ooa else None)),
        (6, "第 2 輪起範圍外的列才沿用：沿用的原列存在且通過，範圍內的類別重判", check_carried(rounds, target, changed)),
    ]
    result = [{"no": no, "check": name, "ok": not problems, "problems": problems} for no, name, problems in checks]
    ok = all(item["ok"] for item in result)
    for warning in warnings:
        print(warning, file=sys.stderr)
    print(f"{len([item for item in result if item['ok']])}/{len(result)} 項通過", file=sys.stderr)
    print(json.dumps({"config": str(cfg_path), "main": str(main_path), "record": args.record, "round": target["number"], "ok": ok,
                      "checks": result, "warnings": warnings}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
