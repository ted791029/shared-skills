# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""管理 plan package 的狀態。編號最大的 plan 是進行中的 plan，交付過也可以繼續修改並再次交付；開立下一個 plan 時它才標為已結案，已結案的 plan 唯讀。
open 以既有最大編號加一開立 plan 資料夾並寫入 .plan.json（狀態、種類、基準 commit），不是 git 倉庫、進行中的 plan 還沒交付過、交付後在 truth 或它的資料夾還有尚未交付的修改，或 truth 有不屬於任何 plan 的未 commit 修改時拒絕，通過時把前一個 plan 標為已結案；
check 確認目標是進行中的 plan，輸出路徑、基準、種類、交付次數、待補跑的擁有者與呼叫者自己的輸入差異，沒有待補跑時一併執行交叉檢查，帶 --owner 時記下擁有者的開始時間（加 --peek 只查詢、不記）；
abandon 只輸出還原步驟（交付過時只還原到最後一次交付的 commit）；files 列出交付時會被 commit 的檔案；deliver 在有可交付的修改、沒有待補跑且交付階段的交叉檢查通過時，記下交付次數並以指定的訊息建立一個 commit，不推送。
plan 資料夾中以「.」開頭的檔案是各 skill 的記帳檔，不算尚未交付或可交付的修改。舊格式的「已交付」：編號最大的 plan 在執行任何指令時寫回進行中，其他的視同已結案。
提醒與拒絕原因只放在 stdout 的 JSON（warnings、refusals），不另印到 stderr，合併兩者讀取時整份輸出仍是 JSON；stderr 只有無法執行時的錯誤。"""

import argparse
import datetime
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cross_check  # noqa: E402
import plan_trace  # noqa: E402

PLAN_DIR_PATTERN = re.compile(r"^(\d{3})-([a-z0-9]+(?:-[a-z0-9]+)*)$")
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
OWNER_PATTERN = re.compile(r"^##\s+(.+?)\s*[（(]\s*(.+?)\s*[）)]\s*$")
PLAN_FILE = ".plan.json"
IN_PROGRESS = "進行中"
CLOSED = "已結案"
LEGACY_DELIVERED = "已交付"
STATUSES = (IN_PROGRESS, CLOSED, LEGACY_DELIVERED)
KINDS = ("需求", "技術修正")
NEXT_OPEN = "以 /specify 開立新的 plan；只為技術修正時以 plan-package open --kind 技術修正 開立"


class Abort(Exception):
    """無法繼續執行的環境或輸入錯誤。"""


class Refused(Exception):
    """腳本拒絕執行；每一項含原因與下一步。"""

    def __init__(self, refusals: list[dict]):
        super().__init__("refused")
        self.refusals = refusals


def run_git(cwd: Path, *args: str, stdin: bytes | None = None) -> tuple[int, str, str]:
    try:
        result = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd, input=stdin, capture_output=True)
    except FileNotFoundError:
        raise Abort("找不到 git 指令。plan 的基準與交付都以 git 為準，請先安裝 git。")
    return result.returncode, result.stdout.decode("utf-8", errors="replace"), result.stderr.decode("utf-8", errors="replace").strip()


def git(cwd: Path, *args: str) -> str:
    code, out, err = run_git(cwd, *args)
    if code != 0:
        raise Abort(f"git {' '.join(args[:2])} 執行失敗：{err}")
    return out


def repo_root(specs_dir: Path) -> Path | None:
    code, out, _ = run_git(specs_dir, "rev-parse", "--show-toplevel")
    return Path(out.strip()) if code == 0 else None


def repo_relative(specs_dir: Path, *parts: str) -> str:
    prefix = git(specs_dir, "rev-parse", "--show-prefix").strip().strip("/")
    return "/".join([part for part in (prefix, *parts) if part])


def load_plans(plans_dir: Path) -> list[dict]:
    plans = []
    if not plans_dir.is_dir():
        return plans
    for folder in sorted(plans_dir.iterdir()):
        match = PLAN_DIR_PATTERN.match(folder.name)
        if not folder.is_dir() or not match:
            continue
        plan = {"name": folder.name, "number": int(match.group(1)), "dir": folder, "data": None}
        plan_file = folder / PLAN_FILE
        if plan_file.is_file():
            try:
                data = json.loads(plan_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = None
            if isinstance(data, dict) and data.get("status") in STATUSES:
                plan["data"] = data
        plans.append(plan)
    return plans


def write_plan_file(plan: dict, data: dict) -> None:
    (plan["dir"] / PLAN_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    plan["data"] = data


def latest(plans: list[dict]) -> dict | None:
    """編號最大、有 .plan.json 的 plan；只有它可以是進行中的 plan。"""
    known = [plan for plan in plans if plan["data"] is not None]
    return max(known, key=lambda item: item["number"]) if known else None


def is_closed(plan: dict, plans: list[dict]) -> bool:
    """已結案：狀態是已結案或舊格式的已交付，或已有編號更大的 plan。"""
    return plan["data"]["status"] != IN_PROGRESS or plan is not latest(plans)


def in_progress(plans: list[dict]) -> list[dict]:
    return [plan for plan in plans if plan["data"] and plan["data"]["status"] == IN_PROGRESS]


def delivery_commits(root: Path, name: str) -> list[str]:
    """這個 plan 的交付 commit（新到舊），以主旨 deliver(<plan>): 或 deliver(<plan>#N): 辨識。"""
    code, out, _ = run_git(root, "log", "-E", f"--grep=^deliver\\({name}(#[0-9]+)?\\): ", "--format=%H")
    return [line for line in out.split() if line] if code == 0 else []


def migrate_legacy(specs_dir: Path, plans: list[dict], write: bool = True) -> list[str]:
    """舊格式中編號最大、狀態為已交付的 plan 改回進行中（write 為 False 時只改記憶體中的資料），交付次數由 git log 推算；其他舊格式的已交付視同已結案，不改檔。"""
    plan = latest(plans)
    if plan is None or plan["data"] is None or plan["data"]["status"] != LEGACY_DELIVERED:
        return []
    root = repo_root(specs_dir)
    count = max(len(delivery_commits(root, plan["name"])), 1) if root else 1
    data = dict(plan["data"], status=IN_PROGRESS, deliveries=count)
    if write:
        write_plan_file(plan, data)
    else:
        plan["data"] = data
    return [f"{plan['name']} 是舊格式的已交付 plan，已改回進行中（已交付 {count} 次）；它是最新的 plan，交付後仍可修改"]


def is_bookkeeping(path: str, plan_rel: str) -> bool:
    """plan 資料夾中以「.」開頭的檔案或資料夾是各 skill 的記帳檔。"""
    if not path.startswith(plan_rel + "/"):
        return False
    return any(part.startswith(".") for part in path[len(plan_rel) + 1:].split("/"))


def undelivered(specs_dir: Path, root: Path, plan: dict, changes: list[dict]) -> list[dict]:
    """交付過的 plan 尚未交付的修改：truth（.truthignore 以外）與它的 plan 資料夾（記帳檔以外）的未 commit 變更。"""
    truth_rel = repo_relative(specs_dir, "truth")
    plan_rel = repo_relative(specs_dir, "plans", plan["name"])
    patterns = load_ignore(specs_dir / "truth")
    result = []
    for item in changes:
        path = item["path"]
        if path.startswith(truth_rel + "/") and not is_ignored(path[len(truth_rel) + 1:], patterns):
            result.append(item)
        elif path.startswith(plan_rel + "/") and not is_bookkeeping(path, plan_rel):
            result.append(item)
    return result


def load_ignore(truth_dir: Path) -> list[str]:
    ignore_file = truth_dir / ".truthignore"
    if not ignore_file.is_file():
        return []
    lines = ignore_file.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def is_ignored(path: str, patterns: list[str]) -> bool:
    parts = path.split("/")
    if any(part.startswith(".") for part in parts):
        return True
    return any(fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(parts[-1], pattern) for pattern in patterns)


def working_changes(root: Path, pathspec: str | None = None) -> list[dict]:
    """工作區相對於 HEAD 的變更（含尚未加入 git 的新檔），路徑相對於倉庫根目錄。"""
    args = ["status", "--porcelain", "--no-renames", "-z", "--untracked-files=all"]
    if pathspec:
        args += ["--", pathspec]
    changes = []
    for entry in git(root, *args).split("\0"):
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        status = "ADD" if "?" in code or "A" in code else "DEL" if "D" in code else "MOD"
        changes.append({"status": status, "path": path})
    return changes


def single_in_progress(plans: list[dict]) -> dict:
    current = in_progress(plans)
    if not current:
        raise Refused([{"reason": "沒有進行中的 plan", "next": NEXT_OPEN}])
    if len(current) > 1:
        names = "、".join(plan["name"] for plan in current)
        raise Refused([{"reason": f"同時有多個進行中的 plan：{names}", "next": "一次只能有一個進行中的 plan；請先交付或放棄多出來的 plan"}])
    return current[0]


def previous_owners(plans: list[dict]) -> list[dict]:
    """沿用編號最大的既有 plan 在 truth-changes.md 中的各節標題。"""
    for plan in sorted(plans, key=lambda item: item["number"], reverse=True):
        record = plan["dir"] / "truth-changes.md"
        if not record.is_file():
            continue
        owners = []
        for line in record.read_text(encoding="utf-8").splitlines():
            match = OWNER_PATTERN.match(line)
            if match:
                owners.append({"owner": match.group(1).strip("` "), "paths": match.group(2)})
        if owners:
            return owners
    return []


def run_open(specs_dir: Path, name: str, kind: str) -> dict:
    if kind not in KINDS:
        raise Abort(f"--kind 只接受 {'、'.join(KINDS)}，收到 {kind}。用法：plan_state.py open specs --name ranking --kind 技術修正")
    if not NAME_PATTERN.match(name):
        raise Abort(f"--name 只接受小寫英數與連字號的英文短名，收到 {name}。用法：plan_state.py open specs --name ranking")
    plans_dir, truth_dir = specs_dir / "plans", specs_dir / "truth"
    root = repo_root(specs_dir)
    if root is None:
        raise Refused([{"reason": "這個專案不是 git 倉庫，無法記錄 truth 的基準", "next": "在專案根目錄執行 git init 並建立第一個 commit 後，再開立 plan"}])
    code, head, _ = run_git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    if code != 0:
        raise Refused([{"reason": "倉庫還沒有任何 commit，無法記錄 truth 的基準", "next": "先把目前的專案內容建立第一個 commit，再開立 plan"}])
    plans = load_plans(plans_dir)
    refusals = []
    for plan in plans:
        if plan["data"] is None:
            refusals.append({"reason": f"{plan['name']} 沒有 {PLAN_FILE}，或其中的狀態無法辨識", "next": f"確認它是已結案還是進行中的 plan；不是 plan 的資料夾請移出 {plans_dir.name}/"})
    if refusals:
        raise Refused(refusals)
    migrate_legacy(specs_dir, plans, write=False)
    warnings = []
    previous = latest(plans)
    for plan in in_progress(plans):
        if plan is not previous:
            refusals.append({"reason": f"{plan['name']} 的狀態是進行中，但已有編號更大的 plan {previous['name']}", "next": f"只有最新的 plan 可以是進行中；請確認 {plan['name']}/{PLAN_FILE} 是否被手動修改，還原後再開立"})
    truth_rel = repo_relative(specs_dir, "truth")
    patterns = load_ignore(truth_dir)
    all_changes = working_changes(root)
    dirty = [item for item in all_changes if item["path"].startswith(truth_rel + "/") and not is_ignored(item["path"][len(truth_rel) + 1:], patterns)]
    pending_changes = []
    if previous is not None and previous["data"]["status"] == IN_PROGRESS:
        if not previous["data"].get("deliveries"):
            refusals.append({"reason": f"已有進行中的 plan {previous['name']}，還沒交付過", "next": "先完成並交付它（plan-package deliver），或放棄它（plan-package abandon）"})
        else:
            pending_changes = undelivered(specs_dir, root, previous, all_changes)
            if pending_changes:
                refusals.append({
                    "reason": f"{previous['name']} 交付後還有 {len(pending_changes)} 個尚未交付的修改",
                    "files": pending_changes,
                    "next": f"交付這些修改（plan-package deliver），或放棄它們（plan-package abandon 只還原到 {previous['name']} 上次交付的 commit）",
                })
    outside = [item for item in dirty if item not in pending_changes]
    if outside:
        refusals.append({
            "reason": f"truth 有 {len(outside)} 個未 commit 的修改，不屬於任何 plan",
            "files": outside,
            "next": "請使用者決定 commit 或還原這些修改後，再開立 plan",
        })
    if refusals:
        raise Refused(refusals)
    closed = None
    if previous is not None and previous["data"]["status"] == IN_PROGRESS:
        write_plan_file(previous, dict(previous["data"], status=CLOSED, closed=datetime.date.today().isoformat()))
        closed = previous["name"]
    number = max((plan["number"] for plan in plans), default=0) + 1
    plan_name = f"{number:03d}-{name}"
    plan_dir = plans_dir / plan_name
    plan_dir.mkdir(parents=True)
    data = {
        "id": plan_name,
        "status": IN_PROGRESS,
        "kind": kind,
        "base": head.strip(),
        "opened": datetime.date.today().isoformat(),
    }
    (plan_dir / PLAN_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    others = [item for item in all_changes if item not in dirty]
    if others:
        warnings.append(f"工作區另有 {len(others)} 個未 commit 的變更，交付這個 plan 時會一併 commit：" + "、".join(item["path"] for item in others))
    return {
        "ok": True, "plan": plan_name, "path": repo_relative(specs_dir, "plans", plan_name),
        "status": IN_PROGRESS, "kind": kind, "base": data["base"], "closed": closed, "truth_owners": previous_owners(plans), "warnings": warnings,
    }


def run_check(specs_dir: Path, target: str | None, owner: str | None, peek: bool = False) -> dict:
    plans = load_plans(specs_dir / "plans")
    migrated = migrate_legacy(specs_dir, plans)
    if target is None:
        plan = single_in_progress(plans)
    else:
        name = Path(target.replace("\\", "/").rstrip("/")).name
        matched = [item for item in plans if item["name"] == name]
        if not matched:
            raise Refused([{"reason": f"找不到 plan {name}", "next": NEXT_OPEN}])
        plan = matched[0]
        if plan["data"] is None:
            raise Refused([{"reason": f"{name} 沒有 {PLAN_FILE}，或其中的狀態無法辨識", "next": "plan 必須由 plan-package 的 open 開立"}])
        if is_closed(plan, plans):
            current = latest(plans)
            if current is plan:
                raise Refused([{"reason": f"{name} 的狀態是已結案，但沒有編號更大的 plan",
                                "next": f"後續的 plan 被放棄時，要依 abandon 列出的步驟以 git restore 還原 {name}/{PLAN_FILE}，還原後再執行"}])
            raise Refused([{"reason": f"{name} 已結案（已有後續的 plan {current['name']}），已結案的 plan 唯讀",
                            "next": f"要修改請在最新的 plan {current['name']} 進行，或{NEXT_OPEN}"}])
    data = plan["data"]
    plan_path = specs_dir / "plans" / plan["name"]
    result = {
        "ok": True, "plan": plan["name"], "path": plan_path.as_posix(),
        "status": data["status"], "kind": data.get("kind") or KINDS[0], "base": data.get("base", ""),
        "deliveries": data.get("deliveries", 0), "warnings": list(migrated),
    }
    try:
        status = plan_trace.run_status(str(plan_path), owner)
    except plan_trace.Abort as error:
        if owner and "不是相依表中的擁有者" in str(error):
            raise Abort(str(error))
        result["trace_error"] = str(error)
        result["warnings"].append(f"無法判定待補跑：{error}")
        return result
    result["pending"] = status["pending"]
    if owner:
        result["self"] = status["self"]
        result["upstream_pending"] = status["upstream_pending"]
        if not peek:
            plan_trace.mark_started(str(plan_path), owner)
    if status["pending"]:
        result["warnings"].append("待補跑：" + "、".join(item["owner"] for item in status["pending"]))
        result["cross_check"] = None
    else:
        try:
            result["cross_check"] = cross_check.run(str(plan_path), "round")
        except plan_trace.Abort as error:
            result["cross_check"] = {"ok": False, "error": str(error)}
        if not result["cross_check"].get("ok"):
            result["warnings"].append("沒有待補跑，但交叉檢查未通過")
        if result["cross_check"].get("warnings"):
            result["warnings"].append(f"交叉檢查另有 {len(result['cross_check']['warnings'])} 個先前 plan 留下的問題（不擋交付，見 cross_check.warnings）")
    return result


def run_abandon(specs_dir: Path) -> dict:
    plans = load_plans(specs_dir / "plans")
    warnings = migrate_legacy(specs_dir, plans)
    plan = single_in_progress(plans)
    root = repo_root(specs_dir)
    if root is None:
        raise Abort("這個專案不是 git 倉庫，無法列出還原步驟。")
    truth_rel = repo_relative(specs_dir, "truth")
    plan_rel = repo_relative(specs_dir, "plans", plan["name"])
    specs_rel = repo_relative(specs_dir)
    changes = working_changes(root)
    outside = [item for item in changes if not item["path"].startswith(specs_rel + "/")]
    deliveries = plan["data"].get("deliveries", 0)
    if deliveries:
        commits = delivery_commits(root, plan["name"])
        if not commits:
            raise Abort(f"{plan['name']} 已交付 {deliveries} 次，但 git log 找不到主旨為 deliver({plan['name']}) 的 commit。請確認交付的 commit 仍在目前的分支上。")
        source = commits[0]
        pending = undelivered(specs_dir, root, plan, changes)
        if not pending and not outside:
            return {"ok": True, "plan": plan["name"], "source": source, "steps": [], "changed_outside_specs": [], "warnings": warnings,
                    "note": f"{plan['name']} 在上次交付（{source[:12]}）之後沒有尚未交付的修改，不需要還原；本指令沒有修改任何檔案"}
        steps = [
            f"還原 truth 與 plan 資料夾中被修改與刪除的檔案：git restore --source={source[:12]} --staged --worktree -- \"{truth_rel}\" \"{plan_rel}\"",
            f"刪除上次交付之後新增的檔案：先以 git clean -nd -- \"{truth_rel}\" \"{plan_rel}\" 預覽，確認後執行 git clean -fd -- \"{truth_rel}\" \"{plan_rel}\"",
        ]
        reference, scope = source, "上次交付"
    else:
        base = plan["data"].get("base", "")
        steps = [
            f"還原 truth 中被修改與刪除的檔案：git restore --source={base[:12]} --staged --worktree -- \"{truth_rel}\"",
            f"刪除 truth 中這次新增的檔案：先以 git clean -nd -- \"{truth_rel}\" 預覽，確認後執行 git clean -fd -- \"{truth_rel}\"",
            f"刪除 plan 資料夾：\"{plan_rel}\"",
        ]
        closed = [item for item in plans if item["data"] and item["data"]["status"] == CLOSED and item["number"] < plan["number"]]
        previous = max(closed, key=lambda item: item["number"]) if closed else None
        if previous is not None and base:
            prev_file = repo_relative(specs_dir, "plans", previous["name"], PLAN_FILE)
            steps.append(f"把 {previous['name']} 改回進行中（開立 {plan['name']} 時把它標為已結案）：git restore --source={base[:12]} --staged --worktree -- \"{prev_file}\"")
        reference, scope = base, "基準"
    if outside:
        steps.append(f"還原這次修改的程式：{specs_rel}/ 以外有 {len(outside)} 個未 commit 的變更，逐一確認後以 git restore <路徑> 還原，新增的檔案自行刪除")
    commits_after = git(root, "rev-list", "--count", f"{reference}..HEAD").strip() if reference else "0"
    if commits_after != "0":
        warnings.append(f"{scope}之後已有 {commits_after} 個 commit，上述步驟不會移除它們，請自行決定是否保留")
    return {
        "ok": True, "plan": plan["name"], "source": reference, "steps": steps, "changed_outside_specs": outside, "warnings": warnings,
        "note": "以上步驟只供使用者自行執行，本指令沒有修改任何檔案",
    }


def run_files(specs_dir: Path) -> dict:
    plans = load_plans(specs_dir / "plans")
    warnings = migrate_legacy(specs_dir, plans)
    plan = single_in_progress(plans)
    root = repo_root(specs_dir)
    if root is None:
        raise Abort("這個專案不是 git 倉庫，無法列出將被 commit 的檔案。")
    files = working_changes(root)
    return {"ok": True, "plan": plan["name"], "delivery": plan["data"].get("deliveries", 0) + 1, "count": len(files), "files": files, "warnings": warnings}


def delivery_blockers(plan_path: Path) -> list[dict]:
    """交付前的防呆：仍有待補跑的擁有者、交付階段的交叉檢查未通過，或主圖檢查、原型檢查有擋下的項目時拒絕。"""
    refusals = []
    status = plan_trace.run_status(str(plan_path), None)
    if status["pending"]:
        names = "、".join(item["owner"] for item in status["pending"])
        refusals.append({"reason": f"仍有待補跑的擁有者：{names}", "next": "依 check 列出的順序補跑這些擁有者，結果是改了或不用改時記錄後再交付"})
    checked = cross_check.run(str(plan_path), "deliver")
    if not checked["ok"]:
        refusals.append({"reason": f"交付階段的交叉檢查有 {len(checked['problems'])} 個問題", "files": checked["problems"],
                         "next": "依每個問題寫明的交辦對象修正後再交付"})
    refusals += skill_check_blockers(plan_path)
    return refusals


CHECK_SCRIPTS = Path(__file__).resolve().parents[2] / "implement" / "scripts"
SKILL_CHECKS = (("主圖檢查", "domain_check.py", "依 implement 的主圖與原型檢查規範修正程式，或把需要改圖的項目交 domain-design 改圖、需要別名的項目交 system-analysis 補別名表後再交付"),
                ("原型檢查", "ui_check.py", "依 implement 的主圖與原型檢查規範修正程式並重新執行驗收測試，或把需要改原型的項目交 ui-ux-plan 後再交付"))


def skill_check_blockers(plan_path: Path) -> list[dict]:
    """交付前重跑 implement 的主圖檢查與原型檢查（全部範圍、交付階段），有擋下的項目、無法執行或找不到瀏覽器時拒絕。"""
    refusals = []
    for title, script, fix in SKILL_CHECKS:
        command = ["uv", "run", str(CHECK_SCRIPTS / script), str(plan_path.parent.parent), "--plan", plan_path.name, "--all", "--stage", "deliver"]
        try:
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        except FileNotFoundError:
            refusals.append({"reason": f"無法執行{title}：找不到 uv", "next": "安裝 uv（https://docs.astral.sh/uv/）後再交付"})
            continue
        except subprocess.TimeoutExpired:
            refusals.append({"reason": f"{title}超過 900 秒沒有結束", "next": f"單獨執行 {script} 找出卡住的原因後再交付"})
            continue
        if done.returncode == 0:
            continue
        if done.returncode != 1:
            refusals.append({"reason": f"無法執行{title}：{done.stderr.strip()[-600:]}", "next": "依錯誤訊息排除原因後再交付；不得略過這項檢查"})
            continue
        try:
            result = json.loads(done.stdout)
        except json.JSONDecodeError:
            refusals.append({"reason": f"{title}的輸出無法解析：{done.stdout.strip()[-600:]}", "next": f"單獨執行 {script} 確認輸出後再交付"})
            continue
        refusals.append({"reason": f"{title}有擋下的項目", "files": check_summary(result), "next": fix})
    return refusals


def check_summary(result: dict) -> list[str]:
    """把兩支檢查腳本擋下的項目整理成一行一項。"""
    lines = []
    blocking = result.get("blocking", {})
    lines += [f"主圖類別在程式找不到：{name}" for name in blocking.get("missing_classes", [])]
    lines += [f"主圖操作在程式找不到：{name}" for name in blocking.get("missing_operations", [])]
    lines += [f"空殼：{name}" for name in blocking.get("shells", [])]
    if result.get("missing_columns"):
        lines.append("UI 契約狀態表缺「原型」「驗收 AC」欄，交 ui-ux-plan 補上：" + "、".join(result["missing_columns"]))
    for item in result.get("results", []):
        if item.get("status") == "通過":
            continue
        detail = [f"缺少 {testid}" for testid in item.get("missing", [])]
        detail += [f"{testid} 的 {'；'.join(diffs)}" for testid, diffs in item.get("style_diffs", {}).items()]
        lines.append(f"原型 {item['key']}（{item['status']}）" + ("：" + "、".join(detail) if detail else f"：{item.get('next', '')}"))
    return lines


def run_deliver(specs_dir: Path, message_file: Path) -> dict:
    plans = load_plans(specs_dir / "plans")
    migrate_legacy(specs_dir, plans)
    plan = single_in_progress(plans)
    root = repo_root(specs_dir)
    if root is None:
        raise Abort("這個專案不是 git 倉庫，無法交付。")
    plan_rel = repo_relative(specs_dir, "plans", plan["name"])
    deliveries = plan["data"].get("deliveries", 0)
    if not [item for item in working_changes(root) if not is_bookkeeping(item["path"], plan_rel)]:
        raise Refused([{"reason": f"{plan['name']} 在上次交付之後沒有可交付的修改（只有記帳檔或沒有任何變更）",
                        "next": "不需要交付；有新的修改時再交付"}])
    try:
        blockers = delivery_blockers(specs_dir / "plans" / plan["name"])
    except plan_trace.Abort as error:
        raise Abort(f"無法確認交付條件：{error}")
    if blockers:
        raise Refused(blockers)
    if not message_file.is_file():
        raise Abort(f"找不到 commit 訊息檔 {message_file}。請先把訊息寫進檔案，再以 --message-file 傳入。")
    try:
        message_file.resolve().relative_to(root.resolve())
        raise Abort(f"commit 訊息檔 {message_file} 位於倉庫內，會被一併 commit。請放到倉庫以外的暫存目錄。")
    except ValueError:
        pass
    message = message_file.read_text(encoding="utf-8-sig").strip() + "\n"
    subject = message.splitlines()[0]
    number = deliveries + 1
    label = plan["name"] if number == 1 else f"{plan['name']}#{number}"
    if not re.match(rf"^deliver\({re.escape(label)}\): \S", subject):
        raise Abort(f"這是 {plan['name']} 的第 {number} 次交付，commit 訊息的第一行必須是「deliver({label}): 標題」，目前是「{subject}」。")
    plan_file = plan["dir"] / PLAN_FILE
    original = plan_file.read_text(encoding="utf-8")
    data = dict(plan["data"], status=IN_PROGRESS, deliveries=number, delivered=datetime.date.today().isoformat())
    plan_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    code, _, err = run_git(root, "add", "-A")
    if code == 0:
        code, _, err = run_git(root, "commit", "-F", "-", stdin=message.encode("utf-8"))
    if code != 0:
        plan_file.write_text(original, encoding="utf-8", newline="\n")
        run_git(root, "reset", "-q")
        raise Refused([{"reason": f"git commit 失敗：{err}", "next": f"沒有建立 commit，交付次數維持 {deliveries}；排除原因後重新交付，不要略過 commit hook"}])
    commit = git(root, "rev-parse", "HEAD").strip()
    return {
        "ok": True, "plan": plan["name"], "status": IN_PROGRESS, "delivery": number, "commit": commit, "subject": subject,
        "clean": not working_changes(root), "pushed": False,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理 plan package 的狀態：開立、檢查、放棄、列出交付檔案與交付。")
    commands = parser.add_subparsers(dest="command", required=True)
    specs_help = "specs 資料夾（其下有 plans/ 與 truth/），例如 specs"
    open_parser = commands.add_parser("open", help="開立新的 plan 資料夾與 .plan.json，並把前一個 plan 標為已結案；條件不符時拒絕且不建立或修改任何檔案")
    open_parser.add_argument("specs_dir", help=specs_help)
    open_parser.add_argument("--name", required=True, help="英文短名（小寫英數與連字號），例如 ranking")
    open_parser.add_argument("--kind", default="需求", help="plan 的種類：需求（預設，由 specify 開立）或 技術修正（沒有需求、只為技術修正 truth 或程式）")
    check = commands.add_parser("check", help="確認目標是進行中的 plan（最新、交付過也算），輸出路徑、基準、種類、交付次數、待補跑，沒有待補跑時一併執行交叉檢查；已結案的 plan 拒絕")
    check.add_argument("specs_dir", help=specs_help)
    check.add_argument("--plan", help="目標 plan 的資料夾名稱或路徑，例如 004-ranking；省略時採用唯一進行中的 plan")
    check.add_argument("--owner", help="呼叫者的 skill 名稱（相依表中的擁有者，例如 api-plan）；有帶時另輸出它自己的輸入差異與上游的待補跑，並記下它開始執行，之後要以 plan_trace.py record 結束；不是擁有者的 skill 不帶")
    check.add_argument("--peek", action="store_true", help="只查詢，不記下擁有者開始執行；不是要開始執行擁有者的 SOP、只想看狀態或某個擁有者的輸入差異時加上")
    abandon = commands.add_parser("abandon", help="輸出放棄進行中 plan 的還原步驟（交付過時只還原到上次交付的 commit），不修改任何檔案")
    abandon.add_argument("specs_dir", help=specs_help)
    files = commands.add_parser("files", help="列出交付時會被 commit 的檔案")
    files.add_argument("specs_dir", help=specs_help)
    deliver = commands.add_parser("deliver", help="記下進行中 plan 的交付次數並建立一個 commit，不推送；可多次交付")
    deliver.add_argument("specs_dir", help=specs_help)
    deliver.add_argument("--message-file", required=True, help="commit 訊息檔的路徑，必須放在倉庫以外；第一行在第 1 次交付為 deliver(NNN-短名): 標題，第 N 次為 deliver(NNN-短名#N): 標題")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    specs_dir = Path(args.specs_dir)
    if not specs_dir.is_dir():
        print(f"錯誤：找不到 specs 資料夾 {specs_dir}。請傳入其下有 plans/ 與 truth/ 的資料夾，例如 specs", file=sys.stderr)
        return 2
    try:
        if args.command == "open":
            result = run_open(specs_dir, args.name, args.kind)
        elif args.command == "check":
            result = run_check(specs_dir, args.plan, args.owner, args.peek)
        elif args.command == "abandon":
            result = run_abandon(specs_dir)
        elif args.command == "files":
            result = run_files(specs_dir)
        else:
            result = run_deliver(specs_dir, Path(args.message_file))
    except Refused as refused:
        print(json.dumps({"ok": False, "refusals": refused.refusals}, ensure_ascii=False, indent=2))
        return 1
    except Abort as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
