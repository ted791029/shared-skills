# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""產生 feature 的核對副本：ignore 確認專案的 .gitignore 排除各 plan 的 feature-diff/，沒有時加入；generate 把進行中的 plan 從上一版以來（沒有上一版時從 plan 基準以來）<specs>/truth/features/ 的 .feature 異動，以 feature 原文寫成 plan 資料夾 feature-diff/<YYYYMMDD-HHMMSS>/ 的一版（新增的檔整份照搬，修改的檔只列有異動的 Rule 與 Example 並以「# 原為：」標出改前，刪除的內容寫成「# 已刪除：」註解區塊，只改「# 預設值：」註解的收進 _只改預設值註解.feature）。先前的版不覆蓋，沒有新異動時不開新的一版；沒通過 verify_feature_diff.py 的版不算數，產生時移除並從最後一個通過的版比起；沒有版次的舊副本也在產生時移除。兩版之間併入的 main 不算 plan 的異動；status 列出使用者最後確認的版次之後還沒確認的版次；confirm 把使用者的確認記進最新一版的紀錄檔，確認之後 feature 又改過時拒絕。已結案的 plan 拒絕執行。結果以 JSON 印到 stdout。"""

import argparse
import datetime
import json
import re
import shutil
import sys
import time
from pathlib import Path

import diff_format as F
from diff_format import Abort

RULE_LINE = re.compile(r"^\s*(?:Rule|規則)\s*:")
BACKGROUND_LINE = re.compile(r"^\s*(?:Background|背景)\s*:")
EXAMPLE_LINE = re.compile(r"^\s*(?:Example|Scenario Outline|Scenario Template|Scenario|場景大綱|劇本大綱|場景|劇本)\s*:")


# ---------- 共用小工具 ----------

