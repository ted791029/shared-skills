# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查系統設計推導紀錄：Force 句子逐字、必須回答齊全、依據有標、每個解法都有交代。"""

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PATTERNS = SCRIPT_DIR.parent / "rules" / "baselines" / "系統設計關鍵句型.md"
SECTIONS = ["結論", "起點", "推導", "其他解法", "缺口"]
FIELDS = ["Context", "Problem", "Solution", "新的 Context"]
NO_PATTERN = "無對應解法"
BASIS_HINT = "以「原文「…」」、「起點」、「第 N 輪」、「推得：…」或「假設；翻轉：…」開頭"


def squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)


def load_patterns(path: Path) -> dict:
    """由句型檔取出每個解法的 Force 句子與必須回答的題數。"""
    patterns = {}
    for block in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]:
        forces = {}
        for m in re.finditer(r"^\| \*\*Force (\d+) (.+?)\*\*[^|]*\| (.+?) \|", block, flags=re.MULTILINE):
            forces[int(m[1])] = {"name": m[2].strip(), "sentence": m[3].replace("`", "").strip()}
        if not forces:
            continue
        asks = re.search(r"^- 必須回答：(.+)$", block, flags=re.MULTILINE)
        name = re.split(r"[（\n]", block, maxsplit=1)[0].strip()
        patterns[name] = {"forces": forces, "asks": asks[1].count("？") if asks else 0}
    return patterns


def sentence_regex(sentence: str) -> tuple[re.Pattern, list[str]]:
    """把句型轉成只有空格可以替換的正規表示式。"""
    parts = re.split(r"<([^<>]+)>", squeeze(sentence))
    regex = "".join(r"〈([^〈〉]+)〉" if i % 2 else re.escape(p) for i, p in enumerate(parts))
    return re.compile(regex), parts[1::2]


def check_basis(basis: str, current: int | None) -> str | None:
    """檢查依據的寫法；current 是目前輪次，起點的表格傳入 None。"""
    basis = basis.strip()
    if not re.match(r"原文「|起點|第 ?\d+ ?輪|推得：|假設", basis) or (current is None and basis.startswith("起點")):
        return f"依據「{basis}」看不出來源，請{BASIS_HINT}"
    if "假設" in basis and not re.search(r"翻轉：\S", basis):
        return "依據是假設，但沒有寫出「翻轉：」改到多少結論會不同"
    for n in re.findall(r"第 ?(\d+) ?輪", basis):
        if current is not None and int(n) >= current:
            return f"依據引用第 {n} 輪，只能引用比第 {current} 輪更早的輪次"
    return None


def split_sections(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    return [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2)]


def table_rows(body: str) -> list[list[str]]:
    """取出 Markdown 表格的資料列，不含標題列與分隔線。"""
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in body.splitlines() if line.strip().startswith("|")]
    return [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c) for c in r)]


def check_round(number: int, title: str, body: str, patterns: dict, errors: list) -> str | None:
    """檢查一輪推導，回傳這一輪使用的解法名稱。"""
    where = f"第 {number} 輪：{title}"

    def add(message: str) -> None:
        errors.append({"位置": where, "問題": message})

    for field in FIELDS:
        if not re.search(rf"^- {re.escape(field)}：\S", body, flags=re.MULTILINE):
            add(f"缺少「- {field}：」或沒有內容")

    found = {}
    for line in re.findall(r"^- Force .+$", body, flags=re.MULTILINE):
        m = re.fullmatch(r"- Force (\d+) ([^：]+)：(.+)（依據：(.+)）", line.strip())
        if not m:
            add(f"這一行要寫成「- Force N 名稱：句子（依據：…）」：{line.strip()}")
            continue
        if int(m[1]) in found:
            add(f"Force {m[1]} 重複")
        found[int(m[1])] = {"name": m[2].strip(), "sentence": m[3]}
        problem = check_basis(m[4], number)
        if problem:
            add(f"Force {m[1]} 的{problem}")

    name = re.split(r"[（(]", title, maxsplit=1)[0].strip()
    if name == NO_PATTERN:
        if not found:
            add("無對應解法時也要寫出歸納的 Force")
        return None
    if name not in patterns:
        add(f"「{name}」不是句型檔的解法名稱；沒有解法可用時標題寫「{NO_PATTERN}（問題短名）」")
        return None

    filled = {}
    for index, expected in patterns[name]["forces"].items():
        label = f"Force {index} {expected['name']}"
        if index not in found:
            add(f"缺少 {label}；所有 Force 都成立才能用這個解法。句型：{expected['sentence']}")
            continue
        if found[index]["name"] != expected["name"]:
            add(f"Force {index} 的名稱應為「{expected['name']}」，寫成「{found[index]['name']}」")
        regex, blanks = sentence_regex(expected["sentence"])
        match = regex.fullmatch(squeeze(found[index]["sentence"]))
        if not match:
            add(f"{label} 和句型不同，只能把 <空格> 換成〈內容〉。句型：{expected['sentence']}")
            continue
        for blank, value in zip(blanks, match.groups()):
            if filled.setdefault(blank, value) != value:
                add(f"空格 <{blank}> 填了「{filled[blank]}」又填「{value}」，同一輪要填同一個值")
    for index in sorted(set(found) - set(patterns[name]["forces"])):
        add(f"這個解法沒有 Force {index}")

    asks = re.search(r"^- 必須回答：[ \t]*\n((?:[ \t]+\d+\. .*(?:\n|$))*)", body, flags=re.MULTILINE)
    answers = re.findall(r"^[ \t]+\d+\. \S", asks[1], flags=re.MULTILINE) if asks else []
    if len(answers) != patterns[name]["asks"]:
        add(f"必須回答有 {patterns[name]['asks']} 題，只答了 {len(answers)} 題；依句型檔的順序，一個問號算一題，每題一列「  1. 答案」"
            if len(answers) < patterns[name]["asks"] else
            f"必須回答有 {patterns[name]['asks']} 題，卻寫了 {len(answers)} 列；一個問號算一題，每題只寫一列")
    return name


