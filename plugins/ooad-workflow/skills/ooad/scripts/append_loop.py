# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""依一份 JSON 把一步的結果寫進 OOA＋OOD 迴圈紀錄（ood-<主題>-loop.md）：更新檔頭的狀態，在版次表、掛在版次上的產出、
發現表、預設表的最後各加上新列（發現表的編號自動接續），並可依編號或 Q# 改寫既有列的欄位。紀錄不存在時依
templates/loop-record.md 建立（需求檔旁的 ood-<主題>-reference/ 不存在時一併建立）。

排法：迴圈紀錄在 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md，需求檔資料夾是 reference 的上一層；
主圖、OOA 紀錄與 ood-<主題>-history/ 在需求檔資料夾，Ⓑ、Ⓒ、Ⓓ 的紀錄和迴圈紀錄同在 reference。
版次表的「快照」與掛在版次上的產出的「檔案」給 ood-<主題>-history/ 底下的路徑（絕對路徑，或任何含
ood-<主題>-history/ 的相對路徑，例如 save_snapshot.py 輸出的 path），寫成以檔名為文字、從 reference 出發的連結
../ood-<主題>-history/…；「紀錄檔」給 OOA 紀錄時連到 ../ooa-<主題>.md，給 Ⓑ、Ⓒ、Ⓓ 的紀錄時直接寫檔名。
只負責寫入，內容是否符合判準由 check_loop.py 檢查。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SKELETON = Path(__file__).resolve().parent.parent / "templates" / "loop-record.md"
TABLES = {
    "版次表": ["版次", "快照", "由哪一步產生", "上一版", "改了什麼", "紀錄在哪一節"],
    "掛在版次上的產出": ["版次", "檔案", "由哪一步產生", "紀錄在哪一節"],
    "發現表": ["#", "發現於", "看的是", "發現", "出處", "出口", "去處", "處理於"],
    "預設表": ["Q#", "發現於", "原文", "狀態", "預設", "另一個答案會改什麼", "回到哪一步"],
}
# JSON 的鍵 → 表名；update 只支援以編號找發現表、以 Q# 找預設表
APPEND_KEYS = {"versions": "版次表", "attached": "掛在版次上的產出", "findings": "發現表", "presets": "預設表"}
UPDATE_KEYS = {"發現表": "#", "預設表": "Q#"}
CREATE_KEYS = ["topic_name", "topic_slug", "requirement", "main_diagram", "ooa_record"]
TOP_KEYS = {"create", "status", "versions", "attached", "findings", "presets", "updates"}
EXAMPLE = ('{"status": "進行中，下一步：Ⓑ 第 1 輪", "findings": [{"發現於": "OOA 第 1 輪", "看的是": "spec.txt", '
           '"發現": "每句都跑完", "出處": "ooa-x.md", "出口": "OOA-1", "去處": "Ⓑ", "處理於": "Ⓑ 第 1 輪"}]}')


class InputError(Exception):
    pass


class Layout:
    """迴圈紀錄所在的 reference 資料夾與它的上一層（需求檔資料夾）。"""

    def __init__(self, record: Path):
        match = re.match(r"^ood-(.+)-loop\.md$", record.name)
        if not match:
            raise InputError(f"迴圈紀錄的檔名 {record.name} 不是 ood-<主題>-loop.md。")
        self.topic = match.group(1)
        self.ref = record.absolute().parent
        self.ref_name = f"ood-{self.topic}-reference"
        self.history = f"ood-{self.topic}-history"
        if self.ref.name != self.ref_name:
            raise InputError(f"迴圈紀錄要放在需求檔旁的 {self.ref_name}/ 裡，收到 {record}。"
                             f"改傳 <需求檔資料夾>/{self.ref_name}/{record.name}；既有的紀錄先搬進 {self.ref_name}/。")
        self.outer = self.ref.parent


