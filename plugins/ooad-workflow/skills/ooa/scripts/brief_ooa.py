# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""依 split_sentences.py 寫出的句子清單（ooa-<主題>.sentences.md）與完整報告（ooa-<主題>.split.json），
為逐句萃取的每一批在紀錄旁寫一份委派交代檔 ooa-<主題>.brief-<k>.md（委派判準 Rule 2、Rule 3）：
需求檔、範圍、命名對照、要寫入的片段檔、可直接執行的片段檢查指令、限制（含跨批補充的寫法：點「補充 S#-P? → <節點>…」、線「<節點>（補充 S#-L?；依據）」）、
前面句子的原文在哪裡、落在本批的前處理待確認（待確認列只寫涉及的點與「Q#（狀態），見待確認清單」，問題與預設寫進片段檔末尾本批的「## 待確認清單」）、
呼叫者指定的被引用句原文，以及本批的章節與句子骨架（「## 章節」「### S#」「> 「原文」」與前處理的註記）。
設計需求句的批標明只抽事實。沒給 --batch 時依工作量自動分批（委派判準 Rule 2）：每句的權重是原文字數，加上命名對照中
第一次出現在這一句的名詞條目數 × NEW_CLASS_WEIGHT（會開成類別或列舉，要判斷實體、開類別、畫線並決定基數與方向，最花時間）
與行為條目數 × NEW_TERM_WEIGHT（英文名寫成「類別.操作」的條目，只開一個操作）；批數是設計需求句以外的總權重
÷ TARGET_WEIGHT（無條件進位，至少 1 批、最多 MAX_BATCHES 批，每批至少 2 句），各批的權重不超過平均的 MAX_RATIO 倍，
在這個範圍內批的邊界優先落在章節之間，合併記錄的段落不拆開；設計需求句另成最後一批。給了 --batch 時照給的範圍。
批的範圍不重疊、不拆開合併記錄的段落、設計需求句與一般句子不混在同一批，前處理待確認不能還是〔待填〕；不符時停止並說明怎麼改。
--ref 以「引用句:被引用句」指定，被引用句只附在引用句所在的批，而且只附引用句之前、不在同一批的句子；引用後面的句子不附，
列在 refs_ignored（由後面那一句處理，ooa-sentence 詞彙辨識判準 Rule 1）。stdout 輸出每批的範圍、權重、交代檔路徑與委派時要送出的一句話。"""

import argparse
import json
import math
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
RANGE_RE = re.compile(r"^S?(\d+)(?:\s*[-–~]\s*S?(\d+))?$")
REF_RE = re.compile(r"^S?(\d+)\s*[:：]\s*(S?\d+(?:\s*[-–~]\s*S?\d+)?(?:\s*[,，、]\s*S?\d+(?:\s*[-–~]\s*S?\d+)?)*)$")
TODO_FILL = "〔待填〕"
NEW_TERM_WEIGHT = 60    # 命名對照中第一次出現在這一句的每個行為條目（類別.操作），加計的權重（約等於 60 字）
# 名詞條目（類別或列舉）的加計權重。行為條目只走 1.5，寫一列操作；名詞條目要走 1.2、1.3 與歸類，
# 再為它和既有類別之間至少一條線走 2.1～2.5（關係種類、兩端基數、導覽方向），並畫進增量圖，約是行為條目的 4 倍。
NEW_CLASS_WEIGHT = 4 * NEW_TERM_WEIGHT
TARGET_WEIGHT = 3500   # 一批的目標權重；批數 = 總權重 ÷ 這個值（無條件進位）
MAX_BATCHES = 8
MAX_RATIO = 1.3        # 各批權重不超過平均的倍數
CHAPTER_SLACK = 0.15   # 邊界改落在章節之間時，可偏離理想切點的幅度（平均權重的比例）


def parse_range(text: str) -> list[int]:
    numbers = []
    for piece in re.split(r"\s*[,，、]\s*", text.strip()):
        m = RANGE_RE.match(piece)
        if not m:
            raise ValueError(f"範圍「{piece}」寫成「S12-S20」或「S12」，多段以逗號分隔，例如 S12-S20,S25。")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        numbers += list(range(min(a, b), max(a, b) + 1))
    return numbers


def range_label(numbers: list[int]) -> str:
    spans, start = [], None
    numbers = sorted(set(numbers))
    for i, n in enumerate(numbers):
        start = n if start is None else start
        if i + 1 == len(numbers) or numbers[i + 1] != n + 1:
            spans.append(f"S{start}" if start == n else f"S{start}-S{n}")
            start = None
    return ",".join(spans)


def parse_skeleton(path: Path) -> list[dict]:
    """句子清單中每個「### S#」段落：標題、句號、所屬章節標題與段落內容（到下一個段落、章節或分隔線為止）。"""
    blocks, chapter, current = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            chapter, current = line.strip(), None
            continue
        if line.strip() == "---":
            current = None
            continue
        if m := re.match(r"^### S(\d+)(?:\s*[–-]\s*S(\d+))?", line):
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            current = {"numbers": list(range(a, b + 1)), "chapter": chapter, "lines": [line]}
            blocks.append(current)
            continue
        if current is not None:
            current["lines"].append(line)
    for block in blocks:
        while block["lines"] and not block["lines"][-1].strip():
            block["lines"].pop()
    return blocks


