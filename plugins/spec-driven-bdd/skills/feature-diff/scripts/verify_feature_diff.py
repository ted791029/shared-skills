# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "gherkin-official>=43.1,<44",
# ]
# ///
"""檢查 feature_diff.py 產生的最新一版核對副本，與產生腳本不共用比對邏輯：truth 檔以官方 Gherkin parser 切塊，副本由標記反推改前與改後，再自行計算這一版的實際異動逐項比對。檢查這一版接續上一版而且等於 truth 現況、副本都能解析、新增的檔與 truth 逐字相同、刪除與修改的內容改前與上一版（第一版為 plan 基準）一致且改後與 truth 一致、沒有漏列或多列、只改預設值註解的清單與改法正確。
truth-changes.md 記的是整個 plan 的異動，因此另以 plan 基準比到現在核對，對不上的紀錄列為警告；這裡用產生腳本判斷 Rule 是改名還是刪除。通過時在這一版的 .version.json 記下已檢查，沒通過的版下次產生時會被換掉。結果以 JSON 印到 stdout，有失敗時以 exit code 1 結束。"""

import argparse
import json
import re
import sys
from pathlib import Path

from gherkin.parser import Parser
from gherkin.token_scanner import TokenScanner

import diff_format as F
import feature_diff
from diff_format import Abort


def gherkin(text: str) -> dict:
    return Parser().parse(TokenScanner(text))


def nb(lines: list[str]) -> list[str]:
    return [line for line in lines if line.strip()]


def same(a: list[str], b: list[str]) -> bool:
    return len(a) == len(b) and all(x.strip() == y.strip() for x, y in zip(a, b))


def strip_defaults(lines: list[str]) -> list[str]:
    return [line for line in lines if not F.DEFAULTS_LINE.match(line)]


def is_header_note(line: str) -> bool:
    return line.startswith((*F.HEADER_NOTES, F.MAP, F.MARK))


def ex_key(rule: str | None, lines: list[str]) -> tuple:
    return (rule, tuple(line.strip() for line in lines))


def pretty(key: tuple) -> str:
    rule, lines = key
    return (f"Rule「{rule}」＞ " if rule is not None else "") + lines[0]


def defaults_key(rel: str, rule: str | None, example: str | None) -> str:
    if example is None:
        return f"{rel}{F.SEP}Background"
    return F.SEP.join([rel, *([f"Rule「{rule}」"] if rule is not None else []), f"Example「{example}」"])


def slice_doc(text: str) -> dict:
    """以 Gherkin parser 的行號切塊：header、Background、每條 Rule 的開頭與每個 Example；tag 屬於它標記的那一塊。"""
    lines = text.split("\n")
    feature = gherkin(text).get("feature")
    doc = {"header": [], "background": None, "rules": []}
    if not feature:
        doc["header"] = nb(lines)
        return doc

    def first(node: dict) -> int:
        return min([node["location"]["line"], *(tag["location"]["line"] for tag in node.get("tags", []))])

    starts = []
    for child in feature["children"]:
        if "background" in child:
            starts.append(("bg", first(child["background"]), None))
        elif "scenario" in child:
            starts.append(("ex", first(child["scenario"]), child["scenario"]["name"]))
        elif "rule" in child:
            starts.append(("rule", first(child["rule"]), child["rule"]["name"]))
            starts += [("ex", first(item["scenario"]), item["scenario"]["name"]) for item in child["rule"]["children"] if "scenario" in item]
    starts.sort(key=lambda item: item[1])
    doc["header"] = nb(lines[: (starts[0][1] if starts else len(lines) + 1) - 1])
    rule = None
    for index, (kind, line, title) in enumerate(starts):
        end = starts[index + 1][1] if index + 1 < len(starts) else len(lines) + 1
        body = nb(lines[line - 1: end - 1])
        if kind == "bg":
            doc["background"] = body
        elif kind == "rule":
            rule = {"title": title, "head": body, "examples": []}
            doc["rules"].append(rule)
        else:
            if rule is None:
                rule = {"title": None, "head": [], "examples": []}
                doc["rules"].append(rule)
            rule["examples"].append({"title": title, "lines": body})
    return doc