def indent(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def non_blank(lines: list[str]) -> list[str]:
    return [line for line in lines if line.strip()]


def same_lines(a: list[str], b: list[str]) -> bool:
    return len(a) == len(b) and all(x.strip() == y.strip() for x, y in zip(a, b))


def strip_defaults(lines: list[str]) -> list[str]:
    return [line for line in lines if not F.DEFAULTS_LINE.match(line)]


def defaults_only(a: list[str], b: list[str]) -> bool:
    return not same_lines(a, b) and same_lines(strip_defaults(a), strip_defaults(b))


def title_of(line: str) -> str:
    return line[line.index(":") + 1:].strip()


def item_key(rel: str, rule: str | None, example: str | None) -> str:
    if example is None:
        return f"{rel}{F.SEP}Background"
    parts = [rel] + ([f"Rule「{rule}」"] if rule is not None else []) + [f"Example「{example}」"]
    return F.SEP.join(parts)


# ---------- 切塊 ----------

def parse(text: str) -> dict:
    """依行首關鍵字切成 header、Background、Rule 與 Example；緊貼在關鍵字上方的 tag 屬於下一塊。"""
    doc = {"header": [], "background": None, "rules": []}
    current, rule, fence = doc["header"], None, None

    def take_tags() -> list[str]:
        tags = []
        while current and current[-1].strip().startswith("@"):
            tags.insert(0, current.pop())
        return tags

    for line in text.split("\n"):
        body = line.strip()
        if fence:
            fence = None if body.startswith(fence) else fence
            current.append(line)
            continue
        if body.startswith(('"""', "```")):
            fence = body[:3]
            current.append(line)
            continue
        if BACKGROUND_LINE.match(line) and rule is None:
            doc["background"] = take_tags() + [line]
            current = doc["background"]
        elif RULE_LINE.match(line):
            rule = {"title": title_of(line), "head": take_tags() + [line], "examples": []}
            doc["rules"].append(rule)
            current = rule["head"]
        elif EXAMPLE_LINE.match(line):
            tags = take_tags()
            if rule is None:
                rule = {"title": None, "head": [], "examples": []}
                doc["rules"].append(rule)
            example = {"title": title_of(line), "lines": tags + [line]}
            rule["examples"].append(example)
            current = example["lines"]
        else:
            current.append(line)
    doc["header"] = non_blank(doc["header"])
    if doc["background"] is not None:
        doc["background"] = non_blank(doc["background"])
    for item in doc["rules"]:
        item["head"] = non_blank(item["head"])
        for example in item["examples"]:
            example["lines"] = non_blank(example["lines"])
    return doc


# ---------- 比對 ----------

def diff_ops(a: list[str], b: list[str]) -> list[dict]:
    """最長共同子序列：相同的行各一組 eq，其餘連續的刪除與新增併成一組 hunk。"""
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = dp[i + 1][j + 1] + 1 if a[i] == b[j] else max(dp[i + 1][j], dp[i][j + 1])
    groups, hunk, i, j = [], None, 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            if hunk:
                groups.append(hunk)
                hunk = None
            groups.append({"t": "eq", "i": i, "j": j})
            i, j = i + 1, j + 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            hunk = hunk or {"t": "hunk", "dels": [], "ins": []}
            hunk["dels"].append(i)
            i += 1
        else:
            hunk = hunk or {"t": "hunk", "dels": [], "ins": []}
            hunk["ins"].append(j)
            j += 1
    if i < n or j < m:
        hunk = hunk or {"t": "hunk", "dels": [], "ins": []}
        hunk["dels"].extend(range(i, n))
        hunk["ins"].extend(range(j, m))
    if hunk:
        groups.append(hunk)
    return groups


def multiset_diff(a: list[str], b: list[str]) -> tuple[list[str], list[str]]:
    rest, removed = list(b), []
    for item in a:
        if item in rest:
            rest.remove(item)
        else:
            removed.append(item)
    return removed, rest


def dice(a: str, b: str) -> float:
    grams = lambda text: [text[k:k + 2] for k in range(len(text) - 1)]  # noqa: E731
    x, y = grams(a), grams(b)
    if not x or not y:
        return 1.0 if a == b else 0.0
    removed, _ = multiset_diff(x, y)
    return 2 * (len(x) - len(removed)) / (len(x) + len(y))


def rule_similarity(a: dict, b: dict) -> float:
    old_titles = {example["title"] for example in a["examples"]}
    new_titles = [example["title"] for example in b["examples"]]
    common = sum(1 for title in new_titles if title in old_titles)
    return max(dice(a["title"] or "", b["title"] or ""), common / max(len(old_titles), len(new_titles), 1))


def example_similarity(a: dict, b: dict) -> float:
    x, y = [line.strip() for line in a["lines"]], [line.strip() for line in b["lines"]]
    equal = sum(1 for group in diff_ops(x, y) if group["t"] == "eq")
    return max(dice(a["title"], b["title"]), 2 * equal / (len(x) + len(y)))


def align(olds: list[dict], news: list[dict], similarity) -> list[tuple]:
    """依標題對齊；標題不同但夠像的配成一對（改名），其餘為新增或刪除。"""
    pairs = []
    for group in diff_ops([item["title"] for item in olds], [item["title"] for item in news]):
        if group["t"] == "eq":
            pairs.append((olds[group["i"]], news[group["j"]]))
            continue
        gone = [olds[k] for k in group["dels"]]
        used, matched = set(), []
        for k in group["ins"]:
            best, best_score = -1, 0.5
            for d, old in enumerate(gone):
                if d in used:
                    continue
                score = similarity(old, news[k])
                if score >= best_score:
                    best, best_score = d, score
            if best >= 0:
                used.add(best)
            matched.append(gone[best] if best >= 0 else None)
        pairs.extend((old, None) for d, old in enumerate(gone) if d not in used)
        pairs.extend((matched[index], news[k]) for index, k in enumerate(group["ins"]))
    return pairs


# ---------- 輸出 ----------

def mark_lines(old: list[str], new: list[str]) -> list[str]:
    """改後的內容；改過的行上方加「# 原為：」，刪掉的行寫成「# 已刪除：」，多出來的行上方加「# 新增：」。"""
    out = []
    for group in diff_ops([line.strip() for line in old], [line.strip() for line in new]):
        if group["t"] == "eq":
            out.append(new[group["j"]])
            continue
        dels, ins = group["dels"], group["ins"]
        paired = min(len(dels), len(ins))
        for k in range(paired):
            out += [indent(new[ins[k]]) + F.WAS + old[dels[k]].strip(), new[ins[k]]]
        out += [indent(old[d]) + F.DELETED_LINE + old[d].strip() for d in dels[paired:]]
        for k in ins[paired:]:
            out += [indent(new[k]) + F.ADDED_LINE, new[k]]
    return out


def deleted_block(lines: list[str], lead: str) -> list[str]:
    least = min(len(indent(line)) for line in lines)
    return [lead + F.DELETED_BLOCK] + [lead + "# " + line[least:] for line in lines]


def with_map(head: list[str], refs: str | None) -> list[str]:
    if not refs:
        return head
    at = next(index for index, line in enumerate(head) if RULE_LINE.match(line))
    return head[: at + 1] + [indent(head[at]) + "  " + F.MAP + refs] + head[at + 1:]


def header(source: str, kind: str, label: str, refs: str | None) -> list[str]:
    return [F.H_SOURCE + source, kind, F.H_BASE + label] + ([F.MAP + refs] if refs else []) + [F.H_READONLY]


def modified_lines(rel: str, old: dict, new: dict, rule_refs: dict) -> tuple[list[str], list[dict], bool]:
    """修改的檔只列有異動的部分；回傳（摘錄的行、只改預設值註解的項目、有沒有要列出的異動）。"""
    out, items, shown = [], [], False
    if same_lines(old["header"], new["header"]):
        out += new["header"]
    else:
        out += mark_lines(old["header"], new["header"])
        shown = True
    out.append("")
    ob, nb = old["background"], new["background"]
    if ob and nb:
        if same_lines(ob, nb):
            out += [indent(nb[0]) + F.BG_SAME, *nb, ""]
        elif defaults_only(ob, nb):
            out += [indent(nb[0]) + F.BG_DEFAULTS, *nb, ""]
            items.append({"key": item_key(rel, None, None), "old": ob, "new": nb})
        else:
            out += [indent(nb[0]) + F.BG_MOD, *mark_lines(ob, nb), ""]
            shown = True
    elif nb:
        out += [indent(nb[0]) + F.BG_ADD, *nb, ""]
        shown = True
    elif ob:
        out += [indent(ob[0]) + F.BG_DEL, *deleted_block(ob, indent(ob[0])), ""]
        shown = True

    for o, n in align(old["rules"], new["rules"], rule_similarity):
        loose = (n or o)["title"] is None  # 第一條 Rule 之前的 Example，沒有 Rule 開頭
        if o is None:
            if not loose:
                out += [indent(n["head"][0]) + F.RULE_ADD, *with_map(n["head"], rule_refs.get(n["title"])), ""]
            for example in n["examples"]:
                out += ([indent(example["lines"][0]) + F.EX_ADD] if loose else []) + example["lines"] + [""]
            shown = True
            continue
        if n is None:
            if loose:
                for example in o["examples"]:
                    lead = indent(example["lines"][0])
                    out += [lead + F.EX_DEL, *deleted_block(example["lines"], lead), ""]
            else:
                lead, refs = indent(o["head"][0]), rule_refs.get(o["title"])
                body = o["head"] + [line for example in o["examples"] for line in example["lines"]]
                out += [lead + F.RULE_DEL, *([lead + F.MAP + refs] if refs else []), *deleted_block(body, lead), ""]
            shown = True
            continue
        renamed = o["title"] != n["title"]
        parts = []
        for oe, ne in align(o["examples"], n["examples"], example_similarity):
            if oe is None:
                parts += [indent(ne["lines"][0]) + F.EX_ADD, *ne["lines"], ""]
            elif ne is None:
                lead = indent(oe["lines"][0])
                parts += [lead + F.EX_DEL, *deleted_block(oe["lines"], lead), ""]
            elif same_lines(oe["lines"], ne["lines"]):
                if renamed:
                    parts += [indent(ne["lines"][0]) + F.EX_SAME, *ne["lines"], ""]
            elif not renamed and defaults_only(oe["lines"], ne["lines"]):
                items.append({"key": item_key(rel, n["title"], ne["title"]), "old": oe["lines"], "new": ne["lines"]})
            else:
                parts += [indent(ne["lines"][0]) + F.EX_MOD, *mark_lines(oe["lines"], ne["lines"]), ""]
        head_changed = not same_lines(o["head"], n["head"])
        if not renamed and not head_changed and not parts:
            continue
        if loose:
            out += parts
        else:
            head = mark_lines(o["head"], n["head"]) if head_changed else n["head"]
            out += [indent(n["head"][0]) + (F.RULE_RENAME if renamed else F.RULE_MOD), *with_map(head, rule_refs.get(n["title"])), "", *parts]
        shown = True
    while out and out[-1] == "":
        out.pop()
    return out, items, shown


def defaults_file(items: list[dict], label: str) -> str:
    groups: dict[tuple, dict] = {}
    for item in items:
        pick = lambda lines: [line.strip() for line in lines if F.DEFAULTS_LINE.match(line)]  # noqa: E731
        removed, added = multiset_diff(pick(item["old"]), pick(item["new"]))
        group = groups.setdefault((tuple(removed), tuple(added)), {"removed": removed, "added": added, "count": 0})
        group["count"] += 1
    out = [F.H_KIND_DEFAULTS, F.H_BASE + label, F.H_READONLY, "Feature: 只改預設值註解", ""]
    for number, group in enumerate(groups.values(), 1):
        out.append(f"  # 改法 {number}（共 {group['count']} 處）：")
        removed, added = group["removed"], group["added"]
        for k in range(max(len(removed), len(added))):
            if k < len(removed) and k < len(added):
                out += ["  " + F.D_WAS + removed[k], "  " + F.D_NOW + added[k]]
            elif k < len(removed):
                out.append("  " + F.D_GONE + removed[k])
            else:
                out.append("  " + F.D_NEW + added[k])
        out.append("")
    out.append("  " + F.D_LIST)
    out += [f"  # {item['key']}" for item in items]
    return "\n".join(out) + "\n"


def record_maps(plan_dir: Path) -> tuple[dict, dict]:
    """truth-changes.md 的需求編號：整份檔的 {rel: 編號}，與 Rule 的 {(rel, Rule 標題): 編號}。"""
    files, rules = {}, {}
    for row in F.read_records(plan_dir):
        if not row["refs"]:
            continue
        match = F.RECORD_RULE.match(row["target"])
        if not row["target"]:
            key, table = row["rel"], files
        elif match:
            key, table = (row["rel"], match.group(1)), rules
        else:
            continue
        table[key] = f"{table[key]}；{row['refs']}" if key in table and row["refs"] not in table[key] else row["refs"]
    return files, rules


def is_copy(path: Path) -> bool:
    """feature-diff 產生的副本，以第一行的標記辨識。"""
    if path.suffix != ".feature":
        return False
    return path.read_text(encoding="utf-8", errors="replace").startswith((F.H_SOURCE, F.MARK))


def check_removable(versions: list[dict]) -> None:
    for version in versions:
        for path in version["dir"].rglob("*"):
            if path.is_file() and path.name != F.VERSION_FILE and not is_copy(path):
                raise Abort(f"{path} 不是 feature-diff 產生的檔，停止移除沒通過檢查的 {version['name']}。請把這個檔移出 {version['dir'].name}/ 後重跑。")


def remove_legacy(out_dir: Path) -> int:
    """移除沒有版次時留下、直接放在 feature-diff/ 底下的副本；不是 feature-diff 產生的檔不動。回傳移除的檔數。"""
    count = 0
    for entry in sorted(out_dir.iterdir()) if out_dir.is_dir() else []:
        if entry.is_dir() and F.VERSION_NAME.match(entry.name):
            continue
        inside = sorted(entry.rglob("*"), reverse=True) if entry.is_dir() else []
        for path in [*inside, entry]:
            if path.is_file() and is_copy(path):
                path.unlink()
                count += 1
            elif path.is_dir() and count and not any(path.iterdir()):
                path.rmdir()
    return count


def new_version_dir(out_dir: Path, versions: list[dict]) -> Path:
    while True:
        name = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        if versions and name < versions[-1]["name"]:
            raise Abort(f"現在的時間 {name} 比最新一版 {versions[-1]['name']} 早，新的一版會排在它前面。請校正系統時間後重跑。")
        if not (out_dir / name).exists():
            (out_dir / name).mkdir(parents=True)
            return out_dir / name
        time.sleep(0.2)


# ---------- 子命令 ----------

def run_ignore(target: Path) -> dict:
    plan_dir = F.resolve_plan(target)
    try:
        root, plans_rel = F.plan_git.locate(plan_dir.parent)
    except F.plan_git.GitError as error:
        raise Abort(str(error))
    probe = f"{plans_rel}/{plan_dir.name}/{F.OUT_DIR_NAME}/probe.feature"
    pattern = f"/{plans_rel}/*/{F.OUT_DIR_NAME}/"
    gitignore = root / ".gitignore"
    ignored = lambda: F.plan_git.run_git(root, "check-ignore", "-q", "--no-index", probe)[0] == 0  # noqa: E731
    if ignored():
        return {"gitignore": str(gitignore), "pattern": pattern, "added": False}
    text = gitignore.read_text(encoding="utf-8") if gitignore.is_file() else ""
    lead = "" if not text else ("\n" if text.endswith("\n") else "\n\n")
    with gitignore.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{lead}# feature-diff 產生的核對副本，每次產生各留一版，只留在本機\n{pattern}\n")
    if not ignored():
        raise Abort(f"已在 {gitignore} 加入 {pattern}，但 git 仍沒有排除 {probe}，可能有其他規則以 ! 取消排除。請檢查 .gitignore。")
    return {"gitignore": str(gitignore), "pattern": pattern, "added": True}


def compare(plan: dict, old_files: dict[str, str], new_files: dict[str, str], label: str) -> tuple[dict[str, str], list[dict], list[dict]]:
    """old_files 到 new_files 的異動；回傳（每個副本檔的內容、只改預設值註解的項目、有異動的檔案清單）。"""
    file_refs, rule_refs = record_maps(plan["plan_dir"])
    outputs, items, summary = {}, [], []
    for rel in sorted(set(old_files) | set(new_files)):
        source = f"{plan['features_rel']}/{rel}"
        if rel not in old_files:
            outputs[rel] = "\n".join(header(source, F.H_KIND_ADD, label, file_refs.get(rel))) + "\n" + new_files[rel]
            summary.append({"file": rel, "kind": "新增"})
        elif rel not in new_files:
            lines = non_blank(old_files[rel].split("\n"))
            outputs[rel] = "\n".join(header(source, F.H_KIND_DEL, label, file_refs.get(rel)) + ["", *deleted_block(lines, "")]) + "\n"
            summary.append({"file": rel, "kind": "刪除"})
        elif old_files[rel] != new_files[rel]:
            refs = {title: value for (name, title), value in rule_refs.items() if name == rel}
            lines, found, shown = modified_lines(rel, parse(old_files[rel]), parse(new_files[rel]), refs)
            items += found
            if shown:
                outputs[rel] = "\n".join(header(source, F.H_KIND_MOD, label, file_refs.get(rel)) + lines) + "\n"
                summary.append({"file": rel, "kind": "修改"})
    return outputs, items, summary


def run_generate(target: Path) -> dict:
    plan = F.load_plan(target)
    versions = F.read_versions(plan["out_dir"])
    checked = [version for version in versions if version["data"]["checked"]]
    unchecked = [version for version in versions if not version["data"]["checked"]]
    check_removable(unchecked)
    last = checked[-1] if checked else None
    base_files, new_files = F.base_features(plan), F.current_features(plan)
    old_files = F.start_state(base_files, last)
    label = plan["base_label"]
    if last:
        label = f"上一版 {last['name']}" + ("，加上之後併入 main 的內容" if last["data"]["base"] != plan["base"] else "")
    outputs, items, summary = compare(plan, old_files, new_files, label)
    if items:
        outputs[F.DEFAULTS_FILE] = defaults_file(items, label)
    target_dir = new_version_dir(plan["out_dir"], versions) if outputs else None
    if target_dir:
        # 先寫紀錄檔並標為未檢查，中途中斷時下次會移除這一版
        texts = {rel: {"base": base_files.get(rel), "old": old_files.get(rel), "now": new_files.get(rel)}
                 for rel in sorted({*base_files, *old_files, *new_files})}
        F.write_version(target_dir, {"previous": last["name"] if last else None, "base": plan["base"], "compared_with": label, "checked": False,
                                     "features": {rel: item for rel, item in texts.items() if len(set(item.values())) > 1}})
    endings = F.line_endings(plan)
    common = max(set(endings.values()), key=list(endings.values()).count) if endings else "\n"
    for rel, content in outputs.items():
        path = target_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline=endings.get(rel, common)) as handle:
            handle.write(content)
    for version in unchecked:
        shutil.rmtree(version["dir"])
    legacy = remove_legacy(plan["out_dir"])
    if plan["out_dir"].is_dir() and not any(plan["out_dir"].iterdir()):
        plan["out_dir"].rmdir()
    shown = target_dir or (last["dir"] if last else None)
    return {"plan": plan["plan_dir"].name, "base": plan["base"], "changed": bool(outputs), "version": shown.name if shown else None,
            "version_count": len(checked) + bool(outputs), "compared_with": label,
            "out_dir": shown.relative_to(plan["root"]).as_posix() if shown else None, "files": summary, "defaults_only": len(items),
            "removed_unchecked": [version["name"] for version in unchecked], "removed_legacy_files": legacy}


