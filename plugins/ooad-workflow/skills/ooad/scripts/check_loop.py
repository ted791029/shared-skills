# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查 OOA＋OOD 迴圈紀錄（ood-<主題>-loop.md）：檔頭與三張表的結構；發現表的輪次連續、每一輪都由前面某個發現送來；
每個發現都有去處（出口代碼取自 rules/baselines/出口表.md、去處在該列允許的去處中、處理於的步驟對得上去處且在後面跑過，
或是狀態寫的下一步；去處是本步繼續時，處理於就是發現它的那一輪）；每一輪看的是當時最新的總版本；版次表連續、底圖是上一版、回報 Ⓒ後-1 的 Ⓒ 後半那一輪才有一版；版次表與掛在版次上的產出
和紀錄旁的實際檔案一致（檔案都在、同主題的檔案都列上、步驟紀錄有那一輪的節）；以及狀態寫結束時，最後一輪 Ⓓ 全部通過、
同一版有一輪 Ⓒ 前半全部沒有衝突且之後沒有新版，進行中時下一步是一個還沒處理的發現的處理於；
以及各步紀錄每一輪「本步的發現」的每個發現類型，都在迴圈紀錄同一輪的發現表裡（改用「分流-」代碼記的列，「發現」要寫出原本回報的代碼）。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
BASELINE_PATH = SCRIPT_DIR.parent / "rules" / "baselines" / "出口表.md"

STEPS = ["OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ"]
CONTINUE = "本步繼續"
DESTINATIONS = STEPS + [CONTINUE, "結束", "回頭再走一次", "不用處理"]
STEP_ROUND_RE = re.compile(r"^(OOA|Ⓑ|Ⓒ\s*前半|Ⓒ\s*後半|Ⓓ)\s*第\s*(\d+)\s*輪$")
VERSION_RE = re.compile(r"^v(\d+)$")
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
SECTION_CELL_RE = re.compile(r"^(?:\[[^\]]*\]\(([^)]+)\)|`?([^`\s]+)`?)\s*第\s*(\d+)\s*輪$")
STATUS_END_RE = re.compile(r"^結束，最終版\s*(v\d+)$")
STATUS_RUNNING_RE = re.compile(r"^進行中，下一步：\s*(.+)$")
RECORD_SUFFIX = {"Ⓑ": "refine", "Ⓒ 前半": "forces", "Ⓒ 後半": "form", "Ⓓ": "architecture"}
VERSION_HEADERS = ["版次", "檔案", "由哪一步產生", "底圖", "改了什麼", "紀錄在哪一節"]
ATTACHED_HEADERS = ["版次", "檔案", "由哪一步產生", "紀錄在哪一節"]
FINDING_HEADERS = ["#", "發現於", "看的是", "發現", "出處", "出口", "去處", "處理於"]
STEP_FINDING_HEADERS = ["發現", "發現類型"]
STEP_FINDING_TITLE = "### 本步的發現"
ROUND_HEADING_RE = re.compile(r"^##\s.*第\s*(\d+)\s*輪")
EXCLUSIVE = {"Ⓒ前-3": "Ⓓ", "Ⓓ-1": "結束"}
FORM_DONE = "Ⓒ後-1"     # Ⓒ 後半另存新版時回報的代碼（圖改完）
BASELINE_COLUMNS = ["代碼", "發現於", "去處"]
TABLES = {"版次表": VERSION_HEADERS, "掛在版次上的產出": ATTACHED_HEADERS, "發現表": FINDING_HEADERS}
NO_HANDLER = "—"


