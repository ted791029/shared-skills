# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""plan 與 git 的關係，供 plan_state.py、plan_trace.py、cross_check.py 與 truth_changes.py 共用：plan 編號的格式、main 是哪些 ref、plan 是不是進行中、比對 truth 異動的基準。
plan 編號是開立時的本地時間 YYYYMMDD-HHMMSS。進行中的 plan：.plan.json 的狀態是進行中，而且 main 上還沒有這個 plan；直接在 main 上開發（或倉庫沒有 main）時是編號最大的那個。分支上可以有多個自己的 plan，開立下一個時前一個標為已結案，所以進行中的只有一個。
基準：分支上取與 main 的共同祖先（合併進行到一半時也看 MERGE_HEAD），.plan.json 的 base 比它新而且還在分支的歷史上時沿用 .plan.json 的 base；直接在 main 上開發時一律用 .plan.json 的 base。
分支上有先前的 plan、開立之後又併入過 main 時，基準是「開立時的內容加上 main 新併入的內容」，由 combined_base 合成一個不屬於任何分支的 commit，先前 plan 與 main 的異動都不會算進這個 plan；同樣的輸入得到同樣的 commit。兩邊改到同一處時取 main 的內容，解衝突的結果因此算進行中的 plan 的異動。
main 的名稱依序取 GITHUB_BASE_REF、origin/HEAD、main、master；本機與 origin 上的都算 main。直接執行時輸出指定 plan 的判斷結果，不修改任何檔案。"""

import argparse
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PLAN_ID_TEXT = r"\d{8}-\d{6}"
PLAN_DIR_PATTERN = re.compile(rf"^({PLAN_ID_TEXT})-([a-z0-9]+(?:-[a-z0-9]+)*)$")
PLAN_FILE = ".plan.json"
IN_PROGRESS = "進行中"
CLOSED = "已結案"
MANY_ACTIVE_NEXT = "同時只能有一個進行中的 plan。多出來的通常是併入了同事還沒進 main 的分支：請等那個分支先併入 main，再從 main 併入；在那之前不要刪除或還原任何 plan 的檔案"


class GitError(Exception):
    """無法執行 git 或讀不到需要的資料。"""


def run_git(cwd: Path, *args: str) -> tuple[int, str, str]:
    try:
        result = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd, capture_output=True)
    except FileNotFoundError:
        raise GitError("找不到 git 指令。plan 的基準與交付都以 git 為準，請先安裝 git。")
    return result.returncode, result.stdout.decode("utf-8", errors="replace"), result.stderr.decode("utf-8", errors="replace").strip()


def plan_id(name: str) -> str | None:
    """plan 資料夾名稱開頭的編號；不是 YYYYMMDD-HHMMSS-短名 時回傳 None。"""
    match = PLAN_DIR_PATTERN.match(name)
    return match.group(1) if match else None


def commit_of(root: Path, ref: str) -> str | None:
    code, out, _ = run_git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return out.strip() if code == 0 else None


def is_ancestor(root: Path, older: str, newer: str) -> bool:
    return run_git(root, "merge-base", "--is-ancestor", older, newer)[0] == 0


def newest(root: Path, commits: list[str]) -> str | None:
    """同一條歷史上最後面的 commit。"""
    best = None
    for commit in dict.fromkeys(commits):
        if best is None or is_ancestor(root, best, commit):
            best = commit
    return best


@functools.lru_cache(maxsize=None)
def main_refs(root: Path) -> tuple[str, ...]:
    """main 的 ref（origin 上的在前）；都不存在時是空的。GitHub Actions 的 PR 中找不到目標分支時不得當成沒有 main，直接報錯。"""
    target = os.environ.get("GITHUB_BASE_REF", "").strip()
    names = [target]
    code, out, _ = run_git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    names.append(out.strip().removeprefix("refs/remotes/origin/") if code == 0 else "")
    for name in [item for item in names if item] + ["main", "master"]:
        found = tuple(ref for ref in (f"refs/remotes/origin/{name}", f"refs/heads/{name}") if commit_of(root, ref))
        if found:
            return found
        if name == target:
            raise GitError(f"找不到 PR 的目標分支 {target}。請在 actions/checkout 設定 fetch-depth: 0，或先執行 git fetch origin {target}:refs/remotes/origin/{target}。")
    return ()


def on_main(root: Path) -> bool:
    """目前直接在 main 上開發，或倉庫沒有 main 可以比較。"""
    refs = main_refs(root)
    if not refs:
        return True
    code, out, _ = run_git(root, "symbolic-ref", "--quiet", "HEAD")
    return code == 0 and out.strip().split("/", 2)[-1] == refs[0].removeprefix("refs/remotes/origin/").removeprefix("refs/heads/")


def merge_head(root: Path) -> str | None:
    """合併進行到一半時，正在併入的 commit。"""
    return commit_of(root, "MERGE_HEAD")


def plans_at(root: Path, ref: str, plans_rel: str) -> set[str]:
    """ref 的 plans 資料夾中的 plan 名稱；plans_rel 是它相對於倉庫根目錄的路徑。"""
    code, out, _ = run_git(root, "ls-tree", "-d", "--name-only", "-z", ref, "--", f"{plans_rel}/")
    names = {item.rsplit("/", 1)[-1] for item in out.split("\0") if item} if code == 0 else set()
    return {name for name in names if PLAN_DIR_PATTERN.match(name)}


@functools.lru_cache(maxsize=None)
def plans_on_main(root: Path, plans_rel: str) -> frozenset[str]:
    return frozenset(name for ref in main_refs(root) for name in plans_at(root, ref, plans_rel))


def fork_point(root: Path) -> str | None:
    """目前的分支與 main 最近的共同祖先；合併進行到一半時，正在併入的內容也算在分支內。直接在 main 上開發時沒有。"""
    if on_main(root):
        return None
    found = []
    for head in filter(None, (commit_of(root, "HEAD"), merge_head(root))):
        for ref in main_refs(root):
            code, out, _ = run_git(root, "merge-base", ref, head)
            if code == 0:
                found.append(out.strip())
    return newest(root, found)


def effective_base(root: Path, stored: str) -> str:
    """比對 truth 異動的基準。stored 是 .plan.json 的 base；它比共同祖先新而且還在分支的歷史上時才沿用，否則別人的修改會算進這個 plan。
    stored 在分支自己的歷史上、之後又併入過 main 時，兩邊都不能單獨當基準，改用兩者合成的 commit。"""
    fork = fork_point(root)
    if not fork:
        return stored
    if not stored or not is_ancestor(root, stored, "HEAD") or is_ancestor(root, stored, fork):
        return fork
    return stored if is_ancestor(root, fork, stored) else combined_base(root, stored, fork)


def tree_changes(root: Path, older: str, newer: str) -> dict[str, tuple[str, str]]:
    """兩個 commit 之間異動的檔案：路徑 → newer 的（mode, blob）；刪除時 mode 是 000000。"""
    code, out, err = run_git(root, "diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-abbrev", older, newer)
    if code != 0:
        raise GitError(f"無法比對 {older[:12]} 與 {newer[:12]}：{err}")
    parts = out.split("\0")
    return {path: (meta.split()[1], meta.split()[3]) for meta, path in zip(parts[::2], parts[1::2])}


@functools.lru_cache(maxsize=None)
def combined_base(root: Path, stored: str, main: str) -> str:
    """stored 加上 main 之後新增的內容；只寫入 git 的物件，不動工作目錄、索引與分支。"""
    code, out, _ = run_git(root, "merge-base", stored, main)
    if code != 0:
        return main
    fork = out.strip()
    ours, theirs = tree_changes(root, fork, stored), tree_changes(root, fork, main)
    with tempfile.TemporaryDirectory() as folder:
        entries = dict(theirs)
        for path in ours.keys() & theirs.keys():
            if ours[path] != theirs[path] and "000000" not in (ours[path][0], theirs[path][0]):
                merged = merge_blobs(root, Path(folder), f"{stored}:{path}", f"{fork}:{path}", f"{main}:{path}")
                entries[path] = (theirs[path][0], merged or theirs[path][1])
        index = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        lines = "".join(f"{mode} {blob}\t{path}\0" for path, (mode, blob) in sorted(entries.items()))
        write_git(root, "read-tree", stored, env=index)
        write_git(root, "update-index", "-z", "--index-info", env=index, stdin=lines.encode("utf-8"))
        tree = write_git(root, "write-tree", env=index).decode().strip()
    who = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER") for key, value in (("NAME", "plan-package"), ("EMAIL", "plan-package@localhost"), ("DATE", "2000-01-01T00:00:00 +0000"))}
    return write_git(root, "-c", "commit.gpgsign=false", "commit-tree", tree, "-p", stored, "-p", main, "-m", "plan 的基準", env=who).decode().strip()


def merge_blobs(root: Path, folder: Path, *specs: str) -> str | None:
    """三方合併一個檔案並回傳 blob；改到同一處時取 main 的內容。共同祖先沒有這個檔案、或無法以文字合併時是 None。"""
    files = []
    for number, spec in enumerate(specs):
        done = subprocess.run(["git", "cat-file", "blob", spec], cwd=root, capture_output=True)
        if done.returncode != 0:
            return None
        files.append(folder / f"blob{number}")
        files[-1].write_bytes(done.stdout)
    done = subprocess.run(["git", "merge-file", "-p", "-q", "--theirs", *map(str, files)], cwd=root, capture_output=True)
    return write_git(root, "hash-object", "-w", "--stdin", stdin=done.stdout).decode().strip() if done.returncode == 0 else None


def write_git(root: Path, *args: str, env: dict[str, str] | None = None, stdin: bytes | None = None) -> bytes:
    done = subprocess.run(["git", *args], cwd=root, input=stdin, capture_output=True, env={**os.environ, **(env or {})})
    if done.returncode != 0:
        raise GitError(f"無法算出 plan 的基準（git {args[0]}）：{done.stderr.decode('utf-8', errors='replace').strip()}")
    return done.stdout


def rebuild_bases(root: Path, stored: str, wanted: str) -> None:
    """紀錄中的舊基準 wanted 不在倉庫時，重新合成這個 plan 每次併入 main 時的基準。合成的 commit 不在任何分支上，換一台電腦或 git 清理之後要這樣找回來。"""
    if not stored or commit_of(root, wanted):
        return
    code, out, _ = run_git(root, "rev-list", "--first-parent", "--merges", "--parents", f"{stored}..HEAD")
    for line in out.splitlines() if code == 0 else []:
        for parent in line.split()[2:]:
            if not is_ancestor(root, stored, parent) and any(is_ancestor(root, parent, ref) for ref in main_refs(root)):
                combined_base(root, stored, parent)


def read_plans(plans_dir: Path) -> list[dict]:
    """plans 資料夾中格式正確的 plan，依編號排序；.plan.json 讀不到或不是物件時 data 是 None。"""
    plans = []
    for folder in sorted(plans_dir.iterdir()) if plans_dir.is_dir() else []:
        number = plan_id(folder.name)
        if not folder.is_dir() or number is None:
            continue
        try:
            data = json.loads((folder / PLAN_FILE).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
        plans.append({"name": folder.name, "number": number, "dir": folder, "data": data if isinstance(data, dict) else None})
    return plans


def locate(plans_dir: Path) -> tuple[Path, str]:
    """倉庫根目錄，與 plans 資料夾相對於它的路徑。"""
    code, out, err = run_git(plans_dir, "rev-parse", "--show-toplevel")
    if code != 0:
        raise GitError(f"{plans_dir} 不在 git 倉庫中（{err}）。plan 的狀態與基準以 git 記錄。")
    root = Path(out.strip())
    return root, run_git(plans_dir, "rev-parse", "--show-prefix")[1].strip().strip("/")


def active_plans(plans: list[dict], root: Path, plans_rel: str) -> list[dict]:
    """進行中的 plan。分支上正常只有一個；併入了同事還沒進 main 的分支時會多於一個，由呼叫者拒絕。"""
    known = [plan for plan in plans if plan["data"] is not None]
    if on_main(root):
        known = known[-1:]
    else:
        merged = plans_on_main(root, plans_rel)
        known = [plan for plan in known if plan["name"] not in merged]
    return [plan for plan in known if plan["data"].get("status") == IN_PROGRESS]


def closed_reason(name: str, plans: list[dict], root: Path, plans_rel: str) -> str:
    """不是進行中的 plan 的原因。"""
    if not on_main(root) and name in plans_on_main(root, plans_rel):
        return "已經在 main 上"
    later = [plan["name"] for plan in plans if plan["data"] is not None and plan["name"] > name]
    if not on_main(root):
        later = [plan["name"] for plan in active_plans(plans, root, plans_rel) if plan["name"] > name]
    if later:
        return f"已有後續的 plan {later[-1]}"
    data = next((plan["data"] for plan in plans if plan["name"] == name), None) or {}
    return f"{PLAN_FILE} 的狀態是「{data.get('status') or '未知'}」"


def plan_status(plan_dir: Path) -> dict:
    """一個 plan 的判斷結果：active（是不是進行中）、label（進行中，或已結案與原因）、base（比對 truth 異動的基準）。"""
    plan_dir = plan_dir.resolve()
    if plan_id(plan_dir.name) is None:
        raise GitError(f"{plan_dir.name} 不是 plan 資料夾的名稱，必須是 YYYYMMDD-HHMMSS-短名，例如 20261212-093000-ranking。plan 由 plan-package 的 open 開立。")
    root, plans_rel = locate(plan_dir.parent)
    plans = read_plans(plan_dir.parent)
    active = plan_dir.name in {plan["name"] for plan in active_plans(plans, root, plans_rel)}
    data = next((plan["data"] for plan in plans if plan["name"] == plan_dir.name), None) or {}
    label = IN_PROGRESS if active else f"{CLOSED}（{closed_reason(plan_dir.name, plans, root, plans_rel)}）"
    return {"active": active, "label": label, "base": effective_base(root, str(data.get("base") or ""))}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="輸出一個 plan 是不是進行中、比對 truth 異動的基準，以及判斷用到的 main 與合併狀態；不修改任何檔案。")
    parser.add_argument("plan_dir", help="plan 資料夾，例如 specs/plans/20261212-093000-ranking")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    plan_dir = Path(parse_args().plan_dir)
    if not plan_dir.is_dir():
        print(f"錯誤：找不到 plan 資料夾 {plan_dir}。請傳入 plan 的路徑，例如 specs/plans/20261212-093000-ranking", file=sys.stderr)
        return 2
    try:
        result = {"plan": plan_dir.resolve().name, **plan_status(plan_dir)}
        root, _ = locate(plan_dir)
    except GitError as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    result |= {"main": list(main_refs(root)), "on_main": on_main(root), "merging": merge_head(root)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
