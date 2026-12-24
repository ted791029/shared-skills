# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""比對合併前後的四個版本（共同祖先、main、我的、合併結果），證明別人的內容沒有被動到。只讀取，不修改任何檔案，結果以 JSON 印到 stdout。
單位：feature 的 Rule（另含 Feature 標頭與 Background）、dsl.md 的句型列、用語表的列、step 程式中每個句型對應的方法，其他檔案以整個檔案為單位。
只有一邊改過的單位，結果必須和那一邊相同；兩邊都改過的列出四個版本，由 AI 判斷有沒有矛盾。
review_state.py install-ci 放進專案的 PR 檢查，內容和 plugin 的版本相同、main 也沒有改過時，列在 installed，不算不該動卻動到。
exit code：0 沒有不該動卻動到的內容；1 有（problems、conflict_markers、others_plans 或遷移檔版號重複）；2 無法比對。兩邊都改過的單位不影響 exit code。"""

import argparse
import ast
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import warnings as python_warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plan-package" / "scripts"))
import plan_git  # noqa: E402
from review_state import CONTINUE, STOPPED, ReviewError, ci_files, pending_rebase  # noqa: E402

SIDES = ("base", "main", "mine")
VERSIONS = (*SIDES, "result")
GENERATED = {".verify-result.json", ".dsl-refine.json", ".plan-trace.json"}
JAVA = {".java"}
SCRIPT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
PYTHON = {".py"}
OTHER_STEP_LANGUAGES = {".kt", ".kts", ".cs", ".rb", ".go", ".groovy", ".scala", ".php"}
INDENT_MATTERS = {".py", ".yaml", ".yml"}
FULL_TEXT_LINES = 120
DIFF_LINES = 200
RENAME_SCORE = 0.7

RULE, HEADER, BACKGROUND, OUTSIDE = "Rule", "Feature 標頭", "Background", "Rule 以外的 Example"
PATTERN, ROW, PROSE = "句型", "表格列", "說明文字"
STEP, IMPORT, SHARED, WHOLE = "step 方法", "匯入", "step 檔的共用部分", "整個檔案"
SOURCE_OF = {"untouched": "base", "main_only": "main", "same_change": "main", "mine_only": "mine"}


class CompareError(Exception):
    """無法比對；訊息要寫出怎麼修正。"""


class Unsplittable(Exception):
    """辨識不出結構，退回以整個檔案為單位。"""


@dataclass
class Unit:
    text: str
    exprs: list[str] = field(default_factory=list)


Units = dict[tuple[str, str], Unit]


# ---------- git ----------

def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root, capture_output=True)
    if result.returncode != 0:
        raise CompareError(f"git {' '.join(args)} 失敗：{result.stderr.decode('utf-8', errors='replace').strip()}")
    return result.stdout


def zero_list(data: bytes) -> list[str]:
    return [item for item in data.decode("utf-8", errors="replace").split("\0") if item]


def merge_bases(root: Path, main: str, mine: str) -> list[str]:
    code, out, _ = plan_git.run_git(root, "merge-base", "--all", main, mine)
    if code != 0:
        raise CompareError(f"main 的 {main[:8]} 與我的 {mine[:8]} 沒有共同祖先。請確認 --mine 與 --main；淺層複製（shallow clone）請先執行 git fetch --unshallow。")
    return out.split()


def side_changes(root: Path, base: str, other: str) -> tuple[set[str], dict[str, str]]:
    """base 到 other 有差異的檔案，與改名的檔案 {舊路徑: 新路徑}。"""
    items, changed, renames = zero_list(git(root, "diff-tree", "-r", "-z", "-M", "--name-status", base, other)), set(), {}
    pos = 0
    while pos < len(items):
        if items[pos][0] in "RC":
            changed |= {items[pos + 1], items[pos + 2]}
            renames[items[pos + 1]] = items[pos + 2]
            pos += 3
        else:
            changed.add(items[pos + 1])
            pos += 2
    return changed, renames


def result_changes(root: Path, main: str, ref: str | None) -> set[str]:
    """合併結果與 main 可能不同的檔案。工作目錄用 diff-index 而不是 git diff，因為 git diff 會改寫 .git/index。"""
    if ref:
        return set(zero_list(git(root, "diff-tree", "-r", "-z", "--no-renames", "--name-only", main, ref)))
    tracked = zero_list(git(root, "diff-index", "-z", "--no-renames", "--name-only", main))
    return set(tracked) | set(zero_list(git(root, "ls-files", "-z", "-o", "--exclude-standard")))


def list_tree(root: Path, commit: str) -> set[str]:
    return set(zero_list(git(root, "ls-tree", "-r", "-z", "--name-only", commit)))


def read_blobs(root: Path, wanted: set[tuple[str, str]]) -> dict[tuple[str, str], bytes]:
    """以一個 git 行程讀完所有 (commit, 路徑)；不存在的不放進結果。"""
    pairs = sorted(pair for pair in wanted if "\n" not in pair[1])
    if not pairs:
        return {}
    asked = "".join(f"{commit}:{path}\n" for commit, path in pairs).encode("utf-8")
    run = subprocess.run(["git", "cat-file", "--batch"], cwd=root, input=asked, capture_output=True)
    if run.returncode != 0:
        raise CompareError(f"git cat-file 失敗：{run.stderr.decode('utf-8', errors='replace').strip()}")
    out, found, pos = run.stdout, {}, 0
    for pair in pairs:
        end = out.index(b"\n", pos)
        head = out[pos:end]
        pos = end + 1
        if head.endswith(b" missing"):
            continue
        kind, size = head.split(b" ")[1:3]
        if kind == b"blob":
            found[pair] = out[pos:pos + int(size)]
        pos += int(size) + 1
    return found


def read_worktree(root: Path, path: str) -> bytes | None:
    file = root / path
    if file.is_symlink():
        return os.readlink(file).encode("utf-8")
    return file.read_bytes() if file.is_file() else None


def decode(data: bytes | None) -> str | None:
    """換行一律轉成 LF；二進位檔以內容的雜湊代表。"""
    if data is None:
        return None
    if b"\0" in data[:8000]:
        return f"（二進位檔，sha1 {hashlib.sha1(data).hexdigest()}）"
    return data.decode("utf-8", errors="backslashreplace").removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


# ---------- 空白正規化 ----------

QUOTED = re.compile(r'("(?:[^"\\]|\\.)*")')
CELL = re.compile(r"(?<!\\)\|")


def norm_line(line: str) -> str:
    """收斂空白，但雙引號內的空白是內容，照原樣保留；表格列不計較欄寬。"""
    body = "".join(part if index % 2 else re.sub(r"\s+", " ", part) for index, part in enumerate(QUOTED.split(line.strip())))
    if body.startswith("|"):
        body = "|".join(cell.strip() for cell in CELL.split(body))
        if re.fullmatch(r"[|:\-]+", body):
            body = re.sub(r"-+", "-", body)
    return body


def norm(text: str | None, path: str) -> str | None:
    """用來判斷有沒有改過的內容：忽略換行符號、空行、行內空白與縮排（縮排有意義的檔案除外）。不合併行，否則接到 // 後面的程式看不出來。"""
    if text is None:
        return None
    keep = PurePosixPath(path).suffix.lower() in INDENT_MATTERS
    lines = []
    for line in text.split("\n"):
        if line.strip():
            expanded = line.expandtabs(4)
            lines.append((" " * (len(expanded) - len(expanded.lstrip())) if keep else "") + norm_line(line))
    return "\n".join(lines)


# ---------- 切單位：feature 與表格 ----------

def put(units: Units, kind: str, name: str, unit: Unit) -> None:
    number, key = 2, (kind, name)
    while key in units:
        key, number = (kind, f"{name}（第 {number} 個）"), number + 1
    units[key] = unit


GHERKIN_RULE = re.compile(r"^\s*(?:Rule|規則|规则)\s*:\s*(.*?)\s*$")
GHERKIN_BACKGROUND = re.compile(r"^\s*(?:Background|背景)\s*:")
GHERKIN_EXAMPLE = re.compile(r"^\s*(?:Example|Scenario|Scenario Outline|Scenario Template|場景|剧本|劇本|場景大綱|劇本大綱)\s*:")