def cell(value) -> str:
    """表格的一格：換行改成空白，| 改成 \\|。"""
    text = re.sub(r"\s*\n\s*", " ", str(value)).strip()
    return text.replace("\\|", "|").replace("|", "\\|")


def split_row(line: str) -> list[str]:
    body = line.strip().replace("\\|", "\u0000")
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") else body
    return [c.strip().replace("\u0000", "\\|") for c in body.split("|")]


def link(name: str) -> str:
    """步驟紀錄的連結：OOA 紀錄 ooa-<主題>.md 在需求檔資料夾，連到 ../；Ⓑ、Ⓒ、Ⓓ 的紀錄和迴圈紀錄同在 reference，直接寫檔名。"""
    name = str(name).strip()
    if name.startswith("["):
        return name
    file_name = Path(name).name
    target = f"../{file_name}" if file_name.startswith("ooa-") else file_name
    return f"[{file_name}]({target})"


def file_link(value, layout: Layout) -> str:
    """快照與局部圖：以檔名為文字，連結從 reference 出發寫 ../ood-<主題>-history/<主圖|局部圖>/<檔名>。"""
    text = str(value).strip()
    if text.startswith("["):
        return text
    path = Path(text)
    parts = path.parts
    if layout.history not in parts:
        raise InputError(f"{text} 不在 {layout.history}/ 底下；快照與局部圖要放在需求檔旁的 {layout.history}/主圖/ 或 局部圖/，"
                         f"請給絕對路徑或含 {layout.history}/ 的路徑，例如 save_snapshot.py 輸出的 path。")
    rel = Path(*parts[parts.index(layout.history):])
    if path.is_absolute() and path.resolve() != (layout.outer / rel).resolve():
        raise InputError(f"{text} 不在需求檔資料夾 {layout.outer} 旁的 {layout.history}/；"
                         f"快照與局部圖要放在 {layout.ref_name}/ 的上一層。")
    return f"[{rel.name}](../{rel.as_posix()})"


def section(item: dict, where: str) -> str:
    """紀錄在哪一節：直接給整格，或給「紀錄檔」與「輪次」。"""
    if "紀錄在哪一節" in item:
        return str(item["紀錄在哪一節"])
    if "紀錄檔" not in item or "輪次" not in item:
        raise InputError(f"{where} 缺少「紀錄檔」與「輪次」（或整格的「紀錄在哪一節」），例如 \"紀錄檔\": \"ood-big2-form.md\", \"輪次\": 1"
                         "（OOA 紀錄寫 ooa-<主題>.md，腳本會連到 ../ooa-<主題>.md）。")
    return f"{link(item['紀錄檔'])} 第 {item['輪次']} 輪"


def build_row(table: str, item: dict, where: str, layout: Layout) -> list[str]:
    if not isinstance(item, dict):
        raise InputError(f"{where} 應為物件，收到 {type(item).__name__}。")
    headers = TABLES[table]
    values = dict(item)
    if table in ("版次表", "掛在版次上的產出"):
        values["紀錄在哪一節"] = section(item, where)
        field = "快照" if table == "版次表" else "檔案"
        if field in values:
            values[field] = file_link(values[field], layout)
    allowed = set(headers) | {"紀錄檔", "輪次"}
    unknown = sorted(set(item) - allowed)
    if unknown:
        raise InputError(f"{where} 有認不得的欄位 {unknown}。{table}的欄位是 {headers}。")
    missing = [h for h in headers if h != "#" and (h not in values or str(values[h]).strip() == "")]
    if missing:
        raise InputError(f"{where} 缺少或空白的欄位：{'、'.join(missing)}。沒有內容的欄位寫「—」。")
    return [cell(values.get(h, "")) for h in headers]


