# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""流程結束時，把最後一輪 Ⓓ 的模組總覽、模組圖、視圖與架構設定檔從 ood-<主題>-history/局部圖/ 複製到需求檔旁（外層），
架構設定檔存成 ood-<主題>-architecture.json，base 改成 .（和主圖同一層）；檔名去掉版號與輪次，模組圖與視圖放進 模組/ 資料夾：
  v<n>-D-第<輪>輪-模組總覽.mmd                      → ood-<主題>-模組總覽.mmd
  v<n>-D-第<輪>輪-模組<k>-<代號>.mmd                → 模組/模組<k>-<代號>/模組圖.mmd
  v<n>-D-第<輪>輪-模組<k>-<代號>-視圖<i>-<區名>.mmd → 模組/模組<k>-<代號>/視圖/<i>-<區名>.mmd
外層舊的平鋪模組圖 ood-<主題>-模組<k>-<代號>.mmd、模組/ 底下這次沒有複製的 .mmd（例如模組或分區變少時留下的）刪除，
刪完變空的資料夾一併刪除。

最後一輪 Ⓓ 依迴圈紀錄的「掛在版次上的產出」找：取「由哪一步產生」是 Ⓓ 的列中輪次最大的那一輪，複製那一輪列出的
模組總覽與模組圖（Ⓓ 的輪次在整個流程連續遞增，最大的就是最後一輪；版號不能用來分，因為 Ⓓ 可能對同一版重做）。
再和 局部圖/ 裡實際的 v<n>-D-第<輪>輪-模組*.mmd 核對：資料夾裡有更晚的一輪、或同一輪的檔案和紀錄列的不同時報錯，
不猜哪一份才對（先依 check_loop.py 讓紀錄和資料夾一致）。