def render_brief(k: int, numbers: list[int], design: bool, paths: dict, sentences: dict[int, dict],
                 blocks: list[dict], pending: list[dict], refs: list[int]) -> str:
    label = range_label(numbers)
    first = min(numbers)
    check = (f'uv run "{(SCRIPT_DIR / "check_ooa.py").as_posix()}" "{paths["part"]}" --partial {label} '
             f'--known "{paths["names"]}"')
    out = [f"# OOA 逐句萃取第 {k} 批交代（{label}）", "",
           f"依 ooa-sentence 萃取 {paths['requirement']} 的 {label}，原文與段落骨架在下方。"]
    if design:
        out.append("這一批是設計需求句（ooa 前處理判準 Rule 5）：只抽出句子寫出的事實，不為了擴充開類別或介面（ooa-sentence 詞彙辨識判準 Rule 6）。")
    out += ["",
            f"- 命名對照：{paths['names']}",
            f"- 寫入：{paths['part']}",
            f"- 檢查：{check}",
            (f"- 前面的句子：{paths['sentences']} 的 S{sentences_start(sentences)}–S{first - 1}（判斷要用到前面句子的原文時讀這裡，不寫它們的紀錄）"
             if first > sentences_start(sentences) else f"- 前面的句子：無（本批從第一句開始）"),
            f"- 限制：不可詢問使用者；以腳本的輸出為準，不讀腳本原始碼；不讀也不改其他批的片段檔與 {paths['record']}；"
            f"補充前一批句子的點時路徑寫成「補充 S#-P? → <節點>…」，補充線時寫成「<節點>（補充 S#-L?；依據）」，"
            f"? 由合併時依 ① 的片段與兩端對號。", ""]
    mine = [p for p in pending if any(int(s[1:]) in numbers for s in re.findall(r"S\d+", p["sentence"]))]
    if mine:
        out += ["## 前處理的待確認", "",
                "在該句點表加一列「| 待確認 | <涉及的點，例如 P1；涉及整句寫 —> | Q#（要問或預設），見待確認清單 |」，"
                "問題、預設與另一個答案會改照抄進片段檔末尾的「## 待確認清單」（出處寫 S#-P#），"
                "狀態依 ooa-sentence 詞彙辨識判準 Rule 4 第 5 步判斷要問或預設：", ""]
        out += [f"- {p['sentence']}：{p['ask']}" for p in mine]
        out.append("")
    if refs:
        out += ["## 被引用句（不在本批，只供套用，不寫紀錄）", ""]
        out += [f"- S{n}「{sentences[n]['text']}」" for n in refs]
        out.append("")
    out += ["## 本批句子", "",
            "照下面的骨架寫入片段檔：章節標題與「### S#」段落照抄，在每段的原文與註記底下接著寫 ①–③（④ 本句增量圖由 ooa 合併時畫出，不寫）；"
            "本批有待確認時，在片段檔末尾寫本批的「## 待確認清單」，從 Q1 編號（合併時改成全文連續編號）。", ""]
    chapter = object()
    for block in blocks:
        if not set(block["numbers"]) & set(numbers):
            continue
        if block["chapter"] != chapter:
            chapter = block["chapter"]
            if chapter:
                out += ["---", "", chapter, ""]
        out += block["lines"] + [""]
    while out and not out[-1]:
        out.pop()
    return "\n".join(out) + "\n"