def render_skeleton(create: dict) -> list[str]:
    missing = [k for k in CREATE_KEYS if not str(create.get(k, "")).strip()]
    if missing:
        raise InputError(f"紀錄還不存在，create 缺少 {'、'.join(missing)}。例如 \"create\": {{\"topic_name\": \"大老二\", "
                         f"\"topic_slug\": \"big2\", \"requirement\": \"spec.txt\", \"main_diagram\": \"ood-big2.puml\", \"ooa_record\": \"ooa-big2.md\"}}。")
    if not SKELETON.is_file():
        raise InputError(f"找不到骨架 {SKELETON}。請確認 ooad skill 的 templates/loop-record.md 存在。")
    fill = {"topic_name": create["topic_name"], "topic_slug": create["topic_slug"], "requirement_file": create["requirement"],
            "main_diagram_file": create["main_diagram"], "ooa_record_file": create["ooa_record"], "loop_status": "進行中"}
    out = []
    for line in SKELETON.read_text(encoding="utf-8").splitlines():
        if line.startswith("<!--"):
            continue
        if line.startswith("|") and "{{" in line:
            continue  # 重複區塊的列：表格只留表頭
        out.append(re.sub(r"\{\{(\w+)\}\}", lambda m: str(fill.get(m.group(1), m.group(0))), line))
    return out


def find_table(lines: list[str], name: str):
    """回傳 (表頭行號, 最後一列的行號)；找不到這一節時回傳 None。"""
    start = next((i for i, l in enumerate(lines) if re.match(rf"^##\s+{re.escape(name)}\s*$", l)), None)
    if start is None:
        return None
    header, last = None, None
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            break
        if lines[i].startswith("|"):
            header = i if header is None else header
            last = i
    if header is None:
        raise InputError(f"「## {name}」底下沒有表格。依 templates/loop-record.md 補上表頭。")
    if split_row(lines[header]) != TABLES[name]:
        raise InputError(f"「## {name}」的表頭是 {split_row(lines[header])}，應為 {TABLES[name]}。先依 templates/loop-record.md 修正表頭。")
    return header, last


