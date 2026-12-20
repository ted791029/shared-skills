# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "playwright>=1.40,<2",
# ]
# ///
"""UI 原型檢查：讀 plan 的 ui/ui-contract.md 狀態表（原型、驗收 AC 兩欄）列出的每個原型狀態，
以驗收測試量好的正式畫面量測檔（<量測目錄>/<頁名>@<狀態>.json）的寬度與深淺色打開原型的 ?state=，
用同一份 bdd/scripts/ui_capture.js 量測，以 data-testid 配對比對 computed style。
擋下（exit 1）：原型有而正式畫面沒有的元素、樣式不同的元素、對應到驗收 AC 卻沒有量測檔、量測檔比產品檔案舊、
原型檔不存在或量不到任何元素、一列寫了多個原型網址；交付階段另擋量測檔比最後一次全端點驗證開始得早、狀態表沒有「原型」「驗收 AC」欄。
只列出不擋：元素位置與大小的差異（版面交給審查）、驗收 AC 欄寫「無」或「非網頁」開頭的狀態（未檢查，不算通過）。
implement 階段時，技術項.md 中修正給 ui-ux-plan、以反引號標出 `頁名@狀態` 的不一致、原型不存在、原型沒有 testid、對應不明改列為待改原型、不擋；交付階段照樣擋下。
這個 plan 沒有 UI 契約或原型時略過並回報 ok。需要已安裝的 Chrome 或 Edge（或 Playwright 的 chromium）。"""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent))
import domain_check as dc  # noqa: E402

CAPTURE_JS = Path(__file__).resolve().parents[2] / "bdd" / "scripts" / "ui_capture.js"
AC_ID = re.compile(r"\bAC-\d+\b")
PROTO_CELL = re.compile(r"([\w./-]+\.html)(\?[^`\s|]*)?")
UNCHECKED_PREFIX = ("無", "非網頁")
PROTOTYPE_WAIT_MS = 1000
RECORDABLE = ("不一致", "原型不存在", "原型沒有 testid", "對應不明")  # 可記成技術項交 ui-ux-plan 的狀態
LAYOUT_TOLERANCE = 8


def contract_rows(contract: Path) -> tuple[list[dict], list[str]]:
    """回傳（狀態列, 有「狀態」欄卻沒有「原型」「驗收 AC」欄的介面）。"""
    rows, header, section, lacking = [], None, "", []
    for line in contract.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        if not line.strip().startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
            continue
        if set("".join(cells)) <= {"-", ":", " "}:
            continue
        if header[0] == "狀態" and ("原型" not in header or "驗收 AC" not in header):
            if section not in lacking:
                lacking.append(section)
            continue
        if "原型" not in header or "驗收 AC" not in header:
            continue
        row = dict(zip(header, cells))
        urls = PROTO_CELL.findall(row.get("原型", ""))
        if not urls:
            continue
        file, query = urls[0][0], urls[0][1][1:].replace("&amp;", "&")
        page, state = Path(file).stem, (parse_qs(query).get("state") or ["default"])[0]
        ac_cell = row.get("驗收 AC", "").strip()
        reason = None
        if ac_cell.startswith(UNCHECKED_PREFIX) or not AC_ID.search(ac_cell):
            reason = ac_cell or "沒有寫驗收 AC"
        rows.append({"interface": section, "state_name": row.get("狀態", ""), "prototype": file + (f"?{query}" if query else ""),
                     "key": f"{page}@{state}", "acs": [] if reason else AC_ID.findall(ac_cell), "unchecked": reason,
                     "extra_urls": ["".join(u) for u in urls[1:]]})
    return rows, lacking


def recorded_states(plan_dir: Path) -> dict[str, str]:
    """技術項.md 中修正給 ui-ux-plan 的行：以反引號標出的原型狀態（頁名@狀態）→ 該行原文；交付時不採用。"""
    path = plan_dir / "技術項.md"
    if not path.is_file():
        return {}
    items = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("-") and "修正：ui-ux-plan" in line:
            for key in re.findall(r"`([\w-]+@[\w-]+)`", line):
                items[key] = line.strip()[2:]
    return items


def phase_acs(plan_dir: Path, phase: str) -> set[str]:
    tasks = plan_dir / "tasks.md"
    if not tasks.is_file():
        raise dc.Abort(f"{tasks} 不存在，無法以 --phase 取得驗收 AC；請改用 --all。")
    m = re.search(rf"(?ms)^## Phase {re.escape(phase)}[：:].*?(?=^## Phase |\Z)", tasks.read_text(encoding="utf-8"))
    if not m:
        raise dc.Abort(f"tasks.md 沒有 Phase {phase}。請確認 Phase 編號。")
    line = re.search(r"\*\*驗收 AC\*\*[：:](.*)", m[0])
    return set(AC_ID.findall(line[1])) if line else set()