def check(text: str, patterns: dict) -> dict:
    errors = []

    def add(where: str, message: str) -> None:
        errors.append({"位置": where, "問題": message})

    sections = split_sections(text)
    names = [name for name, _ in sections]
    if names != SECTIONS:
        add("章節", f"章節必須依序為 {'、'.join(SECTIONS)}，目前是 {'、'.join(names) or '（沒有章節）'}")
    body = dict(sections)

    for name in SECTIONS:
        if name in body and not body[name].strip():
            add(name, "沒有內容；沒有項目時寫「無」")

    for row in table_rows(body.get("起點", "")):
        if len(row) != 3 or not all(row):
            add("起點", f"每一列要有項目、內容、依據：{' | '.join(row)}")
            continue
        problem = check_basis(row[2], None)
        if problem:
            add("起點", f"「{row[0]}」的{problem}")

    parts = re.split(r"^### 第 ?(\d+) ?輪：(.+)$", body.get("推導", ""), flags=re.MULTILINE)
    used, rounds = [], []
    for i in range(1, len(parts), 3):
        number = int(parts[i])
        rounds.append(number)
        name = check_round(number, parts[i + 1].strip(), parts[i + 2], patterns, errors)
        if name and name not in used:
            used.append(name)
    if rounds != list(range(1, len(rounds) + 1)):
        add("推導", f"輪次必須從 1 連續遞增，目前是 {rounds}")
    for heading in re.findall(r"^### (?!第 ?\d+ ?輪：).*$", body.get("推導", ""), flags=re.MULTILINE):
        add("推導", f"標題要寫成「### 第 N 輪：解法名稱」：{heading}")

    listed = []
    for row in table_rows(body.get("其他解法", "")):
        name = re.split(r"[（(]", row[0], maxsplit=1)[0].strip()
        if name not in patterns:
            add("其他解法", f"「{row[0]}」不是句型檔的解法名稱")
        elif name in used:
            add("其他解法", f"「{name}」已經在推導中用到，不要再列")
        elif name in listed:
            add("其他解法", f"「{name}」重複列出")
        if len(row) != 3 or not all(row):
            add("其他解法", f"每一列要有解法、不成立的地方、何時重新考慮：{' | '.join(row)}")
        listed.append(name)
    missing = [name for name in patterns if name not in used and name not in listed]
    if missing:
        add("其他解法", f"這些解法沒有交代：{'、'.join(missing)}")

    for row in table_rows(body.get("缺口", "")):
        if len(row) != 4 or not all(row):
            add("缺口", f"每一列要有缺口、目前的預設、答案不同時的改變、影響的輪次：{' | '.join(row)}")

    for left in sorted(set(re.findall(r"<[^<>\n]*[\u4e00-\u9fff][^<>\n]*>|\{\{[^{}\n]*\}\}|<!--", text))):
        add("全文", f"還有沒填的空格或樣板註解：{left}")

    return {"通過": not errors, "輪數": len(rounds), "用到的解法": used, "問題": errors}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "record", nargs="?", default="-", help="推導紀錄的路徑；沒有給或寫 - 時從標準輸入讀取，不需要建立檔案"
    )
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    if not PATTERNS.is_file():
        print(f"錯誤：找不到句型檔 {PATTERNS}，skill 可能沒有完整複製，請重新安裝或補上這個檔案。", file=sys.stderr)
        return 2
    try:
        if args.record == "-":
            text = sys.stdin.buffer.read().decode("utf-8-sig")
        else:
            path = Path(args.record)
            if not path.is_file():
                print(f"錯誤：找不到推導紀錄 {path}，請確認路徑；沒有存檔時改傳 - 並由標準輸入提供內容。", file=sys.stderr)
                return 2
            text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = ""
    if not re.search(r"[\u4e00-\u9fff]", text):
        print("錯誤：讀到的內容是空的，或中文變成亂碼。請確認內容是 UTF-8；"
              "由標準輸入提供時改用 bash 的 heredoc（<<'EOF'），不要用 PowerShell 的管線。", file=sys.stderr)
        return 2
    result = check(text.replace("\r\n", "\n"), load_patterns(PATTERNS))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["通過"] else 1


if __name__ == "__main__":
    sys.exit(main())
