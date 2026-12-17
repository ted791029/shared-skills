# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""收尾檢查：最終的主圖、快照、架構設定檔、模組圖與流程紀錄（ood-<主題>-loop.md）對不對得起來：
1 流程紀錄的檔頭與三張表（直接修、沒修好的問題、預設表）結構完整；
2 主圖的 PlantUML 語法（找不到 PlantUML 或 Java 時列在 unverified，加了 --allow-unverified 才不阻擋 ok）；
3 快照的版號從 v1 連續、最新一版和主圖相同、狀態寫的最終版就是最新一版；
4 主圖上的每個 R# 都記在某一份紀錄的表格第一欄（起點快照上原有的除外），流程紀錄「直接修」的 R# 都在主圖上（只刪除元素的除外）；
5 主圖的每個類別剛好分進架構設定檔的一個模組，也畫在主圖旁的 模組/；
6 模組之間沒有循環（依 ood-architecture 的 list_dependencies.py 判斷；寫進「沒修好的問題」的除外）；
7 預設表欄位完整，OOA 待確認清單上還沒解決的 Q# 都在預設表；狀態是等待使用者回答時，問的 Q# 在待確認清單上、不在預設表；
8 排法：各步的紀錄都在 ood-<主題>-reference/。
狀態是「進行中」或「等待使用者回答」時只做 1、7、8。

排法：需求檔資料夾是 reference 的上一層，主圖 ood-<主題>.puml、架構設定檔 ood-<主題>-architecture.json、模組/、
OOA 紀錄 ooa-<主題>.md 與 ood-<主題>-history/ 在那裡。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ARCHITECTURE_SCRIPTS = Path(__file__).resolve().parents[2] / "ood-architecture" / "scripts"
sys.path.insert(0, str(ARCHITECTURE_SCRIPTS))
import list_dependencies as ld  # noqa: E402

STEPS = ["OOA", "Ⓑ", "Ⓒ 前半", "Ⓒ 後半", "Ⓓ"]
HEADER_KEYS = ("主題", "需求", "驗收", "主圖", "OOA", "狀態")
TABLES = {
    "直接修": ["R#", "發現於", "問題", "怎麼修", "依據"],
    "沒修好的問題": ["問題", "在哪裡", "試過什麼"],
    "預設表": ["Q#", "發現於", "原文", "狀態", "預設", "另一個答案會改什麼", "回到哪一步"],
}
PRESET_STATES = ("預設", "已解決")
STATUS_END = re.compile(r"^結束，最終版\s*v(\d+)$")
STATUS_RUNNING = re.compile(r"^進行中，做到\s*(OOA|Ⓑ|Ⓒ\s*前半|Ⓒ\s*後半|Ⓓ)$")
STATUS_WAIT = re.compile(r"^等待使用者回答：\s*(Q\d+(?:\s*[、,，]\s*Q\d+)*)$")
REFERENCE_SUFFIXES = ("refine", "forces", "form", "architecture", "loop", "review")
EMPTY = ("", "—")
REF = re.compile(r"(?<![A-Za-z0-9])R\d+(?![0-9])")


def split_row(line: str) -> list[str]:
    body = line.strip().replace("\\|", "\u0000").strip("|")
    return [cell.strip().replace("\u0000", "|") for cell in body.split("|")]


def parse_record(text: str) -> tuple[dict, dict, list[str]]:
    """回傳 (檔頭, {表名: {"header", "rows": [(行號, 欄位)]}}, 全部的 ## 標題)。"""
    header, tables, titles, current = {}, {}, [], None
    for no, line in enumerate(text.splitlines(), start=1):
        if match := re.match(r"^##\s+(.+?)\s*$", line):
            titles.append(match.group(1))
            current = match.group(1) if match.group(1) in TABLES else None
            if current:
                tables[current] = {"header": None, "rows": []}
        elif current is None and (match := re.match(r"^-\s*([^：]+)：\s*(.*)$", line)) and match.group(1) in HEADER_KEYS:
            header[match.group(1)] = match.group(2).strip()
        elif current and line.startswith("|") and not re.match(r"^\|\s*-", line):
            if tables[current]["header"] is None:
                tables[current]["header"] = split_row(line)
            else:
                tables[current]["rows"].append((no, split_row(line)))
    return header, tables, titles