def split_feature(text: str) -> Units:
    lines, marks, fence = text.split("\n"), [], None
    for index, line in enumerate(lines):
        body = line.strip()
        if fence:
            fence = None if body.startswith(fence) else fence
            continue
        if body.startswith(('"""', "```")):
            fence = body[:3] if body.count(body[:3]) == 1 else None
            continue
        rule = GHERKIN_RULE.match(line)
        if rule:
            kind, name = RULE, rule.group(1)
        elif not marks and GHERKIN_BACKGROUND.match(line):
            kind, name = BACKGROUND, "（Feature 的 Background）"
        elif all(mark[1] == BACKGROUND for mark in marks) and GHERKIN_EXAMPLE.match(line):
            kind, name = OUTSIDE, "（第一條 Rule 之前的 Example）"
        else:
            continue
        # 緊貼在上方的註解與 tag 屬於這一段，不屬於前一段
        start, floor = index, marks[-1][0] + 1 if marks else 0
        while start > floor and lines[start - 1].strip().startswith(("#", "@")):
            start -= 1
        marks.append((start, kind, name))
    units: Units = {}
    first = marks[0][0] if marks else len(lines)
    if any(line.strip() for line in lines[:first]):
        put(units, HEADER, "（Feature 標頭）", Unit("\n".join(lines[:first])))
    for (start, kind, name), end in zip(marks, [mark[0] for mark in marks[1:]] + [len(lines)]):
        put(units, kind, name, Unit("\n".join(lines[start:end])))
    return units


SEPARATOR = re.compile(r"\|[\s|:\-]*-[\s|:\-]*")


def parse_tables(text: str) -> list[dict]:
    """依標題與表格切開：[{section, prose, header, rows: [(各欄, 原文)]}]，一個標題下的每張表各一段。"""
    current = {"section": "（開頭）", "prose": [], "header": [], "rows": []}
    parts, titles, fence, lines = [current], {}, False, text.split("\n")
    for index, line in enumerate(lines):
        if line.strip().startswith("```"):
            fence = not fence
        heading = None if fence else re.match(r"^(#{1,6})\s+(.*?)\s*#*$", line)
        if heading:
            level = len(heading.group(1))
            titles = {key: value for key, value in titles.items() if key < level} | {level: heading.group(2)}
            section = "＞".join(titles[key] for key in sorted(titles) if key > 1) or titles[level]
            current = {"section": section, "prose": [line], "header": [], "rows": []}
            parts.append(current)
            continue
        if fence or not line.startswith("|"):
            if line.strip() and current["rows"]:
                current = {"section": current["section"], "prose": [], "header": [], "rows": []}
                parts.append(current)
            current["prose"].append(line)
            continue
        cells = [cell.strip() for cell in CELL.split(line.strip())[1:]]
        cells = cells[:-1] if cells and not cells[-1] else cells
        if SEPARATOR.fullmatch(line.strip()):
            current["prose"].append(line)
        elif index + 1 < len(lines) and SEPARATOR.fullmatch(lines[index + 1].strip()):
            current["header"] = cells
            current["prose"].append(line)
        else:
            current["rows"].append((cells or [""], line))
    return parts


def table_key_widths(texts: list[str | None]) -> dict[str, int]:
    """每張表要用前幾欄才能分辨每一列；由共同祖先、main 與我的一起決定，四個版本用同一種。"""
    widths: dict[str, int] = {}
    for text in texts:
        for part in parse_tables(text) if text else []:
            rows = [cells for cells, _ in part["rows"]]
            most = min(3, max((len(cells) for cells in rows), default=1))
            width = next((count for count in range(1, most + 1) if len({tuple(cells[:count]) for cells in rows}) == len(rows)), 1)
            widths[part["section"]] = max(widths.get(part["section"], 1), width)
    return widths


def split_tables(text: str, widths: dict[str, int]) -> Units:
    units: Units = {}
    for part in parse_tables(text):
        if any(line.strip() for line in part["prose"]):
            put(units, PROSE, part["section"], Unit("\n".join(part["prose"])))
        is_pattern = bool(part["header"]) and part["header"][0].endswith("句型")
        for cells, line in part["rows"]:
            name = f"{part['section']}：{'／'.join(cells[:widths.get(part['section'], 1)])}"
            put(units, PATTERN if is_pattern else ROW, name, Unit(line, [cells[0].strip("` ")] if is_pattern else []))
    return units


# ---------- 切單位：step 程式 ----------

REGEX_BEFORE = re.compile(r"(?:^|[(,=:\[!&|?{};+*%~^]|=>|\b(?:return|typeof|case|in|of|throw|new|else|do|void|delete))$")


def mask_code(text: str, script: bool) -> str:
    """把註解、字串與正規表示式的內容換成空白（長度與換行不變），之後才能放心配對括號。"""
    out, size, pos, nested = list(text), len(text), 0, []

    def blank(start: int, end: int) -> None:
        for index in range(start, min(end, size)):
            if out[index] != "\n":
                out[index] = " "

    def template(start: int) -> int:
        """從反引號內的 start 讀到結尾或下一個 ${。"""
        index = start
        while index < size:
            if text[index] == "\\":
                index += 2
            elif text[index] == "`":
                blank(start, index)
                return index + 1
            elif text.startswith("${", index):
                blank(start, index + 2)
                nested.append(0)
                return index + 2
            else:
                index += 1
        raise Unsplittable("樣板字串沒有結尾")

    while pos < size:
        char = text[pos]
        if text.startswith("//", pos):
            end = text.find("\n", pos)
            end = size if end < 0 else end
            blank(pos, end)
        elif text.startswith("/*", pos):
            end = text.find("*/", pos + 2) + 2
            if end < 2:
                raise Unsplittable("區塊註解沒有結尾")
            blank(pos, end)
        elif not script and text.startswith('"""', pos):
            end = pos + 3
            while end < size and not text.startswith('"""', end):
                end += 2 if text[end] == "\\" else 1
            if end >= size:
                raise Unsplittable("文字區塊沒有結尾")
            end += 3
            blank(pos + 1, end - 1)
        elif char in "\"'":
            end = pos + 1
            while end < size and text[end] not in (char, "\n"):
                end += 2 if text[end] == "\\" else 1
            end = min(end + 1, size)
            blank(pos + 1, end - 1)
        elif script and char == "`":
            end = template(pos + 1)
        elif script and char == "}" and nested and nested[-1] == 0:
            nested.pop()
            blank(pos, pos + 1)
            end = template(pos + 1)
        elif script and char == "/" and REGEX_BEFORE.search("".join(out[max(0, pos - 200):pos]).rstrip()):
            end, group = pos + 1, False
            while end < size and text[end] != "\n" and (group or text[end] != "/"):
                group = text[end] == "[" or (group and text[end] != "]")
                end += 2 if text[end] == "\\" else 1
            end = min(end + 1, size)
            blank(pos + 1, end - 1)
        else:
            if nested and char in "{}":
                nested[-1] += 1 if char == "{" else -1
            end = pos + 1
        pos = end
    return "".join(out)


def closing_of(masked: str, start: int) -> int:
    """start 是左括號，回傳對應右括號的位置。"""
    left, depth = masked[start], 0
    right = {"(": ")", "{": "}", "[": "]"}[left]
    for index in range(start, len(masked)):
        if masked[index] == left:
            depth += 1
        elif masked[index] == right:
            depth -= 1
            if depth == 0:
                return index
    raise Unsplittable(f"第 {masked.count(chr(10), 0, start) + 1} 行的括號沒有配對")


LITERAL = re.compile(r'"""(.*?)"""|"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`', re.S)


def literals(code: str) -> str | None:
    """程式片段中的字串相接後的內容；沒有字串時是 None。"""
    found = [next(group for group in match.groups() if group is not None) for match in LITERAL.finditer(code)]
    return re.sub(r"\\(.)", lambda match: {"n": "\n", "t": "\t"}.get(match.group(1), match.group(1)), "".join(found), flags=re.S) if found else None


def lead_start(text: str, masked: str, start: int, floor: int) -> int:
    """把緊貼在上方的註解與標註（中間沒有空行）算進這個方法，回傳行首位置。"""
    start = max(text.rfind("\n", 0, start) + 1, floor)
    while start > floor:
        above = max(text.rfind("\n", 0, start - 1) + 1, floor)
        line = text[above:start].strip()
        if not line or (masked[above:start].strip() and not line.startswith("@")):
            break
        start = above
    return start