def ensure_table(lines: list[str], name: str) -> None:
    if find_table(lines, name) is not None:
        return
    while lines and not lines[-1].strip():
        lines.pop()
    headers = TABLES[name]
    lines += ["", f"## {name}", "", "| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]


def table_rows(lines: list[str], name: str) -> list[tuple[int, list[str]]]:
    header, last = find_table(lines, name)
    return [(i, split_row(lines[i])) for i in range(header + 2, last + 1) if lines[i].startswith("|")]


def apply(lines: list[str], data: dict, layout: Layout) -> dict:
    report = {"appended": {}, "updated": [], "finding_numbers": []}
    for name in TABLES:
        ensure_table(lines, name)
    if "status" in data:
        status = str(data["status"]).strip()
        index = next((i for i, l in enumerate(lines) if re.match(r"^-\s*狀態：", l)), None)
        if index is None:
            raise InputError("紀錄的檔頭沒有「- 狀態：…」。依 templates/loop-record.md 補上檔頭。")
        lines[index] = f"- 狀態：{status}"
        report["status"] = status
    for key, name in APPEND_KEYS.items():
        items = data.get(key) or []
        if not isinstance(items, list):
            raise InputError(f"「{key}」應為陣列。")
        if not items:
            continue
        existing = table_rows(lines, name)
        rows = []
        for n, item in enumerate(items, start=1):
            row = build_row(name, item, f"{key} 第 {n} 筆", layout)
            if name == "發現表":
                if "#" in item:
                    raise InputError(f"{key} 第 {n} 筆不要給「#」：發現表的編號由腳本接續。")
                number = len(existing) + len(rows) + 1
                row[0] = str(number)
                report["finding_numbers"].append(number)
            if name == "預設表":
                known = {r[0] for _, r in existing} | {r[0] for r in rows}
                if row[0] in known:
                    raise InputError(f"{key} 第 {n} 筆的 {row[0]} 已在預設表。改狀態請用 updates.預設表。")
            rows.append(row)
        _, last = find_table(lines, name)
        lines[last + 1:last + 1] = ["| " + " | ".join(r) + " |" for r in rows]
        report["appended"][name] = len(rows)
    updates = data.get("updates") or {}
    if not isinstance(updates, dict) or set(updates) - set(UPDATE_KEYS):
        raise InputError(f"updates 只接受 {list(UPDATE_KEYS)} 兩個鍵，各是一個陣列。")
    for name, key in UPDATE_KEYS.items():
        headers = TABLES[name]
        for n, change in enumerate(updates.get(name) or [], start=1):
            where = f"updates.{name} 第 {n} 筆"
            if not isinstance(change, dict) or key not in change:
                raise InputError(f"{where} 要用「{key}」指出改哪一列，例如 {{\"{key}\": \"{'16' if key == '#' else 'Q3'}\", \"狀態\": \"已解決\"}}。")
            unknown = sorted(set(change) - set(headers))
            if unknown:
                raise InputError(f"{where} 有認不得的欄位 {unknown}。{name}的欄位是 {headers}。")
            target = str(change[key]).strip()
            match = next(((i, r) for i, r in table_rows(lines, name) if r[0] == target), None)
            if match is None:
                raise InputError(f"{where}：{name}沒有 {key} 是 {target} 的列。")
            index, row = match
            for field, value in change.items():
                if field != key:
                    row[headers.index(field)] = cell(value)
            lines[index] = "| " + " | ".join(row) + " |"
            report["updated"].append(f"{name} {target}")
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="依 JSON 把一步的快照版次、產出、發現、預設與狀態寫進迴圈紀錄 ood-<主題>-loop.md。")
    parser.add_argument("record", help="迴圈紀錄 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md；"
                                       "不存在時依骨架建立（JSON 要有 create），reference 資料夾不存在時一併建立")
    parser.add_argument("--input", required=True,
                        help="JSON 檔路徑，或 - 表示從 stdin 讀。鍵：create、status、versions、attached、findings、presets、updates；"
                             "各列的鍵就是表頭的欄名（版次表與掛在版次上的產出另用「紀錄檔」「輪次」組出紀錄在哪一節）")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    args = parse_args()
    try:
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    except OSError as error:
        print(f"錯誤：讀不到 --input {args.input}（{error}）。請給 JSON 檔的路徑，或用 - 從 stdin 傳入。", file=sys.stderr)
        return 2
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        print(f"錯誤：--input 不是合法的 JSON（第 {error.lineno} 行第 {error.colno} 欄：{error.msg}）。格式例如：{EXAMPLE}", file=sys.stderr)
        return 2
    if not isinstance(data, dict) or set(data) - TOP_KEYS:
        extra = sorted(set(data) - TOP_KEYS) if isinstance(data, dict) else type(data).__name__
        print(f"錯誤：JSON 最外層要是物件，鍵只能是 {sorted(TOP_KEYS)}，收到 {extra}。格式例如：{EXAMPLE}", file=sys.stderr)
        return 2
    record = Path(args.record)
    try:
        layout = Layout(record)
        if not layout.outer.is_dir():
            raise InputError(f"找不到需求檔資料夾 {layout.outer}（{layout.ref_name}/ 的上一層）。"
                             f"請傳入需求檔旁的 {layout.ref_name}/{record.name}。")
        created = not record.is_file()
        if created:
            lines = render_skeleton(data.get("create") or {})
        else:
            lines = record.read_text(encoding="utf-8").splitlines()
        report = apply(lines, data, layout)
    except InputError as error:
        print(f"錯誤：{error}（紀錄沒有改動）", file=sys.stderr)
        return 1
    created_ref = not layout.ref.is_dir()
    layout.ref.mkdir(exist_ok=True)
    record.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report["created_reference"] = created_ref
    print(json.dumps({"record": str(record), "created": created, **report}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