排法：迴圈紀錄在 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md，需求檔資料夾是 reference 的上一層。
迴圈紀錄的狀態不是「結束」時不複製。"""

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True

LOOP_NAME_RE = re.compile(r"^ood-(.+)-loop\.md$")
STATUS_END_RE = re.compile(r"^-\s*狀態：\s*結束")
D_ROUND_RE = re.compile(r"^Ⓓ\s*第\s*(\d+)\s*輪$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]*)\)")
MODULE_RE = re.compile(r"^v(\d+)-D-第(\d+)輪-(模組總覽|模組(\d+)-(.+))\.mmd$")   # 也比得到視圖，要先比 VIEW_RE
VIEW_RE = re.compile(r"^v(\d+)-D-第(\d+)輪-模組(\d+)-(.+?)-視圖(\d+)-(.+)\.mmd$")
ATTACHED_TITLE = "## 掛在版次上的產出"
ATTACHED_HEADERS = ["版次", "檔案", "由哪一步產生", "紀錄在哪一節"]


class PublishError(Exception):
    pass


def split_row(line: str) -> list[str]:
    body = line.strip().replace("\\|", "\u0000")
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") else body
    return [c.strip().replace("\u0000", "|") for c in body.split("|")]


def attached_rows(lines: list[str]) -> list[list[str]]:
    """「掛在版次上的產出」表的資料列。"""
    inside, header, rows = False, None, []
    for line in lines:
        if line.startswith("## "):
            inside = line.strip() == ATTACHED_TITLE
            continue
        if not inside or not line.startswith("|") or re.match(r"^\|\s*-", line):
            continue
        cells = split_row(line)
        if header is None:
            header = cells
            if header != ATTACHED_HEADERS:
                raise PublishError(f"「{ATTACHED_TITLE[3:]}」的表頭是 {header}，應為 {ATTACHED_HEADERS}。先依 templates/loop-record.md 修正。")
        else:
            rows.append(cells)
    if header is None:
        raise PublishError(f"迴圈紀錄沒有「{ATTACHED_TITLE}」表。Ⓓ 每一輪的模組圖都要掛在這張表，先用 append_loop.py 補上。")
    return rows


def published_name(topic: str, name: str) -> str:
    """需求檔旁的相對路徑。"""
    if view := VIEW_RE.match(name):
        return f"模組/模組{view.group(3)}-{view.group(4)}/視圖/{view.group(5)}-{view.group(6)}.mmd"
    match = MODULE_RE.match(name)
    if match.group(3) == "模組總覽":
        return f"ood-{topic}-模組總覽.mmd"
    return f"模組/模組{match.group(4)}-{match.group(5)}/模組圖.mmd"


def sort_key(path: Path) -> tuple:
    """模組總覽在前，再依模組、模組圖在該模組的視圖之前、視圖依編號。"""
    if view := VIEW_RE.match(path.name):
        return (1, int(view.group(3)), 1, int(view.group(5)))
    match = MODULE_RE.match(path.name)
    return (0, 0, 0, 0) if match.group(3) == "模組總覽" else (1, int(match.group(4)), 0, 0)


def last_d_round(loop: Path, outer: Path, history: str) -> tuple[int, list[Path]]:
    """回傳 (最後一輪 Ⓓ 的輪次, 那一輪的模組總覽、模組圖與視圖)；紀錄與資料夾對不上時報錯。"""
    lines = loop.read_text(encoding="utf-8").splitlines()
    if not any(STATUS_END_RE.match(line) for line in lines):
        raise PublishError("迴圈紀錄的狀態不是「結束，最終版 v<n>」。流程結束後再把模組圖複製到需求檔旁。")
    by_round: dict[int, list[Path]] = {}
    for cells in attached_rows(lines):
        if len(cells) != len(ATTACHED_HEADERS):
            continue
        round_match = D_ROUND_RE.match(cells[2])
        link = LINK_RE.search(cells[1])
        if not round_match or not link:
            continue
        path = Path(os.path.normpath(loop.parent / link.group(1)))
        if MODULE_RE.match(path.name):
            by_round.setdefault(int(round_match.group(1)), []).append(path)
    local = outer / history / "局部圖"
    in_folder: dict[int, set[str]] = {}
    if local.is_dir():
        for path in local.iterdir():
            if path.is_file() and (match := MODULE_RE.match(path.name)):
                in_folder.setdefault(int(match.group(2)), set()).add(path.name)
    if not by_round:
        hint = f"；{history}/局部圖/ 裡有第 {'、'.join(map(str, sorted(in_folder)))} 輪的模組圖，卻沒有記進紀錄" if in_folder else ""
        raise PublishError(f"迴圈紀錄的「掛在版次上的產出」沒有任何一輪 Ⓓ 的模組總覽或模組圖{hint}。"
                           "確認 Ⓓ 跑過並以 gen_mermaid.py 產生模組圖，且已用 append_loop.py 記進紀錄。")
    last = max(by_round)
    files = by_round[last]
    if in_folder and max(in_folder) > last:
        raise PublishError(f"{history}/局部圖/ 有 Ⓓ 第 {max(in_folder)} 輪的模組圖，迴圈紀錄最後只記到 Ⓓ 第 {last} 輪。"
                           "先把那一輪記進迴圈紀錄（或確認它是不是多出來的），再跑 check_loop.py 確認通過。")
    listed = {p.name for p in files}
    actual = in_folder.get(last, set())
    if listed != actual:
        detail = []
        if listed - actual:
            detail.append(f"紀錄有、資料夾沒有：{'、'.join(sorted(listed - actual))}")
        if actual - listed:
            detail.append(f"資料夾有、紀錄沒有：{'、'.join(sorted(actual - listed))}")
        raise PublishError(f"Ⓓ 第 {last} 輪的模組圖在迴圈紀錄與 {history}/局部圖/ 不一致（{'；'.join(detail)}）。"
                           "先依 check_loop.py 讓兩邊一致。")
    for path in files:
        if path.parent.resolve() != local.resolve():
            raise PublishError(f"紀錄裡 Ⓓ 第 {last} 輪的 {path.name} 連到 {path.parent}，不是需求檔旁的 {history}/局部圖/。"
                               "連結從 reference 出發應寫 ../" + f"{history}/局部圖/{path.name}。")
    if not any(MODULE_RE.match(p.name).group(3) == "模組總覽" for p in files):
        raise PublishError(f"Ⓓ 第 {last} 輪沒有模組總覽 v<n>-D-第{last}輪-模組總覽.mmd。以 gen_mermaid.py 重新產生那一輪的模組圖。")
    if not any(MODULE_RE.match(p.name).group(4) and not VIEW_RE.match(p.name) for p in files):
        raise PublishError(f"Ⓓ 第 {last} 輪沒有任何模組圖 v<n>-D-第{last}輪-模組<k>-<代號>.mmd。以 gen_mermaid.py 重新產生那一輪的模組圖。")
    return last, sorted(files, key=sort_key)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="把最後一輪 Ⓓ 的模組總覽、模組圖與視圖複製到需求檔旁（模組圖與視圖放進 模組/ 資料夾），"
                                                 "檔名去掉版號與輪次，並刪除舊的平鋪模組圖與這次沒有複製的 .mmd。")
    parser.add_argument("loop", help="迴圈紀錄 <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md；狀態要是結束")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    loop = Path(parse_args().loop)
    name_match = LOOP_NAME_RE.match(loop.name)
    if not loop.is_file() or not name_match:
        print(f"錯誤：找不到迴圈紀錄 {loop}。用法：uv run <skill>/scripts/publish_modules.py <需求檔資料夾>/ood-<主題>-reference/ood-<主題>-loop.md",
              file=sys.stderr)
        return 1
    topic = name_match.group(1)
    ref = loop.absolute().parent
    if ref.name != f"ood-{topic}-reference":
        print(f"錯誤：迴圈紀錄 {loop} 不在 ood-{topic}-reference/ 裡。先把各步的紀錄與迴圈紀錄移進需求檔旁的 ood-{topic}-reference/"
              "（可用 check_loop.py 確認排法），再傳入那裡的迴圈紀錄。", file=sys.stderr)
        return 1
    outer = ref.parent
    try:
        last, files = last_d_round(ref / loop.name, outer, f"ood-{topic}-history")
    except PublishError as error:
        print(f"錯誤：{error}（沒有複製或刪除任何檔案）", file=sys.stderr)
        return 1
    copied, targets = [], set()
    for path in files:
        rel = published_name(topic, path.name)
        target = outer / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        targets.add(rel)
        copied.append({"from": path.relative_to(outer).as_posix(), "to": rel})
    flat_re = re.compile(rf"^ood-{re.escape(topic)}-模組\d+-.+\.mmd$")
    deleted = []
    for path in sorted(outer.iterdir()):
        if path.is_file() and flat_re.match(path.name):
            path.unlink()
            deleted.append(path.name)
    module_dir = outer / "模組"
    if module_dir.is_dir():
        for path in sorted(module_dir.rglob("*.mmd")):
            rel = path.relative_to(outer).as_posix()
            if rel not in targets:
                path.unlink()
                deleted.append(rel)
        for folder in sorted((p for p in module_dir.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            if not any(folder.iterdir()):
                folder.rmdir()
    version = f"v{MODULE_RE.match(files[0].name).group(1)}"
    config = outer / f"ood-{topic}-history" / "局部圖" / f"{version}-D-第{last}輪-architecture.json"
    if not config.is_file():
        print(f"錯誤：找不到 Ⓓ 第 {last} 輪的架構設定檔 {config.relative_to(outer).as_posix()}；模組圖已複製，"
              "請確認 Ⓓ 那一輪寫了設定檔後重跑本腳本。", file=sys.stderr)
        return 1
    data = json.loads(config.read_text(encoding="utf-8"))
    data["base"] = "."
    config_target = outer / f"ood-{topic}-architecture.json"
    config_target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    copied.append({"from": config.relative_to(outer).as_posix(), "to": config_target.name})
    print(json.dumps({"ok": True, "folder": str(outer), "round": f"Ⓓ 第 {last} 輪", "version": version,
                      "copied": copied, "deleted": deleted}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