def confirm_state(target: Path) -> dict:
    """使用者最後確認的版次之後，還有沒有要確認的異動；只改預設值註解不用確認。"""
    plan = F.load_plan(target)
    checked = [version for version in F.read_versions(plan["out_dir"]) if version["data"]["checked"]]
    at = max((index for index, version in enumerate(checked) if version["data"].get("confirmed")), default=-1)
    confirmed, waiting = checked[at] if at >= 0 else None, checked[at + 1:]
    base_files, new_files = F.base_features(plan), F.current_features(plan)

    def changes_since(version: dict | None) -> list[dict]:
        return compare(plan, F.start_state(base_files, version), new_files, "")[2]

    files = changes_since(confirmed)
    if not files:
        step, waiting = "不用確認", []
    elif not waiting or changes_since(waiting[-1]):
        step = "先產生"
    else:
        step = "請使用者確認"
    return {"plan": plan["plan_dir"].name, "next": step, "files": files,
            "confirmed": {"version": confirmed["name"], **confirmed["data"]["confirmed"]} if confirmed else None,
            "unconfirmed": [{"version": version["name"], "out_dir": version["dir"].relative_to(plan["root"]).as_posix()} for version in waiting], "waiting": waiting}


def run_status(target: Path) -> dict:
    state = confirm_state(target)
    return {key: value for key, value in state.items() if key != "waiting"}


