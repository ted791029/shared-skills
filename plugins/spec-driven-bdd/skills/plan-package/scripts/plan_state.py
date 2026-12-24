# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""管理 plan package 的狀態。分支上 main 還沒有的最新 plan 是進行中的 plan，交付過也可以繼續修改並再次交付；併入 main 或在同一個分支開立下一個 plan 之後就是已結案，唯讀。建議一個分支一個 plan，不強制。直接在 main 上開發時，編號最大的 plan 是進行中的 plan。判斷方式見 plan_git.py。
open 以目前的本地時間（YYYYMMDD-HHMMSS）為編號開立 plan 資料夾並寫入 .plan.json（狀態、種類、基準 commit），編號重複、不是 git 倉庫、進行中的 plan 還沒交付過或有尚未交付的修改、這個分支的 plan 都已經在 main 上，或 truth 有不屬於任何 plan 的未 commit 修改時拒絕；在同一個分支接著開立時，把前一個 plan 的狀態改為已結案，並提醒 PR 會變大、要一起合併；
check 確認目標是進行中的 plan，輸出路徑、基準、種類、交付次數、待補跑的擁有者與呼叫者自己的輸入差異，沒有待補跑時一併執行交叉檢查，帶 --owner 時記下擁有者的開始時間（加 --peek 只查詢、不記）；
abandon 只輸出還原步驟（交付過時只還原到最後一次交付的 commit，之後併入過 main 時還原到併入的 commit）；files 列出交付時會被 commit 的檔案，正在合併時把和 main 完全相同的檔案只算數量，使用者選了 rebase 時改列整個 feature 和 main 相比的檔案、會被 squash 的 commit 與備份分支；deliver 在有可交付的修改、沒有未解決的合併衝突、沒有待補跑、交付階段的交叉檢查通過，且要求合併檢查時 review.md 通過且未過期時，記下交付次數並以指定的訊息建立一個 commit，不推送；使用者為這次合併選了 rebase 時，先建立備份分支，再把分支上的 commit squash 成這一個、接在併入的 main 之後，commit 失敗時還原成交付前的狀態；最後輸出下一步是 /merge-review 還是開 PR。
plan 資料夾中以「.」開頭的檔案是各 skill 的記帳檔，不算尚未交付或可交付的修改。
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
import plan_git  # noqa: E402
import plan_trace  # noqa: E402

sys.path.append(str(Path(__file__).resolve().parents[2] / "merge-review" / "scripts"))
import review_state  # noqa: E402

NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
OWNER_PATTERN = re.compile(r"^##\s+(.+?)\s*[（(]\s*(.+?)\s*[）)]\s*$")
PLAN_FILE = plan_git.PLAN_FILE
IN_PROGRESS = plan_git.IN_PROGRESS
KINDS = ("需求", "技術修正")
NEXT_OPEN = "以 /specify 開立新的 plan，只為技術修正時以 plan-package open --kind 技術修正 開立；建議先從最新的 main 開新的分支"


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


def load_context(specs_dir: Path) -> dict:
    """倉庫根目錄、所有 plan 與進行中的 plan；不是 git 倉庫時拒絕。"""
    plans_dir = specs_dir / "plans"
    root = repo_root(specs_dir)
    if root is None:
        raise Refused([{"reason": "這個專案不是 git 倉庫，無法判斷 plan 的狀態與 truth 的基準", "next": "在專案根目錄執行 git init 並建立第一個 commit 後再執行"}])
    plans = plan_git.read_plans(plans_dir)
    plans_rel = repo_relative(specs_dir, "plans")
    return {"root": root, "plans": plans, "plans_rel": plans_rel, "active": plan_git.active_plans(plans, root, plans_rel)}


def unknown_folders(plans_dir: Path) -> list[str]:
    """名稱不是 YYYYMMDD-HHMMSS-短名 的資料夾；它們不會被當成 plan。"""
    return [item.name for item in sorted(plans_dir.iterdir()) if item.is_dir() and not item.name.startswith(".")
            and plan_git.plan_id(item.name) is None] if plans_dir.is_dir() else []