def newest_product_file(root: Path, specs: Path, plan: str) -> tuple[float, str]:
    roots = dc.source_roots(dc.plan_with_source(specs / "plans", plan))
    newest, name = 0.0, ""
    for f in dc.list_files(root, roots):
        mtime = (root / f).stat().st_mtime
        if mtime > newest:
            newest, name = mtime, f
    return newest, name


def last_verify_start(specs: Path) -> float | None:
    """最後一次全端點驗證（ran_scope 為空）的開始時間；結果檔沒有記錄時回傳 None。"""
    path = specs / "truth" / "features" / ".verify-result.json"
    try:
        last = json.loads(path.read_text(encoding="utf-8")).get("last_run") or {}
    except (OSError, json.JSONDecodeError, AttributeError):
        return None
    if last.get("ran_scope") or not last.get("started_at"):
        return None
    from datetime import datetime
    return datetime.fromisoformat(last["started_at"]).timestamp()


def launch(playwright):
    errors = []
    for channel in ("chrome", "msedge", None):
        try:
            return playwright.chromium.launch(channel=channel) if channel else playwright.chromium.launch()
        except Exception as error:  # noqa: BLE001 換下一個瀏覽器
            errors.append(f"{channel or 'playwright chromium'}：{str(error).splitlines()[0]}")
    raise dc.Abort("找不到可用的瀏覽器（" + "；".join(errors) + "）。請安裝 Chrome 或 Edge，或執行 uv run --with playwright playwright install chromium。")


def compare(proto: dict, app: dict) -> tuple[list[str], dict, list[str]]:
    p, a = proto["elements"], app["elements"]
    missing = [t for t in p if t not in a]
    diffs, moved = {}, []
    for t in p:
        if t not in a:
            continue
        changed = [f"{k}: 原型 {v} → 程式 {a[t]['style'].get(k)}" for k, v in p[t]["style"].items() if a[t]["style"].get(k) != v]
        if changed:
            diffs[t] = changed
        if any(abs(x - y) > LAYOUT_TOLERANCE for x, y in zip(p[t]["box"], a[t]["box"])):
            moved.append(f"{t}: 原型 {p[t]['box']} → 程式 {a[t]['box']}")
    return missing, diffs, moved


