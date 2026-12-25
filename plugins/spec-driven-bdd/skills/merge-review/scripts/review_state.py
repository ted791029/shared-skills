# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""管理合併檢查的紀錄，並檢查 review.md 的結論還算不算數。
status 輸出現在該合併、接著做還是先交付，以及上次報告的問題與回答；save 重跑四版比對、讀取全端點測試的結果，算出能不能合併，寫入 .merge-review.json 與 合併比對.md（review.md 由呼叫者撰寫）；兩邊都改過的內容漏了行，又沒有列成問題或寫明理由時，不能合併；
start 依使用者選的方式併入 main，選擇只對這次的 main 有效：merge 執行 git merge --no-commit --no-ff；rebase 先建立備份分支，把分支上的 commit 壓成一個（連同還沒 commit 的記帳檔），再 rebase 到 main，失敗時還原成執行前的狀態。continue 在解完衝突後完成 rebase。兩者都不推送，測試後補的修改由 plan-package 的交付併進同一個 commit；
ask 在規格的衝突解完、程式還沒解之前，記下規格上要問的問題（沒有時也要記，status 才知道規格已經核對過），這時還沒有比對結果，問題的代號由之後的 save 以 links 補上；
answer 記下使用者的回答與「已和同事確認」，並寫回 review.md；install-ci 把檢查用的兩支腳本與 GitHub Actions 設定放進專案的 .github/；
check 只檢查、不修改任何檔案：結論通過、問題都已回答、檢查之後內容沒有再變、記錄的 main 就是 main 最新的 commit。本機看工作目錄，GitHub Actions 的 PR 中看分支本身的 commit；加上 --delivery 時只在正在合併、rebase 還沒交付或報告還沒交付時才要求通過。
內容有沒有變，以「和記錄的 main 相比有哪些檔案不同」判斷；review.md、合併比對.md、plan 資料夾中以「.」開頭的記帳檔與每次執行都會重寫的結果檔不算內容。
exit code：0 通過或完成；1 不通過或拒絕，原因與下一步在 stdout 的 JSON；2 無法執行，stderr 寫出怎麼修正。"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PLAN_GIT_DIRS = (HERE, HERE.parents[1] / "plan-package" / "scripts")  # 放進專案的 .github/ 時，plan_git.py 在同一個資料夾
sys.path.insert(0, str(next((item for item in PLAN_GIT_DIRS if (item / "plan_git.py").is_file()), PLAN_GIT_DIRS[-1])))
import plan_git  # noqa: E402

REVIEW, DETAILS, RECORD = "review.md", "合併比對.md", ".merge-review.json"
GENERATED = {".verify-result.json", ".dsl-refine.json", ".plan-trace.json"}
PASSED, BLOCKED = "可以合併", "還不能合併"
RERUN = "請重新執行 /merge-review"
CONTINUE = "解完衝突並 git add 之後，以 review_state.py continue 完成 rebase"
PENDING, NOT_APPLICABLE = "回答之後還沒有重新檢查", "不適用"
ASKED, ANSWERED, CLEAR = "等回答", "已回答，照回答修改規格後再解程式的衝突", "沒有問題，接著解程式的衝突"  # 規格先核對的進度
CI_DIR, CI_WORKFLOW = Path(".github") / "merge-review", Path(".github") / "workflows" / "merge-review.yml"
CI_SCRIPTS = (HERE / "review_state.py", PLAN_GIT_DIRS[-1] / "plan_git.py")
LISTED = 20
MERGE, REBASE = "merge", "rebase"
STOPPED, ON_MAIN, CANCELLED = "停在衝突", "已接到 main 之後", "已取消"  # 選了 rebase、還沒交付時的三種狀態
LINE_ISSUES = {"lost_from_main": "漏掉 main 的", "lost_from_mine": "漏掉我的", "back_after_main_removed": "main 刪掉的又出現", "back_after_mine_removed": "我刪掉的又出現"}  # in_none 只是合併時新寫的行，不擋


class ReviewError(Exception):
    """無法執行；訊息要寫出怎麼修正。"""


def run(root: Path, *args: str, env: dict | None = None) -> tuple[int, str, str]:
    done = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root, capture_output=True, env={**os.environ, **(env or {})})
    return done.returncode, done.stdout.decode("utf-8", errors="replace"), done.stderr.decode("utf-8", errors="replace").strip()


def git(root: Path, *args: str, env: dict | None = None) -> str:
    code, out, err = run(root, *args, env=env)
    if code != 0:
        raise ReviewError(f"git {' '.join(args[:2])} 執行失敗：{err}")
    return out


def short(commit: str) -> str:
    return commit[:7]


# ---------- 版本與內容 ----------

def main_tip(root: Path) -> str | None:
    """main 最新的 commit；本機與 origin 上的取比較新的。"""
    return plan_git.newest(root, [commit for commit in (plan_git.commit_of(root, ref) for ref in plan_git.main_refs(root)) if commit])


def fetch_main(root: Path) -> str | None:
    """取回 origin 上的 main；失敗時回傳提醒。"""
    refs = [ref for ref in plan_git.main_refs(root) if ref.startswith("refs/remotes/origin/")]
    if not refs:
        return None
    name = refs[0].removeprefix("refs/remotes/origin/")
    code, _, err = run(root, "fetch", "-q", "origin", f"+refs/heads/{name}:{refs[0]}", env={"GIT_TERMINAL_PROMPT": "0"})
    return f"無法取回 origin 的 {name}（{err.splitlines()[-1] if err else code}），以本機已有的版本判斷" if code else None


def report_pending(record: dict, head: str, tip: str | None) -> bool:
    """報告產生之後還沒有交付，main 也沒有再前進；status 以此判斷能不能接續，交付以此判斷要不要求報告通過。"""
    return bool(record.get("mine")) and record["mine"] == head and record.get("main") == tip


def changed_paths(root: Path) -> list[str]:
    """工作目錄中還沒 commit 的檔案。"""
    entries = git(root, "status", "--porcelain", "--no-renames", "-z", "--untracked-files=all").split("\0")
    return [entry[3:] for entry in entries if len(entry) > 3]


def unmerged_paths(root: Path) -> list[str]:
    return sorted(path for path in git(root, "diff", "--name-only", "--diff-filter=U", "-z").split("\0") if path)


def is_content(path: str, plan_rel: str) -> bool:
    """算不算合併檢查看過的內容。"""
    if path.rsplit("/", 1)[-1] in GENERATED:
        return False
    if not path.startswith(f"{plan_rel}/"):
        return True
    inside = path[len(plan_rel) + 1:]
    return inside not in (REVIEW, DETAILS) and not any(part.startswith(".") for part in inside.split("/"))


def raw_diff(out: str, plan_rel: str) -> dict[str, str]:
    parts = out.split("\0")
    found = {path: "刪除" if meta.split()[-1] == "D" else f"{meta.split()[1]} {meta.split()[3]}" for meta, path in zip(parts[::2], parts[1::2])}
    return {path: value for path, value in sorted(found.items()) if is_content(path, plan_rel)}


