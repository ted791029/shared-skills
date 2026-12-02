# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 OOA＋OOD 迴圈紀錄（ood-<主題>-loop.md）：檔頭與三張表的結構；發現表的輪次連續、每一輪都由前面某個發現送來；
每個發現都有去處（出口代碼取自 rules/baselines/出口表.md、去處在該列允許的去處中、處理於的步驟對得上去處且在後面跑過，
或是狀態寫的下一步；去處是本步繼續時，處理於就是發現它的那一輪）；OOD 每一輪看的是當時最新一版快照；版次表連續、v1 是 OOA 第 1 輪或增量的起點第 0 輪、
上一版是前一個版號、只有 OOA、Ⓑ、Ⓒ 後半產生快照、回報 Ⓒ後-1 的 Ⓒ 後半那一輪才有一版；版次表與掛在版次上的產出和
ood-<主題>-history/ 裡的實際檔案一致（快照在 主圖/、局部圖在 局部圖/、檔名的版號、步驟與輪次對得上、資料夾裡的檔案都列上、
主圖和最新一版快照相同、步驟紀錄有那一輪的節；Ⓒ 前半有衝突的一輪有衝突圖，Ⓓ 每一輪一列連到 局部圖/v<n>-D-第<輪>輪/ 資料夾，
資料夾裡有 architecture.json 與 模組/總覽.mmd：和上一輪 Ⓓ 看同一版、只做確認的一輪可以沒有這一列，
設定檔還有類別沒分進模組、gen_mermaid.py 不產出時可以沒有模組總覽；已記在紀錄裡的舊平鋪 Ⓓ 局部圖 v<n>-D-第<輪>輪-*.mmd 照舊接受）；以及狀態寫結束時，最後一輪 Ⓓ 全部通過、
同一版有一輪 Ⓒ 前半全部沒有衝突且之後沒有新的快照，進行中時下一步是一個還沒處理的發現的處理於；
狀態寫「等待使用者回答：Q#…」時，每個 Q# 都由發現表的某一列帶出或在 OOA 待確認清單上是要問、不在預設表，另寫的下一步同進行中；
以及各步紀錄每一輪「本步的發現」的每個發現類型，都在迴圈紀錄同一輪的發現表裡（改用「分流-」代碼記的列，「發現」要寫出原本回報的代碼）；
以及預設表每一列的 Q# 不重複、發現於是發現表跑過的一輪、狀態只有預設或已解決、四個欄位都有內容、回到哪一步是五個步驟之一，
狀態寫結束時，OOA 待確認清單上還沒解決的每個 Q# 都在預設表裡；
以及排法：迴圈紀錄在 <需求檔資料夾>/ood-<主題>-reference/，需求檔資料夾外層不得留有
ood-<主題>-{refine,forces,form,architecture,loop,review}.md（要移進 reference）。

排法：需求檔資料夾是 reference 的上一層，主圖 ood-<主題>.puml、OOA 紀錄 ooa-<主題>.md 與 ood-<主題>-history/ 在那裡；
Ⓑ、Ⓒ、Ⓓ 的紀錄和迴圈紀錄同在 reference。紀錄裡的連結從 reference 出發：快照與局部圖寫 ../ood-<主題>-history/…，
OOA 紀錄寫 ../ooa-<主題>.md，同在 reference 的紀錄直接寫檔名。"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
BASELINE_PATH = SCRIPT_DIR.parent / "rules" / "baselines" / "出口表.md"

STEPS = ["OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ"]
CONTINUE = "本步繼續"
DESTINATIONS = STEPS + [CONTINUE, "結束", "不用處理"]
STEP_ROUND_RE = re.compile(r"^(OOA|Ⓑ|Ⓒ\s*前半|Ⓒ\s*後半|Ⓓ)\s*第\s*(\d+)\s*輪$")
VERSION_RE = re.compile(r"^v(\d+)$")
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
SECTION_CELL_RE = re.compile(r"^(?:\[[^\]]*\]\(([^)]+)\)|`?([^`\s]+)`?)\s*第\s*(\d+)\s*輪$")
STATUS_END_RE = re.compile(r"^結束，最終版\s*(v\d+)$")
STATUS_RUNNING_RE = re.compile(r"^進行中，下一步：\s*(.+)$")
# 停下來等使用者回答（提問判準 Rule 1）：Q# 用、分隔；知道答案後要接的那一輪時另寫「；下一步：<步驟> 第 <n> 輪」
STATUS_WAIT_RE = re.compile(r"^等待使用者回答：\s*(Q\d+(?:\s*[、,，]\s*Q\d+)*)\s*(?:[；;]\s*下一步：\s*(.+))?$")
QUESTION_ID_RE = re.compile(r"(?<![A-Za-z0-9])Q\d+(?![0-9])")
CLASS_DECL_RE = re.compile(r"^\s*(?:abstract\s+class|class|interface|enum|abstract)\s+(\w+)")
RECORD_SUFFIX = {"Ⓑ": "refine", "Ⓒ 前半": "forces", "Ⓒ 後半": "form", "Ⓓ": "architecture"}
SNAPSHOT_STEP = {"起點": "起點", "OOA": "OOA", "Ⓑ": "B", "Ⓒ 後半": "C後"}          # 版本判準 Rule 1：改主圖、存快照的步驟
LOCAL_STEP = {"C前": "Ⓒ 前半", "D": "Ⓓ"}                              # 版本判準 Rule 3：局部圖的步驟代號
SNAPSHOT_RE = re.compile(r"^v(\d+)-(起點|OOA|B|C後)-第(\d+)輪\.puml$")
LOCAL_RE = re.compile(r"^v(\d+)-(C前|D)-第(\d+)輪-(.+)$")
LOCAL_KINDS = {"C前": re.compile(r"^衝突\d+\.puml$"),
               "D": re.compile(r"^(architecture\.json|模組總覽\.mmd|模組\d+-.+\.mmd)$")}   # D：舊的平鋪檔，只為已記在紀錄裡的輪次認得