def split_row(line: str) -> list[str]:
    body = line.strip().replace("\\|", "\u0000")
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [cell.strip().replace("\u0000", "|") for cell in body.split("|")]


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
        bullet = re.match(r"^-\s*(主題|需求|OOA|狀態)：\s*(.*)$", line)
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
        self.dir = record.parent
        self.codes = codes
        self.text = record.read_text(encoding="utf-8")
        self.header, self.tables, _ = parse_record(self.text)
        self.topic = self.header.get("主題", "")
        self.findings, self.versions, self.attached = [], [], []
        self.rounds = []          # 依第一次出現的順序：(step, n)
        self.round_rows = {}      # (step, n) -> [finding]
        self.status = None        # ("結束", "v4") 或 ("進行中", (step, n))

    # 1
    def check_structure(self) -> list[str]:
        problems = []
        for key in ("主題", "需求", "OOA", "狀態"):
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
        elif status:
            problems.append(f"狀態「{status}」認不得。只能寫「結束，最終版 v<n>」或「進行中，下一步：<步驟> 第 <n> 輪」。")
        for name, headers in TABLES.items():
            table = self.tables[name]
            if table is None:
                problems.append(f"缺少「## {name}」。三張表都要在，沒有內容時保留表頭。")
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
                {"版次表": self.versions, "掛在版次上的產出": self.attached, "發現表": self.findings}[name].append(item)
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
        if self.rounds and self.rounds[0] != ("OOA", 1):
            problems.append(f"發現表的第一輪是 {round_name(*self.rounds[0])}，應為 OOA 第 1 輪。依委派判準 Rule 3 從 OOA 第 1 輪記起。")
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
            return []
        problems = []
        if dest != "回頭再走一次" and key[0] != dest:
            problems.append(f"{where}：去處是 {dest}，處理於卻是 {round_name(*key)}。依出口與分流判準 Rule 2 寫 {dest} 的那一輪。")
        if key in self.round_rows:
            if self.round_rows[key][0]["index"] <= item["index"]:
                problems.append(f"{where}：處理於 {round_name(*key)} 在這個發現之前或同一輪就跑過了。依出口與分流判準 Rule 2 寫之後處理它的那一輪。")
        else:
            item["pending"] = key
            if self.status is None or self.status[0] != "進行中":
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
            key = parse_step_round(version["由哪一步產生"])
            if key:
                producers.setdefault(key, []).append(version["版次"])
        current = None
        for key in self.rounds:
            step, number = key
            looked = self.round_rows[key][0]["看的是"]
            if step == "Ⓑ" and number == 1:
                if looked != "OOA 類別圖":
                    problems.append(f"Ⓑ 第 1 輪看的是「{looked}」，應為「OOA 類別圖」。見委派判準 Rule 1。")
            elif step != "OOA":
                if current is None:
                    problems.append(f"{round_name(*key)} 在還沒有任何總版本時就跑了。見版本判準 Rule 1：v1 由 Ⓑ 第 1 輪產生。")
                elif looked != current:
                    problems.append(f"{round_name(*key)} 看的是 {looked}，當時最新的總版本是 {current}。見委派判準 Rule 1。")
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
            expected_base = "OOA 類別圖" if index == 1 else f"v{index - 1}"
            if version["底圖"] != expected_base:
                problems.append(f"{where}：底圖是「{version['底圖']}」，應為「{expected_base}」。見版本判準 Rule 2。")
            if not version["改了什麼"] or version["改了什麼"] == NO_HANDLER:
                problems.append(f"{where}：「改了什麼」是空的。寫出這一版的 R# 或 C#。")
            key = parse_step_round(version["由哪一步產生"])
            if key is None or key[0] not in ("Ⓑ", "Ⓒ 後半"):
                problems.append(f"{where}：由哪一步產生「{version['由哪一步產生']}」不是 Ⓑ 或 Ⓒ 後半的「<步驟> 第 <n> 輪」。見版本判準 Rule 1、Rule 2。")
                continue
            if index == 1 and key != ("Ⓑ", 1):
                problems.append(f"{where}：v1 由 {round_name(*key)} 產生，應為 Ⓑ 第 1 輪。見版本判準 Rule 1。")
            if key in produced_by:
                problems.append(f"{where}：{round_name(*key)} 產生了兩版（{produced_by[key]}、{version['版次']}）。見版本判準 Rule 1：一輪最多一版。")
            produced_by[key] = version["版次"]
            if key not in self.round_rows:
                problems.append(f"{where}：發現表沒有 {round_name(*key)}。產生新版的那一輪也要記它的出口，見出口與分流判準 Rule 1。")
            elif self.round_rows[key][0]["看的是"] != expected_base:
                problems.append(f"{where}：{round_name(*key)} 看的是 {self.round_rows[key][0]['看的是']}，和這一版的底圖 {expected_base} 不同。見版本判準 Rule 2。")
            problems.extend(self._check_section(where, version["紀錄在哪一節"], key))
        for key in self.rounds:
            if key[0] != "Ⓒ 後半":
                continue
            # 版本判準 Rule 1：只有另存新版（回報 Ⓒ後-1）的 Ⓒ 後半那一輪 +1
            saved = any(row["出口"] == FORM_DONE for row in self.round_rows[key])
            if saved and key not in produced_by:
                problems.append(f"{round_name(*key)} 回報 {FORM_DONE}，版次表卻沒有它產生的總版本。見版本判準 Rule 1。")
            elif not saved and key in produced_by:
                problems.append(f"{round_name(*key)} 沒有回報 {FORM_DONE}，版次表卻有它產生的 {produced_by[key]}。見版本判準 Rule 1。")
        return problems

    def _check_section(self, where: str, cell: str, key) -> list[str]:
        match = SECTION_CELL_RE.match(cell.strip())
        if not match:
            return [f"{where}：紀錄在哪一節「{cell}」要寫成「[ood-{self.topic}-<步驟>.md](…) 第 <n> 輪」。"]
        file_name, number = (match.group(1) or match.group(2)), int(match.group(3))
        problems = []
        if key and key[0] in RECORD_SUFFIX:
            expected = f"ood-{self.topic}-{RECORD_SUFFIX[key[0]]}.md"
            if Path(file_name).name != expected:
                problems.append(f"{where}：{key[0]} 的紀錄檔應為 {expected}，不是 {file_name}。")
            if number != key[1]:
                problems.append(f"{where}：紀錄寫第 {number} 輪，產生它的是 {round_name(*key)}。")
        path = self.dir / file_name
        if not path.is_file():
            problems.append(f"{where}：找不到紀錄檔 {file_name}（相對於迴圈紀錄所在的資料夾）。")
        elif not re.search(rf"^#+\s.*第\s*{number}\s*輪", path.read_text(encoding="utf-8"), re.M):
            problems.append(f"{where}：{file_name} 沒有「第 {number} 輪」的節。各步的紀錄依輪次分節。")
        return problems

    # 6
    def check_files(self) -> list[str]:
        problems = []
        topic = re.escape(self.topic)
        listed = set()
        for version in self.versions:
            where = f"第 {version['line']} 行（{version['版次']}）"
            name = link_target(version["檔案"])
            listed.add(name)
            if name != f"ood-{self.topic}-{version['版次']}.puml":
                problems.append(f"{where}：檔名應為 ood-{self.topic}-{version['版次']}.puml，不是 {name}。見版本判準 Rule 1。")
            path = self.dir / name
            if not path.is_file():
                problems.append(f"{where}：找不到 {name}。見版本判準 Rule 2。")
                continue
            first = next((l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()), "")
            if first != f"@startuml {Path(name).stem}":
                problems.append(f"{where}：{name} 的第一行是「{first}」，應為「@startuml {Path(name).stem}」。")
        attached_rounds = {}
        attached_re = re.compile(rf"^ood-{topic}-v(\d+)-(forces\.puml|architecture-model\.iuml|architecture\.puml)$")
        version_names = {v["版次"] for v in self.versions}
        for item in self.attached:
            where = f"第 {item['line']} 行（{item['版次']}）"
            name = link_target(item["檔案"])
            listed.add(name)
            match = attached_re.match(name)
            key = parse_step_round(item["由哪一步產生"])
            if item["版次"] not in version_names:
                problems.append(f"{where}：版次 {item['版次']} 不在版次表。")
            if not match:
                problems.append(f"{where}：{name} 不是 ood-{self.topic}-v<n>-forces.puml、-architecture-model.iuml 或 -architecture.puml。見版本判準 Rule 3。")
            else:
                if f"v{match.group(1)}" != item["版次"]:
                    problems.append(f"{where}：{name} 的版號和這一列的版次 {item['版次']} 不同。見版本判準 Rule 3。")
                expected_step = "Ⓒ 前半" if match.group(2).startswith("forces") else "Ⓓ"
                if key and key[0] != expected_step:
                    problems.append(f"{where}：{name} 應由 {expected_step} 產生，不是 {key[0]}。見版本判準 Rule 3。")
            if key is None:
                problems.append(f"{where}：由哪一步產生「{item['由哪一步產生']}」不是「<步驟> 第 <n> 輪」。")
            else:
                attached_rounds.setdefault(key, []).append(name)
                if key not in self.round_rows:
                    problems.append(f"{where}：發現表沒有 {round_name(*key)}。")
                elif self.round_rows[key][0]["看的是"] != item["版次"]:
                    problems.append(f"{where}：{round_name(*key)} 看的是 {self.round_rows[key][0]['看的是']}，產出卻掛在 {item['版次']}。")
            if not (self.dir / name).is_file():
                problems.append(f"{where}：找不到 {name}。")
            problems.extend(self._check_section(where, item["紀錄在哪一節"], key))
        for key in self.rounds:
            codes = {row["出口"] for row in self.round_rows[key]}
            names = attached_rounds.get(key, [])
            if key[0] == "Ⓒ 前半" and "Ⓒ前-1" in codes and not any(n.endswith("-forces.puml") for n in names):
                problems.append(f"{round_name(*key)} 有衝突，「掛在版次上的產出」卻沒有 ood-{self.topic}-v<n>-forces.puml。見版本判準 Rule 3。")
            if key[0] == "Ⓓ" and not any("-architecture" in n for n in names):
                problems.append(f"{round_name(*key)} 沒有掛架構圖。見版本判準 Rule 3。")
        own_re = re.compile(rf"^ood-{topic}-v\d+(?:-forces\.puml|-architecture-model\.iuml|-architecture\.puml|\.puml)$")
        for path in sorted(self.dir.iterdir()):
            if path.is_file() and own_re.match(path.name) and path.name not in listed:
                problems.append(f"{path.name} 在資料夾裡，卻沒有列在版次表或掛在版次上的產出。把產生它的那一輪記進迴圈紀錄，見版本判準 Rule 2、Rule 3。")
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
            if not any(f.get("pending") == nxt for f in pending):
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
            path = self.dir / name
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

    def run(self) -> list[tuple[int, str, list[str]]]:
        results = [(1, "檔頭與表格結構", self.check_structure())]
        results.append((2, "發現表的輪次連續，每一輪都由前面的發現送來", self.check_rounds()))
        results.append((3, "每個發現都有去處", self.check_destinations()))
        results.append((4, "每一輪看的是當時最新的總版本", self.check_looked_at()))
        results.append((5, "版次表連續、底圖是上一版、回報 Ⓒ後-1 的 Ⓒ 後半那一輪才有一版", self.check_versions()))
        results.append((6, "版次表與實際檔案一致", self.check_files()))
        results.append((7, "停止條件", self.check_stop()))
        results.append((8, "各步回報的發現都進了發現表", self.check_step_findings()))
        return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="檢查 OOA＋OOD 迴圈紀錄 ood-<主題>-loop.md 的發現去處、停止條件與版次表和實際檔案的一致。")
    parser.add_argument("record", help="迴圈紀錄 ood-<主題>-loop.md；設計藍圖、衝突圖、架構圖與各步的紀錄都在它旁邊")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    record = Path(args.record)
    if not record.is_file():
        print(f"錯誤：找不到迴圈紀錄 {record}。用法：uv run <skill>/scripts/check_loop.py <資料夾>/ood-<主題>-loop.md", file=sys.stderr)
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