def line_end(masked: str, end: int) -> int:
    """end 之後到行尾沒有其他程式時，把整行算進來。"""
    stop = masked.find("\n", end)
    stop = len(masked) if stop < 0 else stop + 1
    return stop if not masked[end:stop].strip(" \t\n;") else end


JAVA_STEP_IMPORT = re.compile(r"(?m)^\s*import\s+io\.cucumber\.java\.[a-z_]+\.([\w$]+)\s*;")
STEP_WORDS = ("Given", "When", "Then", "And", "But", "Step", "defineStep")


def java_spans(text: str) -> list[tuple[int, int, list[str]]]:
    masked = mask_code(text, False)
    names = "|".join(sorted({"Given", "When", "Then", "And", "But"} | set(JAVA_STEP_IMPORT.findall(text))))
    step_note = re.compile(rf"@(?:io\.cucumber\.java\.[a-z_]+\.)?(?:{names})\s*(?=\()")
    any_note = re.compile(r"@[\w$.]+\s*")
    spans, floor = [], 0
    for match in step_note.finditer(masked):
        if match.start() < floor:
            continue
        pos, exprs = match.start(), []
        while masked.startswith("@", pos):
            step = step_note.match(masked, pos)
            head = step or any_note.match(masked, pos)
            if not head:
                raise Unsplittable("無法解析標註")
            pos = head.end()
            if masked.startswith("(", pos):
                close = closing_of(masked, pos)
                if step:
                    exprs.append(literals(text[pos + 1:close]) or text[pos + 1:close].strip())
                pos = close + 1
            while pos < len(masked) and masked[pos].isspace():
                pos += 1
        params = masked.find("(", pos)
        body = re.compile(r"[^{;]*([{;])").match(masked, closing_of(masked, params)) if params >= 0 else None
        if not body:
            raise Unsplittable(f"句型「{exprs[0]}」的標註後面找不到方法")
        end = closing_of(masked, body.start(1)) + 1 if body.group(1) == "{" else body.end()
        end = line_end(masked, end)
        spans.append((lead_start(text, masked, match.start(), floor), end, exprs))
        floor = end
    return spans


def script_spans(text: str) -> list[tuple[int, int, list[str]]]:
    masked = mask_code(text, True)
    names = set(STEP_WORDS)
    if "jest-cucumber" in text:
        names |= {"given", "when", "then", "and", "but"}
    names |= {alias for _, alias in re.findall(rf"\b({'|'.join(STEP_WORDS)})\s*(?::|\bas\b)\s*([\w$]+)", masked)}
    call = re.compile(rf"(?<![\w$.@])(@?)(?:{'|'.join(re.escape(name) for name in sorted(names))})\s*(?:<[^<>()]*>\s*)?\(")
    spans, floor = [], 0
    for match in call.finditer(masked):
        if match.start() < floor or re.search(r"\bfunction\s*$", masked[max(0, match.start() - 20):match.start()]):
            continue
        opened = match.end() - 1
        close, depth, comma = closing_of(masked, opened), 0, None
        for index in range(opened + 1, close):
            depth += (masked[index] in "([{") - (masked[index] in ")]}")
            if masked[index] == "," and depth == 0:
                comma = index
                break
        first = text[opened + 1:comma or close].strip()
        expr = first if first.startswith("/") else literals(first) or first
        end = close + 1
        if match.group(1):
            params = masked.find("(", end)
            body = masked.find("{", closing_of(masked, params)) if params >= 0 else -1
            if body < 0:
                raise Unsplittable(f"句型「{expr}」的標註後面找不到方法")
            end = closing_of(masked, body) + 1
        end = line_end(masked, end)
        spans.append((lead_start(text, masked, match.start(), floor), end, [expr]))
        floor = end
    return spans


def parse_python(text: str) -> ast.Module:
    try:
        with python_warnings.catch_warnings():
            python_warnings.simplefilter("ignore")
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError) as error:
        raise Unsplittable(f"Python 語法無法解析（{error}）")


def line_starts(text: str) -> list[int]:
    starts = [0]
    for line in text.split("\n"):
        starts.append(min(starts[-1] + len(line) + 1, len(text)))
    return starts


def python_spans(text: str) -> list[tuple[int, int, list[str]]]:
    lines, starts, spans, floor = text.split("\n"), line_starts(text), [], 0
    functions = [node for node in ast.walk(parse_python(text)) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for node in sorted(functions, key=lambda item: item.lineno):
        exprs = []
        for mark in node.decorator_list:
            name = getattr(mark.func, "attr", getattr(mark.func, "id", "")) if isinstance(mark, ast.Call) else ""
            if name.lower() in ("given", "when", "then", "step", "and_", "but"):
                parts = [item for argument in mark.args for item in ast.walk(argument)]
                words = "".join(item.value for item in parts if isinstance(item, ast.Constant) and isinstance(item.value, str))
                expr = words or ast.get_source_segment(text, mark) or name
                exprs.append(f"/{expr}/" if any(isinstance(item, ast.Attribute) and item.attr == "re" for item in parts) else expr)
        first = min([node.lineno, *(mark.lineno for mark in node.decorator_list)]) - 1
        if not exprs or first < floor:
            continue
        while first > floor and lines[first - 1].strip().startswith("#"):
            first -= 1
        spans.append((starts[first], starts[node.end_lineno], exprs))
        floor = node.end_lineno
    return spans


def import_spans(text: str, suffix: str) -> list[tuple[int, int, str]]:
    if suffix in PYTHON:
        starts = line_starts(text)
        return [(starts[node.lineno - 1], starts[node.end_lineno], "." * (getattr(node, "level", 0) or 0) + (getattr(node, "module", None) or ", ".join(item.name for item in node.names)))
                for node in parse_python(text).body if isinstance(node, (ast.Import, ast.ImportFrom))]
    pattern = r"(?m)^import\s+([^;\n]+);[ \t]*\n?" if suffix in JAVA else r"(?m)^import\b[^;'\"]*['\"]([^'\"\n]+)['\"][ \t]*;?[ \t]*\n?"
    return [(match.start(), match.end(), match.group(1)) for match in re.finditer(pattern, text)]


def split_steps(text: str, suffix: str) -> Units:
    spans = (java_spans if suffix in JAVA else python_spans if suffix in PYTHON else script_spans)(text)
    imports = [item for item in import_spans(text, suffix) if not any(start < item[1] and item[0] < end for start, end, _ in spans)]
    units: Units = {}
    for start, end, exprs in spans:
        put(units, STEP, "、".join(exprs), Unit(text[start:end], exprs))
    for start, end, name in imports:
        put(units, IMPORT, name, Unit(text[start:end]))
    rest, last = [], 0
    for start, end in sorted((start, end) for start, end, _ in [*spans, *imports]):
        rest.append(text[last:start])
        last = end
    put(units, SHARED, "（句型以外的欄位、建構子與共用方法）", Unit("".join([*rest, text[last:]]), [expr for _, _, exprs in spans for expr in exprs]))
    return units


STEP_HINT = re.compile(
    r"import\s+io\.cucumber\.java\.[a-z_]+\.|@(?:Given|When|Then)\b|\bfrom\s+(?:behave|pytest_bdd)\b|\bimport\s+(?:behave|pytest_bdd)\b"
    r"|(?:playwright-bdd|@cucumber/cucumber|jest-cucumber|cucumber-preprocessor)|\b(?:SpecFlow|Reqnroll|godog)\b")
STEP_DEFINITION = re.compile(r"(?m)(?:@|^\s*|\[)(?:Given|When|Then|Step|given|when|then|step)\s*\(")


def split_versions(path: str, texts: dict[str, str | None]) -> tuple[dict[str, Units], str | None]:
    """四個版本用同一種切法；回傳各版本的單位，與應該切得開卻退回整個檔案的原因。"""
    whole = {version: {(WHOLE, "（整個檔案）"): Unit(text)} if text is not None else {} for version, text in texts.items()}
    pure, present = PurePosixPath(path), [text for text in texts.values() if text is not None]
    suffix = pure.suffix.lower()
    is_code = suffix in JAVA | SCRIPT | PYTHON
    if suffix == ".feature":
        split = split_feature
    elif pure.name in ("dsl.md", "用語表.md"):
        widths = table_key_widths([texts[side] for side in SIDES])
        split = lambda text: split_tables(text, widths)  # noqa: E731
    elif (is_code or suffix in OTHER_STEP_LANGUAGES) and any(STEP_HINT.search(text) for text in present):
        if not is_code:
            return whole, f"看起來是 step 程式，但不支援切開 {suffix} 檔"
        split = lambda text: split_steps(text, suffix)  # noqa: E731
    else:
        return whole, None
    try:
        units = {version: split(text) if text is not None else {} for version, text in texts.items()}
    except Unsplittable as error:
        return whole, f"辨識不出 step 的結構：{error}"
    if is_code and not any(kind == STEP for found in units.values() for kind, _ in found):
        return whole, "看起來是 step 程式，但找不到任何句型的定義" if any(STEP_DEFINITION.search(text) for text in present) else None
    return units, None


# ---------- 改名的 Rule 與四個版本的對齊 ----------

def title_of(text: str) -> str:
    return next((match.group(1) for match in map(GHERKIN_RULE.match, text.split("\n")) if match), "")


def body_of(text: str) -> str:
    """Rule 標題與註解以外的內容；預設值註解每個 Example 都很像，算進去會誤判成改名。"""
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line and not line.startswith(("#", "@")) and not GHERKIN_RULE.match(line))