class Checker:
    def __init__(self, record: Path, plantuml: str | None):
        self.record, self.plantuml = record.absolute(), plantuml
        self.header, self.tables, self.titles = parse_record(record.read_text(encoding="utf-8"))
        self.topic = re.match(r"^ood-(.+)-loop\.md$", record.name).group(1)
        self.ref = self.record.parent
        self.in_reference = self.ref.name == f"ood-{self.topic}-reference"
        self.outer = self.ref.parent if self.in_reference else self.ref
        self.main = self.outer / f"ood-{self.topic}.puml"
        self.config = self.outer / f"ood-{self.topic}-architecture.json"
        self.status = self.header.get("狀態", "")
        self.ended = STATUS_END.match(self.status)
        self.waiting = STATUS_WAIT.match(self.status)
        self.unverified: list[str] = []

    def rows(self, name: str) -> list[dict]:
        table = self.tables.get(name) or {"rows": []}
        return [dict(zip(TABLES[name], cells), line=no) for no, cells in table["rows"] if len(cells) == len(TABLES[name])]

    def snapshots(self) -> list[tuple[int, str, Path]]:
        folder = self.outer / f"ood-{self.topic}-history" / "主圖"
        found = [(int(m.group(1)), m.group(2), p) for p in (folder.iterdir() if folder.is_dir() else []) if (m := ld.SNAPSHOT_RE.match(p.name))]
        return sorted(found)

    # 1
    def check_structure(self) -> list[str]:
        problems = []
        if "發現表" in self.titles:
            problems.append("這是有「發現表」的舊格式：把它改名為 ood-<主題>-loop-舊.md，另照 templates/loop-record.md 寫一份新的流程紀錄（委派判準 Rule 1）。")
        for key in HEADER_KEYS:
            if not self.header.get(key):
                problems.append(f"檔頭缺少「- {key}：…」。依 templates/loop-record.md 補上；沒有驗收情境時寫「無」。")
        if self.status and not (self.ended or self.waiting or STATUS_RUNNING.match(self.status)):
            problems.append(f"狀態「{self.status}」認不得。只能寫「結束，最終版 v<n>」、「進行中，做到 <步驟>」（步驟是 {'、'.join(STEPS)}）或「等待使用者回答：Q<n>、Q<m>」。")
        for name, headers in TABLES.items():
            table = self.tables.get(name)
            if table is None or table["header"] != headers:
                problems.append(f"「## {name}」要有表頭 | {' | '.join(headers)} |，沒有內容時也保留表頭。")
                continue
            for no, cells in table["rows"]:
                row = dict(zip(headers, cells))
                solved = name == "預設表" and row.get("狀態") == "已解決"   # 答案已定，沒有另一個答案與要回到的步驟
                if len(cells) != len(headers) or any(c in EMPTY for h, c in row.items() if not (solved and h in ("另一個答案會改什麼", "回到哪一步"))):
                    problems.append(f"第 {no} 行：「{name}」的每一欄都要寫（{'、'.join(headers)}）。")
        for row in self.rows("直接修"):
            if not re.fullmatch(r"R\d+", row["R#"]):
                problems.append(f"第 {row['line']} 行：R#「{row['R#']}」要寫「R<n>」，接續主圖最大的 R#。")
        return problems

    # 2
    def check_plantuml(self) -> list[str]:
        if not self.main.is_file():
            return [f"找不到主圖 {self.main}。"]
        command, source = find_plantuml(self.plantuml)
        if command is None:
            self.unverified.append(f"主圖的 PlantUML 語法沒有驗證：{source}")
            return []
        completed = subprocess.run(command + ["-charset", "UTF-8", "-syntax"], input=self.main.read_bytes(), capture_output=True)
        out = completed.stdout.decode("utf-8", errors="replace").splitlines()
        if completed.returncode == 0 and out and out[0].strip() != "ERROR":
            return []
        if len(out) > 1 and out[0].strip() == "ERROR" and out[1].strip().isdigit():
            number, lines = int(out[1].strip()), self.main.read_text(encoding="utf-8").splitlines()
            text = f"「{lines[number].strip()}」" if number < len(lines) else ""
            return [f"{self.main.name} 第 {number + 1} 行{text}有 PlantUML 語法錯誤：{' '.join(l.strip() for l in out[2:])}"]
        detail = (completed.stderr.decode("utf-8", errors="replace") or "\n".join(out)).strip()[:500]
        return [f"{self.main.name} 的 PlantUML 語法檢查失敗：{detail}"]

    # 3
    def check_snapshots(self) -> list[str]:
        snapshots = self.snapshots()
        if not snapshots or not self.main.is_file():
            return [f"找不到 ood-{self.topic}-history/主圖/ 的快照或主圖。每個改了主圖的步驟都用 save_snapshot.py 存一版（版本判準 Rule 1）。"]
        problems = []
        numbers = [n for n, _, _ in snapshots]
        if numbers != list(range(1, len(numbers) + 1)):
            problems.append(f"快照的版號 {numbers} 不是從 v1 連續遞增（版本判準 Rule 1）。")
        last, _, path = snapshots[-1]
        if path.read_bytes() != self.main.read_bytes():
            problems.append(f"主圖和最新一版快照 {path.name} 不同：改了主圖之後用 save_snapshot.py 再存一版（版本判準 Rule 1）。")
        if int(self.ended.group(1)) != last:
            problems.append(f"狀態寫最終版 v{self.ended.group(1)}，最新一版快照是 v{last}。")
        return problems

    # 4
    def check_fixes(self) -> list[str]:
        if not self.main.is_file():
            return []
        on_main = set(REF.findall(self.main.read_text(encoding="utf-8")))
        given = {r for _, step, path in self.snapshots() if step == "起點" for r in REF.findall(path.read_text(encoding="utf-8"))}
        logged = set()
        for path in sorted(self.ref.glob("*.md")):
            if path.name == f"ood-{self.topic}-review.md":
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("|") and (match := re.fullmatch(r"`?(R\d+)`?", split_row(line)[0])):
                    logged.add(match.group(1))
        number = lambda ref: int(ref[1:])
        problems = [f"主圖上的 {ref} 沒有任何紀錄寫到它：在做出這個改動的那份紀錄（流程紀錄是「直接修」）補一列。"
                    for ref in sorted(on_main - given - logged, key=number)]
        for row in self.rows("直接修"):
            if row["R#"] not in on_main and "刪" not in row["怎麼修"]:
                problems.append(f"第 {row['line']} 行：「直接修」的 {row['R#']} 在主圖上找不到：改到的附註或線標上 {row['R#']} 與依據（只刪除元素時在「怎麼修」寫「刪掉 …」）。")
        return problems

    # 5、6
    def analysis(self) -> tuple[dict | None, dict | None, list[str]]:
        if not self.main.is_file() or not self.config.is_file():
            return None, None, [f"找不到主圖或架構設定檔 {self.config.name}：由 ood-architecture 以 gen_mermaid.py --publish 發布到主圖旁。"]
        model = ld.parse_blueprint(self.main)
        if model["errors"]:
            return None, None, [f"{self.main.name}：{error}" for error in model["errors"]]
        try:
            config = ld.load_config(self.config)
        except ld.InputError as error:
            return None, None, [str(error)]
        return ld.analyze(model, config, None), config, []

    def check_modules(self, analysis, problems) -> list[str]:
        if analysis is None:
            return problems
        problems = [f"主圖的類別 {name} 沒有分進 {self.config.name} 的任何模組：重跑 ood-architecture 更新這個類別的歸屬。" for name in analysis["unassigned"]]
        problems += [f"{self.config.name} 有主圖沒有的類別 {name}。" for name in analysis["not_in_main"]]
        problems += [f"類別 {name} 被分到兩個模組。" for name in sorted(set(analysis["duplicated"]))]
        folder = self.outer / ld.MODULE_DIR
        drawn = "\n".join(p.read_text(encoding="utf-8") for p in folder.rglob("*.mmd")) if folder.is_dir() else ""
        if not (folder / ld.OVERVIEW_NAME).is_file():
            problems.append(f"主圖旁沒有 {ld.MODULE_DIR}/{ld.OVERVIEW_NAME}：以 gen_mermaid.py --publish 發布模組圖。")
        else:
            missing = [c["name"] for c in analysis["classes"] if not re.search(rf"\bclass {c['name']}\b", drawn)]
            if missing:
                problems.append(f"{ld.MODULE_DIR}/ 沒有畫出 {'、'.join(missing)}：模組圖是舊的，以 gen_mermaid.py --publish 重新發布。")
        return problems

    def check_cycles(self, analysis, config) -> list[str]:
        problems = []
        for cycle in (analysis or {}).get("module_cycles", []):
            names = [config["names"][m] for m in cycle]
            if any(all(name in row["問題"] + row["在哪裡"] for name in names) for row in self.rows("沒修好的問題")):
                continue
            types = [f"`{d['member']}` 用到 {d['supplier']}" for d in analysis["module_cycle_types"] if {d["client_module"], d["supplier_module"]} <= set(cycle)]
            where = f"（只寫在型別上的依賴：{'、'.join(types)}）" if types else ""
            problems.append(f"模組之間有循環：{' ↔ '.join(names)}{where}。直接改主圖；改不掉時寫進「沒修好的問題」並寫出這些模組的名稱（收尾判準 Rule 1）。")
        return problems

    # 7
    def ooa_questions(self) -> dict[str, str] | None:
        """OOA 待確認清單的 {Q#: 狀態}；找不到紀錄時回傳 None。"""
        path = self.outer / f"ooa-{self.topic}.md"
        if not path.is_file():
            return None
        states, inside, header = {}, False, None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                inside, header = line.strip() == "## 待確認清單", None
            elif inside and line.startswith("|") and not re.match(r"^\|\s*-", line):
                cells = split_row(line)
                if header is None:
                    header = cells
                elif re.fullmatch(r"Q\d+", cells[0].strip("`")):
                    states[cells[0].strip("`")] = cells[header.index("狀態")] if "狀態" in header and len(cells) == len(header) else ""
        return states

    def check_questions(self) -> list[str]:
        problems, seen = [], {}
        for row in self.rows("預設表"):
            where = f"第 {row['line']} 行（{row['Q#']}）"
            if not re.fullmatch(r"Q\d+", row["Q#"]) or row["Q#"] in seen:
                problems.append(f"{where}：Q# 要寫「Q<n>」，同一個 Q# 只記一列。")
            seen[row["Q#"]] = row["狀態"]
            if row["狀態"] not in PRESET_STATES:
                problems.append(f"{where}：狀態只能是 {'、'.join(PRESET_STATES)}；要問的問題寫在檔頭的狀態，不記在預設表（提問判準 Rule 1）。")
            if row["回到哪一步"] not in STEPS and not (row["狀態"] == "已解決" and row["回到哪一步"] in EMPTY):
                problems.append(f"{where}：回到哪一步只能是 {'、'.join(STEPS)}。")
        states = self.ooa_questions()
        if states is None:
            return problems + [f"找不到 OOA 紀錄 ooa-{self.topic}.md，無法核對待確認清單。"]
        if self.waiting:
            for qid in re.findall(r"Q\d+", self.waiting.group(1)):
                if qid in seen or states.get(qid, "").startswith("已解決"):
                    problems.append(f"狀態等待使用者回答 {qid}，它卻已經有預設或答案：從狀態拿掉。")
        if self.ended:
            for qid, state in states.items():
                if state.startswith("要問"):
                    problems.append(f"OOA 待確認清單上 {qid} 的狀態是要問，流程卻已結束：先問使用者（提問判準 Rule 1）。")
                elif not state.startswith("已解決") and qid not in seen:
                    problems.append(f"OOA 待確認清單上還有 {qid}，預設表沒有它：照它的預設補一列。")
        return problems

    # 8
    def check_layout(self) -> list[str]:
        ref_name = f"ood-{self.topic}-reference"
        problems = [] if self.in_reference else [f"流程紀錄要放在需求檔旁的 {ref_name}/。"]
        for suffix in REFERENCE_SUFFIXES:
            name = f"ood-{self.topic}-{suffix}.md"
            if self.in_reference and (self.outer / name).is_file():
                problems.append(f"需求檔資料夾外層還有 {name}：移進 {ref_name}/，並把裡面的連結改成從那裡出發。")
        return problems

    def run(self) -> list[tuple[int, str, list[str]]]:
        results = [(1, "檔頭與三張表的結構", self.check_structure())]
        if self.ended:
            analysis, config, problems = self.analysis()
            results += [(2, "主圖的 PlantUML 語法", self.check_plantuml()),
                        (3, "快照連續，最新一版就是主圖與最終版", self.check_snapshots()),
                        (4, "主圖的 R# 都有紀錄，「直接修」的 R# 都在主圖上", self.check_fixes()),
                        (5, "主圖、架構設定檔與模組圖的類別一致", self.check_modules(analysis, problems)),
                        (6, "模組之間沒有循環", self.check_cycles(analysis, config))]
        results += [(7, "預設表完整，待確認的 Q# 都有去處", self.check_questions()), (8, "各步的紀錄都在 reference", self.check_layout())]
        return results


