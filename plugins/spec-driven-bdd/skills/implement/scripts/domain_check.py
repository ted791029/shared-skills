# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""主圖檢查：把產品原始碼當文字（去掉註解、匯入與轉匯出的行，不認程式語言），比對 specs/truth/domain/ 主圖的類別與操作。
擋下（exit 1）：主圖的類別在程式中沒有同名的宣告、類別的操作在宣告它（或實作它）的檔案中沒有同名的名稱（忽略大小寫與底線）、
空殼（宣告檔以外沒有同名的字、也沒有以這個名稱結尾的識別字，而且宣告行往上追的父型別與宣告檔都沒有提到它在主圖上實作的介面）、
依賴線 A → B（主圖的 ..>、-->、*--、*-->、o--、o-->，同一對類別只算一次）在 A 的宣告檔看不到：檔案中沒有 B 的名稱，
也沒有引用 B 的宣告行往上追的父型別（B 明確宣告實作或繼承的介面）；依賴線只擋 A 列在這個 plan 的 tasks.md 主圖錨點中的類別，
其他類別的依賴線與 B 在程式中找不到宣告的依賴線只列出。
主圖上標 «C# Adaptee» 的類別由第三方提供：不查它的宣告、操作與空殼，改查依賴它（或繼承它）的類別 A，A 的宣告檔沒有它的名稱（匯入的行不算）
就以依賴線 A → B 擋下，不論 A 是否在這個 plan 的主圖錨點中；第三方的實際名稱和主圖不同時照別名表，別名有前綴（例如 套件.類別）時比對最後一段。
只列出不擋：主圖的實作線在程式中看不到。名稱以所有 plan.md「主圖名稱的別名」表（| 主圖名稱 | 端點 | 程式名稱 | 理由 |）列出的別名為準；
記在進行中 plan 的 技術項.md、修正給 domain-design（改主圖）或 system-analysis（補別名表）的項目在實作階段只列為待改圖，交付階段照樣擋下。
沒有主圖時略過並回報 ok。每次在實作階段以同一個範圍檢查失敗就累計一次（記在 plan 資料夾的 .check-rounds.json），第 3 次失敗回報已達兩輪修正上限。"""

import argparse
import collections
import json
import re
import subprocess
import sys
from pathlib import Path

ROUND_FILE = ".check-rounds.json"
ROUND_LIMIT = 3  # 第一次失敗 + 兩輪修正後仍失敗
DECL = r"\b(?:class|interface|enum|type|struct|trait|record|protocol|object|module|def|func|fun|typealias)\s+(?:\([^)]*\)\s*)?"
CLASS_HEAD = re.compile(r"^\s*(?:abstract\s+)?(?:class|interface|enum)\s+(\w+)")
THIRD_PARTY = re.compile(r"(?:<<|«)\s*C\d+(?:\s*、\s*C\d+)*\s+Adaptee\s*(?:>>|»)")
MEMBER = re.compile(r"^\s+(?:\{(?:abstract|static)\}\s*)?([+\-#~])?\s*(\w+)\s*\(")
DEPENDENCY_KINDS = ("..>", "-->", "*--", "*-->", "o--", "o-->")
RECORDED_LINE = re.compile(r"`([A-Za-z_]\w*)\s*(?:-->|\.\.>|→|\*-->?|o-->?)\s*([A-Za-z_]\w*)`")
RELATION = re.compile(r"^\s*(\w+)\s+(?:\"[^\"]*\"\s+)?(<\|\.\.|<\|--|\.\.\|>|--\|>|\.\.>|-->|\*--|\*-->|o--|o-->|--)\s+(?:\"[^\"]*\"\s+)?(\w+)")
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e|testing|test-data|fixtures|test-fixtures)/|[._-](test|spec)\.[a-z]+$|Tests?\.(java|kt|cs|swift)$|(^|/)test_[^/]*\.py$|_test\.(go|py)$", re.I)
NON_CODE = re.compile(r"\.(css|scss|sass|less|json|html?|md|lock|svg|png|jpe?g|gif|webp|ico|woff2?|ttf|otf|eot|xml|ya?ml|sql|txt|properties|env|toml|ini|cfg|conf|map|dbml|puml|mmd|csv|sh|ps1|bat)$|(^|/)\.", re.I)
SKIP_DIRS = {"node_modules", ".venv", "venv", "target", "build", "dist", ".git", "vendor", "bin", "obj", "__pycache__", ".output"}
TREE_PREFIX = re.compile(r"^([\s│├└─┬┼|`+\\-]*)(\S.*)$")


class Abort(Exception):
    pass


def find_diagram(truth_dir: Path) -> Path | None:
    domain = truth_dir / "domain"
    if not domain.is_dir():
        return None
    for arch in sorted(domain.glob("*-architecture.json")):
        main = json.loads(arch.read_text(encoding="utf-8")).get("main")
        if main and (domain / main).is_file():
            return domain / main
    diagrams = sorted(domain.glob("*.puml"))
    if len(diagrams) > 1:
        raise Abort(f"specs/truth/domain/ 有 {len(diagrams)} 個 .puml 而沒有架構設定檔指出主圖：{[d.name for d in diagrams]}。請由 domain-design 補上架構設定檔的 main。")
    return diagrams[0] if diagrams else None


def parse_diagram(path: Path) -> tuple[dict[str, list[str]], list[tuple[str, str, str]]]:
    classes: dict[str, list[str]] = collections.OrderedDict()
    current = None
    lines = path.read_text(encoding="utf-8").splitlines()
    for line in lines:
        if line.strip().startswith("'"):
            continue
        if current is None:
            m = CLASS_HEAD.match(line)
            if m and line.rstrip().endswith("{"):
                current = m[1]
                classes[current] = []
            elif m:
                classes.setdefault(m[1], [])
        elif line.strip().startswith("}"):
            current = None
        else:
            m = MEMBER.match(line)
            if m and m[1] != "-" and m[2] not in classes[current]:
                classes[current].append(m[2])
    relations = []
    for line in lines:
        m = RELATION.match(line)
        if m and m[1] in classes and m[3] in classes:
            relations.append((m[1], m[2], m[3]))
    return classes, list(dict.fromkeys(relations))


def third_party_classes(path: Path) -> set[str]:
    """主圖上標 «C# Adaptee» 的類別：Adapter 轉接的第三方，專案自己不實作。"""
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = CLASS_HEAD.match(line)
        if m and THIRD_PARTY.search(line):
            found.add(m[1])
    return found