ROUND_DIR_RE = re.compile(r"^v(\d+)-D-第(\d+)輪$")                 # 版本判準 Rule 3：每一輪 Ⓓ 一個資料夾
VERSION_HEADERS = ["版次", "快照", "由哪一步產生", "上一版", "改了什麼", "紀錄在哪一節"]
ATTACHED_HEADERS = ["版次", "檔案", "由哪一步產生", "紀錄在哪一節"]
FINDING_HEADERS = ["#", "發現於", "看的是", "發現", "出處", "出口", "去處", "處理於"]
PRESET_HEADERS = ["Q#", "發現於", "原文", "狀態", "預設", "另一個答案會改什麼", "回到哪一步"]
PRESET_STATES = ["預設", "已解決"]
QUESTION_RE = re.compile(r"^Q\d+$")
STEP_FINDING_HEADERS = ["發現", "發現類型"]
STEP_FINDING_TITLE = "### 本步的發現"
ROUND_HEADING_RE = re.compile(r"^##\s.*第\s*(\d+)\s*輪")
EXCLUSIVE = {"Ⓒ前-3": "Ⓓ", "Ⓓ-1": "結束"}
FORM_DONE = "Ⓒ後-1"     # Ⓒ 後半改了主圖、存快照時回報的代碼（圖改完）
BASELINE_COLUMNS = ["代碼", "發現於", "去處"]
TABLES = {"版次表": VERSION_HEADERS, "掛在版次上的產出": ATTACHED_HEADERS, "發現表": FINDING_HEADERS, "預設表": PRESET_HEADERS}
NO_HANDLER = "—"
REFERENCE_SUFFIXES = ["refine", "forces", "form", "architecture", "loop", "review"]   # 放在 ood-<主題>-reference/ 的紀錄


def split_row(line: str) -> list[str]:
    body = line.strip().replace("\\|", "\u0000")
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [cell.strip().replace("\u0000", "|") for cell in body.split("|")]


START = ("起點", 0)                                                 # 版本判準 Rule 1：增量時呼叫者給的既有主圖存成 v1
START_RE = re.compile(r"^起點\s*第\s*0\s*輪$")


def version_key(text: str):
    """版次表「由哪一步產生」的步驟與輪次：除了發現表的步驟，另接受增量的起點第 0 輪。"""
    return START if START_RE.match(text.strip()) else parse_step_round(text)


def parse_step_round(text: str):
    match = STEP_ROUND_RE.match(text.strip())
    if not match:
        return None
    step = re.sub(r"\s+", " ", match.group(1)).replace("Ⓒ前半", "Ⓒ 前半").replace("Ⓒ後半", "Ⓒ 後半")
    return step, int(match.group(2))


def round_name(step: str, number: int) -> str:
    return f"{step}{'' if step.startswith('Ⓒ') else ' '}第 {number} 輪"


def link_target(cell: str) -> str:
    match = LINK_RE.search(cell)
    return (match.group(2) if match else cell).strip().strip("`")


def has_link(cell: str) -> bool:
    return LINK_RE.search(cell) is not None


def parse_baseline() -> dict:
    if not BASELINE_PATH.is_file():
        raise FileNotFoundError(f"找不到出口表 {BASELINE_PATH}。請確認 ooad skill 的 rules/baselines/出口表.md 存在。")
    codes, columns = {}, None
    for line in BASELINE_PATH.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cells = split_row(line)
        if columns is None:
            # 依表頭名稱找欄，出口表增刪欄位時不必改這裡
            if not set(BASELINE_COLUMNS) <= set(cells):
                raise ValueError(f"出口表 {BASELINE_PATH} 的表頭是 {cells}，缺少 {'、'.join(c for c in BASELINE_COLUMNS if c not in cells)} 欄。"
                                 f"請確認 rules/baselines/出口表.md 的表頭含 {'、'.join(BASELINE_COLUMNS)}。")
            columns = {name: cells.index(name) for name in BASELINE_COLUMNS}
            continue
        if len(cells) <= max(columns.values()):
            continue
        codes[cells[columns["代碼"]]] = {"step": cells[columns["發現於"]],
                                         "destinations": [d.strip() for d in cells[columns["去處"]].split("、")]}
    return codes


def parse_record(text: str):
    header, tables, problems = {}, {name: None for name in TABLES}, []
    current = None
    for no, line in enumerate(text.splitlines(), start=1):
        heading = re.match(r"^##\s+(.+?)\s*$", line)
        if heading:
            current = heading.group(1) if heading.group(1) in TABLES else None
            if current:
                tables[current] = {"header": None, "rows": []}
            continue
        bullet = re.match(r"^-\s*(主題|需求|主圖|OOA|狀態)：\s*(.*)$", line)
        if bullet and current is None:
            header[bullet.group(1)] = bullet.group(2).strip()
            continue
        if current and line.startswith("|"):
            if re.match(r"^\|\s*-", line):
                continue
            cells = split_row(line)
            table = tables[current]
            if table["header"] is None:
                table["header"] = cells
            else:
                table["rows"].append({"line": no, "cells": cells})
    return header, tables, problems


def step_findings(text: str, number: int):
    """回傳某一輪「本步的發現」表的 [(行號, 發現類型)]；找不到那一輪或那張表時回傳 None。"""
    in_round, in_table, header, rows = False, False, None, None
    for no, line in enumerate(text.splitlines(), start=1):
        heading = ROUND_HEADING_RE.match(line)
        if heading:
            if in_round:
                break
            in_round = int(heading.group(1)) == number
            continue
        if not in_round:
            continue
        if line.startswith("#"):
            in_table = line.strip() == STEP_FINDING_TITLE
            if in_table:
                rows, header = [], None
            continue
        if in_table and line.startswith("|") and not re.match(r"^\|\s*-", line):
            cells = split_row(line)
            if header is None:
                header = cells
                if header != STEP_FINDING_HEADERS:
                    return None
            elif len(cells) >= 2 and cells[1].strip("`"):
                rows.append((no, cells[1].strip("`")))
    return rows