def run(specs: Path, plan: str, phase: str | None, captures: Path, stage: str, shots: Path | None) -> dict:
    root = specs.parent
    plan_dir = specs / "plans" / plan
    contract = plan_dir / "ui" / "ui-contract.md"
    prototype_dir = plan_dir / "ui" / "prototype"
    if not contract.is_file() or not prototype_dir.is_dir():
        return {"ok": True, "skipped": "這個 plan 沒有 UI 契約或原型，略過原型檢查"}
    rows, lacking = contract_rows(contract)
    warnings = []
    blocked_columns = lacking if stage == "deliver" else []
    if lacking:
        warnings.append(f"UI 契約這些介面的狀態表沒有「原型」「驗收 AC」欄：{'、'.join(lacking)}；交 ui-ux-plan 補上狀態對應的原型網址與驗收 AC")
    if not rows and not blocked_columns:
        return {"ok": True, "skipped": "UI 契約的狀態表沒有原型網址，略過原型檢查", "warnings": warnings}
    if phase is not None:
        acs = phase_acs(plan_dir, phase)
        rows = [r for r in rows if set(r["acs"]) & acs]
    newest, newest_name = newest_product_file(root, specs, plan)
    verify_start = last_verify_start(specs) if stage == "deliver" else None
    results, unchecked = [], []
    targets = [r for r in rows if not r["unchecked"]]
    unchecked = [{"key": r["key"], "interface": r["interface"], "state": r["state_name"], "reason": r["unchecked"]} for r in rows if r["unchecked"]]
    if targets:
        from playwright.sync_api import sync_playwright
        js = CAPTURE_JS.read_text(encoding="utf-8")
        with sync_playwright() as pw:
            browser = launch(pw)
            for row in targets:
                item = {"key": row["key"], "interface": row["interface"], "state": row["state_name"], "prototype": row["prototype"], "acs": row["acs"]}
                capture = captures / f"{row['key']}.json"
                proto_file = prototype_dir / row["prototype"].split("?")[0]
                if row["extra_urls"]:
                    item.update(status="對應不明", next=f"這一列寫了多個原型網址（另有 {'、'.join(row['extra_urls'])}）：交 ui-ux-plan 改成一列一個網址")
                    results.append(item)
                    continue
                if not proto_file.is_file():
                    item.update(status="原型不存在", next=f"{proto_file.as_posix()} 不存在：交 ui-ux-plan 修正 UI 契約的原型網址或補上原型")
                    results.append(item)
                    continue
                if not capture.is_file():
                    item.update(status="未量測", next=f"驗收測試沒有寫出 {capture.name}：由 bdd 在走到這個狀態的 Example 結束前量測（{'、'.join(row['acs'])}）")
                    results.append(item)
                    continue
                if capture.stat().st_mtime < newest:
                    item.update(status="量測檔過期", next=f"{newest_name} 在量測之後改過：重新執行驗收測試再檢查")
                    results.append(item)
                    continue
                if verify_start is not None and capture.stat().st_mtime < verify_start:
                    item.update(status="量測檔過期", next="最後一次全端點驗證沒有寫出這個量測檔（沒有 Example 走到這個狀態，或量測被拿掉）：由 bdd 補上量測後重新驗證")
                    results.append(item)
                    continue
                try:
                    app = json.loads(capture.read_text(encoding="utf-8"))
                    app["elements"].items()
                except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
                    item.update(status="量測檔無效", next=f"{capture.name} 不是 ui_capture.js 的回傳值：驗收測試要把 ui_capture.js 的回傳值原樣寫成 JSON")
                    results.append(item)
                    continue
                width, height = (app.get("viewport") or [1280, 800])[:2]
                context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=app.get("colorScheme", "light"))
                page = context.new_page()
                page.goto(proto_file.as_uri() + ("?" + row["prototype"].split("?", 1)[1] if "?" in row["prototype"] else ""))
                page.wait_for_load_state("networkidle")
                page.evaluate("document.fonts.ready.then(() => true)")
                page.wait_for_timeout(PROTOTYPE_WAIT_MS)
                proto = page.evaluate(js)
                if shots:
                    shots.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(shots / f"{row['key']}.prototype.png"), full_page=True)
                context.close()
                if not proto["elements"]:
                    item.update(status="原型沒有 testid", next=f"{row['prototype']} 量不到任何 data-testid 元素：交 ui-ux-plan 確認網址會直接打開這個狀態，且重要元素都有 testid")
                    results.append(item)
                    continue
                missing, diffs, moved = compare(proto, app)
                item.update(status="通過" if not (missing or diffs) else "不一致", elements=len(proto["elements"]),
                            missing=missing, style_diffs=diffs, layout_listed=moved, viewport=[width, height], color_scheme=app.get("colorScheme", "light"))
                results.append(item)
            browser.close()
    recorded = recorded_states(plan_dir)
    waiting = []
    if stage == "implement":
        for r in results:
            if r["status"] in RECORDABLE and r["key"] in recorded:
                r["status"] = "待改原型"
                waiting.append({"item": r["key"], "技術項": recorded[r["key"]]})
    failed = [r for r in results if r["status"] not in ("通過", "待改原型")]
    return {"ok": not failed and not blocked_columns, "stage": stage, "checked": len(results), "failed": len(failed), "results": results,
            **({"missing_columns": blocked_columns} if blocked_columns else {}),
            "waiting_for_prototype": waiting,
            "unchecked": unchecked, "captures": captures.as_posix(), **({"warnings": warnings} if warnings else {})}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="UI 原型檢查：以 data-testid 配對原型與正式畫面的元素，比對 computed style。")
    parser.add_argument("specs_dir", help="專案的 specs 資料夾（例如 specs），專案根目錄為它的上一層")
    parser.add_argument("--plan", required=True, help="進行中 plan 的資料夾名稱，例如 20261212-093000-ranking")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--phase", help="只查 tasks.md 這個 Phase 驗收 AC 對應的原型狀態，例如 7")
    scope.add_argument("--all", action="store_true", help="查 UI 契約列出的全部原型狀態")
    parser.add_argument("--captures", help="正式畫面量測檔的目錄（預設 specs/truth/features/.ui-capture，由 run_suite.py 以 SDD_UI_CAPTURE_DIR 傳給驗收測試）")
    parser.add_argument("--stage", choices=("implement", "deliver"), default="implement", help="implement 時累計同一範圍的失敗次數；deliver 不累計")
    parser.add_argument("--shots", help="把原型截圖存到這個目錄（專案外的暫存目錄），供審查比對版面")
    parser.add_argument("--reset-rounds", action="store_true", help="先把這個範圍的失敗次數歸零（使用者要求繼續修正時用）")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    specs = Path(args.specs_dir).resolve()
    if not (specs / "plans" / args.plan).is_dir():
        print(f"錯誤：找不到 {specs / 'plans' / args.plan}。請傳入 specs 資料夾與進行中 plan 的名稱。", file=sys.stderr)
        return 2
    captures = Path(args.captures).resolve() if args.captures else specs / "truth" / "features" / ".ui-capture"
    try:
        result = run(specs, args.plan, args.phase, captures, args.stage, Path(args.shots) if args.shots else None)
    except dc.Abort as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    key = f"ui:phase-{args.phase}" if args.phase else "ui:all"
    if args.reset_rounds:
        dc.bump_rounds(specs / "plans" / args.plan, key, False)
    if args.stage == "implement" and not result.get("skipped"):
        failures = dc.bump_rounds(specs / "plans" / args.plan, key, not result["ok"])
        result["round"] = {"key": key, "failures": failures, "limit_reached": failures >= dc.ROUND_LIMIT}
        if failures >= dc.ROUND_LIMIT:
            result["next"] = "同一範圍已修正兩輪仍不過：停止修正，回報仍擋下的項目"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