def plan_with_source(plans_dir: Path, plan: str) -> Path:
    """原始碼段取自指定的 plan；它沒有 plan.md（技術修正 plan）時取最新的、有 plan.md 的 plan。"""
    own = plans_dir / plan / "plan.md"
    if own.is_file():
        return own
    candidates = sorted(p for p in plans_dir.glob("*/plan.md"))
    if not candidates:
        raise Abort("找不到任何 plan.md，無法取得原始碼目錄。請先由 system-analysis 產出 plan.md。")
    return candidates[-1]


def source_roots(plan_md: Path) -> list[str]:
    """plan.md「原始碼（repo 根目錄）」目錄樹的頂層目錄。"""
    text = plan_md.read_text(encoding="utf-8")
    block = re.search(r"#+\s*原始碼[^\n]*\n+```[^\n]*\n(.*?)```", text, re.S)
    if not block:
        raise Abort(f"{plan_md} 沒有「原始碼」段的目錄樹。請由 system-analysis 補上原始碼段。")
    roots = []
    for raw in block[1].splitlines():
        line = raw.split("#", 1)[0].rstrip()
        m = TREE_PREFIX.match(line)
        if not m or m[1]:
            continue  # 只取沒有縮排與樹狀符號的頂層項目
        name = m[2].strip().split()[0]
        top = name.split("/")[0]
        if "/" in name and top and top not in roots and top != "specs":
            roots.append(top)
    if not roots:
        raise Abort(f"{plan_md} 的原始碼目錄樹沒有頂層目錄（例如 apps/、src/）。")
    return roots


