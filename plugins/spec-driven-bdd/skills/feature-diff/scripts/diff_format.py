# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""feature-diff 副本的標記格式與共用的路徑、基準、版次判斷，供 feature_diff.py 與 verify_feature_diff.py 共用。只定義格式、找出 plan 與每一版的起點，不含任何比對邏輯，檢查腳本才能以不同的方法驗證產生腳本。
每一版是 plan 的 feature-diff/<YYYYMMDD-HHMMSS>/，編號是產生時的本地時間；其中的 .version.json 記下 plan 改過的檔在基準、這一版改前與改後的內容，下一版以它為起點；使用者確認過這一版時，confirmed 另外記下確認的方式、原話與時間。"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plan-package" / "scripts"))
import plan_git  # noqa: E402

OUT_DIR_NAME = "feature-diff"
DEFAULTS_FILE = "_只改預設值註解.feature"
RECORD_FILE = "truth-changes.md"
VERSION_FILE = ".version.json"
VERSION_NAME = re.compile(rf"^{plan_git.PLAN_ID_TEXT}$")

# 檔案開頭的說明註解（縮排 0，位於 Feature 之前）
H_SOURCE = "# 來源："
H_BASE = "# 比對基準："
H_READONLY = "# 這是唯讀副本，要修改請改來源檔（交由 dsl-refine）；重跑 /feature-diff 會另開新的一版"
H_KIND_ADD = "# 異動：整份新增"
H_KIND_MOD = "# 異動：修改，只列出有異動的 Rule 與 Example"
H_KIND_DEL = "# 異動：整份刪除"
H_KIND_DEFAULTS = "# 異動：以下 Background 與 Example 只改了「# 預設值：」註解，步驟與結果都沒有變"
HEADER_NOTES = (H_SOURCE, H_BASE, H_READONLY)

# 對應的 FR / NFR / AC（取自 plan 的 truth-changes.md）
MAP = "# 對應："

# 區塊標記
MARK = "# 異動："
BG_SAME = "# 異動：無（Background 列出供對照）"
BG_DEFAULTS = "# 異動：只改預設值註解（見 _只改預設值註解.feature），Background 列出供對照"
BG_MOD = "# 異動：Background 有修改"
BG_ADD = "# 異動：新增 Background"
BG_DEL = "# 異動：刪除 Background"
RULE_ADD = "# 異動：新增這條 Rule"
RULE_MOD = "# 異動：這條 Rule 有修改，只列出有異動的 Example"
RULE_RENAME = "# 異動：這條 Rule 改名，列出全部 Example"
RULE_DEL = "# 異動：刪除這條 Rule"
EX_ADD = "# 異動：新增這個 Example"
EX_MOD = "# 異動：這個 Example 有修改"
EX_SAME = "# 異動：無（Rule 改名，列出供對照）"
EX_DEL = "# 異動：刪除這個 Example"
# 只出現在新版、不屬於舊版的區塊
NEW_ONLY_MARKS = (BG_DEFAULTS, BG_ADD, RULE_ADD, EX_ADD)

# 行標記
WAS = "# 原為："  # 下一行是取代它的新內容
DELETED_LINE = "# 已刪除："  # 後面接被刪掉的那一行
ADDED_LINE = "# 新增："  # 單獨一行：下一行是新增的內容
DELETED_BLOCK = "# 已刪除："  # 單獨一行：接下來每行「# 」開頭的都是被刪掉的內容，直到空行

# 只改預設值註解的說明檔：每組改法逐行配對，原為之後緊接改為
D_PATTERN = re.compile(r"^# 改法 (\d+)（共 (\d+) 處）：$")
D_WAS = "#   原為："
D_NOW = "#   改為："
D_GONE = "#   刪除："
D_NEW = "#   新增："
D_LIST = "# 清單："
SEP = " ＞ "

DEFAULTS_LINE = re.compile(r"^\s*# 預設值：")
RECORD_ROW = re.compile(r"^\|\s*(ADD|MOD|DEL)\s*\|\s*`features/([^`]+\.feature)`(.*)$")
RECORD_RULE = re.compile(r"^＞\s*Rule「(.*)」$")


class Abort(Exception):
    """無法繼續執行的環境或輸入錯誤。"""


def resolve_plan(target: Path) -> Path:
    """target 是 plan 資料夾時直接使用；是 specs 資料夾或 plans 資料夾時取其中進行中的 plan。"""
    target = target.resolve()
    if not target.is_dir():
        raise Abort(f"找不到 {target}。請傳入 plan 資料夾（例如 specs/plans/20261212-093000-ranking）或 specs 資料夾。")
    if plan_git.plan_id(target.name) is not None:
        return target
    plans_dir = target / "plans" if (target / "plans").is_dir() else target
    try:
        root, plans_rel = plan_git.locate(plans_dir)
        active = plan_git.active_plans(plan_git.read_plans(plans_dir), root, plans_rel)
    except plan_git.GitError as error:
        raise Abort(str(error))
    if not active:
        raise Abort(f"{plans_dir} 底下沒有進行中的 plan。請傳入要比對的 plan 資料夾，或先以 plan-package 開立 plan。")
    if len(active) > 1:
        raise Abort(f"有 {len(active)} 個進行中的 plan（{'、'.join(plan['name'] for plan in active)}）。{plan_git.MANY_ACTIVE_NEXT}")
    return active[0]["dir"].resolve()


