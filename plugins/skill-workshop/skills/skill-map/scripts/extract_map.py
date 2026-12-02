# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""列出一個 plugin 內每個 skill 的委派（SOP 中依其他 skill 執行的 Step，不限動詞）、交由（description 的「…交由 X」）與規則份數、條數；規則不含 script-執行規範.md 與 rules/baselines/。"""

import argparse
import json
import re
import sys
from pathlib import Path

PHASE_PATTERN = re.compile(r"^###\s+Phase\s+(\d+)\s+---\s+(.+?)\s*$")
STEP_PATTERN = re.compile(r"^(\d+)\.\s+([A-Z]+)\s+(.*)$")
LINK_PATTERN = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
EXTERNAL_PATTERN = re.compile(r"使用\s*([a-z0-9-]+)\s*skill（可由\s*([a-z0-9-]+)\s*plugin")
RULE_PATTERN = re.compile(r"^##\s+Rule\s+\d+\s+--\s+")
FENCE_PATTERN = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
SKILL_NAME_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:-\*)?")
ASCII_PHRASE_PATTERN = re.compile(r"[A-Za-z0-9.*-]+(?: [A-Za-z0-9.*-]+)*")
KIND_WORDS = ("skill", "plugin")
SHARED_RULE = "script-執行規範.md"


def frontmatter(text: str) -> dict:
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    fields = {}
    if match:
        for line in match.group(1).splitlines():
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
    return fields


def delegations(skill_md: Path, skills_dir: Path, names: set[str]) -> list[dict]:
    result, phase = [], None
    for line in skill_md.read_text(encoding="utf-8").splitlines():
        if match := PHASE_PATTERN.match(line):
            phase = match.group(1)
            continue
        match = STEP_PATTERN.match(line)
        if not phase or not match:
            continue
        step, verb, text = f"{phase}.{match.group(1)}", match.group(2), match.group(3)
        for href in LINK_PATTERN.findall(text):
            if not href.endswith("SKILL.md"):
                continue
            target = (skill_md.parent / href).resolve().parent
            if target.parent == skills_dir.resolve() and target.name in names:
                result.append({"target": target.name, "external": False, "step": step, "verb": verb, "text": text})
            else:
                result.append({"target": target.name, "external": True, "plugin": None, "step": step, "verb": verb, "text": text})
        for name, plugin in EXTERNAL_PATTERN.findall(text):
            result.append({"target": name, "external": name not in names, "plugin": plugin, "step": step, "verb": verb, "text": text})
    return result


def skill_names(text: str) -> list[str]:
    """取出文字中的 skill 名稱：一段英數片語去掉結尾的 skill、plugin 後須剩一個全小寫、以連字號相連的字，
    「呼叫者 skill」「各 Planner」「truth owner」「spec.md」這類泛稱、大寫字、多字片語與檔名不算。"""
    result = []
    for phrase in ASCII_PHRASE_PATTERN.findall(text):
        words = phrase.split()
        if words and words[-1] in KIND_WORDS:
            words.pop()
        if len(words) == 1 and SKILL_NAME_PATTERN.fullmatch(words[0]):
            result.append(words[0])
    return result


def handoffs(description: str, names: set[str]) -> list[dict]:
    result = []
    for clause in re.split(r"[，。；]", description):
        subject, sep, rest = clause.partition("交由")
        if not sep:
            continue
        targets = []
        for name in skill_names(rest):
            if name.endswith("-*"):
                prefix = name[:-1]
                targets += [{"target": n, "external": False} for n in sorted(names) if n.startswith(prefix)]
            elif len(name) > 1:
                targets.append({"target": name, "external": name not in names})
        result.append({"subject": subject.strip(), "raw": clause.strip(), "targets": targets})
    return result


def rule_counts(rules_dir: Path) -> tuple[int, int]:
    files = [f for f in sorted(rules_dir.glob("*.md")) if f.name != SHARED_RULE] if rules_dir.is_dir() else []
    total = 0
    for rule_file in files:
        fence = False
        for line in rule_file.read_text(encoding="utf-8").splitlines():
            if FENCE_PATTERN.match(line):
                fence = not fence
            elif not fence and RULE_PATTERN.match(line):
                total += 1
    return len(files), total


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="列出 plugin 內每個 skill 的委派（SOP 中依其他 skill 執行的 Step）、交由與規則份數、條數。")
    parser.add_argument("plugin_dir", help="plugin 目錄（含 skills/），例如 plugins/ooad-workflow")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    plugin_dir = Path(args.plugin_dir)
    skills_dir = plugin_dir / "skills"
    if not skills_dir.is_dir():
        print(
            f"錯誤：找不到 {skills_dir}。請傳入含 skills/ 的 plugin 目錄，例如 plugins/ooad-workflow",
            file=sys.stderr,
        )
        return 1
    skill_dirs = [d for d in sorted(skills_dir.iterdir()) if (d / "SKILL.md").is_file()]
    if not skill_dirs:
        print(f"錯誤：{skills_dir} 底下沒有含 SKILL.md 的 skill 資料夾，請確認 plugin 目錄是否正確", file=sys.stderr)
        return 1
    names = {d.name for d in skill_dirs}
    print(f"讀取 {len(skill_dirs)} 個 skill", file=sys.stderr)
    skills = []
    for skill_dir in skill_dirs:
        skill_md = skill_dir / "SKILL.md"
        fields = frontmatter(skill_md.read_text(encoding="utf-8"))
        file_count, rule_count = rule_counts(skill_dir / "rules")
        skills.append({
            "name": fields.get("name", skill_dir.name),
            "description": fields.get("description", ""),
            "delegations": delegations(skill_md, skills_dir, names),
            "handoffs": handoffs(fields.get("description", ""), names),
            "rule_files": file_count,
            "rules": rule_count,
        })
    print(json.dumps({"plugin": plugin_dir.resolve().name, "skills": skills}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