def run_confirm(target: Path, reply: str, skipped: bool) -> dict:
    if not reply.strip():
        raise Abort("--reply 是空的。請帶入使用者確認或略過時的原話。")
    state = confirm_state(target)
    if state["next"] == "先產生":
        raise Abort("feature 在最新一版副本之後又改過，使用者還沒看過這些異動。請先執行 generate 與 verify_feature_diff.py，把新的一版列給使用者後再記錄。")
    if state["next"] == "不用確認":
        return {"plan": state["plan"], "recorded": False, "note": "沒有還沒確認的異動"}
    latest = state["waiting"][-1]
    record = {"how": "略過" if skipped else "看過", "reply": reply.strip(), "at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")}
    F.write_version(latest["dir"], latest["data"] | {"confirmed": record})
    return {"plan": state["plan"], "recorded": True, "version": latest["name"], "covers": [item["version"] for item in state["unconfirmed"]], **record}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="產生 feature 的核對副本：ignore 確認 .gitignore 排除 plan 的 feature-diff/；generate 把進行中的 plan 從上一版以來的 feature 異動寫成 feature-diff/ 底下新的一版唯讀副本；status 與 confirm 查詢與記錄使用者的確認。")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("ignore", "確認專案的 .gitignore 排除各 plan 的 feature-diff/，沒有時加入"),
                       ("generate", "把上一版以來（沒有上一版時為 plan 基準以來）的 feature 異動寫成 plan 資料夾 feature-diff/ 底下新的一版，沒有新異動時不開新的一版"),
                       ("status", "列出使用者還沒確認的版次；next 是「不用確認」「先產生」（feature 在最新一版之後又改過）或「請使用者確認」"),
                       ("confirm", "把使用者的確認記進最新一版，之前還沒確認的版次一併算確認過；feature 在最新一版之後又改過時拒絕")):
        command = sub.add_parser(name, help=text)
        command.add_argument("target", help="plan 資料夾（例如 specs/plans/20261212-093000-ranking），或 specs 資料夾（取其中進行中的 plan）")
        if name == "confirm":
            command.add_argument("--reply", required=True, help="使用者確認或略過時的原話")
            command.add_argument("--skip", action="store_true", help="使用者說不用看、直接做時加上，記成略過而不是看過")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    try:
        if args.command == "confirm":
            result = run_confirm(Path(args.target), args.reply, args.skip)
        else:
            result = {"ignore": run_ignore, "generate": run_generate, "status": run_status}[args.command](Path(args.target))
    except Abort as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