class Checker:
    def __init__(self, record: Path, codes: dict):
        self.record = record
        self.codes = codes
        self.text = record.read_text(encoding="utf-8")
        self.header, self.tables, _ = parse_record(self.text)
        self.topic = self.header.get("主題", "")
        if not self.topic and (match := re.match(r"^ood-(.+)-loop\.md$", record.name)):
            self.topic = match.group(1)
        # 排法：迴圈紀錄在 ood-<主題>-reference/，需求檔資料夾是它的上一層；放錯位置時以紀錄所在的資料夾當需求檔資料夾，
        # 讓其他檢查照舊指出缺的檔案
        self.ref_name = f"ood-{self.topic}-reference"
        parent = record.absolute().parent
        self.in_reference = parent.name == self.ref_name
        self.outer = parent.parent if self.in_reference else parent
        self.ref = parent if self.in_reference else parent / self.ref_name
        self.base = parent        # 紀錄裡的連結從迴圈紀錄所在的資料夾出發
        self.findings, self.versions, self.attached, self.presets = [], [], [], []
        self.rounds = []          # 依第一次出現的順序：(step, n)
        self.round_rows = {}      # (step, n) -> [finding]
        self.status = None        # ("結束", "v4")、("進行中", (step, n)) 或 ("等待", (step, n) 或 None, [Q#…])

    def _outer_rel(self, target: str) -> str:
        """連結指到的檔案相對於需求檔資料夾的路徑（用 / 分隔）；指到需求檔資料夾外時原樣回傳。"""
        path = Path(os.path.normpath(self.base / target))
        try:
            return path.relative_to(Path(os.path.normpath(self.outer))).as_posix()
        except ValueError:
            return Path(target).as_posix()

    # 1
    def check_structure(self) -> list[str]:
        problems = []
        for key in ("主題", "需求", "主圖", "OOA", "狀態"):
            if not self.header.get(key):
                problems.append(f"檔頭缺少「- {key}：…」。依 templates/loop-record.md 在標題下補上。")
        status = self.header.get("狀態", "")
        if STATUS_END_RE.match(status):
            self.status = ("結束", STATUS_END_RE.match(status).group(1))
        elif STATUS_RUNNING_RE.match(status):
            nxt = parse_step_round(STATUS_RUNNING_RE.match(status).group(1))
            if nxt:
                self.status = ("進行中", nxt)
            else:
                problems.append(f"狀態的下一步「{STATUS_RUNNING_RE.match(status).group(1)}」不是「<步驟> 第 <n> 輪」。")
        elif STATUS_WAIT_RE.match(status):
            match = STATUS_WAIT_RE.match(status)
            qids = [q.strip() for q in re.split(r"[、,，]", match.group(1))]
            nxt = parse_step_round(match.group(2)) if match.group(2) else None
            if match.group(2) and nxt is None:
                problems.append(f"狀態的下一步「{match.group(2)}」不是「<步驟> 第 <n> 輪」。")
            self.status = ("等待", nxt, qids)
        elif status:
            problems.append(f"狀態「{status}」認不得。只能寫「結束，最終版 v<n>」、「進行中，下一步：<步驟> 第 <n> 輪」"
                            "或「等待使用者回答：Q<n>、…」（知道答案後要接哪一輪時另加「；下一步：<步驟> 第 <n> 輪」）。")
        for name, headers in TABLES.items():
            table = self.tables[name]
            if table is None:
                problems.append(f"缺少「## {name}」。四張表都要在，沒有內容時保留表頭（可用 append_loop.py 補上）。")
                continue
            if table["header"] != headers:
                problems.append(f"「{name}」的表頭是 {table['header']}，應為 {headers}。")
                continue
            for row in table["rows"]:
                if len(row["cells"]) != len(headers):
                    problems.append(f"第 {row['line']} 行：「{name}」這一列有 {len(row['cells'])} 欄，應為 {len(headers)} 欄。")
                    continue
                item = dict(zip(headers, row["cells"]))
                item["line"] = row["line"]
                {"版次表": self.versions, "掛在版次上的產出": self.attached, "發現表": self.findings, "預設表": self.presets}[name].append(item)
        return problems

    # 2
    def check_rounds(self) -> list[str]:
        problems = []
        last_key, seen_numbers = None, {step: 0 for step in STEPS}
        for index, item in enumerate(self.findings):
            item["index"] = index
            if item["#"] != str(index + 1):
                problems.append(f"第 {item['line']} 行：編號是 {item['#']}，應為 {index + 1}。發現的編號從 1 接續，不重排、不跳號。")
            key = parse_step_round(item["發現於"])
            item["round"] = key
            if key is None:
                problems.append(f"第 {item['line']} 行：發現於「{item['發現於']}」不是「<步驟> 第 <n> 輪」，步驟只能是 {'、'.join(STEPS)}。")
                continue
            if key != last_key:
                if key in self.round_rows:
                    problems.append(f"第 {item['line']} 行：{round_name(*key)} 的列沒有排在一起。同一輪回報的發現要連續記錄。")
                else:
                    step, number = key
                    if number != seen_numbers[step] + 1:
                        problems.append(f"第 {item['line']} 行：{round_name(*key)} 之前的 {step} 是第 {seen_numbers[step]} 輪。每一步的輪次從 1 連續遞增。")
                    seen_numbers[step] = max(seen_numbers[step], number)
                    self.rounds.append(key)
                    self.round_rows[key] = []
            self.round_rows.setdefault(key, []).append(item)
            last_key = key
        starts_from_given = bool(self.versions) and version_key(self.versions[0]["由哪一步產生"]) == START
        if self.rounds and self.rounds[0] != ("OOA", 1) and not starts_from_given:
            problems.append(f"發現表的第一輪是 {round_name(*self.rounds[0])}，應為 OOA 第 1 輪（增量從起點開始時除外）。依委派判準 Rule 3 從 OOA 第 1 輪記起。")
        for key in self.rounds:
            looked = {row["看的是"] for row in self.round_rows[key]}
            if len(looked) > 1:
                problems.append(f"{round_name(*key)} 的「看的是」不一致：{sorted(looked)}。同一輪只看一份底圖。")
        for position, key in enumerate(self.rounds[1:], start=1):
            first = self.round_rows[key][0]["index"]
            senders = [f for f in self.findings[:first] if parse_step_round(f["處理於"]) == key]
            if not senders:
                problems.append(f"{round_name(*key)} 沒有任何前面的發現把它寫在「處理於」。每一輪都要由一個發現送來，才知道為什麼跑這一輪。")
        return problems

    # 3
    def check_destinations(self) -> list[str]:
        problems = []
        for item in self.findings:
            where = f"第 {item['line']} 行（#{item['#']}）"
            code, dest, handler = item["出口"], item["去處"], item["處理於"]
            if dest not in DESTINATIONS:
                problems.append(f"{where}：去處「{dest}」認不得。只能是 {'、'.join(DESTINATIONS)}。")
                continue
            if not item["發現"] or item["發現"] == NO_HANDLER:
                problems.append(f"{where}：「發現」是空的。寫出這一步回報了什麼。")
            if dest == "不用處理":
                if code != NO_HANDLER and code not in EXCLUSIVE:
                    problems.append(f"{where}：去處是不用處理，出口卻是「{code}」。依出口與分流判準 Rule 4 寫出口。")
                if not item["出處"] or item["出處"] == NO_HANDLER:
                    problems.append(f"{where}：去處是不用處理，「出處」卻是空的或「—」。依出口與分流判準 Rule 4 寫出處。")
            elif code == "使用者":
                if "使用者" not in item["出處"]:
                    problems.append(f"{where}：出口是使用者，「出處」是「{item['出處']}」。依出口與分流判準 Rule 5 寫「使用者（日期）」。")
                if dest in ("結束", "不用處理"):
                    problems.append(f"{where}：出口是使用者，去處卻是「{dest}」。依出口與分流判準 Rule 5 與停止判準 Rule 3 寫使用者決定走的那一步。")
            elif code not in self.codes:
                problems.append(f"{where}：出口「{code}」不在 rules/baselines/出口表.md。依出口與分流判準 Rule 1 選出口表的一個代碼。")
            else:
                spec = self.codes[code]
                step = item["round"][0] if item["round"] else None
                if spec["step"] != "任何一步" and step and spec["step"] != step:
                    problems.append(f"{where}：出口 {code} 的發現於是 {spec['step']}，這一列發現於 {step}。依出口與分流判準 Rule 1 改用對得上的代碼。")
                if dest not in spec["destinations"]:
                    problems.append(f"{where}：出口 {code} 的去處只能是 {'、'.join(spec['destinations'])}，這一列寫「{dest}」。依出口與分流判準 Rule 1 修正。")
            problems.extend(self._check_handler(item, where, dest, handler))
        return problems

    def _paused(self, key) -> bool:
        """這一輪停在半路：狀態是進行中或等待，下一步就是這一輪（去處是本步繼續的發現還沒處理）。"""
        return self.status is not None and self.status[0] in ("進行中", "等待") and self.status[1] == key

    def _check_handler(self, item, where, dest, handler) -> list[str]:
        if dest in ("結束", "不用處理"):
            return [] if handler == NO_HANDLER else [f"{where}：去處是{dest}，處理於卻是「{handler}」，應為「—」。見出口與分流判準 Rule 2。"]
        key = parse_step_round(handler)
        if key is None:
            return [f"{where}：處理於「{handler}」不是「<步驟> 第 <n> 輪」。依出口與分流判準 Rule 2 寫處理它的那一輪。"]
        if dest == CONTINUE:
            if item["round"] and key != item["round"]:
                return [f"{where}：去處是本步繼續，處理於是 {round_name(*key)}，應為發現它的 {round_name(*item['round'])}。"
                        f"見出口與分流判準 Rule 2、Rule 6。"]
            if self._paused(key):
                item["pending"] = key
            return []
        problems = []
        if key[0] != dest:
            problems.append(f"{where}：去處是 {dest}，處理於卻是 {round_name(*key)}。依出口與分流判準 Rule 2 寫 {dest} 的那一輪。")
        if key in self.round_rows:
            if self.round_rows[key][0]["index"] <= item["index"]:
                problems.append(f"{where}：處理於 {round_name(*key)} 在這個發現之前或同一輪就跑過了。依出口與分流判準 Rule 2 寫之後處理它的那一輪。")
        else:
            item["pending"] = key
            if self.status is None or self.status[0] not in ("進行中", "等待"):
                problems.append(f"{where}：處理於 {round_name(*key)} 還沒有跑（發現表沒有它的列），狀態卻不是進行中。跑完那一輪，或依委派判準 Rule 4 把狀態改成「進行中，下一步：…」。")
            else:
                step, number = key
                done = max((n for s, n in self.rounds if s == step), default=0)
                if number != done + 1:
                    problems.append(f"{where}：{step} 目前跑到第 {done} 輪，還沒跑的處理於應為第 {done + 1} 輪，不是第 {number} 輪。")
        return problems

    # 4
    def check_looked_at(self) -> list[str]:
        problems = []
        producers = {}
        for version in self.versions:
            key = version_key(version["由哪一步產生"])
            if key:
                producers.setdefault(key, []).append(version["版次"])
        current = "v1" if START in producers else None
        for key in self.rounds:
            step, number = key
            looked = self.round_rows[key][0]["看的是"]
            if step != "OOA":
                if current is None:
                    problems.append(f"{round_name(*key)} 在還沒有任何快照時就跑了。見版本判準 Rule 1：v1 由 OOA 第 1 輪建立主圖時存。")
                elif looked != current:
                    problems.append(f"{round_name(*key)} 看的是 {looked}，當時最新一版快照是 {current}。見委派判準 Rule 1。")
            for produced in producers.get(key, []):
                current = produced
        return problems

    # 5
    def check_versions(self) -> list[str]:
        problems = []
        produced_by = {}
        for index, version in enumerate(self.versions, start=1):
            where = f"第 {version['line']} 行（{version['版次']}）"
            if version["版次"] != f"v{index}":
                problems.append(f"{where}：版次應為 v{index}。見版本判準 Rule 2。")
            expected_prev = "無" if index == 1 else f"v{index - 1}"
            if version["上一版"] != expected_prev:
                problems.append(f"{where}：上一版是「{version['上一版']}」，應為「{expected_prev}」。見版本判準 Rule 2。")
            if not version["改了什麼"] or version["改了什麼"] == NO_HANDLER:
                problems.append(f"{where}：「改了什麼」是空的。寫出這一版補的句子、R# 或 C#。")
            key = version_key(version["由哪一步產生"])
            if key == START:
                if index != 1:
                    problems.append(f"{where}：起點只能是 v1（增量開始時呼叫者給的既有主圖）。見版本判準 Rule 1。")
                produced_by[key] = version["版次"]
                continue
            if key is None or key[0] not in SNAPSHOT_STEP:
                problems.append(f"{where}：由哪一步產生「{version['由哪一步產生']}」不是起點第 0 輪，或 OOA、Ⓑ、Ⓒ 後半的「<步驟> 第 <n> 輪」；"
                                "Ⓒ 前半與 Ⓓ 不改主圖、不存快照。見版本判準 Rule 1、Rule 2。")
                continue
            if index == 1 and key != ("OOA", 1):
                problems.append(f"{where}：v1 由 {round_name(*key)} 產生，應為 OOA 第 1 輪或起點第 0 輪。見版本判準 Rule 1。")
            if key in produced_by:
                problems.append(f"{where}：{round_name(*key)} 存了兩版（{produced_by[key]}、{version['版次']}）。見版本判準 Rule 2：同一步同一輪再存時覆寫那一版。")
            produced_by[key] = version["版次"]
            if key not in self.round_rows:
                problems.append(f"{where}：發現表沒有 {round_name(*key)}。存了快照的那一輪也要記它的出口，見出口與分流判準 Rule 1。")
            elif key[0] != "OOA" and self.round_rows[key][0]["看的是"] != expected_prev:
                problems.append(f"{where}：{round_name(*key)} 看的是 {self.round_rows[key][0]['看的是']}，和這一版的上一版 {expected_prev} 不同。見版本判準 Rule 1、Rule 2。")
            problems.extend(self._check_section(where, version["紀錄在哪一節"], key))
        for key in self.rounds:
            if key[0] != "Ⓒ 後半":
                continue
            # 版本判準 Rule 1：只有改了主圖（回報 Ⓒ後-1）的 Ⓒ 後半那一輪 +1
            saved = any(row["出口"] == FORM_DONE for row in self.round_rows[key])
            if saved and key not in produced_by:
                problems.append(f"{round_name(*key)} 回報 {FORM_DONE}，版次表卻沒有它存的快照。見版本判準 Rule 1。")
            elif not saved and key in produced_by:
                problems.append(f"{round_name(*key)} 沒有回報 {FORM_DONE}，版次表卻有它存的 {produced_by[key]}。見版本判準 Rule 1。")
        return problems

    def _check_section(self, where: str, cell: str, key) -> list[str]:
        match = SECTION_CELL_RE.match(cell.strip())
        if not match:
            return [f"{where}：紀錄在哪一節「{cell}」要寫成「[<紀錄檔>](…) 第 <n> 輪」。"]
        file_name, number = (match.group(1) or match.group(2)), int(match.group(3))
        is_link = match.group(1) is not None
        problems = []
        is_ooa = (bool(key) and key[0] == "OOA") or Path(file_name).name.startswith("ooa-")
        if key and (key[0] in RECORD_SUFFIX or key[0] == "OOA"):
            expected = f"ooa-{self.topic}.md" if key[0] == "OOA" else f"ood-{self.topic}-{RECORD_SUFFIX[key[0]]}.md"
            expected_target = f"../{expected}" if key[0] == "OOA" else expected
            if Path(file_name).name != expected:
                problems.append(f"{where}：{key[0]} 的紀錄檔應為 {expected}，不是 {file_name}。")
            elif is_link and file_name != expected_target:
                problems.append(f"{where}：連結寫 {file_name}，應為 {expected_target}。連結從 {self.ref_name}/ 出發："
                                "OOA 紀錄在需求檔資料夾，寫 ../ooa-<主題>.md；Ⓑ、Ⓒ、Ⓓ 的紀錄和迴圈紀錄同在 reference，直接寫檔名。")
            if number != key[1]:
                problems.append(f"{where}：紀錄寫第 {number} 輪，產生它的是 {round_name(*key)}。")
        if is_link:
            path = self.base / file_name
        else:
            path = (self.outer if is_ooa else self.ref) / Path(file_name).name
        if not path.is_file():
            where_from = f"相對於迴圈紀錄所在的 {self.base.name}/" if is_link else ("需求檔資料夾" if is_ooa else f"{self.ref_name}/")
            problems.append(f"{where}：找不到紀錄檔 {file_name}（{where_from}）。")
        elif not is_ooa and not re.search(rf"^#+\s.*第\s*{number}\s*輪", path.read_text(encoding="utf-8"), re.M):
            problems.append(f"{where}：{file_name} 沒有「第 {number} 輪」的節。各步的紀錄依輪次分節。")
        return problems

    # 6
    def check_files(self) -> list[str]:
        problems = []
        history = f"ood-{self.topic}-history"
        main_name = f"ood-{self.topic}.puml"
        main_path = self.outer / main_name
        local = f"../{history}"           # 快照與局部圖的連結從 reference 出發
        if link_target(self.header.get("主圖", "")) not in ("", main_name, f"../{main_name}"):
            problems.append(f"檔頭的主圖是「{self.header.get('主圖')}」，應為 {main_name}（不帶版本或階段）。見版本判準 Rule 1。")
        if not main_path.is_file():
            problems.append(f"找不到主圖 {main_name}。主圖由 OOA 第 1 輪建立，放在需求檔旁。見版本判準 Rule 1。")
        else:
            first = next((l.strip() for l in main_path.read_text(encoding="utf-8").splitlines() if l.strip()), "")
            if first != f"@startuml ood-{self.topic}":
                problems.append(f"{main_name} 的第一行是「{first}」，應為「@startuml ood-{self.topic}」。見版本判準 Rule 1。")
        listed = set()
        latest_path = None
        for version in self.versions:
            where = f"第 {version['line']} 行（{version['版次']}）"
            name = link_target(version["快照"])
            listed.add(self._outer_rel(name))
            path = self.base / name
            key = version_key(version["由哪一步產生"])
            match = SNAPSHOT_RE.match(Path(name).name)
            if Path(name).parent.as_posix() != f"{local}/主圖" or not match:
                problems.append(f"{where}：快照連結 {name} 應為 {local}/主圖/v<n>-<起點|OOA|B|C後>-第<輪>輪.puml"
                                f"（連結從 {self.ref_name}/ 出發）。見版本判準 Rule 1。")
            else:
                if f"v{match.group(1)}" != version["版次"]:
                    problems.append(f"{where}：{Path(name).name} 的版號和這一列的版次 {version['版次']} 不同。見版本判準 Rule 2。")
                if key and key[0] in SNAPSHOT_STEP and (match.group(2), int(match.group(3))) != (SNAPSHOT_STEP[key[0]], key[1]):
                    problems.append(f"{where}：{Path(name).name} 的步驟與輪次和「{version['由哪一步產生']}」對不上，"
                                    f"應為 {version['版次']}-{SNAPSHOT_STEP[key[0]]}-第{key[1]}輪.puml。見版本判準 Rule 1。")
            if not path.is_file():
                problems.append(f"{where}：找不到 {name}。快照由改主圖的步驟用 save_snapshot.py 存，見版本判準 Rule 1。")
                continue
            latest_path = path
            first = next((l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()), "")
            if first != f"@startuml ood-{self.topic}":
                problems.append(f"{where}：{name} 的第一行是「{first}」，應為「@startuml ood-{self.topic}」（快照是主圖的複本）。")
        if latest_path and main_path.is_file() and latest_path.read_bytes() != main_path.read_bytes():
            problems.append(f"{main_name} 和最新一版快照 {latest_path.name} 不同：改了主圖的步驟做完要用 save_snapshot.py 存一版，"
                            "並把它記進版次表。見版本判準 Rule 1。")
        attached_rounds = {}
        version_names = {v["版次"] for v in self.versions}
        for item in self.attached:
            where = f"第 {item['line']} 行（{item['版次']}）"
            name = link_target(item["檔案"])
            listed.add(self._outer_rel(name))
            key = parse_step_round(item["由哪一步產生"])
            if item["版次"] not in version_names:
                problems.append(f"{where}：版次 {item['版次']} 不在版次表。")
            folder_match = ROUND_DIR_RE.match(Path(name).name)
            match = LOCAL_RE.match(Path(name).name)
            if folder_match and Path(name).parent.as_posix() == f"{local}/局部圖":
                if f"v{folder_match.group(1)}" != item["版次"]:
                    problems.append(f"{where}：{Path(name).name}/ 的版號和這一列的版次 {item['版次']} 不同。見版本判準 Rule 3。")
                if key and (key[0], key[1]) != ("Ⓓ", int(folder_match.group(2))):
                    problems.append(f"{where}：{Path(name).name}/ 應由 Ⓓ 第 {folder_match.group(2)} 輪產生，不是「{item['由哪一步產生']}」。見版本判準 Rule 3。")
            elif Path(name).parent.as_posix() != f"{local}/局部圖" or not match or not LOCAL_KINDS[match.group(2)].match(match.group(4)):
                problems.append(f"{where}：{name} 應為 {local}/局部圖/ 底下的 v<n>-C前-第<輪>輪-衝突<k>.puml，"
                                f"或 Ⓓ 那一輪的資料夾 v<n>-D-第<輪>輪/（連結從 {self.ref_name}/ 出發）。見版本判準 Rule 3。")
            else:
                if f"v{match.group(1)}" != item["版次"]:
                    problems.append(f"{where}：{Path(name).name} 的版號和這一列的版次 {item['版次']} 不同。見版本判準 Rule 3。")
                expected_step = LOCAL_STEP[match.group(2)]
                if key and (key[0], key[1]) != (expected_step, int(match.group(3))):
                    problems.append(f"{where}：{Path(name).name} 應由 {expected_step} 第 {match.group(3)} 輪產生，不是「{item['由哪一步產生']}」。見版本判準 Rule 3。")
            if key is None:
                problems.append(f"{where}：由哪一步產生「{item['由哪一步產生']}」不是「<步驟> 第 <n> 輪」。")
            else:
                attached_rounds.setdefault(key, []).append(Path(os.path.normpath(self.base / name)))
                if key not in self.round_rows:
                    problems.append(f"{where}：發現表沒有 {round_name(*key)}。")
                elif self.round_rows[key][0]["看的是"] != item["版次"]:
                    problems.append(f"{where}：{round_name(*key)} 看的是 {self.round_rows[key][0]['看的是']}，產出卻掛在 {item['版次']}。")
            target = self.base / name
            if not (target.is_dir() if folder_match else target.is_file()):
                problems.append(f"{where}：找不到 {name}（相對於迴圈紀錄所在的 {self.base.name}/）。")
            problems.extend(self._check_section(where, item["紀錄在哪一節"], key))
        for key in self.rounds:
            codes = {row["出口"] for row in self.round_rows[key]}
            names = attached_rounds.get(key, [])
            if key[0] == "Ⓒ 前半" and "Ⓒ前-1" in codes and not any(re.search(r"-衝突\d+\.puml$", n.name) for n in names):
                problems.append(f"{round_name(*key)} 有衝突，「掛在版次上的產出」卻沒有 {history}/局部圖/v<n>-C前-第{key[1]}輪-衝突<k>.puml"
                                "（每組衝突一張，每張一列）。見版本判準 Rule 3。")
            if key[0] == "Ⓓ":
                if self._paused(key) or (not names and self._d_confirm_only(key)):
                    continue
                folders = [n for n in names if ROUND_DIR_RE.match(n.name) and n.is_dir()]
                config = (folders[0] / "architecture.json" if folders
                          else next((n for n in names if n.name.endswith("-architecture.json")), None))
                if config is None or not config.is_file():
                    problems.append(f"{round_name(*key)} 沒有掛 {history}/局部圖/v<n>-D-第{key[1]}輪/ 資料夾，或資料夾裡沒有 architecture.json；Ⓓ 每一輪都有"
                                    "（和上一輪 Ⓓ 看同一版、只做確認而沒有產出的一輪除外）。見版本判準 Rule 3。")
                elif not ((folders[0] / "模組" / "總覽.mmd").is_file() if folders else any(n.name.endswith("-模組總覽.mmd") for n in names)):
                    unplaced = self._unplaced_classes(key, config)
                    if unplaced is None or not unplaced:
                        problems.append(f"{round_name(*key)} 的資料夾沒有 模組/總覽.mmd；設定檔分完所有類別時 Ⓓ 每一輪都以 gen_mermaid.py 產生"
                                        "（還有類別沒分進模組、gen_mermaid.py 不產出時除外）。見版本判準 Rule 3。")
        for sub in ("主圖", "局部圖"):
            folder = self.outer / history / sub
            if not folder.is_dir():
                continue
            for path in sorted(folder.iterdir()):
                rel = f"{history}/{sub}/{path.name}"
                if (path.is_file() or (sub == "局部圖" and ROUND_DIR_RE.match(path.name))) and rel not in listed:
                    problems.append(f"{rel} 在歷史資料夾裡，卻沒有列在版次表或掛在版次上的產出。把產生它的那一輪記進迴圈紀錄，見版本判準 Rule 2、Rule 3。")
        old_re = re.compile(rf"^(ood-{re.escape(self.topic)}-v\d+.*|ooa-{re.escape(self.topic)}\.puml)$")
        for path in sorted(self.outer.iterdir()):
            if path.is_file() and old_re.match(path.name):
                problems.append(f"{path.name} 是舊的檔名（分版另存的藍圖、OOA 類別圖或掛在需求檔旁的產出），已不再產生；"
                                f"主圖只有 {main_name}，快照與局部圖放在 {history}/。見版本判準 Rule 1、Rule 3。")
        return problems

    def _d_confirm_only(self, key) -> bool:
        """這一輪 Ⓓ 和上一輪 Ⓓ 看同一版：主圖沒變，只做確認，設定檔與模組圖和上一輪相同，不必再掛一份。"""
        earlier = [k for k in self.rounds if k[0] == "Ⓓ" and k[1] < key[1]]
        return bool(earlier) and self.round_rows[earlier[-1]][0]["看的是"] == self.round_rows[key][0]["看的是"]

    def _unplaced_classes(self, key, config_path: Path):
        """這一輪 Ⓓ 看的那一版快照裡、設定檔沒有分進任何模組的類別；讀不到快照或設定檔時回傳 None。"""
        looked = self.round_rows[key][0]["看的是"]
        version = next((v for v in self.versions if v["版次"] == looked), None)
        if version is None or not config_path.is_file():
            return None
        snapshot = self.base / link_target(version["快照"])
        if not snapshot.is_file():
            return None
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            placed = {c for module in config.get("modules", []) for c in module.get("classes", [])}
        except (json.JSONDecodeError, AttributeError, TypeError):
            return None
        declared = {m.group(1) for line in snapshot.read_text(encoding="utf-8").splitlines() if (m := CLASS_DECL_RE.match(line))}
        return sorted(declared - placed)

    # 10
    def check_layout(self) -> list[str]:
        problems = []
        if not self.in_reference:
            problems.append(f"迴圈紀錄在 {self.base}，應在需求檔旁的 {self.ref_name}/ 裡（{self.ref_name}/{self.record.name}）。"
                            f"把 ood-{self.topic}-{{{','.join(REFERENCE_SUFFIXES)}}}.md 移進 {self.ref_name}/，並把紀錄裡的連結改成從那裡出發。")
        for suffix in REFERENCE_SUFFIXES:
            name = f"ood-{self.topic}-{suffix}.md"
            if (self.outer / name).is_file():
                both = (f"{self.ref_name}/ 裡也有 {name}，比對兩份後只留一份在 {self.ref_name}/。" if (self.ref / name).is_file()
                        else f"把它移進 {self.ref_name}/{name}，並把裡面的連結改成從 {self.ref_name}/ 出發。")
                problems.append(f"需求檔資料夾外層還有 {name}：Ⓑ、Ⓒ、Ⓓ 的紀錄、迴圈紀錄與審查摘要都放在 {self.ref_name}/，"
                                f"外層只放需求原文、主圖、OOA 紀錄、架構設定檔與 模組/、ood-{self.topic}-history/、{self.ref_name}/ 三個資料夾。{both}")
        return problems

    # 7
    def check_stop(self) -> list[str]:
        problems = []
        for key in self.rounds:
            codes = [row["出口"] for row in self.round_rows[key] if row["去處"] not in ("不用處理", CONTINUE)]
            others = sorted({c for c in codes if c not in EXCLUSIVE})
            for row in self.round_rows[key]:
                code, dest = row["出口"], row["去處"]
                if code not in EXCLUSIVE:
                    continue
                if others and dest != "不用處理":
                    problems.append(f"第 {row['line']} 行：{round_name(*key)} 回報 {code}，同一輪還有其他要處理的發現 {others}，"
                                    f"去處卻是「{dest}」。見停止判準 Rule 1。")
                elif not others and dest != EXCLUSIVE[code]:
                    problems.append(f"第 {row['line']} 行：{round_name(*key)} 只回報 {code}，去處應為 {EXCLUSIVE[code]}，不是「{dest}」。見停止判準 Rule 1。")
        if self.status is None:
            return problems
        latest = self.versions[-1]["版次"] if self.versions else None
        pending = [f for f in self.findings if f.get("pending")]
        if self.status[0] == "結束":
            final = self.status[1]
            if final != latest:
                problems.append(f"狀態寫最終版 {final}，版次表最後一版是 {latest}。見停止判準 Rule 3。")
            if pending:
                problems.append(f"狀態是結束，還有沒處理的發現：{', '.join('#' + f['#'] for f in pending)}。見停止判準 Rule 3。")
            if not self.rounds or self.rounds[-1][0] != "Ⓓ":
                problems.append("狀態是結束，發現表的最後一輪卻不是 Ⓓ。見停止判準 Rule 3。")
            else:
                last = self.rounds[-1]
                rows = self.round_rows[last]
                if not any(r["出口"] == "Ⓓ-1" for r in rows):
                    problems.append(f"狀態是結束，{round_name(*last)} 卻沒有 Ⓓ-1。見停止判準 Rule 3。")
                if rows[0]["看的是"] != latest:
                    problems.append(f"{round_name(*last)} 看的是 {rows[0]['看的是']}，不是最新的 {latest}。見停止判準 Rule 3。")
            forces_rounds = [k for k in self.rounds if k[0] == "Ⓒ 前半"]
            if not forces_rounds:
                problems.append("狀態是結束，卻沒有任何一輪 Ⓒ 前半。見停止判準 Rule 2、Rule 3。")
            else:
                last_forces = forces_rounds[-1]
                rows = self.round_rows[last_forces]
                if rows[0]["看的是"] != latest or not all(r["出口"] == "Ⓒ前-3" or r["去處"] in ("不用處理", CONTINUE) for r in rows) \
                        or not any(r["出口"] == "Ⓒ前-3" for r in rows):
                    problems.append(f"狀態是結束，最後一輪 Ⓒ 前半（{round_name(*last_forces)}，看的是 {rows[0]['看的是']}）"
                                    f"不是看最新版 {latest}、只有 Ⓒ前-3 生效的那一輪。見停止判準 Rule 2、Rule 3。")
        else:
            nxt = self.status[1]
            if self.status[0] == "等待":
                problems.extend(self._check_waiting(self.status[2]))
            if nxt is not None and not any(f.get("pending") == nxt for f in pending):
                problems.append(f"狀態的下一步是 {round_name(*nxt)}，卻沒有任何還沒處理的發現把它寫在處理於。見委派判準 Rule 4。")
            if any(f["去處"] == "結束" for f in self.findings):
                problems.append("發現表已有去處是結束的列，狀態卻是進行中。見停止判準 Rule 3。")
        return problems

    # 8
    def check_step_findings(self) -> list[str]:
        problems = []
        for key in self.rounds:
            step, number = key
            if step not in RECORD_SUFFIX:
                continue
            name = f"ood-{self.topic}-{RECORD_SUFFIX[step]}.md"
            path = self.ref / name
            if not path.is_file():
                continue  # 檢查 5、6 已回報缺檔
            reported = step_findings(path.read_text(encoding="utf-8"), number)
            if reported is None:
                problems.append(f"{name} 第 {number} 輪沒有「{STEP_FINDING_TITLE}」表（表頭 | 發現 | 發現類型 |）。"
                                f"請那一步依它的樣板補上，ooad 才讀得到它回報了什麼。")
                continue
            rows = self.round_rows[key]
            logged = {row["出口"] for row in rows}
            for line, code in reported:
                recoded = any(row["出口"].startswith("分流-") and code in row["發現"] for row in rows)
                # 出口與分流判準 Rule 1、Rule 4：改用「分流-」代碼或出口寫「—」的列，「發現」寫出原本回報的代碼
                dismissed = any(row["出口"] == NO_HANDLER and row["去處"] == "不用處理" and code in row["發現"] for row in rows)
                if code not in logged and not recoded and not dismissed:
                    problems.append(f"{name} 第 {number} 輪第 {line} 行回報 {code}，迴圈紀錄的 {round_name(*key)} 卻沒有出口是 {code} 的列，"
                                    f"也沒有在「發現」寫出 {code} 的列。依出口與分流判準 Rule 1、Rule 4 記進發現表。")
        return problems

    # 9
    def check_presets(self) -> list[str]:
        problems, seen = [], set()
        for item in self.presets:
            where = f"第 {item['line']} 行（{item['Q#']}）"
            if not QUESTION_RE.match(item["Q#"]):
                problems.append(f"{where}：Q# 應為「Q<n>」。預設沿用回報它的那一步開的 Q#。")
            elif item["Q#"] in seen:
                problems.append(f"{where}：{item['Q#']} 在預設表出現兩次。同一個 Q# 只記一列，狀態改了就改那一列。")
            seen.add(item["Q#"])
            key = parse_step_round(item["發現於"])
            if key is None:
                problems.append(f"{where}：發現於「{item['發現於']}」不是「<步驟> 第 <n> 輪」。")
            elif key not in self.round_rows:
                problems.append(f"{where}：發現於 {round_name(*key)}，發現表卻沒有這一輪。預設記在回報它的那一輪。")
            if item["狀態"] not in PRESET_STATES:
                problems.append(f"{where}：狀態「{item['狀態']}」只能是 {'、'.join(PRESET_STATES)}。要問的問題不記在預設表，見提問判準 Rule 1。")
            for field in ("原文", "預設", "另一個答案會改什麼"):
                if not item[field] or item[field] == NO_HANDLER:
                    problems.append(f"{where}：「{field}」是空的。每筆預設都要寫出原文、採用的預設、另一個答案會改什麼與回到哪一步。")
            if item["回到哪一步"] not in STEPS:
                problems.append(f"{where}：回到哪一步「{item['回到哪一步']}」只能是 {'、'.join(STEPS)}。")
        if self.status and self.status[0] == "結束":
            problems.extend(self._check_ooa_questions(seen))
        return problems

    def _ooa_questions(self):
        """讀檔頭 OOA 紀錄的待確認清單，回傳 (檔案, {Q#: 狀態})；檔頭沒寫 OOA 時回傳 (None, {})，找不到檔案時回傳 (錯誤訊息, None)。"""
        names = [n.strip() for n in re.split(r"[、,，]", self.header.get("OOA", "")) if n.strip().endswith(".md")]
        if not names:
            return None, {}
        target = link_target(names[0])
        path = self.base / target if target.startswith("../") else self.outer / Path(target).name
        if not path.is_file():
            return f"找不到檔頭 OOA 寫的 {names[0]}，無法核對待確認清單。", None
        states, in_list, header = {}, False, None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                in_list = line.strip() == "## 待確認清單"
                continue
            if not in_list or not line.startswith("|") or re.match(r"^\|\s*-", line):
                continue
            cells = split_row(line)
            if header is None:
                header = cells
                continue
            qid = cells[0].strip("`")
            if QUESTION_RE.match(qid):
                states[qid] = cells[header.index("狀態")] if "狀態" in header and len(cells) == len(header) else ""
        return path, states

    def _check_waiting(self, qids: list[str]) -> list[str]:
        """狀態是等待使用者回答時：每個 Q# 都由發現表的某一列帶出（發現或出處寫了它），或在 OOA 待確認清單上是要問；
        已記進預設表或已解決的不算要等的問題（提問判準 Rule 1）。"""
        problems = []
        mentioned = {q for f in self.findings for q in QUESTION_ID_RE.findall(f["發現"] + " " + f["出處"])}
        _, states = self._ooa_questions()
        states = states or {}
        presets = {p["Q#"]: p["狀態"] for p in self.presets}
        for qid in qids:
            if qid in presets:
                problems.append(f"狀態等待使用者回答 {qid}，預設表卻已有它（{presets[qid]}）。記了預設的問題不停下來問，見提問判準 Rule 1；"
                                "已經問完就把狀態改回「進行中，下一步：…」。")
            elif states.get(qid) == "已解決":
                problems.append(f"狀態等待使用者回答 {qid}，OOA 待確認清單上它已解決。把狀態改回「進行中，下一步：…」。")
            elif qid not in mentioned and states.get(qid) != "要問":
                problems.append(f"狀態等待使用者回答 {qid}，發現表沒有任何一列帶出它，OOA 待確認清單上它也不是要問。"
                                "把回報這個問題的發現記進發現表（發現或出處寫出 Q#），或改正狀態的 Q#。")
        return problems

    def _check_ooa_questions(self, listed: set) -> list[str]:
        """結束時，OOA 待確認清單上還沒解決的 Q# 都要在預設表（停止判準 Rule 4）。"""
        path, states = self._ooa_questions()
        if states is None:
            return [path]
        problems = []
        for qid, state in states.items():
            if state == "已解決":
                continue
            if state == "要問":
                problems.append(f"{path.name} 的待確認清單上 {qid} 的狀態是要問，流程卻已結束。要問的問題要在中途問完，見提問判準 Rule 1。")
            elif qid not in listed:
                problems.append(f"{path.name} 的待確認清單上還列著 {qid}，預設表卻沒有它。照它的預設記進預設表，結束報告的「待你確認的預設」才會列出，見停止判準 Rule 4。")
        return problems

    def run(self) -> list[tuple[int, str, list[str]]]:
        results = [(1, "檔頭與表格結構", self.check_structure())]
        results.append((2, "發現表的輪次連續，每一輪都由前面的發現送來", self.check_rounds()))
        results.append((3, "每個發現都有去處", self.check_destinations()))
        results.append((4, "OOD 每一輪看的是當時最新一版快照", self.check_looked_at()))
        results.append((5, "版次表連續、v1 是 OOA 第 1 輪或起點、上一版是前一版、回報 Ⓒ後-1 的 Ⓒ 後半那一輪才有一版", self.check_versions()))
        results.append((6, "主圖、快照與局部圖和版次表一致", self.check_files()))
        results.append((7, "停止條件", self.check_stop()))
        results.append((8, "各步回報的發現都進了發現表", self.check_step_findings()))
        results.append((9, "預設表欄位完整，結束時 OOA 待確認清單上的 Q# 都在預設表", self.check_presets()))
        results.append((10, "排法：迴圈紀錄在 reference，外層沒有留下各步的紀錄", self.check_layout()))
        return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 OOA＋OOD 迴圈紀錄 ood-<主題>-loop.md 的發現去處、停止條件與版次表和實際檔案的一致。")
    parser.add_argument("record", help="迴圈紀錄 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md；Ⓑ、Ⓒ、Ⓓ 的紀錄在它旁邊，"
                                       "主圖 ood-<主題>.puml、OOA 紀錄與 ood-<主題>-history/ 在 reference 的上一層")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    record = Path(args.record)
    if not record.is_file():
        print(f"錯誤：找不到迴圈紀錄 {record}。用法：uv run <skill>/scripts/check_loop.py <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md", file=sys.stderr)
        return 2
    try:
        codes = parse_baseline()
    except (FileNotFoundError, ValueError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    checker = Checker(record, codes)
    results = checker.run()
    checks = [{"no": no, "check": name, "ok": not problems, "problems": problems} for no, name, problems in results]
    status = checker.header.get("狀態", "")
    print(json.dumps({"record": str(record), "status": status, "checks": checks}, ensure_ascii=False, indent=2))
    return 0 if all(item["ok"] for item in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