def delivery_commits(root: Path, name: str) -> list[str]:
    """這個 plan 的交付 commit（新到舊），以主旨 deliver(<plan>): 或 deliver(<plan>#N): 辨識。"""
    code, out, _ = run_git(root, "log", "-E", f"--grep=^deliver\\({name}(#[0-9]+)?\\): ", "--format=%H")
    return [line for line in out.split() if line] if code == 0 else []


def existing_paths(root: Path, source: str, paths: list[str]) -> list[str]:
    """source 或索引中有的路徑；兩邊都沒有的路徑會讓 git restore 整個失敗。"""
    return [path for path in paths if git(root, "ls-tree", "--name-only", source, "--", path).strip() or git(root, "ls-files", "--", path).strip()]


def changed_between(root: Path, older: str, newer: str, paths: list[str]) -> list[str]:
    """兩個 commit 之間，指定路徑底下改動的檔案；其中一個 commit 已經不在倉庫時是空的。"""
    code, out, _ = run_git(root, "diff", "--name-only", "--no-renames", "-z", older, newer, "--", *paths)
    return [path for path in out.split("\0") if path] if code == 0 else []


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


def single_in_progress(context: dict) -> dict:
    current = context["active"]
    if not current:
        raise Refused([{"reason": "沒有進行中的 plan", "next": NEXT_OPEN}])
    if len(current) > 1:
        names = "、".join(plan["name"] for plan in current)
        raise Refused([{"reason": f"這個分支有多個進行中的 plan：{names}", "next": plan_git.MANY_ACTIVE_NEXT}])
    return current[0]


def previous_owners(plans: list[dict]) -> list[dict]:
    """沿用最新的既有 plan 在 truth-changes.md 中的各節標題。"""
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