def sentences_start(sentences: dict[int, dict]) -> int:
    return min(sentences)


def first_appearances(names: Path) -> dict[int, tuple[int, int]]:
    """命名對照中每一句是幾個名詞條目與幾個行為條目的第一次出現：英文名含「.」（類別.操作）的是行為，其餘是名詞
    （類別或列舉）；沒有命名對照時是空的。第一次出現寫「既有」的條目沒有句號，不計。"""
    counts: dict[int, tuple[int, int]] = {}
    if not names.is_file():
        return counts
    for line in names.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and (m := re.search(r"S(\d+)", cells[2])) and not re.match(r"^-+$", cells[0]):
            n = int(m.group(1))
            nouns, behaviors = counts.get(n, (0, 0))
            if "." in cells[1].strip("`"):
                behaviors += 1
            else:
                nouns += 1
            counts[n] = (nouns, behaviors)
    return counts


def plan_batches(sentences: dict[int, dict], blocks: list[dict], weight: dict[int, int]) -> list[list[int]]:
    """依權重把設計需求句以外的句子切成連續的批（不拆合併記錄的段落），設計需求句另成最後一批。"""
    units = []  # 不可拆的單位：(句號清單, 權重, 章節)
    covered = set()
    for block in blocks:
        numbers = [n for n in block["numbers"] if n in sentences and not sentences[n]["design"]]
        if numbers:
            units.append((numbers, sum(weight[n] for n in numbers), sentences[numbers[0]]["chapter"]))
            covered |= set(numbers)
    for n in sorted(sentences):
        if n not in covered and not sentences[n]["design"]:
            units.append(([n], weight[n], sentences[n]["chapter"]))
    units.sort(key=lambda u: u[0][0])
    count = sum(len(u[0]) for u in units)
    total = sum(u[1] for u in units)
    batches: list[list[int]] = []
    if units:
        n_batches = max(1, min(MAX_BATCHES, math.ceil(total / TARGET_WEIGHT), count // 2 or 1))
        cuts = choose_cuts(units, n_batches, total, prefer_chapters=True)
        if max_ratio(units, cuts, total, n_batches) > MAX_RATIO:
            cuts = choose_cuts(units, n_batches, total, prefer_chapters=False)
        edges = [0] + cuts + [len(units)]
        batches = [[n for u in units[a:b] for n in u[0]] for a, b in zip(edges, edges[1:]) if b > a]
    design = [n for n in sorted(sentences) if sentences[n]["design"]]
    if design:
        batches.append(design)
    return batches


def choose_cuts(units: list[tuple], n_batches: int, total: int, prefer_chapters: bool) -> list[int]:
    """依序為第 k 個切點找最接近 k × 總權重 ÷ 批數 的單位邊界；prefer_chapters 時，偏離不超過 CHAPTER_SLACK 的章節邊界優先。"""
    cum = [0]
    for u in units:
        cum.append(cum[-1] + u[1])
    avg = total / n_batches
    cuts, low = [], 1
    for k in range(1, n_batches):
        high = len(units) - (n_batches - k)  # 後面每一批至少留一個單位
        if low > high:
            break
        ideal = k * avg
        options = range(low, high + 1)
        best = min(options, key=lambda i: abs(cum[i] - ideal))
        if prefer_chapters:
            chapter_cuts = [i for i in options if units[i][2] != units[i - 1][2] and abs(cum[i] - ideal) <= CHAPTER_SLACK * avg]
            if chapter_cuts:
                best = min(chapter_cuts, key=lambda i: abs(cum[i] - ideal))
        cuts.append(best)
        low = best + 1
    return cuts


def max_ratio(units: list[tuple], cuts: list[int], total: int, n_batches: int) -> float:
    edges = [0] + cuts + [len(units)]
    loads = [sum(u[1] for u in units[a:b]) for a, b in zip(edges, edges[1:])]
    return max(loads) / (total / n_batches) if total else 0.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="為逐句萃取的每一批在紀錄旁寫委派交代檔 ooa-<主題>.brief-<k>.md，stdout 列出每批的交代檔與委派時要送出的一句話。")
    parser.add_argument("record", help="要產生的 OOA 分析紀錄，例如 docs/ooa-rpg.md；同資料夾要有 split_sentences.py 寫的 ooa-rpg.sentences.md 與 ooa-rpg.split.json")
    parser.add_argument("--batch", action="append", default=[],
                        help="手動指定一批的句號範圍，依批的順序重複給，第 k 個就是第 k 批，例如 --batch S1-S8 --batch S9-S14；"
                             "設計需求句另成一批。未給時依工作量自動分批（委派判準 Rule 2）")
    parser.add_argument("--ref", action="append", default=[],
                        help="引用其他句子的句子與被引用句「<引用句>:<被引用句>」，例如 --ref \"S20:S9\" 或 --ref \"S20:S9,S12\"，可重複；"
                             "被引用句附在引用句所在批的交代檔，只附引用句之前的句子")
    parser.add_argument("--overwrite", action="store_true", help="交代檔已存在時覆寫；未加時已有交代檔就停止")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    record = Path(args.record)
    m = re.match(r"^ooa-(.+)\.md$", record.name)
    if not m:
        print(f"錯誤：紀錄檔名要是 ooa-<主題>.md，收到 {record.name}。", file=sys.stderr)
        return 1
    stem = record.stem
    sentences_path = record.with_name(f"{stem}.sentences.md")
    report_path = record.with_name(f"{stem}.split.json")
    for path in (sentences_path, report_path):
        if not path.is_file():
            print(f"錯誤：找不到 {path}。先以 split_sentences.py --topic {m.group(1)} 在需求檔旁切句，紀錄也要寫在需求檔旁。", file=sys.stderr)
            return 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    sentences = {int(s["id"][1:]): s for s in report["sentence_list"]}
    blocks = parse_skeleton(sentences_path)
    pending = report.get("pending", [])
    problems = []
    unfilled = [p for p in pending if TODO_FILL in p["ask"]]
    problems += [f"第 {p['line']} 行的待確認還是〔待填〕：以 split_sentences.py 同一行的 --ask 填上預設與另一個答案會改，或以 --no-ask 排除，"
                 f"加 --overwrite 重新切句（切句判準 Rule 1）。" for p in unfilled]
    names = record.with_name(f"{stem}.names.md")
    firsts = first_appearances(names)
    weight = {n: len(s["text"]) + NEW_CLASS_WEIGHT * firsts.get(n, (0, 0))[0] + NEW_TERM_WEIGHT * firsts.get(n, (0, 0))[1]
              for n, s in sentences.items()}
    try:
        batches = [parse_range(b) for b in args.batch] if args.batch else plan_batches(sentences, blocks, weight)
    except ValueError as e:
        print(f"錯誤：--batch {e}", file=sys.stderr)
        return 1
    seen: dict[int, int] = {}
    for k, numbers in enumerate(batches, start=1):
        for n in numbers:
            if n not in sentences:
                problems.append(f"第 {k} 批的 S{n} 不在句子清單（{report['sentences']}）中；改正 --batch 的範圍。")
            elif n in seen:
                problems.append(f"S{n} 同時在第 {seen[n]} 批與第 {k} 批；各批的範圍不能重疊。")
            else:
                seen[n] = k
        flags = {sentences[n]["design"] for n in numbers if n in sentences}
        if len(flags) > 1:
            problems.append(f"第 {k} 批混了設計需求句與一般句子；設計需求句（前處理判準 Rule 5 以 --design 標出）另成一批。")
    for block in blocks:
        owners = {seen.get(n) for n in block["numbers"]}
        if len(owners) > 1:
            problems.append(f"合併記錄的 {block['lines'][0][4:]} 被拆到不同批；合併記錄的句子放在同一批（委派判準 Rule 2）。")
    missing = [n for n in sorted(sentences) if n not in seen]
    refs: dict[int, list[int]] = {}
    ignored = []
    for text in args.ref:
        rm = REF_RE.match(text.strip())
        if not rm:
            problems.append(f"--ref 收到「{text}」；寫成「<引用句>:<被引用句>」，例如 --ref \"S20:S9\" 或 --ref \"S20:S9,S12\"。")
            continue
        citing = int(rm.group(1))
        if citing not in seen:
            problems.append(f"--ref {text} 的引用句 S{citing} 不在任何一批；改成本次要萃取的句子。")
            continue
        k = seen[citing]
        for n in parse_range(rm.group(2)):
            if n not in sentences:
                problems.append(f"--ref {text} 的 S{n} 不在句子清單中。")
            elif n >= citing:
                ignored.append(f"S{citing}:S{n}（被引用句不在引用句之前，由 S{n} 自己處理，不附原文）")
            elif n not in batches[k - 1]:
                refs.setdefault(k, []).append(n)
    if problems:
        print(json.dumps({"ok": False, "problems": problems}, ensure_ascii=False, indent=2))
        return 1
    out = []
    for k, numbers in enumerate(batches, start=1):
        brief = record.with_name(f"{stem}.brief-{k}.md")
        if brief.exists() and not args.overwrite:
            print(f"錯誤：{brief} 已存在。沿用它，或要依新的分批重寫時加 --overwrite。", file=sys.stderr)
            return 1
        paths = {"requirement": report["requirement"], "record": record.as_posix(), "names": names.as_posix(),
                 "part": record.with_name(f"{stem}.part-{k}.md").as_posix(), "sentences": sentences_path.as_posix()}
        design = all(sentences[n]["design"] for n in numbers)
        brief.write_text(render_brief(k, numbers, design, paths, sentences, blocks, pending, sorted(set(refs.get(k, [])))),
                         encoding="utf-8")
        out.append({"batch": k, "range": range_label(numbers), "design": design, "weight": sum(weight[n] for n in numbers),
                    "brief": brief.as_posix(), "prompt": f"依 ooa-sentence 執行 {brief.as_posix()} 的交代。"})
    loads = [b["weight"] for b in out if not b["design"]]
    result = {"ok": True, "planned": not args.batch, "briefs": out,
              "max_over_average": round(max(loads) / (sum(loads) / len(loads)), 2) if loads else 0,
              "names_exists": names.exists(), "refs_ignored": ignored,
              "sentences_not_in_any_batch": [f"S{n}" for n in missing]}
    if not names.exists():
        result["hint_names"] = "命名對照不存在，權重只算字數；先依委派判準 Rule 1 補完 ooa-<主題>.names.md 再分批"
    if missing:
        result["hint"] = "sentences_not_in_any_batch 的句子沒有分到任何一批；確定要萃取時加進某一批的 --batch 再執行一次並加 --overwrite"
    result["next_command"] = (f'uv run "{(SCRIPT_DIR / "merge_ooa.py").as_posix()}" "{Path(args.record).as_posix()}"'
                              "（各批都寫完片段檔之後）")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