def ratio(old: str, new: str) -> float:
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    return matcher.ratio() if matcher.real_quick_ratio() >= 0.5 and matcher.quick_ratio() >= 0.5 else 0.0


def similarity(old: str, new: str) -> float:
    """兩條 Rule 的相似程度：內容占八成，標題占兩成。"""
    return 0.8 * ratio(body_of(old), body_of(new)) + 0.2 * ratio(title_of(old), title_of(new))


def pair_renames(gone: dict, added: dict) -> dict:
    """{舊的鍵: (新的鍵, 相似度)}，每個只配一次，最像的先配。"""
    scores = [(similarity(old.text, new.text), old_key, new_key) for old_key, old in gone.items() for new_key, new in added.items()]
    pairs, used = {}, set()
    for score, old_key, new_key in sorted(scores, reverse=True, key=lambda item: item[0]):
        if score >= RENAME_SCORE and old_key not in pairs and new_key not in used:
            pairs[old_key] = (new_key, round(score, 2))
            used.add(new_key)
    return pairs


def align(units: dict[str, Units]) -> list[dict]:
    """把四個版本的單位對齊成一列一列；某一邊改名的 Rule 對到它原本的 Rule。"""
    rows, handled, stale = [], {version: set() for version in VERSIONS}, {}
    pairs = {}
    for side in ("main", "mine"):
        gone = {key: unit for key, unit in units["base"].items() if key[0] == RULE and key not in units[side]}
        added = {key: unit for key, unit in units[side].items() if key[0] == RULE and key not in units["base"]}
        pairs[side] = pair_renames(gone, added)
    for old in sorted({*pairs["main"], *pairs["mine"]}):
        renamed = {side: pairs[side][old] for side in pairs if old in pairs[side]}
        names = {"base": old, **{side: renamed[side][0] if side in renamed else (old if old in units[side] else None) for side in pairs}}
        new_names = list(dict.fromkeys(names[side] for side in renamed))
        # 另一邊自己也有同名的 Rule：兩邊各是各的，不當成改名
        if any(name in units[side] and names[side] != name for name in new_names for side in pairs):
            continue
        found = [name for name in [*new_names, old] if name in units["result"]]
        names["result"] = found[0] if found else None
        rows.append({"kind": RULE, "name": new_names[0][1], "names": names,
                     "rename": {side: {"from": old[1], "to": new[1], "similarity": score} for side, (new, score) in renamed.items()}})
        for version, name in names.items():
            handled[version].add(name)
        for name in found[1:]:
            stale[name] = f"「{old[1]}」改名為「{new_names[0][1]}」之後，這一條也還留著，同一條 Rule 有兩份"
    for key in dict.fromkeys(key for version in ("main", "mine", "base", "result") for key in units[version]):
        names = {version: key if key in units[version] and key not in handled[version] else None for version in VERSIONS}
        if any(names.values()):
            rows.append({"kind": key[0], "name": key[1], "names": names, "stale": stale.get(key)})
    for row in rows:
        row["units"] = {version: units[version].get(name) if name else None for version, name in row["names"].items()}
    return rows


# ---------- 分類 ----------

def classify(base: str | None, main: str | None, mine: str | None) -> tuple[str, str | None]:
    """分類，與合併結果應有的內容（兩邊都改且不同時沒有標準答案）。"""
    if main == base and mine == base:
        return "untouched", base
    if mine == base:
        return "main_only", main
    if main == base:
        return "mine_only", mine
    return ("same_change", main) if main == mine else ("both", None)


def change_of(before: str | None, after: str | None) -> str:
    return "新增" if before is None else "刪除" if after is None else "修改"


def reason_of(category: str, base: str | None, expected: str | None, result: str | None) -> str:
    if category == "untouched":
        if base is None:
            return "共同祖先、main 與我的分支都沒有，合併結果卻多出來"
        return "兩邊都沒改，合併結果卻不見了" if result is None else "兩邊都沒改，合併結果卻不同"
    who = {"main_only": "別人的修改沒有照原樣保留", "mine_only": "我的修改在合併時被改掉或漏掉", "same_change": "兩邊相同的修改沒有照原樣保留"}[category]
    if expected is None:
        return f"{who}：刪掉的內容又出現了"
    if result is None:
        return f"{who}：{'新增的內容' if base is None else '整個'}不見了"
    return f"{who}：{'退回修改前的內容' if result == base else '內容不同'}"


def diff_text(old: str | None, new: str | None, names: tuple[str, str]) -> list[str]:
    lines = list(difflib.unified_diff((old or "").strip("\n").split("\n"), (new or "").strip("\n").split("\n"), *names, lineterm="", n=2))
    return lines if len(lines) <= DIFF_LINES else [*lines[:DIFF_LINES], f"（還有 {len(lines) - DIFF_LINES} 行沒有列出）"]