def truth_changed_between(root: Path, older: str, newer: str, truth_rel: str, patterns: list[str]) -> list[str]:
    """兩個 commit 之間 truth 底下（.truthignore 以外）改動的檔案。"""
    paths = git(root, "diff", "--name-only", "--no-renames", "-z", older, newer, "--", truth_rel).split("\0")
    return [path for path in paths if path and not is_ignored(path[len(truth_rel) + 1:], patterns)]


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
    context = load_context(specs_dir)
    plans = context["plans"]
    refusals = []
    for plan in plans:
        if plan["data"] is None:
            refusals.append({"reason": f"{plan['name']} 沒有 {PLAN_FILE}，或它不是合法的 JSON", "next": f"plan 必須由 plan-package 的 open 開立；不是 plan 的資料夾請移出 {plans_dir.name}/"})
    if refusals:
        raise Refused(refusals)
    number = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    taken = {plan["name"] for plan in plans} | plan_git.plans_on_main(root, context["plans_rel"])
    same = sorted(item for item in taken if plan_git.plan_id(item) == number)
    if same:
        raise Refused([{"reason": f"編號 {number} 已經被 {same[0]} 使用", "next": "等一秒後重新開立，編號會取新的時間"}])
    warnings = []
    ignored = unknown_folders(plans_dir)
    if ignored:
        warnings.append(f"{plans_dir.name}/ 有 {len(ignored)} 個資料夾的名稱不是 YYYYMMDD-HHMMSS-短名，不會被當成 plan：{'、'.join(ignored)}")
    working_on_main = plan_git.on_main(root)
    previous = single_in_progress(context) if context["active"] else None
    fork = plan_git.fork_point(root)
    base = fork or head.strip()
    own = []
    if not working_on_main:
        at_fork, on_main = plan_git.plans_at(root, base, context["plans_rel"]), plan_git.plans_on_main(root, context["plans_rel"])
        opened = [plan["name"] for plan in plans if plan["name"] not in at_fork]
        own = [name for name in opened if name not in on_main]
        if opened and not own:
            refusals.append({"reason": f"這個分支的 plan {'、'.join(opened)} 已經在 main 上", "next": "從最新的 main 開新的分支，再開立 plan"})
        if own:  # 從前一個 plan 最後一次交付算起，之前的異動屬於先前的 plan
            base = next(iter(delivery_commits(root, own[-1])), head.strip())
    truth_rel = repo_relative(specs_dir, "truth")
    patterns = load_ignore(truth_dir)
    all_changes = working_changes(root)
    dirty = [item for item in all_changes if item["path"].startswith(truth_rel + "/") and not is_ignored(item["path"][len(truth_rel) + 1:], patterns)]
    pending_changes = []
    if previous is not None:
        if not previous["data"].get("deliveries"):
            refusals.append({"reason": f"已有進行中的 plan {previous['name']}，還沒交付過", "next": "先完成並交付它（plan-package deliver），或放棄它（plan-package abandon）" + ("" if working_on_main else "；要同時做別的功能時，從最新的 main 開新的分支再開立")})
        else:
            previous_rel = repo_relative(specs_dir, "plans", previous["name"])
            pending_changes = undelivered(specs_dir, root, previous, all_changes) if working_on_main else [item for item in all_changes if not is_bookkeeping(item["path"], previous_rel)]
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
    earlier = [] if base == head.strip() else truth_changed_between(root, plan_git.effective_base(root, base), head.strip(), truth_rel, patterns)
    if earlier:
        warnings.append(f"這個分支在開立 plan 之前已 commit 了 {len(earlier)} 個 truth 的修改，算進這個 plan，請由各 truth owner 記進 truth-changes.md：" + "、".join(earlier))
    if own:
        warnings.append(f"這個分支另有 {len(own)} 個還沒併入 main 的 plan（{'、'.join(own)}）：PR 會變大，而且只能一起合併。要分開合併時，請改為從最新的 main 開新的分支再開立。{own[-1]} 已結案、唯讀，之後的修正記在新的 plan")
    if working_on_main and plan_git.main_refs(root):
        warnings.append("目前直接在 main 上開發；多人協作時請先開新的分支再開立 plan，一個 plan 一個分支、一個 PR")
    plan_name = f"{number}-{name}"
    plan_dir = plans_dir / plan_name
    plan_dir.mkdir(parents=True)
    data = {
        "id": plan_name,
        "status": IN_PROGRESS,
        "kind": kind,
        "base": base,
        "opened": datetime.date.today().isoformat(),
    }
    if base != head.strip():
        data["head"] = head.strip()
    if previous and not working_on_main:
        data["previous"] = previous["name"]
        closed = dict(previous["data"], status=plan_git.CLOSED, closed=datetime.date.today().isoformat())
        (previous["dir"] / PLAN_FILE).write_text(json.dumps(closed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (plan_dir / PLAN_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    others = [item for item in all_changes if item not in dirty]
    if others:
        warnings.append(f"工作區另有 {len(others)} 個未 commit 的變更，交付這個 plan 時會一併 commit：" + "、".join(item["path"] for item in others))
    return {
        "ok": True, "plan": plan_name, "path": repo_relative(specs_dir, "plans", plan_name),
        "status": IN_PROGRESS, "kind": kind, "base": data["base"], "closed": previous["name"] if previous else None, "truth_owners": previous_owners(plans), "warnings": warnings,
    }


def run_check(specs_dir: Path, target: str | None, owner: str | None, peek: bool = False) -> dict:
    context = load_context(specs_dir)
    plans, active = context["plans"], context["active"]
    if target is None:
        plan = single_in_progress(context)
    else:
        name = Path(target.replace("\\", "/").rstrip("/")).name
        matched = [item for item in plans if item["name"] == name]
        if not matched:
            hint = "" if plan_git.plan_id(name) else "；plan 的名稱是 YYYYMMDD-HHMMSS-短名，例如 20261212-093000-ranking"
            raise Refused([{"reason": f"找不到 plan {name}{hint}", "next": NEXT_OPEN}])
        plan = matched[0]
        if plan["data"] is None:
            raise Refused([{"reason": f"{name} 沒有 {PLAN_FILE}，或它不是合法的 JSON", "next": "plan 必須由 plan-package 的 open 開立"}])
        if plan not in active:
            why = plan_git.closed_reason(name, plans, context["root"], context["plans_rel"])
            current = f"要修改請在進行中的 plan {active[-1]['name']} 進行，或" if active else ""
            raise Refused([{"reason": f"{name} 已結案（{why}），已結案的 plan 唯讀", "next": f"{current}{NEXT_OPEN}"}])
        single_in_progress(context)
    data = plan["data"]
    plan_path = specs_dir / "plans" / plan["name"]
    result = {
        "ok": True, "plan": plan["name"], "path": plan_path.as_posix(),
        "status": data["status"], "kind": data.get("kind") or KINDS[0], "base": plan_git.effective_base(context["root"], str(data.get("base") or "")),
        "deliveries": data.get("deliveries", 0), "warnings": [],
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
    if status["from_main"]:
        result["from_main"] = status["from_main"]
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


def restore_steps(title: str, root: Path, source: str, paths: list[str]) -> list[str]:
    """還原指定路徑的步驟；source 與索引中都沒有這些路徑時不需要還原。"""
    found = existing_paths(root, source, paths)
    return [f"{title}：git restore --source={source[:12]} --staged --worktree -- " + " ".join(f'"{path}"' for path in found)] if found else []


def run_abandon(specs_dir: Path) -> dict:
    context = load_context(specs_dir)
    plan, root, warnings = single_in_progress(context), context["root"], []
    truth_rel = repo_relative(specs_dir, "truth")
    plan_rel = repo_relative(specs_dir, "plans", plan["name"])
    specs_rel = repo_relative(specs_dir)
    changes = working_changes(root)
    outside = [item for item in changes if not item["path"].startswith(specs_rel + "/")]
    deliveries = plan["data"].get("deliveries", 0)
    if plan_git.merge_head(root):
        return {"ok": True, "plan": plan["name"], "source": git(root, "rev-parse", "HEAD").strip(),
                "steps": ["取消還沒 commit 的合併，並捨棄合併後的所有修改：git merge --abort"], "changed_outside_specs": outside, "warnings": warnings,
                "note": "正在合併 main，只能先取消合併；要還原更早的修改時，取消後再執行一次 abandon。本指令沒有修改任何檔案"}
    if deliveries:
        commits = delivery_commits(root, plan["name"])
        if not commits:
            raise Abort(f"{plan['name']} 已交付 {deliveries} 次，但 git log 找不到主旨為 deliver({plan['name']}) 的 commit。請確認交付的 commit 仍在目前的分支上。")
        merges = git(root, "rev-list", "--first-parent", "--merges", f"{commits[0]}..HEAD").split()
        source = merges[0] if merges else commits[0]  # 交付後併入過 main 時還原到併入的 commit，別人的內容才會留著
        scope = "上次交付後併入 main 的 commit" if merges else "上次交付"
        kept = int(git(root, "rev-list", "--first-parent", "--no-merges", "--count", f"{commits[0]}..{source}"))
        if kept:
            warnings.append(f"上次交付之後、併入 main 之前已有 {kept} 個 commit，它們的修改會保留，請自行決定是否還原")
        pending = undelivered(specs_dir, root, plan, changes)
        restored = [truth_rel, plan_rel]
        if not pending and not outside and not changed_between(root, source, "HEAD", restored):
            return {"ok": True, "plan": plan["name"], "source": source, "steps": [], "changed_outside_specs": [], "warnings": warnings,
                    "note": f"{plan['name']} 在{scope}（{source[:12]}）之後沒有尚未交付的修改，不需要還原；本指令沒有修改任何檔案"}
        steps = restore_steps("還原 truth 與 plan 資料夾中被修改與刪除的檔案", root, source, restored)
        steps += [
            f"刪除{scope}之後新增的檔案：先以 git clean -nd -- \"{truth_rel}\" \"{plan_rel}\" 預覽，確認後執行 git clean -fd -- \"{truth_rel}\" \"{plan_rel}\"",
        ]
    else:
        stored, opened_at = str(plan["data"].get("base") or ""), str(plan["data"].get("head") or "")
        source, scope, restored = plan_git.effective_base(root, stored), "基準", [truth_rel]
        # 開立之前就 commit 在這個分支的 truth 修改不屬於要放棄的內容；之後併入過 main 時，從 main 的內容開始逐檔補回
        earlier = changed_between(root, stored, opened_at, restored) if opened_at else []
        if earlier and source == stored:
            source, scope, earlier = opened_at, "開立", []
        steps = restore_steps("還原 truth 中被修改與刪除的檔案", root, source, restored)
        steps += [
            f"刪除 truth 中這次新增的檔案：先以 git clean -nd -- \"{truth_rel}\" 預覽，確認後執行 git clean -fd -- \"{truth_rel}\"",
            f"刪除 plan 資料夾：\"{plan_rel}\"",
        ]
        if plan["data"].get("previous"):
            steps.append(f"把 {plan['data']['previous']} 改回進行中：git restore --source={stored[:12]} --staged --worktree -- \"{repo_relative(specs_dir, 'plans', plan['data']['previous'], PLAN_FILE)}\"")
        both = set(changed_between(root, stored, source, restored))
        own = [path for path in earlier if path not in both]
        if own:
            steps.append(f"補回開立 plan 之前就 commit 的修改：git restore --source={opened_at[:12]} --staged --worktree -- " + " ".join(f'"{path}"' for path in own))
        if len(own) < len(earlier):
            warnings.append("以下檔案在開立 plan 之前就 commit 過修改，之後 main 也改了，還原後只剩 main 的內容，要保留開立前的修改請自行合併："
                            + "、".join(path for path in earlier if path in both))
    if outside:
        steps.append(f"還原這次修改的程式：{specs_rel}/ 以外有 {len(outside)} 個未 commit 的變更，逐一確認後以 git restore <路徑> 還原，新增的檔案自行刪除")
    undone = changed_between(root, source, "HEAD", restored)
    if undone:
        warnings.append(f"{scope}之後已經 commit 的 {len(undone)} 個檔案也會被還原，commit 本身不會移除，還原後要再 commit 一次：" + "、".join(undone))
    return {
        "ok": True, "plan": plan["name"], "source": source, "steps": steps, "changed_outside_specs": outside, "warnings": warnings,
        "note": "以上步驟只供使用者自行執行，本指令沒有修改任何檔案",
    }


def run_files(specs_dir: Path) -> dict:
    context = load_context(specs_dir)
    plan, root = single_in_progress(context), context["root"]
    files = working_changes(root)
    same = same_as_main(root, files)
    listed = [item for item in files if item["path"] not in same]
    result = {"ok": True, "plan": plan["name"], "delivery": plan["data"].get("deliveries", 0) + 1, "count": len(listed), "files": listed, "warnings": []}
    merging = plan_git.merge_head(root)
    if merging and rebase_chosen(specs_dir, root, plan["name"], merging):
        listed = changes_from(root, merging)
        commits = review_state.commits_of(root, f"{merging}..HEAD")
        return result | {"count": len(listed), "files": listed, "rebase": {
            "main": merging, "commits": commits, "backup": backup_name(root, result["delivery"]), "coauthors": coauthors(root, merging, commits)}}
    return result | {"from_main": {"commit": merging, "count": len(same)}} if merging else result


def rebase_chosen(specs_dir: Path, root: Path, name: str, merging: str) -> bool:
    """使用者為正在併入的 main 選了 rebase。"""
    record = review_state.load_record(review_state.read_at(root, None, repo_relative(specs_dir, "plans", name, review_state.RECORD)))
    return review_state.chosen_method(record, merging) == review_state.REBASE


def changes_from(root: Path, commit: str) -> list[dict]:
    """工作目錄（含還沒加入 git 的新檔）和 commit 相比不同的檔案。"""
    parts = git(root, "diff", "--name-status", "--no-renames", "-z", commit).split("\0")
    found = {path: {"A": "ADD", "D": "DEL"}.get(code[:1], "MOD") for code, path in zip(parts[::2], parts[1::2])}
    found |= {path: "ADD" for path in git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0") if path and path not in found}
    return [{"status": status, "path": path} for path, status in sorted(found.items())]


def coauthors(root: Path, merging: str, commits: list[dict]) -> list[str]:
    """squash 之後要以 Co-authored-by 保留的人：別人的 commit 的作者，與原本 commit 訊息中的共同作者。"""
    found = {item["email"].lower(): f"{item['author']} <{item['email']}>" for item in commits if not review_state.is_me(root, item["author"], item["email"])}
    for line in git(root, "log", "--no-merges", "--format=%(trailers:key=Co-authored-by,valueonly,unfold)", f"{merging}..HEAD").splitlines():
        match = re.match(r"^(.*?)\s*<([^<>]+)>$", line.strip())
        if match and not review_state.is_me(root, match.group(1), match.group(2)):
            found.setdefault(match.group(2).lower(), line.strip())
    return list(found.values())


def backup_name(root: Path, number: int) -> str:
    """squash 之前保留原本 commit 的分支名稱；已經有同名的分支時加上流水號。"""
    name = f"backup/{review_state.current_branch(root)}-{number}"
    taken = set(git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())
    return next(item for item in (name, *(f"{name}-{count}" for count in range(2, len(taken) + 3))) if item not in taken)


MERGE_FILES = ("MERGE_HEAD", "MERGE_MODE", "MERGE_MSG")


def commit_on_main(root: Path, main: str, backup: str, message: str) -> str:
    """把分支上的 commit 與這次的合併結果 squash 成一個 commit，接在 main 之後；失敗時還原 HEAD 與合併狀態並刪除備份分支，回傳原因。索引由呼叫者還原。"""
    head = git(root, "rev-parse", "HEAD").strip()
    files = {name: root / git(root, "rev-parse", "--git-path", name).strip() for name in MERGE_FILES}
    kept = {name: path.read_bytes() for name, path in files.items() if path.is_file()}
    code, _, err = run_git(root, "branch", "--no-track", backup, head)
    if code != 0:
        return f"無法建立備份分支 {backup}：{err}"
    for args, stdin in ((("merge", "--quit"), None), (("reset", "-q", "--soft", main), None), (("commit", "-F", "-"), message.encode("utf-8"))):
        code, out, err = run_git(root, *args, stdin=stdin)
        if code != 0:
            break
    else:
        return ""
    reason = err or out.strip() or f"git {args[0]} 結束代碼 {code}"
    run_git(root, "update-ref", "-m", "plan-package: 還原失敗的 rebase 交付", "HEAD", head)
    for name, content in kept.items():
        files[name].write_bytes(content)
    run_git(root, "branch", "-q", "-D", backup)
    return reason


def same_as_main(root: Path, changes: list[dict]) -> set[str]:
    """正在合併時，變更中和併入的 main 內容完全相同的檔案。"""
    merging = plan_git.merge_head(root)
    if not merging:
        return set()
    differs = {path for path in git(root, "diff", "--name-only", "--no-renames", "-z", merging).split("\0") if path}
    known = {path for path in git(root, "ls-tree", "-r", "-z", "--name-only", merging).split("\0") if path}
    return {item["path"] for item in changes if item["path"] not in differs and (item["path"] in known or item["status"] == "DEL")}


def review_check(specs_dir: Path, name: str, ref: str | None = None) -> dict:
    """merge-review 的檢查結果；沒有 ref 時是交付前的檢查，有 ref 時檢查那個 commit 能不能開 PR。"""
    root, plans_rel = plan_git.locate(specs_dir / "plans")
    return review_state.run_check(root, plans_rel, argparse.Namespace(plan=name, ref=ref, fetch=False, delivery=ref is None))


def review_blockers(plan_path: Path) -> list[dict]:
    """要求合併檢查時，review.md 沒有通過或已經過期就不能交付。"""
    result = review_check(plan_path.parent.parent, plan_path.name)
    return [{"reason": f"合併檢查：{item['reason']}", **({"files": item["files"]} if item.get("files") else {}), "next": item["next"]} for item in result["failures"]]


def after_delivery(specs_dir: Path, name: str, commit: str) -> dict:
    """交付之後該做什麼。"""
    if plan_git.on_main(plan_git.locate(specs_dir / "plans")[0]):
        return {"next": "不需要合併檢查", "why": "目前直接在 main 上開發"}
    try:
        result = review_check(specs_dir, name, commit)
    except (review_state.ReviewError, plan_git.GitError) as error:
        return {"next": "執行 /merge-review", "why": str(error)}
    if result["ok"]:
        return {"next": "不需要合併檢查", "why": result["note"]} if "note" in result else push_step(plan_git.locate(specs_dir / "plans")[0], commit, f"review.md 和 main 的 {result['main'][:7]} 比對通過")
    return {"next": "執行 /merge-review", "why": "；".join(item["reason"] for item in result["failures"])}


def push_step(root: Path, commit: str, why: str) -> dict:
    """推送的下一步。本機記得的遠端分支不在新的歷史上時，要 force push；其中有本機任何分支都沒有的 commit 時，先處理那些 commit。"""
    branch = review_state.current_branch(root)
    remote = plan_git.commit_of(root, f"refs/remotes/origin/{branch}") if branch else None
    if not remote or plan_git.is_ancestor(root, remote, commit):
        return {"next": "推送並開 PR，已有 PR 時直接推送", "why": why}
    unseen = review_state.commits_of(root, remote, "--not", commit, "--branches")
    if unseen:
        return {"next": f"先不要推送：遠端的 {branch} 有 {len(unseen)} 個本機分支沒有的 commit，請先決定怎麼保留", "why": "、".join(f"{item['commit']} {item['subject']}（{item['author']}）" for item in unseen)}
    return {"next": "以 push 的指令推送並開 PR，已有 PR 時直接推送", "push": f"git push --force-with-lease --force-if-includes origin {branch}", "why": f"{why}；遠端的 {branch} 還是 squash 之前的 commit，一般的推送會被拒絕"}


def delivery_blockers(plan_path: Path) -> list[dict]:
    """交付前的防呆：仍有待補跑的擁有者、交付階段的交叉檢查未通過，主圖檢查、原型檢查有擋下的項目，或要求合併檢查而 review.md 沒通過時拒絕。"""
    refusals = review_blockers(plan_path)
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


CONFLICT_PATTERN = re.compile(rb"^(?:<{7}|>{7}) ", re.MULTILINE)


def conflict_blockers(root: Path, changes: list[dict]) -> list[dict]:
    """還沒解決的合併衝突：git 標為未合併的檔案，或變更的檔案中留有衝突標記。"""
    unmerged = {path for path in git(root, "diff", "--name-only", "--diff-filter=U", "-z").split("\0") if path}
    for item in changes:
        path = root / item["path"]
        if item["status"] != "DEL" and path.is_file() and CONFLICT_PATTERN.search(path.read_bytes()):
            unmerged.add(item["path"])
    return [{"reason": f"有 {len(unmerged)} 個檔案的合併衝突還沒解決", "files": sorted(unmerged), "next": "解決衝突、刪除衝突標記並以 git add 標記已解決後再交付"}] if unmerged else []


def run_deliver(specs_dir: Path, message_file: Path) -> dict:
    context = load_context(specs_dir)
    plan, root = single_in_progress(context), context["root"]
    plan_rel = repo_relative(specs_dir, "plans", plan["name"])
    deliveries = plan["data"].get("deliveries", 0)
    changes = working_changes(root)
    conflicts = conflict_blockers(root, changes)
    if conflicts:
        raise Refused(conflicts)
    if not plan_git.merge_head(root) and not [item for item in changes if not is_bookkeeping(item["path"], plan_rel)]:
        raise Refused([{"reason": f"{plan['name']} 在上次交付之後沒有可交付的修改（只有記帳檔或沒有任何變更）",
                        "next": "不需要交付；有新的修改時再交付"}])
    try:
        blockers = delivery_blockers(specs_dir / "plans" / plan["name"])
    except (plan_trace.Abort, review_state.ReviewError, plan_git.GitError) as error:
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
    merging = plan_git.merge_head(root)
    rebasing = bool(merging) and rebase_chosen(specs_dir, root, plan["name"], merging)
    blocked = review_state.rebase_blockers(root, context["plans_rel"], plan["name"], merging) if rebasing else []
    if blocked:
        raise Refused([{"reason": f"不能以 rebase 交付：{item}", "next": "重新執行 /merge-review 並改選 merge"} for item in blocked])
    backup = backup_name(root, number) if rebasing else None
    squashed = len(review_state.commits_of(root, f"{merging}..HEAD")) if rebasing else 0
    plan_file = plan["dir"] / PLAN_FILE
    original = plan_file.read_text(encoding="utf-8")
    index = git(root, "write-tree").strip()
    data = dict(plan["data"], status=IN_PROGRESS, deliveries=number, delivered=datetime.date.today().isoformat())
    plan_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    code, _, err = run_git(root, "add", "-A")
    if code == 0 and rebasing:
        err = commit_on_main(root, merging, backup, message)
        code = 1 if err else 0
    elif code == 0:
        code, _, err = run_git(root, "commit", "-F", "-", stdin=message.encode("utf-8"))
    if code != 0:
        plan_file.write_text(original, encoding="utf-8", newline="\n")
        run_git(root, "read-tree", index)  # 不用 git reset：它會一併清掉還沒 commit 的合併狀態
        run_git(root, "update-index", "-q", "--refresh")
        raise Refused([{"reason": f"git commit 失敗：{err}", "next": f"沒有建立 commit，交付次數維持 {deliveries}；排除原因後重新交付，不要略過 commit hook"}])
    commit = git(root, "rev-parse", "HEAD").strip()
    return {
        "ok": True, "plan": plan["name"], "status": IN_PROGRESS, "delivery": number, "commit": commit, "subject": subject,
        **({"rebase": {"main": merging, "squashed": squashed, "backup": backup, "undo": f"git reset --keep {backup}"}} if rebasing else {}),
        "clean": not working_changes(root), "pushed": False, "after": after_delivery(specs_dir, plan["name"], commit),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理 plan package 的狀態：開立、檢查、放棄、列出交付檔案與交付。")
    commands = parser.add_subparsers(dest="command", required=True)
    specs_help = "specs 資料夾（其下有 plans/ 與 truth/），例如 specs"
    open_parser = commands.add_parser("open", help="以目前的本地時間為編號開立新的 plan 資料夾與 .plan.json；條件不符時拒絕且不建立或修改任何檔案")
    open_parser.add_argument("specs_dir", help=specs_help)
    open_parser.add_argument("--name", required=True, help="英文短名（小寫英數與連字號），例如 ranking")
    open_parser.add_argument("--kind", default="需求", help="plan 的種類：需求（預設，由 specify 開立）或 技術修正（沒有需求、只為技術修正 truth 或程式）")
    check = commands.add_parser("check", help="確認目標是進行中的 plan（分支上 main 還沒有的那個，交付過也算），輸出路徑、基準、種類、交付次數、待補跑，沒有待補跑時一併執行交叉檢查；已結案的 plan 拒絕")
    check.add_argument("specs_dir", help=specs_help)
    check.add_argument("--plan", help="目標 plan 的資料夾名稱或路徑，例如 20261212-093000-ranking；省略時採用唯一進行中的 plan")
    check.add_argument("--owner", help="呼叫者的 skill 名稱（相依表中的擁有者，例如 api-plan）；有帶時另輸出它自己的輸入差異與上游的待補跑，並記下它開始執行，之後要以 plan_trace.py record 結束；不是擁有者的 skill 不帶")
    check.add_argument("--peek", action="store_true", help="只查詢，不記下擁有者開始執行；不是要開始執行擁有者的 SOP、只想看狀態或某個擁有者的輸入差異時加上")
    abandon = commands.add_parser("abandon", help="輸出放棄進行中 plan 的還原步驟（交付過時只還原到上次交付的 commit），不修改任何檔案")
    abandon.add_argument("specs_dir", help=specs_help)
    files = commands.add_parser("files", help="列出交付時會被 commit 的檔案；使用者選了 rebase 時另列會被 squash 的 commit、備份分支與要保留的共同作者")
    files.add_argument("specs_dir", help=specs_help)
    deliver = commands.add_parser("deliver", help="記下進行中 plan 的交付次數並建立一個 commit，不推送；可多次交付。使用者選了 rebase 時，這個 commit 取代分支上原本的 commit，原本的留在備份分支")
    deliver.add_argument("specs_dir", help=specs_help)
    deliver.add_argument("--message-file", required=True, help="commit 訊息檔的路徑，必須放在倉庫以外；第一行在第 1 次交付為 deliver(<plan 資料夾名稱>): 標題，第 N 次為 deliver(<plan 資料夾名稱>#N): 標題")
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
    except (Abort, plan_git.GitError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