def load_plan(target: Path) -> dict:
    """進行中的 plan 的路徑與比對基準；已結案的 plan 拒絕。"""
    plan_dir = resolve_plan(target)
    features_dir = plan_dir.parent.parent / "truth" / "features"
    if not features_dir.is_dir():
        raise Abort(f"找不到 {features_dir}。plan 必須位於 <specs>/plans/ 底下，且 <specs>/truth/features/ 存在。")
    try:
        state = plan_git.plan_status(plan_dir)
        root, _ = plan_git.locate(plan_dir)
    except plan_git.GitError as error:
        raise Abort(str(error))
    if not state["active"]:
        raise Abort(f"{plan_dir.name} {state['label']}，只能為進行中的 plan 產生核對副本。")
    if not state["base"]:
        raise Abort(f"{plan_dir.name} 的 .plan.json 沒有基準 commit（base）。請以 plan-package 重新開立 plan。")
    features_rel = features_dir.resolve().relative_to(root.resolve()).as_posix()
    return {"plan_dir": plan_dir, "root": root, "base": state["base"], "features_dir": features_dir,
            "features_rel": features_rel, "out_dir": plan_dir / OUT_DIR_NAME,
            "base_label": f"plan {plan_dir.name} 的基準 {state['base'][:7]}"}


def read_versions(out_dir: Path) -> list[dict]:
    """依編號由舊到新的每一版：name、dir、data（.version.json 的內容）。"""
    versions = []
    for folder in sorted(out_dir.iterdir()) if out_dir.is_dir() else []:
        if not folder.is_dir() or not VERSION_NAME.match(folder.name):
            continue
        try:
            data = json.loads((folder / VERSION_FILE).read_text(encoding="utf-8"))
            valid = isinstance(data["features"], dict) and isinstance(data["checked"], bool)
        except (OSError, ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            raise Abort(f"{folder} 的 {VERSION_FILE} 不存在或讀不出內容，無法得知這一版當時的 feature。請刪除這個資料夾後重跑 /feature-diff，會改從它的前一版比起。")
        versions.append({"name": folder.name, "dir": folder, "data": data})
    return versions


def write_version(folder: Path, data: dict) -> None:
    (folder / VERSION_FILE).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def merge_text(kept: str, then: str, latest: str) -> str:
    """把 main 之後的修改（then → latest）套到 kept；改到同一處時取 main 的內容，和 plan_git 合成基準的做法相同。"""
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / name for name in ("kept", "then", "latest")]
        for path, text in zip(files, (kept, then, latest)):
            path.write_bytes(text.encode("utf-8"))
        done = subprocess.run(["git", "merge-file", "-p", "-q", "--theirs", *map(str, files)], capture_output=True)
    return done.stdout.decode("utf-8") if done.returncode == 0 else latest


def start_state(base: dict[str, str], version: dict | None) -> dict[str, str]:
    """version 之後的下一版要從哪裡比起：version 當時的內容，加上之後併入的 main；沒有 version 時就是 plan 的基準 base。"""
    state = dict(base)
    for rel, item in version["data"]["features"].items() if version else []:
        then, kept, latest = item["base"], item["now"], base.get(rel)
        if latest == then:
            text = kept
        elif None in (then, kept, latest):
            text = latest
        else:
            text = merge_text(kept, then, latest)
        if text is None:
            state.pop(rel, None)
        else:
            state[rel] = text
    return state


def git_text(root: Path, *args: str) -> str:
    code, out, err = plan_git.run_git(root, *args)
    if code != 0:
        raise Abort(f"git {' '.join(args)} 失敗：{err.strip()}")
    return out


def base_features(plan: dict) -> dict[str, str]:
    """基準中 features 底下每個 .feature 的內容，鍵為相對於 features 的路徑。"""
    names = git_text(plan["root"], "ls-tree", "-r", "-z", "--name-only", plan["base"], "--", plan["features_rel"]).split("\0")
    prefix = plan["features_rel"] + "/"
    return {name[len(prefix):]: git_text(plan["root"], "show", f"{plan['base']}:{name}").replace("\r\n", "\n")
            for name in names if name.endswith(".feature") and name.startswith(prefix)}


def current_features(plan: dict) -> dict[str, str]:
    """工作區中 features 底下每個 .feature 的內容（含還沒 commit 的檔）。"""
    folder = plan["features_dir"]
    return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8").replace("\r\n", "\n")
            for path in sorted(folder.rglob("*.feature"))}


def line_endings(plan: dict) -> dict[str, str]:
    """工作區中每個 .feature 的換行符號（CRLF 或 LF），副本照來源的換行寫出，新增的檔才能逐字相同。"""
    folder = plan["features_dir"]
    return {path.relative_to(folder).as_posix(): "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            for path in sorted(folder.rglob("*.feature"))}


def read_records(plan_dir: Path) -> list[dict]:
    """truth-changes.md 中 feature 的紀錄列：op、rel、target（空字串表示整份檔）、desc、refs。"""
    record = plan_dir / RECORD_FILE
    if not record.is_file():
        return []
    rows = []
    for line in record.read_text(encoding="utf-8").splitlines():
        match = RECORD_ROW.match(line)
        if not match:
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", match.group(3))]
        rows.append({"op": match.group(1), "rel": match.group(2), "target": cells[0], "desc": " | ".join(cells[1:-2]),
                     "refs": cells[-2] if len(cells) >= 2 else ""})
    return rows