def fingerprint(*texts: str | None) -> str:
    return hashlib.sha1(json.dumps(texts, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def pieces(text: str | None, path: str) -> Counter:
    """比對有沒有遺失時的最小片段：一行；Markdown 的表格列再以欄位與 <br> 切開。只有括號之類符號的行不算。"""
    parts = (norm(text, path) or "").split("\n")
    if path.endswith(".md"):
        parts = [item.strip() for line in parts for item in (re.split(r"<br>|(?<!\\)\|", line) if line.startswith("|") else [line])]
    return Counter(part for part in parts if re.search(r"\w", part))


def line_check(texts: dict[str, str | None], path: str) -> dict:
    """兩邊都改過的內容：哪一邊新增的行不見了、哪一邊刪掉的行又出現、哪些行三個版本都沒有。"""
    base, main, mine, result = (pieces(texts[version], path) for version in VERSIONS)
    found = {"lost_from_main": [], "lost_from_mine": [], "back_after_main_removed": [], "back_after_mine_removed": [], "in_none": []}
    for line in dict.fromkeys([*base, *main, *mine, *result]):
        b, m, i, r = base[line], main[line], mine[line], result[line]
        if m > b and r < m - max(0, b - i):
            found["lost_from_main"].append(line)
        if i > b and r < i - max(0, b - m):
            found["lost_from_mine"].append(line)
        if m < b and r > m + max(0, i - b):
            found["back_after_main_removed"].append(line)
        if i < b and r > i + max(0, m - b):
            found["back_after_mine_removed"].append(line)
        if r and not (b or m or i):
            found["in_none"].append(line)
    return {key: value for key, value in found.items() if value}


MARKER = re.compile(r"^(?:<{7}(?: .*)?|\|{7}(?: .*)?|>{7}(?: .*)?|={7})$")


def find_markers(texts: dict[str, str | None]) -> list[int]:
    """合併結果中還留著衝突標記的行號；合併前的版本本來就有的行不算。"""
    known = {line.rstrip() for side in SIDES for line in (texts[side] or "").split("\n") if MARKER.match(line.rstrip())}
    return [number for number, line in enumerate((texts["result"] or "").split("\n"), 1) if MARKER.match(line.rstrip()) and line.rstrip() not in known]


def both_item(path: str, row: dict, normal: dict[str, str | None], marked: bool) -> dict:
    texts = {version: unit.text.strip("\n") if unit else None for version, unit in row["units"].items()}
    item = {"path": path, "kind": row["kind"], "unit": row["name"], "main_change": change_of(normal["base"], normal["main"]), "mine_change": change_of(normal["base"], normal["mine"]),
            "fingerprint": fingerprint(normal["base"], normal["main"], normal["mine"])}
    if row.get("rename"):
        item["rename"] = row["rename"]
    if marked:
        item["result_is"] = "還有衝突標記，尚未解完"
    else:
        item["result_is"] = ("刪除" if normal["result"] is None else "和 main 相同" if normal["result"] == normal["main"] else "和我的相同" if normal["result"] == normal["mine"]
                             else "和共同祖先相同" if normal["result"] == normal["base"] else "合併後的內容")
        item["result_fingerprint"] = fingerprint(normal["result"])
        item["line_check"] = line_check(texts, path)
    if all(text is None or text.count("\n") < FULL_TEXT_LINES for text in texts.values()):
        item["texts"] = texts
    else:
        item["diffs"] = {"main": diff_text(texts["base"], texts["main"], ("共同祖先", "main")), "mine": diff_text(texts["base"], texts["mine"], ("共同祖先", "我的")),
                         "result": diff_text(texts["main"], texts["result"], ("main", "合併結果"))}
    return item


class Comparison:
    """逐檔累積比對結果。"""

    def __init__(self, ci: dict[str, str]) -> None:
        self.ci = ci
        self.installed: list[str] = []
        self.problems: list[dict] = []
        self.markers: list[dict] = []
        self.both: list[dict] = []
        self.mine_only: list[dict] = []
        self.main_only: dict[str, list[str]] = {}
        self.same_change: list[dict] = []
        self.renames: list[dict] = []
        self.relocated: list[dict] = []
        self.whole_files: list[dict] = []
        self.untouched = 0
        self.main_rules_changed: list[dict] = []
        self.my_rules: set[tuple[str, str]] = set()
        self.touched_steps: list[dict] = []
        self.lost_files: dict[str, str] = {}
        self.extra_files: dict[str, str] = {}

    def add_file(self, paths: dict[str, str | None], texts: dict[str, str | None]) -> None:
        path = next(paths[version] for version in ("result", "main", "mine", "base") if paths[version])
        if all(text is None for text in texts.values()):
            return
        if path in self.ci and self.is_installed(path, texts):
            self.installed.append(path)
            return
        markers = find_markers(texts)
        if markers:
            self.markers.append({"path": path, "lines": markers})
        units, why = split_versions(path, texts)
        if why:
            self.whole_files.append({"path": path, "reason": why})
        bad = []
        for row in align(units):
            normal = {version: norm(unit.text, path) if unit else None for version, unit in row["units"].items()}
            category, expected = classify(normal["base"], normal["main"], normal["mine"])
            self.renames += [{"path": path, "by": "別人" if side == "main" else "我", **rename} for side, rename in row.get("rename", {}).items()]
            if category == "both":
                self.both.append(both_item(path, row, normal, bool(markers)))
            elif markers:
                continue
            elif normal["result"] != expected:
                bad.append((row, normal, category, expected))
            elif category == "untouched":
                self.untouched += 1
                continue
            else:
                self.add_clean(path, row, normal, category)
            self.note_main_change(path, paths["main"], row, normal, category)
        self.add_problems(path, bad)
        # 以下供 pair_relocated 判斷整個檔案是不是被搬走
        if texts["result"] is None and texts["base"] is None and texts["main"] is None:
            self.lost_files[path] = norm(texts["mine"], path)
        elif texts["result"] is not None and all(texts[side] is None for side in SIDES):
            self.extra_files[norm(texts["result"], path)] = path

    def is_installed(self, path: str, texts: dict[str, str | None]) -> bool:
        """這次由 install-ci 寫入或更新的檔案：結果就是 plugin 的版本，而 main 沒有改過、和我合併前的不同。"""
        base, main, mine, result = (norm(texts[version], path) for version in VERSIONS)
        return result == norm(self.ci[path], path) and main == base and result != mine

    def add_clean(self, path: str, row: dict, normal: dict, category: str) -> None:
        change = "改名" if row.get("rename") else change_of(normal["base"], normal["result"])
        if category == "main_only":
            self.main_only.setdefault(path, []).append(f"{change} {row['kind']}：{row['name']}")
            return
        item = {"path": path, "kind": row["kind"], "unit": row["name"], "change": change, "fingerprint": fingerprint(normal["base"], normal["main"], normal["mine"])}
        if category == "same_change":
            self.same_change.append(item)
            return
        if row.get("rename"):
            item["renamed_from"] = row["rename"]["mine"]["from"]
        if row["kind"] in (RULE, PATTERN) and change != "新增":
            item |= {"before": row["units"]["base"].text.strip("\n"), "after": row["units"]["result"].text.strip("\n") if row["units"]["result"] else None}
        self.mine_only.append(item)

    def note_main_change(self, path: str, main_path: str | None, row: dict, normal: dict, category: str) -> None:
        """main 上的 Rule、句型、step 與合併結果不同的，記下來算條數與影響。"""
        unit = row["units"]["main"]
        if unit is None or normal["result"] == normal["main"]:
            return
        if row["kind"] == RULE:
            self.main_rules_changed.append({"path": path, "rule": row["names"]["main"][1], "category": category, "main_path": main_path})
            if category in ("mine_only", "both"):
                self.my_rules.add((main_path, row["names"]["main"][1]))
        elif unit.exprs:
            if row["kind"] == SHARED and not any(part not in pieces(normal["result"], path) for part in pieces(normal["main"], path)):
                return  # 只新增欄位或方法，不影響既有的句型
            self.touched_steps += [{"expr": expr, "path": path, "main_path": main_path, "kind": row["kind"]} for expr in unit.exprs]

    def add_problems(self, path: str, bad: list[tuple]) -> None:
        """合併結果少一條、又多一條很像的 Rule：是名稱被改了，只列一項。"""
        rules = {index: item for index, item in enumerate(bad) if item[0]["kind"] == RULE}
        missing = {index: row["units"][SOURCE_OF[category]] for index, (row, normal, category, expected) in rules.items() if normal["result"] is None and expected is not None}
        extra = {index: row["units"]["result"] for index, (row, normal, category, expected) in rules.items() if category == "untouched" and normal["base"] is None and not row.get("stale")}
        pairs = pair_renames(missing, extra)
        skip = {new for new, _ in pairs.values()}
        for index, (row, normal, category, expected) in enumerate(bad):
            if index in skip:
                continue
            want, got = row["units"][SOURCE_OF[category]], row["units"]["result"]
            reason = row.get("stale") or reason_of(category, normal["base"], expected, normal["result"])
            if index in pairs:
                got = extra[pairs[index][0]]
                reason = f"合併結果把名稱改成「{bad[pairs[index][0]][0]['name']}」（相似度 {pairs[index][1]}），兩邊都沒有這個改法"
            owner = "我" if category == "mine_only" else "不明" if category == "untouched" and normal["base"] is None else "別人"
            item = {"path": path, "kind": row["kind"], "unit": row["name"], "owner": owner, "reason": reason,
                    "fingerprint": fingerprint(expected, norm(got.text, path) if got else None),
                    "diff": diff_text(want.text if want else None, got.text if got else None, ("應有的內容", "合併結果"))}
            if row.get("rename"):
                item["rename"] = row["rename"]
            self.problems.append(item)

    def pair_relocated(self) -> None:
        """我新增的檔案跟著別人改名的資料夾搬走：內容完全相同就不算遺失。"""
        self.relocated = [{"from": path, "to": self.extra_files[text]} for path, text in self.lost_files.items() if text in self.extra_files]
        moved = {path for entry in self.relocated for path in entry.values()}
        self.problems = [item for item in self.problems if item["path"] not in moved]


# ---------- 受影響的 Rule ----------

STEP_LINE = re.compile(r"^\s*(?:Given|When|Then|And|But|\*|假如|假設|假设|假定|當|当|那麼|那么|並且|而且|并且|同時|同时|但是)\s*(\S.*?)\s*$")


def expression_regex(expr: str, kind: str, suffix: str) -> re.Pattern | None:
    """句型轉成比對 feature 步驟的正規表示式；看不懂時是 None。"""
    literal = re.fullmatch(r"/(.*)/[a-z]*", expr, re.S)
    if literal or (kind != PATTERN and (expr.startswith("^") or expr.endswith("$"))):
        try:
            return re.compile(literal.group(1) if literal else expr)
        except re.error:
            return None
    # 只有 cucumber expression 有跳脫字元、選填文字 (s) 與擇一 a/b
    extra = r"|\\(.)|\(([^()]*)\)|(?<!\S)([^\s/{}()\\]+(?:/[^\s/{}()\\]+)+)(?!\S)" if kind != PATTERN and suffix not in PYTHON else "|(?!)()()()"
    out, pos = "", 0
    for match in re.finditer(r"\{[^{}]*\}" + extra, expr):
        out += re.escape(expr[pos:match.start()])
        pos = match.end()
        escaped, optional, choices = match.groups()
        if escaped is not None:
            out += re.escape(escaped)
        elif optional is not None:
            out += f"(?:{re.escape(optional)})?"
        elif choices is not None:
            out += "(?:" + "|".join(re.escape(item) for item in choices.split("/")) + ")"
        elif expr[max(0, match.start() - 1):match.start()] == '"' and expr[pos:pos + 1] == '"':
            out += r'[^"]*'
        else:
            out += r'(?:"[^"]*"|\'[^\']*\'|<[^>]+>|\S+)'
    return re.compile("^" + out + re.escape(expr[pos:]) + "$")


def step_endpoints(path: str, dsl_texts: dict[str, str]) -> list[str]:
    """step 檔屬於哪個端點：先看各端點 dsl.md 列出的 step 檔，重複時看路徑中最後出現的端點資料夾名稱；都看不出來時是全部端點。"""
    listed = [name for name, text in dsl_texts.items() if any(f"/{path}".endswith(f"/{file}") for file in re.findall(r"`([^`\s]+\.\w+)`", text))]
    named = [part for part in PurePosixPath(path).parts if part in dsl_texts]
    if named and (not listed or named[-1] in listed):
        return [named[-1]]
    return listed or list(dsl_texts)


def find_impact(touched: list[dict], rules: dict[tuple[str, str, str], list[str]], mine: set[tuple[str, str]], dsl_texts: dict[str, str], features: str, notes: list[str]) -> list[dict]:
    """合併後和 main 不同的既有句型或 step，以及用到它的別人的 Rule。"""
    groups: dict[tuple, dict] = {}
    for item in touched:
        pattern = expression_regex(item["expr"], item["kind"], PurePosixPath(item["path"]).suffix.lower())
        if pattern is None:
            notes.append(f"{item['path']} 的句型「{item['expr']}」無法轉成比對步驟的格式，沒有列出用到它的 Rule，請自行搜尋 feature。")
            continue
        ends = [PurePosixPath(item["main_path"]).parent.name] if item["kind"] == PATTERN else step_endpoints(item["main_path"], dsl_texts)
        group = groups.setdefault((tuple(ends), re.sub(r"\{[^{}]*\}", "{}", item["expr"])), {"expression": item["expr"], "endpoints": ends, "changed_in": [], "count": 0, "rules": {}})
        source = f"{item['path']}（{item['kind']}）"
        if source in group["changed_in"]:
            continue
        group["changed_in"].append(source)
        for (path, _, name), steps in rules.items():
            if (path, name) in mine or not any(path.startswith(f"{features}/{end}/") for end in ends) or name in group["rules"].get(path, []):
                continue
            if any(pattern.search(step) for step in steps):
                group["rules"].setdefault(path, []).append(name)
                group["count"] += 1
    return sorted(groups.values(), key=lambda group: -group["count"])


# ---------- 資料庫遷移檔 ----------

NAME_PART = r"(?:`[^`]+`|\"[^\"]+\"|\[[^\]]+\]|[\w$#{}]+)"
TABLE = rf"({NAME_PART}(?:\s*\.\s*{NAME_PART})*)"
TABLE_ACTIONS = [
    ("建立", rf"\bCREATE\s+(?:\w+\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?{TABLE}"),
    ("修改", rf"\bALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?{TABLE}"),
    ("刪除", rf"\bDROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?{TABLE}"),
    ("改名", rf"\bRENAME\s+TABLE\s+{TABLE}"),
    ("建立索引", rf"\bINDEX\s+(?:CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?(?:{NAME_PART}\s+)?ON\s+(?:ONLY\s+)?{TABLE}"),
    ("寫入資料", rf"\b(?:INSERT\s+(?:IGNORE\s+)?INTO|REPLACE\s+INTO|MERGE\s+INTO)\s+{TABLE}"),
    ("改資料", rf"\bUPDATE\s+{TABLE}\s+(?:(?:AS\s+)?\w+\s+)?SET\b"),
    ("刪資料", rf"\b(?:DELETE\s+FROM|TRUNCATE(?:\s+TABLE)?)\s+{TABLE}"),
    ("參照", rf"\bREFERENCES\s+{TABLE}"),
]
VERSIONED = re.compile(r"^[VB](\d+(?:[._]\d+)*)__.+\.sql$")


def is_migration(path: str) -> bool:
    pure = PurePosixPath(path)
    return pure.suffix.lower() == ".sql" and (bool(re.match(r"^(?:[VUB]\d[\d._]*|R)__", pure.name)) or any(part.lower() in ("migration", "migrations", "migrate") for part in pure.parts[:-1]))


def tables_in(sql: str) -> dict[str, list[str]]:
    """SQL 動到的表 {表名: [動作]}；表名不含 schema 與引號。"""
    plain = re.sub(r"/\*.*?\*/|--[^\n]*|(?m:^[ \t]*#[^\n]*)", " ", sql, flags=re.S)
    plain = re.sub(r"'(?:[^'\\]|\\.|'')*'", "''", plain)
    found: dict[str, list[str]] = {}
    for action, pattern in TABLE_ACTIONS:
        for match in re.finditer(pattern, plain, re.I):
            name = re.findall(NAME_PART, match.group(1))[-1].strip('`"[]').lower()
            if action not in found.setdefault(name, []):
                found[name].append(action)
    return found


def flyway_version(path: str) -> tuple[int, ...] | None:
    match = VERSIONED.match(PurePosixPath(path).name)
    if not match:
        return None
    numbers = [int(part) for part in re.split(r"[._]", match.group(1))]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


def check_migrations(texts: dict[str, dict[str, str]], result_files: set[str], in_merge: list[str]) -> dict:
    """兩邊新增的遷移檔（{main 或 mine: {路徑: 內容}}）有沒有改到同一張表、版號有沒有重複、我的版號（含合併時才新增的 in_merge）有沒有比 main 新增的舊。"""
    used = {side: {path: tables_in(text) for path, text in files.items()} for side, files in texts.items()}
    names = [{name for tables in used[side].values() for name in tables} for side in ("main", "mine")]
    same = []
    for table in sorted(names[0] & names[1]):
        sides = {side: {path: tables[table] for path, tables in sorted(files.items()) if table in tables} for side, files in used.items()}
        if any(action != "參照" for files in sides.values() for actions in files.values() for action in actions):
            same.append({"table": table, **sides, "fingerprint": fingerprint(table, *sides["main"], *sides["mine"])})
    groups: dict[tuple, list[str]] = {}
    for path in result_files:
        version = flyway_version(path)
        if version is not None:
            groups.setdefault((str(PurePosixPath(path).parent), PurePosixPath(path).name[0], version), []).append(path)
    versions = {side: [(flyway_version(path), path) for path in sorted(files) if flyway_version(path) is not None] for side, files in {**texts, "mine": [*texts["mine"], *in_merge]}.items()}
    newest = max(versions["main"], default=None)
    older = [{"mine": path, "main": newest[1]} for version, path in versions["mine"] if newest and version < newest[0]]
    return {"added_by_main": sorted(texts["main"]), "added_by_mine": sorted(texts["mine"]), "added_in_merge": in_merge, "same_table": same,
            "duplicate_versions": [sorted(paths) for _, paths in sorted(groups.items()) if len(paths) > 1], "older_than_main": older}


# ---------- 流程 ----------

def resolve_versions(root: Path, plans_rel: str, args: argparse.Namespace, notes: list[str]) -> tuple[str, str, str]:
    """(我的 commit, main 的 commit, 怎麼決定的)。"""
    def commit(ref: str, option: str) -> str:
        found = plan_git.commit_of(root, ref)
        if not found:
            raise CompareError(f"{option} 的 {ref} 不是這個倉庫的 commit。請用 git log 確認 commit，遠端的 commit 要先 git fetch。")
        return found

    given = (commit(args.mine, "--mine") if args.mine else None, commit(args.main, "--main") if args.main else None)
    if all(given):
        return given[0], given[1], "由 --mine 與 --main 指定"
    head = commit(args.ref or "HEAD", "--ref" if args.ref else "HEAD")
    try:
        rebase = None if args.ref else pending_rebase(root, plans_rel)
    except ReviewError as error:
        raise CompareError(str(error))
    if rebase and rebase["state"] == STOPPED:
        raise CompareError(f"rebase 還停在衝突，現在的內容不是合併結果。請{CONTINUE}，再重新比對。")
    tips = [item for item in (plan_git.commit_of(root, ref) for ref in plan_git.main_refs(root)) if item]
    merging = None if args.ref else plan_git.merge_head(root)
    parents = git(root, "rev-list", "--parents", "-n", "1", head).decode("ascii").split()[1:]
    working_on_main = bool(tips) and not args.ref and plan_git.on_main(root)
    if rebase:
        mine, main, how = rebase["mine"], rebase["main"], f"已經 rebase、還沒交付：mine 取壓縮之前最後的 commit（{rebase['backup']}），main 取 rebase 到的 commit"
    elif merging and working_on_main:
        mine, main, how = merging, head, "合併進行中，而且目前在 main 上：mine 取 MERGE_HEAD，main 取 HEAD"
    elif merging:
        mine, main, how = head, merging, "合併進行中：mine 取 HEAD，main 取 MERGE_HEAD"
    elif len(parents) > 2:
        raise CompareError(f"{head[:8]} 一次合併了 {len(parents)} 個分支，無法判斷哪個是 main。請以 --mine 與 --main 指定。")
    elif len(parents) == 2 and (working_on_main or head in tips):
        main, mine, how = *parents, f"{head[:8]} 是 main 上的合併 commit：main 取第一個 parent，mine 取第二個"
    elif len(parents) == 2:
        mine, main, how = *parents, f"{head[:8]} 是合併 commit：mine 取第一個 parent，main 取第二個"
    else:
        tip = plan_git.newest(root, tips)
        if not tip:
            raise CompareError("目前沒有進行中的合併，也找不到 main。請以 --mine 與 --main 指定 commit。")
        if not plan_git.is_ancestor(root, tip, head):
            raise CompareError(f"main 的 {tip[:8]} 還沒有併入目前的分支。請先合併 main 並解完衝突再執行，或以 --mine 與 --main 指定 commit。")
        mine, main, how = head, tip, "main 沒有尚未併入的內容：mine 取 HEAD，main 取 main 最新的 commit"
        earlier = git(root, "rev-list", "--merges", "--first-parent", "-n", "1", f"{tip}..{head}").decode("ascii").strip()
        if earlier:
            notes.append(f"之前的合併 {earlier[:8]} 不在這次比對的範圍。要檢查它，請加上 --mine {earlier[:8]}^1 --main {earlier[:8]}^2。")
    if tips and not any(given) and not any(plan_git.is_ancestor(root, main, tip) for tip in tips):
        notes.append(f"當成 main 的 {main[:8]} 不在 main 的歷史上，可能併入的是別的分支。不對時請以 --mine 與 --main 指定。")
    return given[0] or mine, given[1] or main, how


def map_files(changed: set[str], renames: dict[str, dict[str, str]], trees: dict[str, set[str]], in_result, notes: list[str]) -> tuple[list[dict], list[dict]]:
    """每個檔案在四個版本的路徑；某一邊改名的檔案對到原本的檔案。另外回傳沒有照著改名的問題。"""
    files, problems, done = [], [], set()
    for old in sorted({*renames["main"], *renames["mine"]}):
        new = {side: renames[side].get(old) for side in ("main", "mine")}
        target = new["main"] or new["mine"]
        if new["main"] and new["mine"] and new["main"] != new["mine"]:
            notes.append(f"{old} 兩邊改成不同的名稱（main 是 {new['main']}，我是 {new['mine']}），各自當成新檔案比對，請確認只留一個。")
            continue
        if any(new[side] is None and target in trees[side] for side in new):
            continue
        paths = {"base": old, **{side: new[side] or (old if old in trees[side] else None) for side in new}}
        paths["result"] = next((path for path in (target, old) if in_result(path)), None)
        owner = "別人" if new["main"] else "我"
        if in_result(old) and old.lower() != target.lower():
            problems.append({"path": old, "kind": WHOLE, "unit": "（檔名）", "owner": owner, "fingerprint": fingerprint(old, target, paths["result"]), "diff": [],
                             "reason": f"{owner}把檔案改名為 {target}，合併結果" + ("還是舊的名稱" if paths["result"] == old else "還留著舊的檔案")})
        files.append(paths)
        done |= {old, target}
    files += [{version: path for version in VERSIONS} for path in sorted(changed - done)]
    return files, problems


def check_others_plan(path: str, texts: dict[str, str | None]) -> dict | None:
    """別人的 plan 資料夾必須和 main 一模一樣（只忽略換行符號）。"""
    if texts["result"] == texts["main"]:
        return None
    change = "這個檔案不見了" if texts["result"] is None else "多出這個檔案" if texts["main"] is None else "內容和 main 不同"
    source = "是我的分支改的" if texts["mine"] != texts["base"] and texts["result"] == texts["mine"] else "是合併時改的"
    return {"path": path, "reason": f"別人的 plan：{change}，{source}", "diff": diff_text(texts["main"], texts["result"], ("main", "合併結果"))}


def find_own_plans(wanted: str | None, folders: dict[str, set[str]], plans: str, notes: list[str]) -> list[str]:
    """自己的 plan 資料夾名稱；folders 是各版本與工作目錄（work）中有異動的 plan 資料夾。"""
    named = {Path(wanted).name} if wanted else set()
    if not named <= set().union(*folders.values()):
        raise CompareError(f"{plans} 裡沒有 {Path(wanted).name}。--plan 請寫自己的 plan 資料夾名稱，例如 20261212-093000-ranking。")
    known = folders["main"] | folders["base"]
    own = sorted(named | ((folders["mine"] | folders["work"]) - known))
    if not own:
        notes.append("找不到自己的 plan（main 上沒有的 plan 資料夾），所有 plan 資料夾都當成別人的。plan 已經併入 main 時，請以 --plan 指定。")
    elif len(own) > 1:
        notes.append(f"我的分支有 {len(own)} 個 main 上沒有的 plan（{'、'.join(own)}），都當成自己的。其中有同事的 plan 時，請等它先併入 main。")
    return own


def compare(root: Path, specs_rel: str, args: argparse.Namespace) -> dict:
    notes: list[str] = []
    mine, main, how = resolve_versions(root, f"{specs_rel}/plans" if specs_rel else "plans", args, notes)
    ref = plan_git.commit_of(root, args.ref) if args.ref else None
    bases = merge_bases(root, main, mine)
    if len(bases) > 1:
        notes.append(f"main 與我的分支有 {len(bases)} 個共同祖先（{'、'.join(item[:8] for item in bases)}），以第一個為準，分類可能和 git 合併時不同。")
    base = bases[0]
    commits = {"base": base, "main": main, "mine": mine, "result": ref}
    with ThreadPoolExecutor() as pool:
        jobs = {f"tree_{version}": pool.submit(list_tree, root, commit) for version, commit in commits.items() if commit}
        jobs |= {"main": pool.submit(side_changes, root, base, main), "mine": pool.submit(side_changes, root, base, mine), "result": pool.submit(result_changes, root, main, ref)}
        jobs["unmerged"] = pool.submit(git, root, "ls-files", "-u", "-z")
        done = {name: job.result() for name, job in jobs.items()}
    trees = {side: done[f"tree_{side}"] for side in SIDES}
    changed = done["main"][0] | done["mine"][0] | done["result"]

    def in_result(path: str) -> bool:
        return path in done["tree_result"] if ref else os.path.lexists(root / path) and not (root / path).is_dir()

    prefix = f"{specs_rel}/" if specs_rel else ""
    plans, features, truth = f"{prefix}plans/", f"{prefix}truth/features", f"{prefix}truth/"

    def plan_of(path: str) -> str | None:
        rest = path.removeprefix(plans)
        return rest.split("/", 1)[0] if path != rest and "/" in rest else None

    folders = {version: {plan_of(path) for path in paths} - {None} for version, paths in (*trees.items(), ("work", changed))}
    own = find_own_plans(args.plan, folders, plans, notes)
    others_changed = sorted(path for path in changed if plan_of(path) and plan_of(path) not in own)
    own_changed = {path for path in changed if plan_of(path) in own}
    closed = set(own[:-1])  # 分支上先前的 plan 已結案，唯讀
    regenerate = sorted(path for path in changed - set(others_changed) if PurePosixPath(path).name in GENERATED and plan_of(path) not in closed and (in_result(path) or path in trees["main"]))

    def special(path: str) -> bool:
        return plan_of(path) is not None or PurePosixPath(path).name in GENERATED

    renames = {side: {old: new for old, new in done[side][1].items() if not special(old) and not special(new)} for side in ("main", "mine")}
    files, name_problems = map_files({path for path in changed if not special(path)}, renames, trees, in_result, notes)
    added = {side: {path for path in done[side][0] & (trees[side] - trees["base"]) if is_migration(path) and path not in renames[side].values()} for side in ("main", "mine")}
    main_features = sorted(path for path in trees["main"] if path.startswith(f"{features}/") and (path.endswith(".feature") or path.endswith("/dsl.md")))
    markers_only = sorted(own_changed | set(regenerate))

    wanted = {(commits[version], paths[version]) for paths in files for version in VERSIONS if commits[version] and paths[version]}
    wanted |= {(commits[version], path) for path in [*others_changed, *markers_only] for version in VERSIONS if commits[version]}
    wanted |= {(main, path) for path in main_features}
    blobs = read_blobs(root, wanted)

    def load(version: str, path: str | None) -> str | None:
        if path is None:
            return None
        return decode(blobs.get((commits[version], path)) if commits[version] else read_worktree(root, path))

    found = Comparison(ci_files(root, f"{prefix}plans"))
    found.problems += name_problems
    for paths in files:
        found.add_file(paths, {version: load(version, paths[version]) for version in VERSIONS})
    found.pair_relocated()
    others_plans = [item for item in (check_others_plan(path, {version: load(version, path) for version in VERSIONS}) for path in others_changed) if item]
    # 工作目錄中只有時間戳記不同的檔案也會列在 done["result"]，內容相同就不用重新產生
    regenerate = [path for path in regenerate if path in done["main"][0] | done["mine"][0] or load("result", path) != load("main", path)]
    for path in markers_only:
        lines = find_markers({version: load(version, path) for version in VERSIONS})
        found.markers += [{"path": path, "lines": lines}] if lines else []

    rules: dict[tuple[str, str, str], list[str]] = {}
    dsl_texts: dict[str, str] = {}
    for path in main_features:
        text = load("main", path) or ""
        if path.endswith("/dsl.md"):
            dsl_texts[PurePosixPath(path).parent.name] = text
            continue
        for (kind, name), unit in split_feature(text).items():
            rules[(path, kind, name)] = [match.group(1) for match in map(STEP_LINE.match, unit.text.split("\n")) if match]
    total = sum(kind == RULE for _, kind, _ in rules)
    changed_rules = [item for item in found.main_rules_changed if item["main_path"].startswith(f"{features}/")]
    result_files = (trees["main"] - changed) | {path for path in changed if in_result(path)}
    migrations = check_migrations({side: {path: load(side, path) or "" for path in paths} for side, paths in added.items()}, result_files,
                                  sorted(path for path in result_files - trees["main"] - trees["mine"] if is_migration(path)))
    impact = find_impact(found.touched_steps, rules, found.my_rules, dsl_texts, features, notes)
    unmerged = sorted({item.split("\t", 1)[1] for item in zero_list(done["unmerged"])}) if not ref else []
    if unmerged:
        notes.append(f"git 還有 {len(unmerged)} 個檔案標示為衝突未解（unmerged）。確認解完後請 git add。")

    blocked = bool(found.problems or found.markers or others_plans or migrations["duplicate_versions"])
    return {
        "ok": not blocked,
        "versions": {"base": base, "main": main, "mine": mine, "result": ref or "工作目錄", "how": how, "main_has_new": base != main},
        "own_plans": own,
        "summary": {
            "main_rules": total, "main_rules_untouched": total - len(changed_rules),
            "problems": len(found.problems), "problems_by_owner": dict(Counter(item["owner"] for item in found.problems)),
            "conflict_markers": len(found.markers), "others_plans": len(others_plans),
            "both": len(found.both), "both_rules": sum(item["kind"] == RULE for item in found.both), "both_with_line_issues": sum(bool(item.get("line_check", True)) for item in found.both),
            "mine_only": len(found.mine_only), "mine_only_rules": sum(item["kind"] == RULE for item in found.mine_only),
            "main_only": sum(map(len, found.main_only.values())), "same_change": len(found.same_change),
            "untouched_in_changed_files": found.untouched, "files_compared": len(files),
        },
        "main_rules_changed": [{"path": item["path"], "rule": item["rule"], "category": item["category"]} for item in changed_rules],
        "problems": found.problems, "conflict_markers": found.markers, "unmerged": unmerged, "others_plans": others_plans,
        "both": found.both, "mine_only": found.mine_only, "main_only": found.main_only, "same_change": found.same_change,
        "renames": found.renames, "relocated": found.relocated, "impact": impact, "migrations": migrations,
        "regenerate": regenerate, "whole_files": found.whole_files, "installed": found.installed, "warnings": notes,
    }


def brief(result: dict) -> dict:
    """去掉原文與差異，只留判斷要看哪裡需要的欄位。"""
    heavy = {"texts", "diffs", "diff", "before", "after"}
    slim = {key: [{name: part for name, part in item.items() if name not in heavy} for item in result[key]] for key in ("problems", "both", "mine_only", "others_plans")}
    return {**result, **slim, "main_only": {path: len(units) for path, units in result["main_only"].items()}}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="比對共同祖先、main、我的、合併結果四個版本，找出不該動卻動到的內容；不修改任何檔案。")
    parser.add_argument("specs", help="specs 資料夾的路徑，例如 specs")
    parser.add_argument("--mine", help="我合併前的 commit；省略時合併進行中取 HEAD，rebase 還沒交付時取壓縮之前最後的 commit，已 commit 的合併取第一個 parent")
    parser.add_argument("--main", help="併入的 main commit；省略時合併進行中取 MERGE_HEAD，rebase 還沒交付時取 rebase 到的 commit，已 commit 的合併取第二個 parent")
    parser.add_argument("--ref", help="合併結果的 commit；省略時看工作目錄")
    parser.add_argument("--out", help="把完整結果寫進這個檔案（放在專案以外），stdout 只印不含原文與差異的精簡版；省略時 stdout 印完整結果")
    parser.add_argument("--plan", help="自己的 plan 資料夾；我的分支有而 main 沒有的 plan 一律算自己的，plan 已經併入 main 時才需要指定")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    specs = Path(args.specs)
    if not specs.is_dir():
        print(f"錯誤：找不到 specs 資料夾 {specs}。請在專案根目錄執行，並傳入 specs 的路徑，例如 specs", file=sys.stderr)
        return 2
    try:
        root, specs_rel = plan_git.locate(specs)
        result = compare(root, specs_rel, args)
    except (CompareError, plan_git.GitError) as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        result = brief(result) | {"full": args.out}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