def list_files(root: Path, roots: list[str]) -> list[str]:
    files: list[str] = []
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "--", *roots], cwd=root,
                         capture_output=True, text=True, encoding="utf-8")
    if out.returncode == 0 and out.stdout.strip():
        files = [f for f in dict.fromkeys(out.stdout.split("\n")) if f]
    else:
        for top in roots:
            base = root / top
            if base.is_dir():
                for path in base.rglob("*"):
                    if path.is_file() and not SKIP_DIRS.intersection(path.relative_to(root).parts):
                        files.append(path.relative_to(root).as_posix())
    return [f for f in files if not SKIP_DIRS.intersection(f.split("/")) and not TEST_PATH.search(f) and (root / f).is_file()]


def strip_source(text: str) -> str:
    text = re.sub(r"/\*.*?\*/|\"\"\".*?\"\"\"|'''.*?'''|^=begin.*?^=end", lambda m: "\n" * m[0].count("\n"), text, flags=re.S | re.M)
    text = re.sub(r"(?m)(^|[ \t])(//|#|--(?=\s)).*$", "", text)
    text = re.sub(r"(?ms)^\s*import\s*\(.*?\)", "", text)  # Go 的 import 區塊
    text = re.sub(r"(?ms)^\s*(import|from|using|use|require|require_relative|package)(?=[\s{*'\"]).*?(;|['\"][^'\"\n]*['\"]\)?|$)", "", text)
    text = re.sub(r"(?ms)^\s*export\s+(type\s+)?(\{[^}]*\}|\*(\s+as\s+\w+)?)\s*from\s*['\"][^'\"]*['\"];?", "", text)
    return text


def norm(word: str) -> str:
    return word.replace("_", "").lower()


def snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def load_aliases(plans_dir: Path) -> dict[str, set[str]]:
    """所有 plan.md「主圖名稱的別名」中「| 主圖名稱 | 端點 | 程式名稱 | 理由 |」表的別名；同一個主圖名稱可在不同端點有不同別名。"""
    aliases: dict[str, set[str]] = collections.defaultdict(set)
    for plan_md in sorted(plans_dir.glob("*/plan.md")):
        in_table = False
        for line in plan_md.read_text(encoding="utf-8").splitlines():
            cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else None
            if cells and cells[0] == "主圖名稱":
                in_table = True
                continue
            if in_table and cells:
                if set(cells[0]) <= {"-", ":", " "}:
                    continue
                if len(cells) >= 3 and cells[0] and cells[2]:
                    aliases[cells[0]].add(cells[2])
            elif in_table:
                in_table = False
    return aliases


def recorded_items(plan_dir: Path) -> dict[str, str]:
    """技術項.md 中修正給 domain-design 或 system-analysis 的行：以反引號標出的名稱 → 該行原文。"""
    path = plan_dir / "技術項.md"
    if not path.is_file():
        return {}
    items = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("-") and ("修正：domain-design" in line or "修正：system-analysis" in line):
            for name in re.findall(r"`([A-Za-z_][\w.]*)`", line):
                items[name] = line.strip()[2:]
            for a, b in RECORDED_LINE.findall(line):
                items[f"{a} → {b}"] = line.strip()[2:]
    return items


def anchor_classes(text: str, classes: dict) -> list[str]:
    """tasks.md 文字中主圖錨點（`….puml › 類別、類別`）列出的主圖類別。"""
    names = []
    for anchor in re.findall(r"`[^`]*\.puml\s*›\s*([^`]+)`", text):
        for name in re.split(r"[、,，\s]+", anchor):
            if name in classes and name not in names:
                names.append(name)
    return names


