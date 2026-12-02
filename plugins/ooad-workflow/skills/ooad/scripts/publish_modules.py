# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""流程結束時，把最後一輪 Ⓓ 的資料夾 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/ 發布到需求檔旁（外層）：
  模組/（總覽.mmd 與 L0-核心概念/、L1-插件/、L2-門面/、L3-應用/ 底下的模組圖）照原結構複製到外層的 模組/
  architecture.json                                              → ood-<主題>-architecture.json（base 改成 .，和主圖同一層）
外層舊結構（ood-<主題>-模組總覽.mmd、平鋪的 ood-<主題>-模組<k>-<代號>.mmd）與 模組/ 底下這次沒有複製的 .mmd
（含舊的 模組/模組<k>-<代號>/ 與視圖、改名或刪除的模組）刪除，刪完變空的資料夾一併刪除。

最後一輪 Ⓓ 依迴圈紀錄的「掛在版次上的產出」找：取「由哪一步產生」是 Ⓓ、連到 局部圖/v<n>-D-第<輪>輪/ 資料夾的列中輪次最大的那一輪
（Ⓓ 的輪次在整個流程連續遞增，最大的就是最後一輪；版號不能用來分，因為 Ⓓ 可能對同一版重做）。
再和 局部圖/ 裡實際的 Ⓓ 資料夾核對：資料夾裡有更晚的一輪、或那一輪的資料夾沒有 architecture.json、模組/總覽.mmd 或任何模組圖時報錯，
不猜哪一份才對（先依 check_loop.py 讓紀錄和資料夾一致）。舊的平鋪 Ⓓ 局部圖（v<n>-D-第<輪>輪-*.mmd）不發布：
最後一輪是舊格式時報錯，請以現行的 ood-architecture 重跑那一輪 Ⓓ。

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
ROUND_DIR_RE = re.compile(r"^v(\d+)-D-第(\d+)輪$")          # 每一輪 Ⓓ 一個資料夾（ooad 版本判準 Rule 3）
LEGACY_D_RE = re.compile(r"^v\d+-D-第(\d+)輪-.+$")            # 舊的平鋪 Ⓓ 局部圖
MODULE_DIR = "模組"
OVERVIEW = "總覽.mmd"
CONFIG = "architecture.json"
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