def defaults_change(old: list[str], new: list[str]) -> tuple[list[str], list[str]]:
    pick = lambda lines: [line.strip() for line in lines if F.DEFAULTS_LINE.match(line)]  # noqa: E731
    rest, removed = pick(new), []
    for line in pick(old):
        if line in rest:
            rest.remove(line)
        else:
            removed.append(line)
    return removed, rest


def real_changes(rel: str, base: dict, cur: dict) -> dict:
    """自行計算 base 到 cur 的實際異動：要列出的改後與改前 Example、開頭改過的 Rule、只改預設值註解的項目。"""
    result = {"defaults": [], "need_new": [], "need_old": [], "rule_heads": [],
              "header_changed": not same(base["header"], cur["header"]), "bg_changed": False}
    if not same(base["background"] or [], cur["background"] or []):
        if base["background"] and cur["background"] and same(strip_defaults(base["background"]), strip_defaults(cur["background"])):
            removed, added = defaults_change(base["background"], cur["background"])
            result["defaults"].append({"key": defaults_key(rel, None, None), "removed": removed, "added": added})
        else:
            result["bg_changed"] = True
    base_rules = {rule["title"]: rule for rule in base["rules"]}
    cur_rules = {rule["title"]: rule for rule in cur["rules"]}
    result["rule_heads"] = [title for title, rule in cur_rules.items() if title in base_rules and not same(base_rules[title]["head"], rule["head"])]
    for title in dict.fromkeys([*base_rules, *cur_rules]):
        old_examples = base_rules[title]["examples"] if title in base_rules else []
        new_examples = cur_rules[title]["examples"] if title in cur_rules else []
        for name in dict.fromkeys(example["title"] for example in [*old_examples, *new_examples]):
            olds = [example["lines"] for example in old_examples if example["title"] == name]
            news = [example["lines"] for example in new_examples if example["title"] == name]
            for compare in (same, lambda a, b: same(strip_defaults(a), strip_defaults(b))):
                left = []
                for old in olds:
                    match = next((k for k, new in enumerate(news) if compare(old, new)), None)
                    if match is None:
                        left.append(old)
                        continue
                    if compare is not same:
                        removed, added = defaults_change(old, news[match])
                        result["defaults"].append({"key": defaults_key(rel, title, name), "removed": removed, "added": added})
                    news.pop(match)
                olds = left
            result["need_new"] += [ex_key(title, new) for new in news]
            result["need_old"] += [ex_key(title, old) for old in olds]
    return result


def reconstruct(text: str) -> tuple[list[str], list[str]]:
    """由標記反推副本的改前與改後內容。"""
    old_lines, new_lines = [], []
    scope, in_deleted, new_only_next = None, False, False
    for line in text.split("\n"):
        body = line.strip()
        lead = len(line) - len(line.lstrip())
        if not body:
            in_deleted = False
            continue
        if in_deleted:
            old_lines.append(body[1:].lstrip(" ") if body.startswith("#") else body)
            continue
        if lead == 0 and is_header_note(line):
            continue
        if body == F.DELETED_BLOCK:
            in_deleted = True
            continue
        if body.startswith(F.MARK):
            if scope is not None and lead <= scope:
                scope = None
            if body in F.NEW_ONLY_MARKS:
                scope = lead
            continue
        if body.startswith(F.MAP):
            continue
        if body.startswith(F.WAS):
            old_lines.append(body[len(F.WAS):])
            new_only_next = True
            continue
        if body.startswith(F.DELETED_LINE):
            old_lines.append(body[len(F.DELETED_LINE):])
            continue
        if body == F.ADDED_LINE:
            new_only_next = True
            continue
        new_lines.append(line)
        if scope is None and not new_only_next:
            old_lines.append(line)
        new_only_next = False
    return old_lines, new_lines