def phase_classes(plan_dir: Path, phase: str, classes: dict) -> list[str]:
    tasks = plan_dir / "tasks.md"
    if not tasks.is_file():
        raise Abort(f"{tasks} 不存在，無法以 --phase 取得類別；請改用 --classes 或 --all。")
    text = tasks.read_text(encoding="utf-8")
    m = re.search(rf"(?ms)^## Phase {re.escape(phase)}[：:].*?(?=^## Phase |\Z)", text)
    if not m:
        raise Abort(f"tasks.md 沒有 Phase {phase}。請確認 Phase 編號。")
    return anchor_classes(m[0], classes)


def plan_classes(plan_dir: Path, classes: dict) -> set[str]:
    """這個 plan 的 tasks.md 所有主圖錨點列出的類別；沒有 tasks.md 時為空。"""
    tasks = plan_dir / "tasks.md"
    return set(anchor_classes(tasks.read_text(encoding="utf-8"), classes)) if tasks.is_file() else set()


def bump_rounds(plan_dir: Path, key: str, failed: bool) -> int:
    path = plan_dir / ROUND_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    data[key] = data.get(key, 0) + 1 if failed else 0
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data[key]


def check(root: Path, specs: Path, plan: str, scope: list[str] | None, stage: str) -> dict:
    diagram = find_diagram(specs / "truth")
    if diagram is None:
        return {"ok": True, "skipped": "specs/truth/domain/ 沒有主圖，略過主圖檢查"}
    classes, relations = parse_diagram(diagram)
    third_party = third_party_classes(diagram)
    plans_dir = specs / "plans"
    plan_md = plan_with_source(plans_dir, plan)
    roots = source_roots(plan_md)
    text = {}
    for f in list_files(root, roots):
        if NON_CODE.search(f):
            continue
        try:
            text[f] = strip_source((root / f).read_text(encoding="utf-8"))
        except (UnicodeDecodeError, OSError):
            continue
    words = {f: collections.Counter(re.findall(r"\w+", s)) for f, s in text.items()}
    nwords = {f: {norm(w) for w in c} for f, c in words.items()}
    decl_cache: dict[str, list[str]] = {}

    def decl(name: str) -> list[str]:
        if name not in decl_cache:
            pattern = re.compile(DECL + re.escape(name) + r"\b")
            decl_cache[name] = [f for f, s in text.items() if pattern.search(s)]
        return decl_cache[name]

    code_types = collections.defaultdict(set)
    for f, s in text.items():
        for m in re.finditer(DECL + r"(\w+)", s):
            code_types[m[1]].add(f)

    def supers(name: str) -> set[str]:
        found = set()
        for f in decl(name):
            for m in re.finditer(DECL + re.escape(name) + r"\b([^{\n]{0,300})", text[f]):
                found |= set(re.findall(r"[A-Za-z_]\w*", m[1])) - {name}
        return found

    def reaches(name: str, parent: str) -> bool:
        if any(words[f][parent] for f in decl(name)):
            return True
        seen, frontier = {name}, {name}
        for _ in range(4):
            nxt = set()
            for c in frontier:
                ss = supers(c)
                if parent in ss:
                    return True
                nxt |= {w for w in ss if w in code_types and w not in seen}
            seen |= nxt
            frontier = nxt
            if not frontier:
                break
        return False

    def ancestors(name: str) -> set[str]:
        """宣告行往上追（最多 4 層）的父型別：只認宣告行上明確寫出的實作與繼承。"""
        seen, frontier = set(), {name}
        for _ in range(4):
            nxt = set()
            for c in frontier:
                nxt |= {w for w in supers(c) if w in code_types and w not in seen and w != name}
            seen |= nxt
            frontier = nxt
            if not frontier:
                break
        return seen

    parents = collections.defaultdict(set)
    for a, kind, b in relations:
        if kind.startswith("<|"):
            parents[b].add(a)
        elif kind.endswith("|>"):
            parents[a].add(b)
    children = collections.defaultdict(set)
    for c, ps in parents.items():
        for p in ps:
            children[p].add(c)

    aliases = load_aliases(plans_dir)
    recorded = recorded_items(plans_dir / plan)
    in_plan = plan_classes(plans_dir / plan, classes)
    targets = scope if scope is not None else list(classes)
    unknown = [n for n in targets if n not in classes]
    missing_classes, missing_ops, shells, used_aliases = [], [], [], []

    def code_names(name: str) -> list[str]:
        return [name] + sorted(aliases.get(name, ()))

    for n in targets:
        if n in unknown or n in third_party:
            continue
        names = code_names(n)
        declared = {nm: decl(nm) for nm in names if decl(nm)}
        if not declared:
            missing_classes.append(n)
            continue
        used_aliases += [f"{n} → {nm}" for nm in declared if nm != n]
        files = set().union(*declared.values())
        used = False
        for nm in declared:
            sn = snake(nm)
            used = used or any(words[f][nm] or any(w != nm and (w.endswith(nm) or w.lower().endswith("_" + sn)) for w in words[f])
                               for f in text if f not in files)
        linked = any(reaches(nm, p) for nm in declared for p in parents[n])
        if not used and not linked:
            shells.append(n)
        impl_files = set(files)
        for c in children[n]:
            for nm in code_names(c):
                impl_files |= set(decl(nm))
        for op in classes[n]:
            op_names = [op] + sorted(aliases.get(f"{n}.{op}", ()))
            if not any(norm(o) in nwords[f] for o in op_names for f in impl_files):
                missing_ops.append(f"{n}.{op}")
            elif op_names[1:] and not any(norm(op) in nwords[f] for f in impl_files):
                used_aliases.append(f"{n}.{op} → {'、'.join(op_names[1:])}")

    def split(items: list[str]) -> tuple[list[str], list[dict]]:
        blocking, waiting = [], []
        for item in items:
            owner = item.split(" → ")[0] if " → " in item else item.split(".")[0] if "." in item else ""
            hit = recorded.get(item) or recorded.get(owner)
            if hit and stage == "implement":
                waiting.append({"item": item, "技術項": hit})
            else:
                blocking.append(item)
        return blocking, waiting

    missing_classes, w1 = split(missing_classes)
    missing_ops, w2 = split(missing_ops)
    shells, w3 = split(shells)
    realization = [f"{b} 沒有看到實作 {a}" for a, k, b in relations if k.startswith("<|") and b in targets and decl(b) and not reaches(b, a)]
    realization += [f"{a} 沒有看到實作 {b}" for a, k, b in relations if k.endswith("|>") and a in targets and decl(a) and not reaches(a, b)]

    def files_of(name: str) -> set[str]:
        return {f for nm in code_names(name) for f in decl(nm)}

    def dependency_seen(a: str, b: str) -> bool:
        a_files = files_of(a)
        if any(words[f][nm] for f in a_files for nm in code_names(b)):
            return True
        roles = set().union(*(ancestors(nm) for nm in code_names(b) if decl(nm)))
        return any(words[f][r] for f in a_files for r in roles)

    def third_party_seen(a: str, b: str) -> bool:
        names = {re.findall(r"\w+", nm)[-1] for nm in code_names(b) if re.search(r"\w", nm)}
        return any(words[f][nm] for f in files_of(a) for nm in names)

    pairs = list(dict.fromkeys((a, b) for a, k, b in relations if k in DEPENDENCY_KINDS and a != b))
    own_pairs = [(a, b) for a, b in pairs if b not in third_party]
    unseen = [(a, b) for a, b in own_pairs if a in targets and files_of(a) and not dependency_seen(a, b)]
    dep_check = [f"{a} → {b}" for a, b in unseen if a in in_plan and files_of(b)]
    dependencies = [f"{a} → {b}" for a, b in unseen if not (a in in_plan and files_of(b))]
    adapter_pairs = [(a, b) for a, b in pairs if b in third_party] + [(c, b) for b in classes if b in third_party for c in sorted(children[b])]
    adapter_pairs = [(a, b) for a, b in dict.fromkeys(adapter_pairs)
                     if a not in third_party and (a in targets or b in targets) and files_of(a)]
    adapter_unseen = [(a, b) for a, b in adapter_pairs if not third_party_seen(a, b)]
    dep_check += [f"{a} → {b}" for a, b in adapter_unseen]
    used_aliases += [f"{b} → {'、'.join(sorted(aliases[b]))}" for b in dict.fromkeys(b for _, b in adapter_pairs)
                     if aliases.get(b) and (b not in {u for _, u in adapter_unseen})]
    dep_blocking, w4 = split(dep_check)
    ok = not (missing_classes or missing_ops or shells or dep_blocking)
    return {
        "ok": ok,
        "stage": stage,
        "diagram": diagram.relative_to(root).as_posix(),
        "source_roots": roots,
        "source_files": len(text),
        "checked_classes": len(targets) - len(unknown),
        "third_party": [n for n in targets if n in third_party],
        "blocking": {"missing_classes": missing_classes, "missing_operations": missing_ops, "shells": shells,
                     "dependencies_not_seen": dep_blocking},
        "waiting_for_diagram": w1 + w2 + w3 + w4,
        "listed_only": {"realization_not_seen": realization, "dependency_not_seen": dependencies},
        "aliases_used": used_aliases,
        "warnings": [f"範圍內的 {n} 不在主圖上" for n in unknown]
                    + [f"{a} 的程式沒有用到第三方 {b}：已經用到、只是實際名稱不同時，由 system-analysis 補別名表，不改程式" for a, b in adapter_unseen],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="主圖檢查：產品程式的類別與操作名稱照主圖，且不是空殼。")
    parser.add_argument("specs_dir", help="專案的 specs 資料夾（例如 specs），專案根目錄為它的上一層")
    parser.add_argument("--plan", required=True, help="進行中 plan 的資料夾名稱，例如 20261212-093000-ranking")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--phase", help="只查 tasks.md 這個 Phase 必讀列出的主圖類別，例如 7")
    scope.add_argument("--classes", help="只查這些主圖類別，以逗號分隔")
    scope.add_argument("--all", action="store_true", help="查主圖上的全部類別")
    parser.add_argument("--stage", choices=("implement", "deliver"), default="implement",
                        help="implement：記成待改圖的項目只列出，並累計同一範圍的失敗次數；deliver：待改圖的項目也擋下，不累計")
    parser.add_argument("--reset-rounds", action="store_true", help="先把這個範圍的失敗次數歸零（使用者要求繼續修正時用）")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    specs = Path(args.specs_dir).resolve()
    if not (specs / "plans" / args.plan).is_dir():
        print(f"錯誤：找不到 {specs / 'plans' / args.plan}。請傳入 specs 資料夾與進行中 plan 的名稱。", file=sys.stderr)
        return 2
    try:
        if args.phase or args.classes:
            diagram = find_diagram(specs / "truth")
            if diagram is None:
                print(json.dumps({"ok": True, "skipped": "specs/truth/domain/ 沒有主圖，略過主圖檢查"}, ensure_ascii=False, indent=2))
                return 0
            classes, _ = parse_diagram(diagram)
            scope = phase_classes(specs / "plans" / args.plan, args.phase, classes) if args.phase else [c.strip() for c in args.classes.split(",") if c.strip()]
            key = f"domain:phase-{args.phase}" if args.phase else "domain:classes"
        else:
            scope, key = None, "domain:all"
        if args.reset_rounds:
            bump_rounds(specs / "plans" / args.plan, key, False)
        result = check(specs.parent, specs, args.plan, scope, args.stage)
    except Abort as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    if args.stage == "implement" and not result.get("skipped"):
        failures = bump_rounds(specs / "plans" / args.plan, key, not result["ok"])
        result["round"] = {"key": key, "failures": failures, "limit_reached": failures >= ROUND_LIMIT}
        if failures >= ROUND_LIMIT:
            result["next"] = "同一範圍已修正兩輪仍不過：停止修正，回報仍擋下的項目"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