def last_d_round(loop: Path, outer: Path, history: str) -> tuple[int, Path]:
    """回傳 (最後一輪 Ⓓ 的輪次, 那一輪的資料夾)；紀錄與資料夾對不上時報錯。"""
    lines = loop.read_text(encoding="utf-8").splitlines()
    if not any(STATUS_END_RE.match(line) for line in lines):
        raise PublishError("迴圈紀錄的狀態不是「結束，最終版 v<n>」。流程結束後再把模組圖複製到需求檔旁。")
    by_round: dict[int, Path] = {}
    legacy_rounds = set()
    for cells in attached_rows(lines):
        if len(cells) != len(ATTACHED_HEADERS):
            continue
        round_match = D_ROUND_RE.match(cells[2])
        link = LINK_RE.search(cells[1])
        if not round_match or not link:
            continue
        path = Path(os.path.normpath(loop.parent / link.group(1)))
        if ROUND_DIR_RE.match(path.name):
            by_round[int(round_match.group(1))] = path
        elif LEGACY_D_RE.match(path.name):
            legacy_rounds.add(int(round_match.group(1)))
    local = outer / history / "局部圖"
    in_folder = {int(m.group(2)): p for p in (local.iterdir() if local.is_dir() else []) if p.is_dir() and (m := ROUND_DIR_RE.match(p.name))}
    last_legacy = max(legacy_rounds, default=0)
    if not by_round or last_legacy > max(by_round):
        if last_legacy:
            raise PublishError(f"最後一輪 Ⓓ（第 {last_legacy} 輪）的局部圖是舊的平鋪檔名，不是 局部圖/v<n>-D-第<輪>輪/ 資料夾。"
                               "以現行的 ood-architecture 重跑一輪 Ⓓ（產出每輪一個資料夾），記進迴圈紀錄後再發布。")
        raise PublishError(f"迴圈紀錄的「掛在版次上的產出」沒有任何一輪 Ⓓ 的資料夾 {history}/局部圖/v<n>-D-第<輪>輪/。"
                           "確認 Ⓓ 跑過並以 gen_mermaid.py 產生模組圖，且已用 append_loop.py 記進紀錄。")
    last = max(by_round)
    folder = by_round[last]
    if in_folder and max(in_folder) > last:
        raise PublishError(f"{history}/局部圖/ 有 Ⓓ 第 {max(in_folder)} 輪的資料夾，迴圈紀錄最後只記到 Ⓓ 第 {last} 輪。"
                           "先把那一輪記進迴圈紀錄（或確認它是不是多出來的），再跑 check_loop.py 確認通過。")
    if folder.parent.resolve() != local.resolve():
        raise PublishError(f"紀錄裡 Ⓓ 第 {last} 輪連到 {folder}，不是需求檔旁的 {history}/局部圖/。"
                           f"連結從 reference 出發應寫 ../{history}/局部圖/{folder.name}/。")
    if not folder.is_dir():
        raise PublishError(f"找不到 Ⓓ 第 {last} 輪的資料夾 {history}/局部圖/{folder.name}/。先依 check_loop.py 讓紀錄和資料夾一致。")
    if not (folder / CONFIG).is_file():
        raise PublishError(f"Ⓓ 第 {last} 輪的資料夾沒有 {CONFIG}；確認 Ⓓ 那一輪寫了設定檔。")
    if not (folder / MODULE_DIR / OVERVIEW).is_file():
        raise PublishError(f"Ⓓ 第 {last} 輪沒有 {MODULE_DIR}/{OVERVIEW}。以 gen_mermaid.py 重新產生那一輪的模組圖。")
    if not [p for p in (folder / MODULE_DIR).rglob("*.mmd") if p.name != OVERVIEW or p.parent != folder / MODULE_DIR]:
        raise PublishError(f"Ⓓ 第 {last} 輪沒有任何模組圖 {MODULE_DIR}/<Level 資料夾>/<模組名>.mmd。以 gen_mermaid.py 重新產生那一輪的模組圖。")
    return last, folder


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="把最後一輪 Ⓓ 的資料夾（模組/ 與 architecture.json）發布到需求檔旁，"
                                                 "並刪除舊的平鋪模組圖、舊的 模組/模組<k>-<代號>/ 與這次沒有複製的 .mmd。")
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
        last, folder = last_d_round(ref / loop.name, outer, f"ood-{topic}-history")
    except PublishError as error:
        print(f"錯誤：{error}（沒有複製或刪除任何檔案）", file=sys.stderr)
        return 1
    copied, targets = [], set()
    source_dir = folder / MODULE_DIR
    for path in sorted(source_dir.rglob("*.mmd")):
        rel = f"{MODULE_DIR}/{path.relative_to(source_dir).as_posix()}"
        target = outer / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        targets.add(rel)
        copied.append({"from": path.relative_to(outer).as_posix(), "to": rel})
    flat_re = re.compile(rf"^ood-{re.escape(topic)}-模組.+\.mmd$")
    deleted = []
    for path in sorted(outer.iterdir()):
        if path.is_file() and flat_re.match(path.name):
            path.unlink()
            deleted.append(path.name)
    module_dir = outer / MODULE_DIR
    for path in sorted(module_dir.rglob("*.mmd")):
        rel = path.relative_to(outer).as_posix()
        if rel not in targets:
            path.unlink()
            deleted.append(rel)
    for sub in sorted((p for p in module_dir.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(sub.iterdir()):
            sub.rmdir()
    version = f"v{ROUND_DIR_RE.match(folder.name).group(1)}"
    config = folder / CONFIG
    data = json.loads(config.read_text(encoding="utf-8"))
    data["base"] = "."
    config_target = outer / f"ood-{topic}-architecture.json"
    config_target.write_bytes((json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    copied.append({"from": config.relative_to(outer).as_posix(), "to": config_target.name})
    print(json.dumps({"ok": True, "folder": str(outer), "round": f"Ⓓ 第 {last} 輪", "version": version,
                      "copied": copied, "deleted": deleted}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
