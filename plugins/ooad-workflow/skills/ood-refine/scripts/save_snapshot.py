# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""把主圖 ood-<主題>.puml 存成歷史的一版快照：
需求檔旁 ood-<主題>-history/主圖/v<n>-<步驟>-第<輪>輪.puml，n 接在已有的最大版號後面，v1 必須是 OOA 第 1 輪或起點第 0 輪。
起點（--step 起點 --round 0）只用在增量：主圖是呼叫者給的既有設計（例如從 truth 複製來），存成 v1，
主圖旁有 ood-<主題>-architecture.json 時另存成 局部圖/v1-起點-第0輪-architecture.json（base 改成 ../..），給 Ⓓ 當上一輪的設定檔。
主圖和最新一版相同時不另存；最新一版就是同一步同一輪存的（檢查後修正又存一次）時覆寫那一版，不另編版號。
stdout 輸出 JSON：saved（有沒有寫檔）、version、path、previous（上一版的版號，沒有時為 null）。
（ooa、ood-refine、ood-form 各帶一份，內容相同；ood-architecture 與 ooad 用 ood-refine 的那一份。）"""

import argparse
import json
import re
import sys
from pathlib import Path

STEPS = ("起點", "OOA", "B", "C後", "D", "修")
SNAPSHOT_RE = re.compile(r"^v(\d+)-(起點|OOA|B|C後|D|修)-第(\d+)輪\.puml$")
MAIN_RE = re.compile(r"^ood-(.+)\.puml$")


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(1)


def list_snapshots(folder: Path) -> list[tuple[int, str, int, Path]]:
    found = []
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        m = SNAPSHOT_RE.match(path.name)
        if not m:
            fail(f"{path} 的檔名不是 v<n>-<步驟>-第<輪>輪.puml（步驟是 {'、'.join(STEPS)}）；"
                 "主圖/ 只放快照，其他檔案移到 局部圖/ 或刪除。")
        found.append((int(m.group(1)), m.group(2), int(m.group(3)), path))
    found.sort()
    numbers = [n for n, *_ in found]
    if numbers != list(range(1, len(numbers) + 1)):
        fail(f"{folder} 的版號 {numbers} 不是從 v1 連續遞增；補回缺的快照或改正檔名後再存。")
    return found


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="把主圖 ood-<主題>.puml 存成 ood-<主題>-history/主圖/ 的下一版快照。")
    parser.add_argument("main", help="主圖路徑，檔名 ood-<主題>.puml")
    parser.add_argument("--step", required=True, choices=STEPS, help="改了主圖的步驟：起點（增量的既有設計）、OOA、B（Ⓑ）、C後（Ⓒ 後半）、D（Ⓓ 直接修）、修（收尾或設計完成後的直接修）")
    parser.add_argument("--round", required=True, type=int, help="這一步的第幾輪（從 1 開始；起點是 0）")
    args = parser.parse_args()

    main_path = Path(args.main)
    m = MAIN_RE.match(main_path.name)
    if not m or not main_path.is_file():
        fail(f"找不到主圖 {main_path}；要給需求檔旁的 ood-<主題>.puml（檔名不帶版本或階段）。")
    if args.step == "起點" and args.round != 0:
        fail(f"--step 起點 的 --round 是 {args.round}；起點固定是第 0 輪（--round 0）。")
    if args.step != "起點" and args.round < 1:
        fail(f"--round 是 {args.round}；輪次從 1 開始。")
    folder = main_path.parent / f"ood-{m.group(1)}-history" / "主圖"
    snapshots = list_snapshots(folder)
    content = main_path.read_bytes()
    name = f"-{args.step}-第{args.round}輪.puml"

    if not snapshots:
        if (args.step, args.round) not in (("OOA", 1), ("起點", 0)):
            fail(f"{folder} 還沒有快照；v1 要由 OOA 第 1 輪存（--step OOA --round 1），增量時由起點存（--step 起點 --round 0），"
                 "請先依 ooad 委派 OOA 建立主圖並存 v1。")
        version, previous = 1, None
    elif args.step == "起點":
        fail(f"{folder} 已經有快照；起點只能是 v1，增量開始前主圖資料夾必須沒有快照。")
    else:
        last_n, last_step, last_round, last_path = snapshots[-1]
        if last_path.read_bytes() == content:
            print(json.dumps({"saved": False, "version": f"v{last_n}", "path": str(last_path),
                              "previous": f"v{last_n - 1}" if last_n > 1 else None,
                              "reason": f"主圖和 v{last_n} 相同，不另存"}, ensure_ascii=False))
            return
        if (last_step, last_round) == (args.step, args.round):
            last_path.write_bytes(content)
            print(json.dumps({"saved": True, "version": f"v{last_n}", "path": str(last_path),
                              "previous": f"v{last_n - 1}" if last_n > 1 else None,
                              "reason": "同一步同一輪再存一次，覆寫這一版"}, ensure_ascii=False))
            return
        for n, step, rnd, path in snapshots:
            if (step, rnd) == (args.step, args.round):
                fail(f"{path.name} 已經是 {args.step} 第 {args.round} 輪的快照，後面還有更新的版本；"
                     "確認 --round 是這一步這一次的輪次（每次 +1）。")
        version, previous = last_n + 1, f"v{last_n}"

    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"v{version}{name}"
    target.write_bytes(content)
    result = {"saved": True, "version": f"v{version}", "path": str(target), "previous": previous}
    config = main_path.parent / f"ood-{m.group(1)}-architecture.json"
    if args.step == "起點" and config.is_file():
        data = json.loads(config.read_text(encoding="utf-8"))
        data["base"] = "../.."
        partial = main_path.parent / f"ood-{m.group(1)}-history" / "局部圖"
        partial.mkdir(parents=True, exist_ok=True)
        config_target = partial / "v1-起點-第0輪-architecture.json"
        config_target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        result["config"] = str(config_target)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