PLANTUML_EXTENSION_GLOBS = (".vscode/extensions/jebbs.plantuml-*/plantuml.jar", ".cursor/extensions/jebbs.plantuml-*/plantuml.jar")


def extension_version(jar: Path) -> tuple[int, ...]:
    match = re.search(r"jebbs\.plantuml-(\d+(?:\.\d+)*)", jar.parent.name)
    return tuple(int(n) for n in match.group(1).split(".")) if match else ()


def find_plantuml(explicit: str | None) -> tuple[list[str] | None, str]:
    """依序找 PlantUML（和 ooa、ood-forces 的檢查腳本相同，複製）：--plantuml-jar → 環境變數 PLANTUML_JAR → PATH 上的 plantuml →
    VS Code／Cursor 擴充套件附的 plantuml.jar（取版本最新）。找不到時指令前綴為 None，說明是未驗證的原因。"""
    env = os.environ.get("PLANTUML_JAR")
    if explicit:
        target, source = explicit, "--plantuml-jar"
    elif env:
        target, source = env, "環境變數 PLANTUML_JAR"
    elif exe := shutil.which("plantuml"):
        return [exe], f"PATH 上的 {exe}"
    else:
        jars = [jar for pattern in PLANTUML_EXTENSION_GLOBS for jar in Path.home().glob(pattern) if jar.is_file()]
        if not jars:
            return None, ("找不到 PlantUML：請以 --plantuml-jar 或環境變數 PLANTUML_JAR 指定 plantuml.jar，"
                          "或把 plantuml 放上 PATH，或安裝 VS Code／Cursor 的 PlantUML 擴充套件（jebbs.plantuml）")
        target, source = str(max(jars, key=extension_version)), "擴充套件附的 plantuml.jar"
    if not Path(target).is_file() and not shutil.which(target):
        return None, f"{source} 指到的 {target} 不存在：請改成 plantuml.jar 或 plantuml 執行檔的實際路徑"
    if not target.lower().endswith(".jar"):
        return [shutil.which(target) or target], f"{source}（{target}）"
    java = shutil.which("java")
    if java is None:
        return None, f"找不到 java：{source}（{target}）需要 Java 才能執行，請安裝 Java 或把 java 放上 PATH"
    return [java, "-jar", target], f"{source}（{target}）"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="收尾檢查：最終的主圖、快照、架構設定檔、模組圖與流程紀錄 ood-<主題>-loop.md 對不對得起來。")
    parser.add_argument("record", help="流程紀錄 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md；主圖、架構設定檔、模組/ 與 OOA 紀錄在 reference 的上一層")
    parser.add_argument("--plantuml-jar", help="plantuml.jar 或 plantuml 執行檔的路徑；未給時依序找環境變數 PLANTUML_JAR、PATH、VS Code／Cursor 擴充套件")
    parser.add_argument("--allow-unverified", action="store_true", help="使用者同意略過未驗證的 PlantUML 語法檢查時加上；輸出仍列在 unverified")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    record = Path(args.record)
    if not record.is_file() or not re.match(r"^ood-.+-loop\.md$", record.name):
        print(f"錯誤：找不到流程紀錄 {record}。用法：uv run <skill>/scripts/check_loop.py <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md", file=sys.stderr)
        return 1
    checker = Checker(record, args.plantuml_jar)
    checks = [{"no": no, "check": name, "ok": not problems, "problems": problems} for no, name, problems in checker.run()]
    ok = all(item["ok"] for item in checks) and (args.allow_unverified or not checker.unverified)
    print(f"{len([c for c in checks if c['ok']])}/{len(checks)} 項通過", file=sys.stderr)
    print(json.dumps({"record": str(record), "status": checker.status, "ok": ok, "checks": checks, "unverified": checker.unverified},
                     ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