def deleted_lines(text: str) -> list[str]:
    """整份刪除的檔：「# 已刪除：」區塊中的原文。"""
    old, _ = reconstruct(text)
    return old


def parse_defaults_file(text: str) -> tuple[list[str], list[dict]]:
    listed, patterns, in_list, current = [], [], False, None
    for raw in text.split("\n"):
        body, lead = raw.strip(), raw.lstrip()
        match = F.D_PATTERN.match(body)
        if match:
            current = {"no": int(match.group(1)), "count": int(match.group(2)), "removed": [], "added": [], "seen": 0, "order_ok": True, "last": None}
            patterns.append(current)
        elif body == F.D_LIST:
            in_list, current = True, None
        elif in_list and body.startswith("# "):
            listed.append(body[2:])
        elif current is not None:
            for prefix, side in ((F.D_WAS, "removed"), (F.D_GONE, "removed"), (F.D_NOW, "added"), (F.D_NEW, "added")):
                if lead.startswith(prefix):
                    current[side].append(lead[len(prefix):])
                    # 原為之後必須緊接改為
                    if prefix == F.D_NOW and current["last"] != F.D_WAS:
                        current["order_ok"] = False
                    if current["last"] == F.D_WAS and prefix != F.D_NOW:
                        current["order_ok"] = False
                    current["last"] = prefix
                    break
    return listed, patterns


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []

    def fail(self, where: str, message: str) -> None:
        self.failures.append(f"{where}：{message}")

    def failed_in(self, prefix: str) -> bool:
        return any(item.startswith(prefix) for item in self.failures)


def match_blocks(report: Report, rel: str, excerpt: dict, truth: dict, label: str, truth_label: str) -> list[tuple]:
    seen = []
    for rule in excerpt["rules"]:
        found = next((item for item in truth["rules"] if item["title"] == rule["title"]), None)
        if found is None:
            report.fail(rel, f"{label}的 Rule「{rule['title']}」在{truth_label}找不到")
            continue
        if not same(rule["head"], found["head"]):
            report.fail(rel, f"{label}的 Rule「{rule['title']}」開頭與{truth_label}不一致")
        pool = list(found["examples"])
        for example in rule["examples"]:
            match = next((k for k, item in enumerate(pool) if item["title"] == example["title"] and same(item["lines"], example["lines"])), None)
            if match is None:
                report.fail(rel, f"{label}的 {pretty(ex_key(rule['title'], example['lines']))} 與{truth_label}不一致")
            else:
                pool.pop(match)
            seen.append(ex_key(rule["title"], example["lines"]))
    return seen


def need(report: Report, rel: str, wanted: list[tuple], seen: list[tuple], label: str) -> None:
    pool = list(seen)
    for key in wanted:
        if key in pool:
            pool.remove(key)
        else:
            report.fail(rel, f"漏列{label}的 {pretty(key)}")
    for key in pool:
        report.fail(rel, f"多列了沒有異動的 {pretty(key)}（{label}）")


def is_real(change: dict) -> bool:
    """除了只改預設值註解以外，還有要列出的異動。"""
    return bool(change["need_new"] or change["need_old"] or change["header_changed"] or change["bg_changed"] or change["rule_heads"])