def content_map(root: Path, main: str, ref: str | None, plan_rel: str) -> dict[str, str]:
    """和 main 相比不同的檔案（路徑 → 內容的代號）。沒有 ref 時看工作目錄，以暫存的索引計算，不動到 .git。"""
    options = ("-r", "-z", "--raw", "--no-renames", "--no-abbrev", main)
    if ref:
        return raw_diff(git(root, "diff-tree", *options, ref), plan_rel)
    with tempfile.TemporaryDirectory() as folder:
        index, objects = (root / git(root, "rev-parse", "--git-path", name).strip() for name in ("index", "objects"))
        (Path(folder) / "objects").mkdir()
        if index.is_file():
            shutil.copy2(index, Path(folder) / "index")
        others = [str(objects.resolve()), *filter(None, [os.environ.get("GIT_ALTERNATE_OBJECT_DIRECTORIES")])]
        env = {"GIT_INDEX_FILE": str(Path(folder) / "index"), "GIT_OBJECT_DIRECTORY": str(Path(folder) / "objects"), "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(others)}
        git(root, "add", "-A", env=env)
        return raw_diff(git(root, "diff-index", "--cached", *options, env=env), plan_rel)


# ---------- 目標 plan 與紀錄 ----------

def worktree_plans(root: Path, plans_rel: str) -> list[str]:
    """工作目錄中 main 還沒有的 plan。"""
    merged = plan_git.plans_on_main(root, plans_rel)
    return [plan["name"] for plan in plan_git.read_plans(root / plans_rel) if plan["name"] not in merged]


def choose_plan(root: Path, plans_rel: str, plans: list[str], ref: str | None = None) -> list[str]:
    """分支上有多個自己的 plan 時，報告放在進行中的那一個；都不是進行中時放在最新的。回傳多於一個表示有多個進行中的 plan。"""
    if len(plans) < 2:
        return plans
    active = []
    for name in plans:
        try:
            data = json.loads(read_at(root, ref, f"{plans_rel}/{name}/{plan_git.PLAN_FILE}") or "{}")
        except json.JSONDecodeError:
            continue
        active += [name] if isinstance(data, dict) and data.get("status") == plan_git.IN_PROGRESS else []
    return active or plans[-1:]


def closed_next(chosen: list[str]) -> str:
    return f"整個分支只有一份報告，放在 {chosen[0]}，請以它執行或省略 --plan"


def target_plan(root: Path, plans_rel: str, wanted: str | None) -> str:
    own = worktree_plans(root, plans_rel)
    chosen = choose_plan(root, plans_rel, own)
    if len(chosen) > 1:
        raise ReviewError(f"這個分支有多個進行中的 plan（{'、'.join(chosen)}）。{plan_git.MANY_ACTIVE_NEXT}。")
    if wanted and Path(wanted).name in set(own) - set(chosen):
        raise ReviewError(f"{Path(wanted).name} 已結案，唯讀。{closed_next(chosen)}。")
    plans = [Path(wanted).name] if wanted else chosen
    if not plans or not (root / plans_rel / plans[0]).is_dir():
        raise ReviewError(f"無法決定要檢查的 plan（{'、'.join(plans) or '分支上沒有 main 還沒有的 plan'}）。請以 --plan 指定這個分支的 plan 資料夾名稱，例如 20261212-093000-ranking。")
    return plans[0]


def read_at(root: Path, ref: str | None, path: str) -> str | None:
    if ref is None:
        file = root / path
        return file.read_text(encoding="utf-8-sig") if file.is_file() else None
    code, out, _ = run(root, "show", f"{ref}:{path}")
    return out if code == 0 else None


def load_record(text: str | None) -> dict:
    try:
        data = json.loads(text or "{}")
    except json.JSONDecodeError:
        raise ReviewError(f"{RECORD} 不是合法的 JSON，可能是合併衝突。請刪除它並重新執行 /merge-review。")
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def spec_check(record: dict, main: str | None) -> str | None:
    """這次併入的 main 在規格上核對到哪裡；還沒核對，或記的是另一個 main 時是 None。"""
    found = record.get("spec_check") or {}
    if not main or found.get("main") != main:
        return None
    waiting = [item["id"] for item in open_questions(record) if item["id"] in found["questions"]]
    return ASKED if waiting else ANSWERED if found["questions"] else CLEAR


def open_questions(record: dict) -> list[dict]:
    return [item for item in record.get("questions", []) if not item.get("answer")]


def unconfirmed(record: dict) -> list[dict]:
    """決定會改掉同事已經合併的行為，使用者還沒說和同事確認過的問題。"""
    return [item for item in record.get("questions", []) if item.get("confirmed") is False]


# ---------- 合併方式 ----------

def current_branch(root: Path) -> str | None:
    code, out, _ = run(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    return out.strip() if code == 0 else None


def chosen_method(record: dict, main: str | None) -> str | None:
    """使用者為 main 的這個 commit 選的合併方式；換了一個 commit 就要重新選。"""
    chosen = record.get("merge_method") or {}
    return chosen.get("how") if main and chosen.get("main") == main else None


def commits_of(root: Path, *revisions: str) -> list[dict]:
    """指定範圍的 commit（新到舊，不含合併 commit）。"""
    out = git(root, "log", "--no-merges", "--format=%h%x1f%an%x1f%ae%x1f%s%x1e", *revisions, "--")
    return [dict(zip(("commit", "author", "email", "subject"), entry.strip("\n").split("\x1f"))) for entry in out.split("\x1e") if entry.strip("\n")]


def is_me(root: Path, name: str, email: str) -> bool:
    return email.lower() == run(root, "config", "user.email")[1].strip().lower() or name == run(root, "config", "user.name")[1].strip()


def remote_commits(root: Path, branch: str, main: str) -> tuple[bool, list[dict], str | None]:
    """origin 上同名的分支：有沒有、本機任何分支都沒有的 commit，以及無法查詢時的提醒。
    不更新本機記得的遠端位置：git push --force-with-lease 靠它擋下還沒看過的 commit。"""
    if run(root, "remote", "get-url", "origin")[0] != 0:
        return False, [], None
    quiet = {"GIT_TERMINAL_PROMPT": "0"}
    code, out, err = run(root, "ls-remote", "origin", f"refs/heads/{branch}", env=quiet)
    if code == 0 and not out.strip():
        return False, [], None
    tip = out.split()[0] if code == 0 else ""
    if code == 0 and not plan_git.commit_of(root, tip):
        code, _, err = run(root, "fetch", "-q", "--refmap=", "--no-write-fetch-head", "origin", f"refs/heads/{branch}", env=quiet)
    if code != 0:
        return False, [], f"無法查詢 origin 的 {branch}（{err.splitlines()[-1] if err else code}），不知道別人有沒有推送新的 commit"
    return True, commits_of(root, tip, "--not", "HEAD", main, "--branches"), None


def rebase_blockers(root: Path, plans_rel: str, plan: str, main: str) -> list[str]:
    """不能選 rebase 的原因。"""
    reasons, own = [], worktree_plans(root, plans_rel)
    if plan_git.merge_head(root):
        reasons.append("已經在合併中，要改用 rebase 請先由使用者執行 git merge --abort（會捨棄已經解的衝突）")
    if current_branch(root) is None:
        reasons.append("目前不在任何分支上（detached HEAD）")
    if len(own) > 1:
        reasons.append(f"分支上有 {len(own)} 個 main 還沒有的 plan（{'、'.join(own)}），壓成一個 commit 之後分不出異動屬於哪個 plan")
    data = next((item["data"] for item in plan_git.read_plans(root / plans_rel) if item["name"] == plan), None) or {}
    base = str(data.get("base") or "")
    if len(own) < 2 and base and not plan_git.is_ancestor(root, base, main):
        reasons.append(f"{plan} 的基準 {short(base)} 不在 main 的歷史上（前一個 plan 可能以 squash 併入 main），壓縮之後找不回異動紀錄的基準")
    return reasons


def merge_choice(root: Path, plans_rel: str, plan: str, main: str) -> tuple[dict, str | None]:
    """詢問合併方式時要讓使用者知道的事。"""
    mine, branch = commits_of(root, f"{main}..HEAD"), current_branch(root)
    pushed, ahead, warning = remote_commits(root, branch, main) if branch else (False, [], None)
    return {"main_commits": int(git(root, "rev-list", "--count", f"HEAD..{main}")), "my_commits": len(mine), "others": [item for item in mine if not is_me(root, item["author"], item["email"])],
            "remote_ahead": ahead, "pushed": pushed, "rebase_blocked": rebase_blockers(root, plans_rel, plan, main)}, warning


# ---------- 併入 main ----------

def rebase_running(root: Path) -> bool:
    return any((root / git(root, "rev-parse", "--git-path", name).strip()).is_dir() for name in ("rebase-merge", "rebase-apply"))


def rebase_state(root: Path, record: dict) -> dict | None:
    """選了 rebase、還沒交付的紀錄，加上目前的狀態（state）；沒有時是 None。mine 是壓縮之前最後的 commit，backup 是指向它的分支。"""
    found, head = record.get("rebase"), plan_git.commit_of(root, "HEAD")
    if not found or found["mine"] == head or not plan_git.commit_of(root, found["mine"]):
        return None
    on_main = plan_git.is_ancestor(root, found["main"], head)
    return found | {"state": STOPPED if rebase_running(root) else ON_MAIN if on_main else CANCELLED}


def pending_rebase(root: Path, plans_rel: str) -> dict | None:
    """這個分支上選了 rebase、還沒交付的紀錄；紀錄只會在自己的 plan 裡。"""
    records = (load_record(read_at(root, None, f"{plans_rel}/{name}/{RECORD}")) for name in worktree_plans(root, plans_rel))
    return next((state for state in (rebase_state(root, record) for record in records) if state), None)


def my_commit(root: Path, record: dict) -> str | None:
    """報告上「我的」commit：併入 main 之前最後的 commit。"""
    rebase = rebase_state(root, record)
    return rebase["mine"] if rebase else plan_git.commit_of(root, "HEAD")


def undo_steps(root: Path, rebase: dict) -> list[str]:
    """回到選 rebase 之前的步驟，由使用者自行執行。"""
    steps = []
    if rebase["state"] == STOPPED:
        steps.append("取消進行中的 rebase，並捨棄已經解的衝突：git rebase --abort")
    elif changed_paths(root):
        steps.append('收起還沒 commit 的修改，之後以 git stash list 找得到：git stash push -u -m "取消 rebase 之前的修改"')
    kept = plan_git.commit_of(root, f"refs/heads/{rebase['backup']}") == rebase["mine"]
    steps.append(f"回到選 rebase 之前的 commit：git reset --keep {rebase['backup'] if kept else rebase['mine']}")
    code, out, _ = run(root, "ls-tree", "-r", "-z", "--name-only", rebase["before"])
    files = sorted(set(rebase["files"]) & set(out.split("\0"))) if code == 0 else []
    if files:
        steps.append(f"還原當時還沒 commit 的記帳檔：git restore --source={rebase['before'][:12]} --worktree -- " + " ".join(f'"{path}"' for path in files))
    return steps


def backup_name(root: Path, plan_dir: Path) -> str:
    """保留原本 commit 的分支名稱，編號是下一次交付的次數；已經有同名的分支時加上流水號。"""
    data = json.loads((plan_dir / plan_git.PLAN_FILE).read_text(encoding="utf-8"))
    name = f"backup/{current_branch(root)}-{data.get('deliveries', 0) + 1}"
    taken = set(git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())
    return next(item for item in (name, *(f"{name}-{count}" for count in range(2, len(taken) + 3))) if item not in taken)


def snapshot(root: Path) -> str:
    """工作目錄目前的內容（含還沒加入 git 的新檔）存成 tree；不動到索引與工作目錄。"""
    with tempfile.TemporaryDirectory() as folder:
        index = root / git(root, "rev-parse", "--git-path", "index").strip()
        if index.is_file():
            shutil.copy2(index, Path(folder) / "index")
        env = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        git(root, "add", "-A", env=env)
        return git(root, "write-tree", env=env).strip()


def write_back(path: Path, original: bytes | None) -> None:
    """還原成原本的內容；None 表示原本沒有這個檔案。"""
    path.unlink(missing_ok=True) if original is None else path.write_bytes(original)


def refused(reason: str, next_step: str, files: list[str] | None = None) -> dict:
    return {"ok": False, "reason": reason, "next": next_step, **({"files": files} if files else {})}


def run_start(root: Path, plans_rel: str, args: argparse.Namespace) -> dict:
    plan = target_plan(root, plans_rel, args.plan)
    path = root / plans_rel / plan / RECORD
    record = load_record(read_at(root, None, f"{plans_rel}/{plan}/{RECORD}"))
    pending = rebase_state(root, record)
    if pending and pending["state"] == CANCELLED:
        return refused("上次的 rebase 被取消，分支停在壓縮之後的 commit", "請使用者先執行這些步驟，再重新執行 /merge-review：" + "；".join(undo_steps(root, pending)))
    if pending or rebase_running(root):
        return refused("已經有還沒交付或還沒完成的 rebase", "以 status 確認現在該做什麼")
    merging = plan_git.merge_head(root)
    main = merging or main_tip(root)
    if not main or plan_git.on_main(root) or plan_git.is_ancestor(root, main, "HEAD"):
        raise ReviewError("main 沒有還沒併入的內容，不需要合併。請以 status 確認現在該做什麼。")
    record |= {"merge_method": {"main": main, "how": args.how}}
    if args.how == REBASE:
        blocked = rebase_blockers(root, plans_rel, plan, main)
        return refused("不能選 rebase：" + "；".join(blocked), "說明原因，問使用者要不要以 merge 繼續") if blocked else start_rebase(root, plans_rel, plan, main, record)
    original = path.read_bytes() if path.is_file() else None
    write_json(path, record)
    result = {"ok": True, "plan": plan, "method": MERGE, "main": main}
    if merging:
        return result | {"conflicts": unmerged_paths(root), "next": "已經在合併中，只記下選擇，繼續解衝突"}
    code, out, err = run(root, "merge", "--no-commit", "--no-ff", main)
    if not plan_git.merge_head(root):
        write_back(path, original)
        return refused(f"git merge 失敗，沒有修改任何檔案：{err or out.strip() or code}", "排除原因後重新執行 start")
    conflicts = unmerged_paths(root)
    return result | {"conflicts": conflicts, "next": "解衝突並 git add" if conflicts else "沒有衝突，直接比對四個版本"}


def start_rebase(root: Path, plans_rel: str, plan: str, main: str, record: dict) -> dict:
    """建立備份分支，把分支上的 commit 壓成一個再 rebase 到 main；失敗時還原成執行前的狀態。"""
    plan_rel = f"{plans_rel}/{plan}"
    files, installed = changed_paths(root), ci_files(root, plans_rel)
    unexpected = [path for path in files if is_content(path, plan_rel) and path not in installed]
    if unexpected:
        return refused(f"有 {len(unexpected)} 個還沒 commit 的修改，rebase 會把它們混進去", "請先執行 /plan-package deliver，再重新執行 /merge-review", unexpected)
    mine, branch = git(root, "rev-parse", "HEAD").strip(), current_branch(root)
    base, squashed = git(root, "merge-base", main, mine).strip(), commits_of(root, f"{main}..{mine}")
    delivered = git(root, "log", "-1", "-E", f"--grep=^deliver\\({re.escape(plan)}(#[0-9]+)?\\): ", "--format=%B", f"{main}..{mine}").strip()
    message = delivered or git(root, "log", "-1", "--format=%B", mine).strip() or plan
    before, backup, path = snapshot(root), backup_name(root, root / plans_rel / plan), root / plan_rel / RECORD
    original = path.read_bytes() if path.is_file() else None
    write_json(path, record | {"rebase": {"main": main, "mine": mine, "backup": backup, "before": before, "files": files}})
    reason = ""
    try:
        git(root, "branch", "--no-track", backup, mine)
        git(root, "reset", "-q", git(root, "commit-tree", snapshot(root), "-p", base, "-m", message).strip())
        code, out, err = run(root, "-c", "rerere.autoUpdate=false", "rebase", "--merge", "--onto", main, base, env={"GIT_EDITOR": "true"})
        reason = "" if code == 0 or unmerged_paths(root) else err or out.strip() or f"git rebase 結束代碼 {code}"
    except ReviewError as error:
        reason = str(error)
    if reason:
        if rebase_running(root):
            run(root, "rebase", "--abort")
        for step in (("symbolic-ref", "HEAD", f"refs/heads/{branch}"), ("read-tree", "--reset", "-u", before), ("reset", "-q", mine)):
            git(root, *step)
        write_back(path, original)
        run(root, "branch", "-q", "-D", backup)
        return refused(f"rebase 失敗，已還原成執行前的狀態：{reason}", "排除原因後重新執行 start，或問使用者要不要以 merge 繼續")
    conflicts = unmerged_paths(root)
    return {"ok": True, "plan": plan, "method": REBASE, "main": main, "mine": mine, "squashed": len(squashed), "backup": backup, "conflicts": conflicts,
            "next": CONTINUE if conflicts else "沒有衝突，rebase 已經完成，直接比對四個版本"}


def run_continue(root: Path, plans_rel: str, args: argparse.Namespace) -> dict:
    plan = target_plan(root, plans_rel, args.plan)
    rebase = rebase_state(root, load_record(read_at(root, None, f"{plans_rel}/{plan}/{RECORD}")))
    if not rebase or rebase["state"] != STOPPED:
        raise ReviewError("沒有停在衝突的 rebase。請以 status 確認現在該做什麼。")
    left = unmerged_paths(root)
    if left:
        return refused(f"還有 {len(left)} 個檔案的衝突沒有解完或沒有 git add", CONTINUE, left)
    git(root, "add", "-A")  # git 不接受還沒 add 的修改；衝突都解完了，其餘的修改也屬於這個 commit
    code, out, err = run(root, "rebase", "--continue", env={"GIT_EDITOR": "true"})
    if code != 0 or rebase_running(root):
        return refused(f"git rebase --continue 失敗：{err or out.strip() or code}", "排除原因後重新執行 continue", unmerged_paths(root))
    return {"ok": True, "plan": plan, "main": rebase["main"], "mine": rebase["mine"], "backup": rebase["backup"], "next": "比對四個版本"}


# ---------- status ----------

def ci_state(root: Path, record: dict) -> str:
    """GitHub Actions 的檢查：不適用、未安裝、使用者不要、過期、最新。"""
    installed = [(root / CI_DIR / source.name, source) for source in CI_SCRIPTS]
    if all(target.is_file() for target, _ in installed):
        same = all(target.read_text(encoding="utf-8") == source.read_text(encoding="utf-8") for target, source in installed)
        return "最新" if same and (root / CI_WORKFLOW).is_file() else "過期"
    if "github.com" not in run(root, "remote", "get-url", "origin")[1]:
        return "不適用"
    return "使用者不要" if record.get("ci") == "使用者不要" else "未安裝"


def run_status(root: Path, plans_rel: str, args: argparse.Namespace) -> dict:
    warnings = list(filter(None, [fetch_main(root)]))
    if not plan_git.main_refs(root):
        return {"ok": True, "next": "不需要", "reason": "倉庫沒有 main，沒有要合併的內容", "warnings": warnings}
    if plan_git.on_main(root):
        return {"ok": True, "next": "不需要", "reason": "目前直接在 main 上開發，沒有要合併的內容", "warnings": warnings}
    plan = target_plan(root, plans_rel, args.plan)
    plan_rel = f"{plans_rel}/{plan}"
    record = load_record(read_at(root, None, f"{plan_rel}/{RECORD}"))
    tip, head, merging = main_tip(root), plan_git.commit_of(root, "HEAD"), plan_git.merge_head(root)
    rebase = rebase_state(root, record)
    if rebase_running(root) and not rebase:
        raise ReviewError("有一個不是由 /merge-review 開始的 rebase 還沒完成。請使用者先完成它，或以 git rebase --abort 取消，再重新執行 /merge-review。")
    contained = any(plan_git.is_ancestor(root, tip, commit) for commit in (head, merging) if commit)
    dirty = [path for path in changed_paths(root) if is_content(path, plan_rel)]
    resumed = report_pending(record, my_commit(root, record), tip)
    merging = merging or (rebase and rebase["main"])
    if rebase and rebase["state"] == CANCELLED:
        step, why = "先還原", "上次的 rebase 被取消，分支停在壓縮之後的 commit。請使用者執行 undo 的步驟回到選 rebase 之前，再重新執行 /merge-review"
    elif rebase and rebase["state"] == STOPPED:
        step, why = "接著做", f"rebase 到 main 的 {short(merging)} 時停在衝突：{CONTINUE}"
    elif merging and not contained:
        step, why = "先交付再合併", f"正在併入的是 main 的 {short(merging)}，main 現在是 {short(tip)}。請先完成這次的檢查並交付，再重新執行 /merge-review 併入新的內容"
    elif merging:
        step, why = "接著做", f"已經 rebase 到 main 的 {short(merging)}，還沒交付" if rebase else f"main 的 {short(merging)} 已經在合併中"
    elif dirty and not resumed:
        step, why = "先交付", f"有 {len(dirty)} 個還沒 commit 的修改，直接合併會和 main 的內容混在一起。請先執行 /plan-package deliver，再重新執行 /merge-review"
    elif not contained:
        step, why = "合併", f"main 的 {short(tip)} 還沒有併入這個分支"
    elif dirty:
        step, why = "接著做", "main 沒有新內容，接續上次的檢查"
    else:
        step, why = "只檢查", "main 沒有新內容，不需要合併，仍要檢查並產生 review.md"
    method = chosen_method(record, merging)
    method = None if method == REBASE and not rebase else method  # 選了 rebase 卻停在合併中，不算照選的方式做
    incoming = tip if step == "合併" else merging if not method else None
    choice, warning = merge_choice(root, plans_rel, plan, incoming) if incoming else (None, None)
    warnings += [warning] if warning else []
    return {"ok": True, "plan": plan, "next": step, "reason": why, "main": tip, "mine": my_commit(root, record), "merging": merging, "method": method, "choice": choice, "spec_check": spec_check(record, merging), "uncommitted": dirty[:LISTED],
            "rebase": {key: rebase[key] for key in ("state", "mine", "backup")} | {"undo": undo_steps(root, rebase)} if rebase else None,
            "last": {key: record.get(key) for key in ("conclusion", "blockers", "mine", "main", "questions", "waivers")} if record.get("conclusion") or record.get("questions") else None,
            "ci": ci_state(root, record), "warnings": warnings}


# ---------- save ----------

def test_result(root: Path, specs: Path) -> dict:
    """全端點測試最後一次的結果；由 bdd 的 baseline.py 判斷它是不是最新的。"""
    features = specs / "truth" / "features"
    folders = sorted(item for item in features.iterdir() if item.is_dir() and any(item.glob("*.feature"))) if features.is_dir() else []
    if not folders:
        return {"total": 0, "failed": [], "fresh": True, "reasons": []}
    script = HERE.parents[1] / "bdd" / "scripts" / "baseline.py"
    paths = [item.resolve().relative_to(root.resolve()).as_posix() for item in [*folders, features / ".verify-result.json"]]
    done = subprocess.run([sys.executable, str(script), *paths[:-1], "--root", str(root), "--result", paths[-1]], capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if done.returncode != 0:
        raise ReviewError(f"無法讀取測試結果：{done.stderr.decode('utf-8', errors='replace').strip()[-600:]}")
    data = json.loads(done.stdout.decode("utf-8"))
    return {"total": data["scope"]["examples"], "failed": [f"{item['location']} {item['title']}" for item in data["scope"]["failed"]], "fresh": data["reusable"], "reasons": data["reasons"]}


def merge_questions(record: dict, given: list[dict], current: set[str] | None, notes: list[str]) -> list[dict]:
    """已回答的問題保留；沒回答而且依據已經不在的刪除；新的問題接續編號。current 是 None 表示還沒有比對結果，問題可以沒有 about。"""
    if current is None:
        given = [{**item, "about": []} for item in given]
    kept = []
    for item in record.get("questions", []):
        if current is not None and not item.get("answer") and item["about"] and not set(item["about"]) & current:
            notes.append(f"問題 {item['id']}「{item['title']}」的內容已經變了，不再詢問")
            continue
        kept.append(item)
    number = max((item["id"] for item in record.get("questions", [])), default=0)
    for item in given:
        missing = [key for key in ("title", "options", "recommend", "why", "about") if not item.get(key) and not (key == "about" and current is None)]
        options = item.get("options")
        usable = isinstance(options, dict) and len(options) > 1 and item.get("recommend") in options and all(isinstance(value, dict) and all(value.get(key) for key in ("text", "origin", "effect")) for value in options.values())
        if missing or not usable:
            raise ReviewError(f"問題「{item.get('title', '（沒有標題）')}」的格式不對（{'缺少 ' + '、'.join(missing) if missing else 'options 要有兩個以上的選項，每個都有 text、origin、effect，recommend 要是其中一個'}）。"
                              '每個問題要有 title、options（例如 {"A": {"text": "要", "origin": "同事已經做好的", "effect": "使用者常只記得中文意思"}, "B": …}）、recommend、why、about（比對結果中的代號），'
                              "會推翻同事行為的選項列在 overturns，需要舉例時寫 example。")
        unknown = set(item["about"]) - (current or set())
        if unknown:
            raise ReviewError(f"問題「{item['title']}」的 about 有比對結果中找不到的代號：{'、'.join(sorted(unknown))}。請填 both、problems、migrations.same_table 的 fingerprint；矛盾來自不同的單位時，填各單位在 mine_only 或 both 的 fingerprint。")
        if any(set(item["about"]) == set(old["about"]) and item["title"] == old["title"] for old in kept):
            continue
        number += 1
        kept.append({"id": number, "title": item["title"], "example": item.get("example", ""), "options": item["options"], "recommend": item["recommend"], "why": item["why"], "about": item["about"],
                     "overturns": [key for key in item.get("overturns", []) if key in item["options"]], "answer": None})
    return kept


def link_questions(questions: list[dict], given: list[dict], current: set[str]) -> None:
    """替規格階段先問的問題補上比對結果中的代號。"""
    known = {item["id"]: item for item in questions}
    for link in given:
        unknown = set(link.get("about") or []) - current
        if link.get("question") not in known or not link.get("about") or unknown:
            raise ReviewError(f"links 的 {json.dumps(link, ensure_ascii=False)} 無法使用。question 要是現有的問題編號（{'、'.join(map(str, known)) or '沒有'}），about 要是比對結果中的 fingerprint"
                              + (f"，找不到：{'、'.join(sorted(unknown))}" if unknown else "") + "。")
        item = known[link["question"]]
        item["about"] = list(dict.fromkeys([*item["about"], *link["about"]]))


def adaptable(path: str, specs_rel: str) -> bool:
    """可以不問使用者就配合調整的檔案：程式、測試與類別主圖。規格寫的是看得到的行為，改到時一律要問。"""
    prefix = f"{specs_rel}/" if specs_rel else ""
    return path.startswith(f"{prefix}truth/domain/") or not path.startswith((f"{prefix}truth/", f"{prefix}plans/"))


def merge_waivers(record: dict, given: list[dict], questions: list[dict], problems: dict[str, dict], specs_rel: str) -> list[dict]:
    """放行只對當時的內容有效：內容再變時 fingerprint 不同，自動失效。沒有 question 的是看不到差別的配合調整，寫明理由就放行。"""
    answered = {item["id"] for item in questions if item.get("answer")}
    found = {item["fingerprint"]: item for item in record.get("waivers", []) if item["fingerprint"] in problems}
    for item in given:
        if item.get("fingerprint") not in problems:
            raise ReviewError(f"要放行的 {item.get('fingerprint')} 不在這次的 problems 中。請重新執行 merge_compare.py 取得現在的 fingerprint。")
        source, question = problems[item["fingerprint"]], item.get("question")
        if not item.get("reason") or (question is not None and question not in answered):
            raise ReviewError("每個放行都要有 reason；因為使用者的決定而放行時，question 要是已經回答的問題編號，使用者還沒同意時先把它列成問題。")
        if question is None and not adaptable(source["path"], specs_rel):
            raise ReviewError(f"{source['path']} 是規格，改到它就會改變看得到的行為，不能當成配合調整放行。請還原成 main 的內容，或列成問題並填使用者已經回答的 question。")
        found[item["fingerprint"]] = {"fingerprint": item["fingerprint"], "path": source["path"], "unit": source["unit"], "question": question, "reason": item["reason"]}
    return list(found.values())


def line_issues(result: dict) -> list[dict]:
    """兩邊都改過、合併後漏了行的單位；lines 只留會擋下合併的幾種。"""
    found = [{**{key: item.get(key) for key in ("path", "kind", "unit", "fingerprint", "result_fingerprint")}, "lines": {key: lines for key, lines in item.get("line_check", {}).items() if key in LINE_ISSUES}}
             for item in result["both"]]
    return [item for item in found if item["lines"]]


def merge_line_reasons(record: dict, given: list[dict], issues: list[dict], notes: list[str]) -> list[dict]:
    """不用補回漏行的理由；任一個版本或合併後的內容再變，代號就對不上，理由失效。"""
    def key_of(item: dict) -> tuple:
        return item["path"], item["fingerprint"], item["result_fingerprint"]

    current = {key_of(item) for item in issues}
    found = {}
    for item in record.get("line_reasons", []):
        if key_of(item) in current:
            found[key_of(item)] = item
        elif any((item["path"], item["unit"]) == (other["path"], other["unit"]) for other in issues):
            notes.append(f"{item['path']} ＞ {item['unit']} 的內容已經變了，先前寫的漏行理由不再算數")
    for item in given:
        matched = [other for other in issues if other["fingerprint"] == item.get("fingerprint") and item.get("path") in (None, other["path"])]
        if not matched:
            raise ReviewError(f"line_reasons 的 {item.get('fingerprint')} 不是漏了行的單位。請填 both 中 line_check 有 {'、'.join(LINE_ISSUES)} 的 fingerprint；內容改過時先重新執行 merge_compare.py。")
        if len(matched) > 1:
            raise ReviewError(f"line_reasons 的 {item['fingerprint']} 對到多個單位（{'、'.join(other['path'] for other in matched)}）。請各寫一個理由，並以 path 指定是哪一個檔案。")
        if not str(item.get("reason") or "").strip():
            raise ReviewError(f"line_reasons 的 {item['fingerprint']} 沒有 reason。請寫明合併後的哪一行已經包含兩邊的改法；沒有包含時補回漏掉的內容，刻意拿掉時列成問題。")
        found[key_of(matched[0])] = {**{key: matched[0][key] for key in ("path", "unit", "fingerprint", "result_fingerprint")}, "reason": item["reason"].strip()}
    return list(found.values())


def unsettled_lines(issues: list[dict], questions: list[dict], reasons: list[dict]) -> list[dict]:
    """漏了行，又沒有列成問題或寫明理由的單位。"""
    asked = {key for item in questions for key in item["about"]}
    explained = {(item["path"], item["fingerprint"], item["result_fingerprint"]) for item in reasons}
    return [item for item in issues if item["fingerprint"] not in asked and (item["path"], item["fingerprint"], item["result_fingerprint"]) not in explained]


def withheld_of(result: dict, issues: list[dict], questions: list[dict]) -> list[dict]:
    """還沒回答的問題中，我的哪些內容暫時沒有照原樣放進來。"""
    mine = [item for item in result["problems"] if item["owner"] == "我"] + [item for item in issues if "lost_from_mine" in item["lines"]]
    return [{"question": question["id"], "path": item["path"], "unit": item["unit"]} for question in questions if not question.get("answer") for item in mine if item["fingerprint"] in question["about"]]


def blockers_of(result: dict, questions: list[dict], waivers: list[dict], lines: list[dict], tests: dict) -> list[str]:
    """還不能合併的原因。"""
    reasons = []
    waiting = [item for item in questions if not item.get("answer")]
    if waiting:
        reasons.append(f"有 {len(waiting)} 個問題等你回答")
    asking = unconfirmed({"questions": questions})
    if asking:
        reasons.append("決定會改掉同事已經合併的行為，還沒記下已和同事確認：" + "、".join(f"問題 {item['id']} {item['title']}" for item in asking))
    if result["conflict_markers"]:
        reasons.append("還有沒解完的衝突：" + "、".join(item["path"] for item in result["conflict_markers"]))
    elif result["unmerged"]:
        reasons.append("衝突已解但還沒有 git add：" + "、".join(result["unmerged"]))
    settled = {item["fingerprint"] for item in waivers} | {key for item in waiting for key in item["about"]}
    left = [item for item in result["problems"] if item["fingerprint"] not in settled]
    if left:
        reasons.append(f"有 {len(left)} 個不該動卻動到的內容還沒還原或放行：" + "、".join(f"{item['path']} ＞ {item['unit']}" for item in left[:LISTED]))
    if lines:
        reasons.append(f"有 {len(lines)} 個兩邊都改過的內容在合併後漏了行，還沒補回、列成問題或寫明理由：" + "、".join(f"{item['path']} ＞ {item['unit']}（{lines_text(item)}）" for item in lines[:LISTED]))
    if result["others_plans"]:
        reasons.append("別人的 plan 被改到，必須還原成 main 的內容：" + "、".join(item["path"] for item in result["others_plans"]))
    if result["migrations"]["duplicate_versions"]:
        reasons.append("遷移檔的版號重複：" + "、".join(" 與 ".join(paths) for paths in result["migrations"]["duplicate_versions"]))
    covered = {key for item in questions for key in item["about"]}
    tables = [item["table"] for item in result["migrations"]["same_table"] if item["fingerprint"] not in covered]
    if tables:
        reasons.append("兩邊的遷移檔改到同一張表，還沒有列成問題：" + "、".join(tables))
    if not tests["fresh"]:
        reasons.append("測試結果不是最新的，要重新執行全部端點的測試：" + "；".join(tests["reasons"]))
    if tests["failed"]:
        reasons.append(f"有 {len(tests['failed'])} 個測試沒有通過：" + "、".join(tests["failed"][:LISTED]))
    return reasons


def lines_text(item: dict) -> str:
    return "，".join(f"{LINE_ISSUES[key]} {len(lines)} 行" for key, lines in item["lines"].items())


def run_save(root: Path, plans_rel: str, specs: Path, args: argparse.Namespace) -> dict:
    sys.path.insert(0, str(HERE))
    import merge_compare
    given = {}
    if args.input:
        try:
            given = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            raise ReviewError(f"無法讀取 --input {args.input}：{error}。它必須是含 questions、links、waivers、line_reasons 清單的 JSON 物件，沒有的可以省略。")
    plan = target_plan(root, plans_rel, args.plan)
    folder = root / plans_rel / plan
    record = load_record(read_at(root, None, f"{plans_rel}/{plan}/{RECORD}"))
    try:
        result = merge_compare.compare(root, plans_rel.rpartition("/")[0], argparse.Namespace(mine=args.mine, main=args.main, ref=None, plan=plan))
    except merge_compare.CompareError as error:
        raise ReviewError(str(error))
    notes: list[str] = list(result["warnings"])
    problems = {item["fingerprint"]: item for item in result["problems"]}
    current = {item["fingerprint"] for item in (*result["problems"], *result["both"], *result["mine_only"], *result["migrations"]["same_table"])}
    questions = merge_questions(record, given.get("questions", []), current, notes)
    link_questions(questions, given.get("links", []), current)
    waivers = merge_waivers(record, given.get("waivers", []), questions, problems, plans_rel.rpartition("/")[0])
    issues = line_issues(result)
    line_reasons = merge_line_reasons(record, given.get("line_reasons", []), issues, notes)
    unsettled = unsettled_lines(issues, questions, line_reasons)
    tests = test_result(root, specs)
    reasons = blockers_of(result, questions, waivers, unsettled, tests)
    main, head = result["versions"]["main"], my_commit(root, record)
    data = {
        "conclusion": BLOCKED if reasons else PASSED, "blockers": reasons, "mine": head, "main": main, "checked_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "tests": {"total": tests["total"], "failed": len(tests["failed"])}, "questions": questions, "waivers": waivers, "line_reasons": line_reasons,
        "files": content_map(root, main, None, f"{plans_rel}/{plan}"),
    }
    data |= {key: record[key] for key in ("ci", "merge_method", "rebase", "spec_check") if record.get(key)}
    (folder / DETAILS).write_text(details(plan, data, result, issues, tests), encoding="utf-8", newline="\n")
    write_json(folder / RECORD, data)
    summary = result["summary"]
    return {
        "ok": not reasons, "conclusion": data["conclusion"], "blockers": reasons, "plan": plan, "mine": short(head), "main": short(main), "checked_at": data["checked_at"],
        "main_has_new": result["versions"]["main_has_new"], "main_rules": summary["main_rules"], "main_rules_untouched": summary["main_rules_untouched"], "main_rules_changed": result["main_rules_changed"],
        "line_issues": unsettled, "withheld": withheld_of(result, issues, questions),
        "questions": questions, "waivers": waivers, "tests": data["tests"], "notes": notes, "written": [f"{plans_rel}/{plan}/{name}" for name in (RECORD, DETAILS)],
    }


def line_rows(item: dict, data: dict) -> list[str]:
    """一個漏了行的單位：漏了什麼，以及怎麼處理的。"""
    asked = [f"問題 {question['id']}「{question['title']}」" for question in data["questions"] if item["fingerprint"] in question["about"]]
    reason = next((other["reason"] for other in data["line_reasons"] if all(other[key] == item[key] for key in ("path", "fingerprint", "result_fingerprint"))), None)
    rows = [f"  - {LINE_ISSUES[key]}：`` {line} ``" for key, lines in item["lines"].items() for line in lines]
    return [*rows, f"  - 處理：{'、'.join(filter(None, ['、'.join(asked), reason and f'不用補回，{reason}'])) or '還沒處理'}"]


def details(plan: str, data: dict, result: dict, issues: list[dict], tests: dict) -> str:
    """合併比對.md：腳本比對的細節，需要追查時才看。"""
    summary, migrations = result["summary"], result["migrations"]
    lines = [f"# 合併比對的細節：{plan}", "", f"結論與要做的事在 [{REVIEW}]({REVIEW})；這一份是腳本比對的結果，需要追查時才看。", "",
             f"- 我的 commit：`{data['mine']}`", f"- main 的 commit：`{data['main']}`", f"- 比對方式：{result['versions']['how']}", f"- 檢查時間：{data['checked_at']}",
             f"- main 的 {summary['main_rules']} 條 Rule 中，{summary['main_rules_untouched']} 條完全沒有動到", f"- 測試 {tests['total']} 個，沒有通過 {len(tests['failed'])} 個"]

    def section(title: str, rows: list[str]) -> None:
        lines.extend(["", f"## {title}", "", *(rows or ["沒有。"])])

    def place(item: dict) -> str:
        return f"`{item['path']}` ＞ {item['unit']}"

    owners = {"我": "我的內容", "別人": "別人的內容", "不明": "合併時新增的內容"}
    allowed = {item["fingerprint"]: f"問題 {item['question']}：{item['reason']}" for item in data["waivers"] if item["question"] is not None}
    adapted = {item["fingerprint"]: item["reason"] for item in data["waivers"] if item["question"] is None}
    waiting = {key: f"等問題 {item['id']} 決定。{{}}" for item in open_questions(data) for key in item["about"]}
    groups: dict[str, list[str]] = {"依你的決定改的": [], "為了讓兩邊同時成立而配合調整的": [], "等你決定的": [], "不該動卻動到的": []}
    for item in result["problems"]:
        key = item["fingerprint"]
        title, why = ("依你的決定改的", allowed[key]) if key in allowed else ("為了讓兩邊同時成立而配合調整的", adapted[key]) if key in adapted else ("等你決定的", waiting[key].format(item["reason"])) if key in waiting else ("不該動卻動到的", item["reason"])
        groups[title].append(f"- {place(item)}（{owners[item['owner']]}）：{why}")
        groups[title] += ["", "  ```diff", *(f"  {line}" for line in item["diff"]), "  ```", ""] if item["diff"] else []
    for title, rows in groups.items():
        section(title, rows)
    section("別人的 plan 被改到的", [f"- `{item['path']}`：{item['reason']}" for item in result["others_plans"]])
    missing = {(item["path"], item["kind"], item["unit"]): line_rows(item, data) for item in issues}
    section("兩邊都改過、由 AI 合併的", [row for item in result["both"] for row in (f"- {place(item)}（{item['kind']}）：{item['result_is']}", *missing.get((item["path"], item["kind"], item["unit"]), []))])
    section("只有我改的", [f"- {place(item)}（{item['kind']}，{item['change']}）" for item in result["mine_only"]])
    section("main 上有、合併後不同的 Rule", [f"- `{item['path']}` ＞ {item['rule']}" for item in result["main_rules_changed"]])
    section("我改到的 step 或句型，以及用到它的別人的 Rule", impact_rows(result["impact"]))
    section("遷移檔", [f"- 兩邊都改到 {item['table']}：main 的 {'、'.join(item['main'])}；我的 {'、'.join(item['mine'])}" for item in migrations["same_table"]]
            + [f"- 合併時新增 `{path}`" for path in migrations["added_in_merge"]]
            + [f"- 我的 `{item['mine']}` 版號比 main 的 `{item['main']}` 舊，需要開啟 outOfOrder 才會執行" for item in migrations["older_than_main"]])
    section("只有別人改的", [f"- `{path}`：{'、'.join(units)}" for path, units in result["main_only"].items()])
    section("放進專案的 PR 檢查（這次由 /merge-review 寫入）", [f"- `{path}`" for path in result["installed"]])
    section("其他提醒", [f"- {note}" for note in result["warnings"]])
    return "\n".join(lines) + "\n"


def impact_rows(items: list[dict]) -> list[str]:
    rows = []
    for item in items:
        rows.append(f"- `{item['expression']}`（{'、'.join(item['changed_in'])}）：{item['count']} 條")
        rows += [f"  - `{path}` ＞ {name}" for path, names in item["rules"].items() for name in names]
    return rows


# ---------- ask ----------

def run_ask(root: Path, plans_rel: str, args: argparse.Namespace) -> dict:
    """規格先核對完：記下要問的問題，之後才解程式的衝突。"""
    plan = target_plan(root, plans_rel, args.plan)
    specs_rel = plans_rel.rpartition("/")[0]
    record = load_record(read_at(root, None, f"{plans_rel}/{plan}/{RECORD}"))
    rebase = rebase_state(root, record)
    main = rebase["main"] if rebase and rebase["state"] != CANCELLED else plan_git.merge_head(root)
    if not main:
        raise ReviewError("沒有進行中的合併或 rebase，沒有規格要先核對。請以 status 確認現在該做什麼。")
    left = [path for path in unmerged_paths(root) if not specs_rel or path.startswith(f"{specs_rel}/")]
    if left:
        return refused(f"規格還有 {len(left)} 個檔案的衝突沒有解完或沒有 git add", "先解完規格的衝突並 git add，再執行 ask", left)
    given = []
    if args.input:
        try:
            given = json.loads(Path(args.input).read_text(encoding="utf-8-sig")).get("questions", [])
        except (OSError, json.JSONDecodeError, AttributeError) as error:
            raise ReviewError(f"無法讀取 --input {args.input}：{error}。它必須是含 questions 清單的 JSON 物件。")
    before = {item["id"] for item in record.get("questions", [])}
    questions = merge_questions(record, given, None, [])
    earlier = (record.get("spec_check") or {}) if (record.get("spec_check") or {}).get("main") == main else {}
    asked = sorted({*earlier.get("questions", []), *(item["id"] for item in questions if item["id"] not in before)})
    record |= {"questions": questions, "spec_check": {"main": main, "questions": asked}}
    write_json(root / plans_rel / plan / RECORD, record)
    return {"ok": True, "plan": plan, "spec_check": spec_check(record, main), "questions": [item for item in questions if item["id"] in asked], "code_conflicts": unmerged_paths(root)}


# ---------- answer ----------

def run_answer(root: Path, plans_rel: str, args: argparse.Namespace) -> dict:
    plan = target_plan(root, plans_rel, args.plan)
    record = load_record(read_at(root, None, f"{plans_rel}/{plan}/{RECORD}"))
    questions = {item["id"]: item for item in record.get("questions", [])}
    if not args.set and not args.confirmed:
        raise ReviewError("沒有要記下的內容。請以 --set 帶入回答，或以 --confirmed 帶入已和同事確認的問題編號。")
    for entry in args.set:
        number, _, answer = entry.partition("=")
        item, answer = questions.get(int(number)) if number.strip().isdigit() else None, answer.strip()
        if item is None or not answer:
            raise ReviewError(f"--set {entry} 無法使用。格式是 <問題編號>=<選項或其他決定>，例如 1=A；現有的問題編號：{'、'.join(map(str, questions)) or '沒有'}。")
        choice = answer.upper() if answer.upper() in item["options"] else None
        if item.get("answer") == (choice or answer):
            continue  # 同一個回答再記一次，不清掉已和同事確認的紀錄
        item["answer"], item["decision"] = choice or answer, item["options"][choice]["text"] if choice else answer
        item.pop("confirmed", None)
        if choice in item["overturns"] or (not choice and item["overturns"] and answer != NOT_APPLICABLE):
            item["confirmed"] = False
    for number in args.confirmed:
        if not questions.get(number, {}).get("answer"):
            raise ReviewError(f"--confirmed {number} 無法使用：沒有這個問題，或它還沒有回答。")
        questions[number]["confirmed"] = True
    write_json(root / plans_rel / plan / RECORD, record | {"conclusion": BLOCKED, "blockers": [PENDING]})
    write_answers(root / plans_rel / plan / REVIEW, record)
    return {"ok": True, "plan": plan, "questions": record["questions"], "unanswered": [item["id"] for item in open_questions(record)],
            "overturned": [{key: item[key] for key in ("id", "title", "decision")} for item in unconfirmed(record)]}


def write_answers(path: Path, record: dict) -> None:
    """把回答填進 review.md 的「你的回答：」，結論改成還沒改完；改完後由呼叫者重寫整份報告。"""
    if not path.is_file():
        return
    questions, current, lines = {item["id"]: item for item in record["questions"]}, None, []
    left = len(open_questions(record))
    for line in path.read_bytes().decode("utf-8-sig").split("\n"):
        end = "\r" if line.endswith("\r") else ""
        if line.startswith("#"):
            found = re.match(r"### 問題 (\d+)：", line)
            current = questions.get(int(found.group(1))) if found else None
        if re.match(r"## (🔴|🟢)", line):
            line = f"## 🔴 還不能合併：{f'還有 {left} 個問題等你回答' if left else '已記下你的回答，還沒改完'}{end}"
        elif line.startswith("你的回答：") and current and current.get("answer"):
            chosen = f"{current['answer']}. {current['decision']}" if current["answer"] in current["options"] else current["answer"]
            line = f"你的回答：{chosen}{'（等你和同事確認）' if current.get('confirmed') is False else ''}{end}"
        lines.append(line)
    path.write_bytes("\n".join(lines).encode("utf-8"))


# ---------- install-ci ----------

def ci_files(root: Path, plans_rel: str) -> dict[str, str]:
    """install-ci 會寫入的每個檔案（路徑 → 內容）；merge_compare.py 以它認出 plugin 自己裝的檔案。"""
    refs = plan_git.main_refs(root)
    workflow = (HERE.parent / "templates" / "merge-review.yml").read_text(encoding="utf-8")
    workflow = workflow.replace("{{main_branch}}", refs[0].rsplit("/", 1)[-1] if refs else "main").replace("{{specs_dir}}", plans_rel.rpartition("/")[0] or ".")
    return {**{(CI_DIR / source.name).as_posix(): source.read_text(encoding="utf-8") for source in CI_SCRIPTS}, CI_WORKFLOW.as_posix(): workflow}


def run_install(root: Path, plans_rel: str, args: argparse.Namespace) -> dict:
    if args.decline:
        path = root / plans_rel / target_plan(root, plans_rel, args.plan) / RECORD
        write_json(path, load_record(path.read_text(encoding="utf-8") if path.is_file() else None) | {"ci": "使用者不要"})
        return {"ok": True, "written": []}
    written = []
    for path, text in ci_files(root, plans_rel).items():
        target = root / path
        if path == CI_WORKFLOW.as_posix() and target.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return {"ok": True, "written": written}


# ---------- check ----------

def event_head() -> str | None:
    """GitHub Actions 的 PR 事件中，分支本身的 commit（不是自動產生的合併 commit）。"""
    path = os.environ.get("GITHUB_EVENT_PATH")
    if not path or not Path(path).is_file():
        return None
    event = json.loads(Path(path).read_text(encoding="utf-8"))
    return ((event.get("pull_request") or {}).get("head") or {}).get("sha")


def failure(code: str, reason: str, next_step: str, files: list[str] | None = None) -> dict:
    return {"code": code, "reason": reason, "next": next_step, **({"files": files[:LISTED], "count": len(files)} if files else {})}


def check_text(text: str, record: dict) -> list[str]:
    """review.md 和紀錄對不上的地方。"""
    issues = []
    heading = next((line for line in text.splitlines() if line.startswith("## ")), "")
    passed = record["conclusion"] == PASSED
    mark, other = ("🟢", "🔴") if passed else ("🔴", "🟢")
    if mark not in heading or other in heading:
        issues.append(f"第一個二級標題必須是以 {mark} 開頭的結論，目前是「{heading}」")
    if passed and short(record["main"]) not in heading:
        issues.append(f"結論沒有寫明是和 main 的 {short(record['main'])} 比對")
    table = next((line for line in text.splitlines() if line.startswith("| 檢查的版本")), "")
    issues += [f"「檢查的版本」沒有 {name} {short(record[key])}" for name, key in (("我的 commit", "mine"), ("main 的 commit", "main")) if short(record[key]) not in table]
    if passed and re.search(r"^你的回答：\s*$", text, re.MULTILINE):
        issues.append("還有空白的「你的回答：」")
    return issues


def run_check(root: Path, plans_rel: str, args: argparse.Namespace) -> dict:
    warnings = list(filter(None, [fetch_main(root)])) if args.fetch else []
    wanted = None if args.delivery else args.ref or event_head()
    ref = plan_git.commit_of(root, wanted) if wanted else None
    if wanted and not ref:
        raise ReviewError(f"找不到 commit {wanted}。GitHub Actions 請在 actions/checkout 設定 ref 為 PR 分支的 commit 與 fetch-depth: 0；本機請先 git fetch。")
    tip = main_tip(root)
    if tip is None or (ref is None and plan_git.on_main(root)):
        return {"ok": True, "note": "目前在 main 上，或倉庫沒有 main，不需要合併檢查", "failures": [], "warnings": warnings}
    own = sorted(plan_git.plans_at(root, ref, plans_rel) - plan_git.plans_at(root, tip, plans_rel)) if ref else worktree_plans(root, plans_rel)
    plans = choose_plan(root, plans_rel, own, ref)
    if args.plan and len(plans) < 2:
        if Path(args.plan).name in set(own) - set(plans):
            return {"ok": False, "failures": [failure("closed_plan", f"{Path(args.plan).name} 已結案，唯讀", closed_next(plans))], "warnings": warnings}
        plans = [Path(args.plan).name]
    if not plans:
        return check_without_plan(root, plans_rel, tip, ref, warnings)
    if len(plans) > 1:
        return {"ok": False, "failures": [failure("many_plans", f"這個分支有多個進行中的 plan：{'、'.join(plans)}", plan_git.MANY_ACTIVE_NEXT)], "warnings": warnings}
    plan_rel = f"{plans_rel}/{plans[0]}"
    output = {"ok": False, "plan": plans[0], "merging": bool(ref is None and plan_git.merge_head(root)), "main": tip, "failures": [], "warnings": warnings}
    text, record = read_at(root, ref, f"{plan_rel}/{REVIEW}"), load_record(read_at(root, ref, f"{plan_rel}/{RECORD}"))
    rebase = None if ref else rebase_state(root, record)
    if rebase and rebase["state"] != ON_MAIN:
        output["failures"] = [failure("rebase_unfinished", f"rebase 還沒完成（{rebase['state']}）", "請執行 /merge-review，依 status 完成或還原它")]
        return output
    if args.delivery and not output["merging"] and not rebase and not report_pending(record, plan_git.commit_of(root, "HEAD"), tip):
        return output | {"ok": True, "required": False, "note": "沒有還沒交付的合併或 rebase，也沒有還沒交付的報告：這次先交付成果，交付後再執行 /merge-review"}
    if text is None or not record.get("mine"):
        output["failures"] = [failure("no_report", f"{plans[0]} 還沒有合併檢查的報告", "請執行 /merge-review")]
        return output
    failures, main = output["failures"], record["main"]
    if rebase and main != rebase["main"]:
        failures.append(failure("other_main", f"報告比對的是 main 的 {short(main)}，這次 rebase 到的是 {short(rebase['main'])}", RERUN))
    if args.delivery and output["merging"] and main == plan_git.merge_head(root) and chosen_method(record, main) != MERGE:
        failures.append(failure("no_method", f"正在合併 main 的 {short(main)}，但沒有記下使用者選的是 merge", "請使用者選擇，再以 review_state.py start 記下"))
    waiting = open_questions(record)
    if waiting:
        failures.append(failure("unanswered", f"{REVIEW} 還有 {len(waiting)} 個問題沒有回答：" + "、".join(f"問題 {item['id']} {item['title']}" for item in waiting), "請在執行 /merge-review 的對話中回答，例如「1 選 A」"))
    elif record["conclusion"] != PASSED:
        failures.append(failure("not_passed", f"{REVIEW} 的結論是還不能合併：" + "；".join(record.get("blockers", [])), f"處理這些項目後，{RERUN}"))
    issues = check_text(text, record)
    if issues:
        failures.append(failure("mismatch", f"{REVIEW} 和檢查紀錄對不上：" + "；".join(issues), f"{REVIEW} 可能被手動改過，{RERUN}"))
    if not plan_git.commit_of(root, main):
        failures.append(failure("main_unknown", f"倉庫中找不到報告記錄的 main {short(main)}", "本機請先 git fetch；GitHub Actions 請在 actions/checkout 設定 fetch-depth: 0"))
        return output
    if main != tip and args.delivery:
        warnings.append(f"報告是和 main 的 {short(main)} 比對的，main 現在是 {short(tip)}：先交付這次的合併，再執行 /merge-review 併入新的內容")
    elif main != tip:
        failures.append(failure("main_moved", f"報告是和 main 的 {short(main)} 比對的，main 現在是 {short(tip)}", RERUN))
    heads = [ref] if ref else [commit for commit in (plan_git.commit_of(root, "HEAD"), plan_git.merge_head(root)) if commit]
    if not any(plan_git.is_ancestor(root, main, commit) for commit in heads):
        failures.append(failure("main_not_merged", f"報告比對的 main {short(main)} 沒有併入這個分支", RERUN))
    else:
        now, before = content_map(root, main, ref, plan_rel), record.get("files", {})
        changed = sorted(path for path in {*now, *before} if now.get(path) != before.get(path))
        if changed:
            failures.append(failure("content_changed", f"報告之後又有 {len(changed)} 個檔案變了", RERUN, changed))
    output["ok"] = not failures
    return output


def check_without_plan(root: Path, plans_rel: str, tip: str, ref: str | None, warnings: list[str]) -> dict:
    """分支上沒有自己的 plan：沒改到 truth 就不需要檢查。"""
    specs_rel = plans_rel.rpartition("/")[0]
    base = git(root, "merge-base", tip, ref or "HEAD").strip()
    out = git(root, "diff", "--name-only", "-z", base, *([ref] if ref else []), "--", f"{specs_rel}/truth" if specs_rel else "truth")
    changed = [path for path in out.split("\0") if path]
    if not changed:
        return {"ok": True, "note": "這個分支沒有 plan，也沒有改到 truth，不需要合併檢查", "failures": [], "warnings": warnings}
    return {"ok": False, "failures": [failure("no_plan", "這個分支改了 truth，卻沒有 plan", "以 /specify 或 /plan-package open 開立 plan 並記錄這些修改", changed)], "warnings": warnings}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="管理合併檢查的紀錄，並檢查 review.md 的結論還算不算數。")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text, description=text)
        command.add_argument("specs_dir", help="specs 資料夾（其下有 plans/ 與 truth/），例如 specs")
        command.add_argument("--plan", help="plan 資料夾名稱，例如 20261212-093000-ranking；省略時取分支上 main 還沒有的那一個，有多個時取進行中的")
        return command

    add("status", "取回最新的 main，輸出現在該做什麼（合併、只檢查、接著做、先交付、先交付再合併、先還原、不需要）、上次報告的問題與回答，以及 GitHub Actions 的檢查裝好了沒；main 有新內容要併入或正在合併而還沒選過合併方式時，choice 列出詢問合併方式要用到的 commit 數、別人的 commit（others）、遠端有而本機沒有的 commit（remote_ahead）與不能選 rebase 的原因（rebase_blocked）；選了 rebase 還沒交付時，rebase 列出它的狀態、備份分支與回到選 rebase 之前的步驟（undo）")
    start = add("start", "依使用者選的方式把 main 併進來並記下選擇，conflicts 列出要解的衝突；不能照做時拒絕並還原。已經在合併中時只記下選擇")
    start.add_argument("--how", required=True, choices=(MERGE, REBASE), help="merge 保留原本的 commit，執行 git merge 而不 commit；rebase 當場把分支上的 commit 壓成一個再 rebase 到 main，原本的 commit 留在備份分支")
    add("continue", "rebase 停在衝突時，解完並 git add 之後完成 rebase；還有沒解完的衝突時拒絕")
    ask = add("ask", "規格的衝突解完、程式還沒解之前使用：記下規格上要問的問題並輸出編號，沒有問題時也要執行；規格還有衝突時拒絕。code_conflicts 列出還沒解的程式衝突")
    ask.add_argument("--input", help="JSON 檔，放在專案以外：questions 的格式同 save，不用填 about；沒有問題時省略")
    save = add("save", "重跑四版比對、讀取測試結果並算出結論，寫入 .merge-review.json 與 合併比對.md；有還不能合併的原因時 exit code 是 1，檔案照樣寫入。輸出的 line_issues 是還沒處理的漏行，withheld 是還沒回答的問題中暫時沒放進來的自己的內容")
    save.add_argument("--input", help='JSON 檔，放在專案以外：{"questions": [{"title", "example", "options": {"A": {"text", "origin", "effect"}, …}, "recommend", "why", "about": [fingerprint], "overturns": ["B"]}], "links": [{"question", "about": [fingerprint]}], "waivers": [{"fingerprint", "question", "reason"}], "line_reasons": [{"fingerprint", "reason"}]}；'
                      "links 替 ask 先問的問題補上比對結果中的代號；waivers 因為使用者的決定而放行時填 question，只是讓兩邊同時成立、使用者看不到差別的程式、測試與類別主圖省略 question；"
                      "line_reasons 是兩邊都改過的內容漏了行、但合併後的新行已包含兩邊改法的理由，每個單位一個，fingerprint 取自 both（同一個代號出現在多個檔案時加上 path）；只放這次新增的，先前的自動保留")
    save.add_argument("--mine", help="我合併前的 commit，同 merge_compare.py")
    save.add_argument("--main", help="併入的 main commit，同 merge_compare.py")
    answer = add("answer", "記下使用者的回答並寫回 review.md；overturned 列出會推翻同事行為、還沒和同事確認的決定")
    answer.add_argument("--set", action="append", default=[], metavar="N=選項", help="問題編號與選項，例如 1=A；不選任何選項時寫使用者的決定，因為其他題的決定而不用回答時寫 不適用。可重複")
    answer.add_argument("--confirmed", action="append", type=int, default=[], metavar="N", help="使用者說已經和同事確認過的問題編號。可重複")
    install = add("install-ci", "把檢查用的腳本與 GitHub Actions 設定放進專案的 .github/；設定檔已經存在時只更新腳本")
    install.add_argument("--decline", action="store_true", help="使用者不要安裝：只記下來，這個 plan 不再詢問")
    check = add("check", "檢查 review.md 的結論還算不算數，不修改任何檔案")
    check.add_argument("--ref", help="要檢查的 commit；省略時在 GitHub Actions 的 PR 中取分支本身的 commit，其他情況看工作目錄")
    check.add_argument("--fetch", action="store_true", help="先取回 origin 上的 main 再檢查")
    check.add_argument("--delivery", action="store_true", help="交付前的檢查：沒有還沒交付的合併或 rebase、也沒有還沒交付的報告時不要求報告（required 為 false）；main 在合併途中又前進時只提醒")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    specs = Path(args.specs_dir)
    if not (specs / "plans").is_dir():
        print(f"錯誤：找不到 {specs}/plans。請在專案根目錄執行，並傳入其下有 plans/ 與 truth/ 的資料夾，例如 specs", file=sys.stderr)
        return 2
    try:
        root, plans_rel = plan_git.locate(specs / "plans")
        if args.command == "save":
            result = run_save(root, plans_rel, specs, args)
        else:
            result = {"status": run_status, "start": run_start, "continue": run_continue, "ask": run_ask, "answer": run_answer, "install-ci": run_install, "check": run_check}[args.command](root, plans_rel, args)
    except (ReviewError, plan_git.GitError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command == "check" and os.environ.get("GITHUB_ACTIONS"):
        for item in result["failures"]:
            print(f"::error title=合併檢查::{item['reason']}，{item['next']}", file=sys.stderr)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