def same_text(a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return a is b
    return same(nb(a.split("\n")), nb(b.split("\n")))


def check_version(report: Report, versions: list[dict], plan_base: dict, truth: dict) -> None:
    """最新一版等於 truth 現況；還沒檢查過時，另外確認它的改前接續上一版。"""
    latest = versions[-1]
    if not latest["data"]["checked"]:
        previous = next((item for item in versions if item["name"] == latest["data"]["previous"]), None)
        start = F.start_state(plan_base, previous)
        for rel, item in latest["data"]["features"].items():
            if item["old"] != start.get(rel):
                report.fail("版次", f"{rel} 的改前內容與{'上一版' if previous else '基準'}不一致")
    state = F.start_state(plan_base, latest)
    for rel in sorted({*state, *truth}):
        if not same_text(state.get(rel), truth.get(rel)):
            report.fail("版次", f"{rel} 在 {latest['name']} 產生之後又改過，請重跑 /feature-diff 產生新的一版")


def shown_titles(text: str, rules: list[dict]) -> set:
    """副本列出的 Rule；改名的 Rule 以新名稱記錄，舊名稱只有整條刪除時才需要紀錄。"""
    titles = {rule["title"] for rule in rules}
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.strip() == F.RULE_DEL:
            head = next((item for item in lines[index + 1:] if re.match(r"^\s*#\s*Rule\s*:", item)), None)
            if head:
                titles.add(head.split(":", 1)[1].strip())
    return titles


def check_records(report: Report, plan_dir: Path, plan_base: dict, truth: dict) -> None:
    """以整個 plan 的異動（基準到現在）核對 truth-changes.md，不受版次影響。"""
    shown_rules, defaults_files = {}, set()
    for rel in sorted(set(plan_base) & set(truth)):
        if plan_base[rel] == truth[rel]:
            continue
        change = real_changes(rel, slice_doc(plan_base[rel]), slice_doc(truth[rel]))
        if change["defaults"]:
            defaults_files.add(rel)
        if is_real(change):
            lines, _, _ = feature_diff.modified_lines(rel, feature_diff.parse(plan_base[rel]), feature_diff.parse(truth[rel]), {})
            text = "\n".join(lines)
            shown_rules[rel] = shown_titles(text, slice_doc("\n".join(reconstruct(text)[1]) + "\n")["rules"])
    cross_check(report, plan_dir, sorted(set(truth) - set(plan_base)), sorted(set(plan_base) - set(truth)), shown_rules, defaults_files, truth)


def cross_check(report: Report, plan_dir: Path, added: list[str], deleted: list[str], shown_rules: dict, defaults_files: set, current: dict) -> None:
    """truth-changes.md 的 feature 紀錄與實際異動互相核對，對不上的只列為警告。"""
    if not (plan_dir / F.RECORD_FILE).is_file():
        report.warnings.append(f"plan 沒有 {F.RECORD_FILE}，無法核對紀錄")
        return
    covered = set()
    for row in F.read_records(plan_dir):
        where = f"{row['op']} features/{row['rel']}" + (f" {row['target']}" if row["target"] else "")
        rule = F.RECORD_RULE.match(row["target"])
        if not row["target"]:
            real = "ADD" if row["rel"] in added else "DEL" if row["rel"] in deleted else None
            if real != row["op"]:
                report.warnings.append(f"{where}：實際上這個檔不是整份{'新增' if row['op'] == 'ADD' else '刪除'}")
            counts = re.search(r"(\d+) 條 Rule、(\d+) 個 Example", row["desc"])
            if counts and real == "ADD":
                doc = slice_doc(current[row["rel"]])
                rules = [item for item in doc["rules"] if item["title"] is not None]
                examples = sum(len(item["examples"]) for item in doc["rules"])
                if (len(rules), examples) != (int(counts.group(1)), int(counts.group(2))):
                    report.warnings.append(f"{where}：紀錄寫 {counts.group(1)} 條 Rule、{counts.group(2)} 個 Example，實際是 {len(rules)} 條、{examples} 個")
            covered.add((row["rel"], None))
        elif rule:
            # 整份新增的檔除了檔案一列，改名的 Rule 另有一列 ADD，只要檔案裡有這條 Rule 就對得上
            in_added = row["op"] == "ADD" and row["rel"] in added and any(item["title"] == rule.group(1) for item in slice_doc(current[row["rel"]])["rules"])
            if not in_added and rule.group(1) not in shown_rules.get(row["rel"], set()):
                report.warnings.append(f"{where}：這個 plan 沒有這條 Rule 的異動")
            covered.add((row["rel"], rule.group(1)))
        else:
            if row["rel"] not in defaults_files and row["rel"] not in shown_rules:
                report.warnings.append(f"{where}：這個 plan 沒有這個檔的異動")
            covered.add((row["rel"], "*"))
    for rel in [*added, *deleted]:
        if (rel, None) not in covered:
            report.warnings.append(f"features/{rel}：整份{'新增' if rel in added else '刪除'}，但 {F.RECORD_FILE} 沒有紀錄")
    for rel, titles in shown_rules.items():
        for title in titles:
            if title is not None and (rel, title) not in covered:
                report.warnings.append(f"features/{rel} ＞ Rule「{title}」：有異動，但 {F.RECORD_FILE} 沒有紀錄")
    for rel in defaults_files:
        if not any(key[0] == rel for key in covered):
            report.warnings.append(f"features/{rel}：只改預設值註解，但 {F.RECORD_FILE} 沒有紀錄")


def verify(target: Path) -> dict:
    plan = F.load_plan(target)
    plan_base, truth = F.base_features(plan), F.current_features(plan)
    versions, report = F.read_versions(plan["out_dir"]), Report()
    latest = versions[-1] if versions else None
    out_dir = latest["dir"] if latest else plan["out_dir"]
    before = "上一版" if latest and latest["data"]["previous"] else "基準"
    if latest:
        # 這一版的改前與改後；沒有記下的檔在這一版沒有異動
        base, current = ({rel: item[side] for rel, item in latest["data"]["features"].items() if item[side] is not None} for side in ("old", "now"))
        check_version(report, versions, plan_base, truth)
    else:
        base, current = plan_base, truth
    outputs = {path.relative_to(out_dir).as_posix(): path.read_text(encoding="utf-8").replace("\r\n", "\n")
               for path in sorted(out_dir.rglob("*.feature"))} if latest else {}
    stray = [path.relative_to(out_dir).as_posix() for path in out_dir.rglob("*") if path.is_file() and path.suffix != ".feature" and path.name != F.VERSION_FILE] if latest else []
    for rel in stray:
        report.fail(rel, "副本資料夾裡有不是 .feature 的檔")

    parsed = 0
    for rel, text in outputs.items():
        try:
            gherkin(text)
            parsed += 1
        except Exception as error:  # noqa: BLE001  parser 的錯誤類別依版本不同
            report.fail(rel, f"不是合法的 Gherkin（{str(error).splitlines()[0]}）")

    added = sorted(rel for rel in current if rel not in base)
    deleted = sorted(rel for rel in base if rel not in current)
    modified, expected_defaults = {}, []
    for rel in sorted(set(base) & set(current)):
        if base[rel] != current[rel]:
            change = real_changes(rel, slice_doc(base[rel]), slice_doc(current[rel]))
            expected_defaults += change["defaults"]
            modified[rel] = change

    if latest and not added and not deleted and not any(map(is_real, modified.values())) and not expected_defaults:
        report.fail("版次", f"{latest['name']} 沒有任何 feature 異動，不應該開這一版")

    copied = 0
    for rel in added:
        text = outputs.get(rel)
        if text is None:
            report.fail(rel, "整份新增，但副本裡沒有這個檔")
            continue
        lines = text.split("\n")
        if len(lines) < 2 or lines[1] != F.H_KIND_ADD:
            report.fail(rel, "開頭沒有標明「整份新增」")
        start = 0
        while start < len(lines) and is_header_note(lines[start]):
            start += 1
        if "\n".join(lines[start:]) == current[rel]:
            copied += 1
        else:
            report.fail(rel, "副本與 truth 原檔不是逐字相同")
    removed_ok = 0
    for rel in deleted:
        text = outputs.get(rel)
        if text is None:
            report.fail(rel, "整份刪除，但副本裡沒有這個檔")
        elif same(deleted_lines(text), nb(base[rel].split("\n"))):
            removed_ok += 1
        else:
            report.fail(rel, f"刪除區塊與{before}的原檔不一致")

    mod_files, mod_rules, mod_examples = 0, 0, 0
    for rel, change in modified.items():
        text = outputs.get(rel)
        real = is_real(change)
        if text is None:
            if real:
                report.fail(rel, "有實際異動，但副本裡沒有這個檔")
            continue
        if not real:
            report.fail(rel, "只改了預設值註解，不應該產生摘錄檔")
            continue
        if text.split("\n")[1] != F.H_KIND_MOD:
            report.fail(rel, "開頭沒有標明「修改」")
        old_lines, new_lines = reconstruct(text)
        try:
            ex_old, ex_new = slice_doc("\n".join(old_lines) + "\n"), slice_doc("\n".join(new_lines) + "\n")
        except Exception as error:  # noqa: BLE001
            report.fail(rel, f"由標記反推的改前或改後不是合法的 Gherkin（{str(error).splitlines()[0]}）")
            continue
        b_doc, c_doc = slice_doc(base[rel]), slice_doc(current[rel])
        if not same(ex_new["header"], c_doc["header"]):
            report.fail(rel, "Feature 開頭與 truth 不一致")
        if not same(ex_old["header"], b_doc["header"]):
            report.fail(rel, f"Feature 開頭的改前內容與{before}不一致")
        if ex_new["background"] and not same(ex_new["background"], c_doc["background"] or []):
            report.fail(rel, "Background 與 truth 不一致")
        if ex_old["background"] and not same(ex_old["background"], b_doc["background"] or []):
            report.fail(rel, f"Background 的改前內容與{before}不一致")
        if change["bg_changed"] and not (ex_new["background"] or ex_old["background"]):
            report.fail(rel, "Background 有修改但沒有列出")
        new_seen = match_blocks(report, rel, ex_new, c_doc, "改後", "truth")
        old_seen = match_blocks(report, rel, ex_old, b_doc, "改前", before)
        need(report, rel, change["need_new"], new_seen, "改後")
        need(report, rel, change["need_old"], old_seen, "改前")
        for title in change["rule_heads"]:
            if not any(rule["title"] == title for rule in ex_new["rules"]):
                report.fail(rel, f"Rule「{title}」的開頭有修改但沒有列出")
        old_titles = {rule["title"] for rule in b_doc["rules"]}
        for rule in ex_new["rules"]:
            unchanged_head = any(item["title"] == rule["title"] and same(item["head"], rule["head"]) for item in b_doc["rules"])
            listed_old = any(item["title"] == rule["title"] and item["examples"] for item in ex_old["rules"])
            if not rule["examples"] and unchanged_head and not listed_old and rule["title"] in old_titles:
                report.fail(rel, f"多列了沒有異動的 Rule「{rule['title']}」")
        mod_files += 1
        mod_rules += len([rule for rule in ex_new["rules"] if rule["title"] is not None])
        mod_examples += len(change["need_new"])

    for rel in outputs:
        if rel != F.DEFAULTS_FILE and rel not in added and rel not in deleted and rel not in modified:
            report.fail(rel, "副本裡有這個檔，但它沒有任何異動")

    defaults_text, pattern_count = outputs.get(F.DEFAULTS_FILE), 0
    if defaults_text is None:
        if expected_defaults:
            report.fail(F.DEFAULTS_FILE, f"有 {len(expected_defaults)} 處只改預設值註解，但沒有這個說明檔")
    else:
        listed, patterns = parse_defaults_file(defaults_text)
        pattern_count = len(patterns)
        pool = list(listed)
        for item in expected_defaults:
            if item["key"] in pool:
                pool.remove(item["key"])
            else:
                report.fail(F.DEFAULTS_FILE, f"漏列 {item['key']}")
            found = next((p for p in patterns if p["removed"] == item["removed"] and p["added"] == item["added"]), None)
            if found:
                found["seen"] += 1
            else:
                report.fail(F.DEFAULTS_FILE, f"{item['key']} 的改法不在列出的改法裡")
        for key in pool:
            report.fail(F.DEFAULTS_FILE, f"多列了 {key}")
        for pattern in patterns:
            if pattern["seen"] != pattern["count"]:
                report.fail(F.DEFAULTS_FILE, f"改法 {pattern['no']} 寫共 {pattern['count']} 處，實際是 {pattern['seen']} 處")
            if not pattern["order_ok"]:
                report.fail(F.DEFAULTS_FILE, f"改法 {pattern['no']} 的「原為」之後沒有緊接「改為」")

    check_records(report, plan["plan_dir"], plan_base, truth)

    status = lambda ok: "通過" if ok else "失敗"  # noqa: E731
    count = lambda prefixes: sum(1 for item in report.failures if item.startswith(tuple(prefixes)))  # noqa: E731
    mod_failures = count(rel + "：" for rel in modified)
    defaults_failures = count([F.DEFAULTS_FILE + "："])
    version_failures = count(["版次："])
    checks = [
        {"item": "版次", "status": status(not version_failures),
         "detail": (f"{version_failures} 項不符，見 failures" if version_failures else f"{latest['name']} 接續{before}，內容等於 truth 現況") if latest else "還沒有任何一版"},
        {"item": "Gherkin 語法", "status": status(parsed == len(outputs)), "detail": f"{parsed}/{len(outputs)} 個檔能解析"},
        {"item": "整份新增", "status": status(copied == len(added)), "detail": f"{copied}/{len(added)} 個檔與 truth 逐字相同"},
        {"item": "整份刪除", "status": status(removed_ok == len(deleted)), "detail": f"{removed_ok}/{len(deleted)} 個檔與{before}一致"},
        {"item": "修改", "status": status(not any(report.failed_in(rel + "：") for rel in modified)),
         "detail": f"{mod_files} 個檔、{mod_rules} 條 Rule、{mod_examples} 個 Example；"
                   + (f"{mod_failures} 項與 truth 或{before}不一致、漏列或多列，見 failures" if mod_failures else f"改後與 truth 一致、改前與{before}一致、沒有漏列或多列")},
        {"item": "只改預設值註解", "status": status(not defaults_failures),
         "detail": f"{len(expected_defaults)} 處，改法 {pattern_count} 種" + (f"；{defaults_failures} 項清單或改法不符，見 failures" if defaults_failures else "")},
        {"item": F.RECORD_FILE, "status": "警告" if report.warnings else "通過", "detail": f"對不上 {len(report.warnings)} 筆" if report.warnings else "每筆紀錄都對得上"},
    ]
    if latest and not report.failures and not latest["data"]["checked"]:
        F.write_version(latest["dir"], latest["data"] | {"checked": True})
    return {"plan": plan["plan_dir"].name, "base": plan["base"], "version": latest["name"] if latest else None,
            "compared_with": latest["data"]["compared_with"] if latest else None,
            "out_dir": out_dir.relative_to(plan["root"]).as_posix() if latest else None,
            "passed": not report.failures, "checks": checks, "failures": report.failures, "warnings": report.warnings}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="以官方 Gherkin parser 檢查 feature_diff.py 產生的最新一版核對副本與 truth 現況、上一版及 truth-changes.md 是否一致。")
    parser.add_argument("target", help="plan 資料夾（例如 specs/plans/20261212-093000-ranking），或 specs 資料夾（取其中進行中的 plan）")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    try:
        result = verify(Path(args.target))
    except Abort as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
