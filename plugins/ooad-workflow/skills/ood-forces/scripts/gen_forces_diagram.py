# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""由主圖（需求檔旁的 ood-<主題>.puml）與察覺紀錄（ood-<主題>-forces.md）的一輪，為衝突表的每組衝突各產生一張衝突圖
<主圖所在資料夾>/ood-<主題>-history/局部圖/v<n>-C前-第<輪>輪-衝突<衝突編號>.puml（資料夾不存在時建立；使用者補充，2026-12-01：
每組衝突一張，只畫衝突的部分）。v<n> 是這一輪看的那一版快照，由 --version 給；輪次是察覺紀錄的那一輪。

每張圖的內容：
    衝突點在行為上：只畫衝突點所在的類別，只列衝突的操作（簽名照主圖）；每個衝突點一則粉紅附註，內文先搬主圖該操作的附註，
                    由 agent 依衝突圖判準改寫成這組衝突那一段行為；同一個操作在多個類別的實作算一個衝突點
    衝突點在結構上（衝突點欄只有類別名稱，例如「`DecisionMaker`（結構）」）：畫出主圖上那個類別的全部成員，箭頭射進類別
    Force：照察覺表逐字，依關鍵句型基準（rules/baselines/關鍵句型.md）以整句的固定文字比對出屬於衝突表解方欄的哪一個模式，
           同一個模式一組；同一組同色、放在衝突點的同一側（依序：上方、右側、下方、左側），以粗箭頭射向衝突點；
           未化解的組用暖色，同一輪內不同組不重複（超過色盤時重複並提出警告）；已化解（Problem 寫「已由 Ⓑ …化解」）用綠色
    圖例（左上角）列出每組的顏色、模式與 Force 分類；Problem 照衝突表逐字，黃色便條，連到第一個衝突點
--resolved-round 指定上一輪時，另為那一輪每組套用了 Form 的衝突各畫一張化解檢視（已由 Ⓑ 化解的在那一輪已畫成綠色，不再畫）：
全部綠色，射進主圖上標著同一個 C# 的類別（畫出整個類別）。
Force 對到哪些衝突點：Force 的定位欄寫出某個衝突點的 `類別.操作`（結構上的寫出類別名稱）時射向它，寫出幾個就射幾條；
沒寫出時射向同一組其他 Force 定位到的衝突點；整組都定位不出時，同一組的 Force 依序輪流分配所有衝突點；
最後仍沒有箭頭的衝突點由第一組的第一個 Force 補一條：每個衝突點都有箭頭。
衝突表的每組衝突都必須產生；衝突在察覺表沒有 Force、衝突點在主圖找不到時報錯結束，不產生任何檔。
stdout 輸出 JSON：每張圖的檔名與衝突、警告。"""

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_main as scan  # noqa: E402

BASELINE = Path(__file__).resolve().parent.parent / "rules" / "baselines" / "關鍵句型.md"
BACKTICK_RE = re.compile(r"`([^`]+)`")
PALETTE = ["#D32F2F", "#EF6C00", "#C2185B", "#7F0000", "#F9A825", "#FF5252", "#BF360C", "#AD1457", "#FF8F00", "#E65100"]
RESOLVED = "#2E7D32"
SIDES = ["down", "left", "up", "right"]
RESOLVED_RE = re.compile(r"^已由\s*Ⓑ.*化解")


class GenError(Exception):
    pass


def split_row(line: str) -> list[str]:
    cells = re.split(r"(?<!\\)\|", line.strip())
    return [c.strip().replace("\\|", "|") for c in cells[1:-1]]


def read_round(record: Path, round_no: int | None) -> tuple[int, dict]:
    """讀察覺紀錄的一輪：察覺表的每個 Force（定位欄的「同上」換成上一列的定位）、衝突表的每組衝突。"""
    text = record.read_text(encoding="utf-8")
    sections = re.split(r"^## 第\s*(\d+)\s*輪\s*$", text, flags=re.M)
    rounds = {int(sections[i]): sections[i + 1] for i in range(1, len(sections), 2)}
    if not rounds:
        raise GenError(f"{record} 沒有「## 第 n 輪」的節。")
    n = round_no or max(rounds)
    if n not in rounds:
        raise GenError(f"{record} 沒有第 {n} 輪；現有的輪次：{sorted(rounds)}。")
    body = rounds[n]

    def table(title: str) -> list[list[str]]:
        m = re.search(rf"^### {title}\s*$(.*?)(?=^### |\Z)", body, flags=re.M | re.S)
        if not m:
            return []
        rows = [split_row(l) for l in m.group(1).splitlines() if l.startswith("|")]
        return [r for r in rows[2:] if r and r[0]]

    forces, last_locate = [], ""
    for r in table("察覺表"):
        if len(r) < 5:
            continue
        locate = last_locate if r[2] in ("同上", "") else r[2]
        last_locate = locate
        forces.append({"no": r[0].strip(), "sentence": r[1], "locate": locate,
                       "category": re.sub(r"（色條：.*?）$", "", r[3]), "sources": r[4]})
    conflicts = []
    for r in table("衝突表"):
        if len(r) < 4:
            continue
        m = re.match(r"(\d+)\s*(.*)", r[0])
        if not m:
            raise GenError(f"第 {n} 輪衝突表的「{r[0]}」不是「編號 名稱」。")
        patterns = [p.strip() for p in re.split(r"[、,，]", re.sub(r"（.*?）|\(.*?\)", "", r[3])) if p.strip()]
        conflicts.append({"no": m.group(1), "title": r[0], "point": r[1], "problem": r[2], "patterns": patterns,
                          "resolved": bool(RESOLVED_RE.match(r[2].strip()))})
    return n, {"forces": forces, "conflicts": conflicts}


def load_templates(path: Path) -> dict[str, list[str]]:
    """關鍵句型基準：每個模式的句型（去掉「分類：」前綴）。"""
    templates, pattern = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := re.match(r"^## (.+)$", line):
            pattern = m.group(1).strip()
        elif pattern and (m := re.match(r"^\s+\d+\.\s*[^：]*：(.+)$", line)):
            templates.setdefault(pattern, []).append(m.group(1).strip())
    return templates


def literal(text: str, placeholder: str) -> str:
    """只留句型的固定文字：拿掉填位（句型的 <…>、Force 的〈…〉）與空白。"""
    return re.sub(r"\s+", "", re.sub(placeholder, "", text))


def match_pattern(sentence: str, candidates: list[str], templates: dict[str, list[str]], previous: str | None) -> str:
    """以整句的固定文字比對解方欄的每個模式，取最相近的；同分時沿用前一個 Force 的模式。"""
    target = literal(sentence, r"〈[^〉]*〉")
    best, best_score = None, -1.0
    for p in candidates:
        score = max((difflib.SequenceMatcher(None, target, literal(t, r"<[^>]*>")).ratio()
                     for t in templates.get(p, [])), default=0.0)
        if score > best_score + 1e-9 or (abs(score - best_score) <= 1e-9 and p == previous):
            best, best_score = p, score
    return best or candidates[0]


def wrap(text: str, width: int) -> list[str]:
    """超過寬度後，在下一個標點或空白處斷行。"""
    out, cur = [], ""
    for ch in text:
        cur += ch
        if len(cur) >= width and ch in "，,、；。 ":
            out.append(cur.strip())
            cur = ""
    if cur.strip():
        out.append(cur.strip())
    return out


def plain(text: str) -> str:
    """圖上的文字：拿掉反引號；「--」會被 PlantUML 當成刪除線，跳脫成「~-~-」。"""
    return BACKTICK_RE.sub(r"\1", text).replace("--", "~-~-")


def parse_points(point: str, model: dict) -> list[dict]:
    """把衝突點欄拆成衝突點：以「、」「；」分項，同一個操作在多個類別的實作併成一個衝突點。"""
    items = [s.strip() for s in re.split(r"[、；;]", point) if s.strip()]
    points: list[dict] = []
    pending_owners: list[str] = []
    for item in items:
        names = BACKTICK_RE.findall(item)
        if not names:
            continue
        pairs = [tuple(n.split(".", 1)) for n in names if "." in n]
        if not pairs:
            ops = [n for n in names if n[:1].islower()]
            owners = [n for n in names if n[:1].isupper()]
            if ops:
                pairs = [(c, ops[-1]) for c in pending_owners + owners]
                pending_owners = []
            elif "結構" in item:
                points += [{"kind": "structural", "cls": c, "title": plain(item)} for c in owners]
                continue
            else:
                pending_owners += owners
                continue
        for cls, op in pairs:
            same = next((p for p in points if p["kind"] == "behavior" and p["op"] == op), None)
            if same and (cls, op) not in same["pairs"]:
                same["pairs"].append((cls, op))
                same["titles"].append(plain(item))
            elif not same:
                points.append({"kind": "behavior", "op": op, "pairs": [(cls, op)], "titles": [plain(item)]})
    points += [{"kind": "structural", "cls": c, "title": c} for c in pending_owners]
    for p in points:
        if p["kind"] == "behavior":
            p["title"] = "、".join(dict.fromkeys(p["titles"]))
            for cls, op in p["pairs"]:
                if op not in model["classes"].get(cls, {}).get("members", {}):
                    raise GenError(f"衝突點「{p['title']}」的 `{cls}.{op}` 在主圖找不到。")
        elif p["cls"] not in model["classes"]:
            raise GenError(f"結構上的衝突點 `{p['cls']}` 在主圖找不到。")
    return points


def behavior(point: dict, model: dict) -> list[str]:
    """衝突點附註的內文底稿：主圖該操作的附註；多個類別時每段前面寫類別名稱。"""
    out = []
    many = len(point["pairs"]) > 1
    for cls, op in point["pairs"]:
        lines = [l.strip() for text in model["op_notes"].get((cls, op), []) for l in text.splitlines() if l.strip()]
        for text in model["class_notes"].get(cls, []):
            lines += [l.strip()[len(op) + 1:] for l in text.splitlines() if l.strip().startswith(f"{op}：")]
        if many and lines:
            lines[0] = f"{cls}：{lines[0]}"
        out += lines
    return [w for line in out for w in wrap(plain(line), 40)] or ["（主圖沒有這個操作的附註，請依衝突圖判準寫出行為）"]


def class_block(cls: str, model: dict, background: str | None, ops: list[str] | None) -> list[str]:
    """ops 為 None 時照主圖畫整個類別並換底色；否則只畫 class 與這幾個操作。"""
    block = model["classes"][cls]["block"]
    if ops is None:
        head = re.sub(r"(\s+#[0-9A-Fa-f]{3,8})?\s*\{\s*$", f" {background} {{", block[0].strip())
        return [head] + block[1:]
    keep = [l for l in block[1:-1]
            if (m := re.match(r"^\s*[+\-#~]?\s*(?:\{(?:abstract|static)\}\s*)*(\w+)\s*\(", l)) and m.group(1) in ops]
    return [f"class {cls} {{"] + ["  " + l.strip() for l in keep] + ["}"]


def located_points(force: dict, points: list[dict]) -> list[int]:
    """這個 Force 的定位欄寫出的衝突點：行為上的寫出 `類別.操作`，結構上的寫出類別名稱。"""
    found = []
    for i, p in enumerate(points):
        if p["kind"] == "behavior":
            hit = any(f"{c}.{o}" in force["locate"] for c, o in p["pairs"])
        else:
            hit = p["cls"] in BACKTICK_RE.findall(force["locate"])
        if hit:
            found.append(i)
    return found


def force_targets(groups: list[dict], points: list[dict]) -> dict[tuple[int, int], list[int]]:
    """每個 Force 要射向的衝突點（索引）：定位欄寫出的那幾個；沒寫出時用同組其他 Force 定位到的；
    整組都定位不出時，同組的 Force 依序輪流分配所有衝突點（每個衝突點都分到）。
    最後仍沒有箭頭的衝突點，由第一組的第一個 Force 補一條，讓每個衝突點都有箭頭。"""
    targets: dict[tuple[int, int], list[int]] = {}
    for gi, g in enumerate(groups):
        own = [located_points(f, points) for f in g["forces"]]
        group_hits = sorted({i for hits in own for i in hits})
        n = len(g["forces"])
        for fi, hits in enumerate(own):
            if hits:
                targets[(gi, fi)] = hits
            elif group_hits:
                targets[(gi, fi)] = group_hits
            elif len(points) >= n:
                targets[(gi, fi)] = [j for j in range(len(points)) if j % n == fi]
            else:
                targets[(gi, fi)] = [fi % len(points)]
    covered = {i for hits in targets.values() for i in hits}
    missing = [i for i in range(len(points)) if i not in covered]
    if missing and groups:
        targets[(0, 0)] = sorted(set(targets[(0, 0)]) | set(missing))
    return targets


def header(stem: str, title: str, comments: list[str]) -> list[str]:
    return [f"@startuml {stem}", "!pragma layout smetana", *[f"' {l}" for l in comments],
            "allowmixing", "hide empty members", "hide circle", "hide <<force>> stereotype",
            "skinparam classAttributeIconSize 0", "skinparam shadowing false", "skinparam nodesep 40", "skinparam ranksep 70",
            "skinparam rectangle<<force>> {", "  BorderColor transparent", "  BackgroundColor transparent", "}",
            "skinparam class {", "  BackgroundColor #E8EAF6", "  BorderColor #1A237E", "  BorderThickness 2", "}",
            f"title {title}", ""]


def legend(groups: list[dict]) -> list[str]:
    return (["legend top left"]
            + [f"  <color:{g['color']}>■</color> {g['pattern']}：{'＋'.join(f['category'] for f in g['forces'])}"
               f"{'（已化解）' if g['resolved'] else ''}" for g in groups]
            + ["endlegend", ""])


def force_lines(groups: list[dict], target_of) -> list[str]:
    out = []
    for gi, g in enumerate(groups):
        side = SIDES[gi % len(SIDES)]
        previous = None
        for fi, f in enumerate(g["forces"]):
            body = "\\n".join(f"<color:{g['color']}>{l}" for l in wrap(plain(f["sentence"]), 20))
            sources = "\\n".join(f"<color:gray><size:10>{l}" for l in wrap("出處：" + plain(f["sources"]), 36))
            out.append(f'rectangle "<color:{g["color"]}><b>{g["pattern"]}｜{f["category"]}</b>\\n{body}\\n{sources}" '
                       f'<<force>> as {f["alias"]}')
            targets = target_of(gi, fi)
            for target in [targets] if isinstance(targets, str) else targets:
                out.append(f"{f['alias']} -[{g['color']},thickness=4]{side}-> {target}")
            if previous:
                out.append(f"{previous} -[hidden]{'right' if side in ('down', 'up') else 'down'}- {f['alias']}")
            previous = f["alias"]
    return out


def make_groups(c: dict, forces: list[dict], templates: dict, palette: dict, resolved: bool) -> list[dict]:
    """Force 依模式分組，組的順序照解方欄；每組配色。"""
    previous = None
    for i, f in enumerate(forces):
        f["alias"] = f"F{c['no']}{chr(ord('a') + i)}"
        f["pattern"] = match_pattern(f["sentence"], c["patterns"], templates, previous)
        previous = f["pattern"]
    groups = []
    for p in c["patterns"]:
        members = [f for f in forces if f["pattern"] == p]
        if not members:
            continue
        if resolved:
            color = RESOLVED
        else:
            color = PALETTE[palette["i"] % len(PALETTE)]
            if palette["i"] >= len(PALETTE):
                palette["warnings"].append(f"衝突 {c['no']} 的 {p}：本輪超過 {len(PALETTE)} 組，顏色和前面的組重複")
            palette["i"] += 1
        groups.append({"pattern": p, "color": color, "resolved": resolved, "forces": members})
    return groups


def problem_note(c: dict, target: str) -> list[str]:
    problem = "\\n".join(wrap(plain(c["problem"]), 28))
    return [f'note "<b>Problem（衝突 {c["no"]}）</b>\\n{problem}" as P{c["no"]} #FFF9C4', f"P{c['no']} .. {target}"]


def conflict_diagram(c: dict, forces: list[dict], model: dict, templates: dict, palette: dict, ctx: dict) -> list[str]:
    points = parse_points(c["point"], model)
    if not points:
        raise GenError(f"衝突 {c['no']} 的衝突點「{c['point']}」沒有以反引號寫出 `類別.操作` 或類別名稱。")
    groups = make_groups(c, forces, templates, palette, c["resolved"])
    behavior_points = [p for p in points if p["kind"] == "behavior"]
    for i, p in enumerate(behavior_points):
        p["alias"] = f"N{c['no']}" + ("" if i == 0 else chr(ord("a") + i))
    for p in points:
        if p["kind"] == "structural":
            p["alias"] = p["cls"]
    targets = force_targets(groups, points)

    def target_of(gi: int, fi: int) -> list[str]:
        return [points[i]["alias"] for i in targets[(gi, fi)]]

    mark = "（已化解）" if c["resolved"] else ""
    out = header(diagram_stem(ctx, c["no"]),
                 f"衝突 {c['title']}（Ⓒ 前半第 {ctx['round']} 輪）→ {'、'.join(c['patterns'])}{mark}", [
        f"衝突圖：Ⓒ 前半第 {ctx['round']} 輪的衝突 {c['no']}，畫在主圖 v{ctx['version']} 上。主圖：{ctx['main']}；察覺紀錄：{ctx['record']} 第 {ctx['round']} 輪",
        "只畫這個衝突：衝突點所在的類別只列衝突的操作；衝突在結構上時畫出整個類別",
        "Force 依模式關鍵句分組，同一組同色、放在衝突點的同一側；暖色＝尚未化解（同一輪內不同組不重複），綠色＝已化解"])
    out += legend(groups)
    owners: dict[str, list[str]] = {}
    for p in behavior_points:
        for cls, op in p["pairs"]:
            owners.setdefault(cls, []).append(op)
    for cls, ops in owners.items():
        out += class_block(cls, model, None, ops)
    for p in points:
        if p["kind"] == "structural":
            out += class_block(p["cls"], model, "#EAF5EA" if c["resolved"] else "#FFE4E4", None)
    out.append("")
    for p in behavior_points:
        body = "\\n".join(behavior(p, model))
        out.append(f'note "<color:red><b>✕ 衝突點 {c["no"]}：{p["title"]}</b></color>\\n{body}" as {p["alias"]} #FFE4E4')
        out += [f"{p['alias']} .. {cls}::{op}" for cls, op in p["pairs"]]
    out.append("")
    out += force_lines(groups, target_of)
    out.append("")
    out += problem_note(c, points[0]["alias"])
    out.append("@enduml")
    return out


def resolved_diagram(c: dict, forces: list[dict], model: dict, templates: dict, ctx: dict) -> list[str]:
    roles = [name for name, cls in model["classes"].items() if f"C{c['no']}" in cls["cards"]]
    if not roles:
        raise GenError(f"化解檢視：上一輪衝突 {c['no']} 在主圖找不到標著 C{c['no']} 的類別。")
    groups = make_groups(c, forces, templates, {"i": 0, "warnings": []}, True)
    out = header(diagram_stem(ctx, c["no"]),
                 f"衝突 {c['title']}（Ⓒ 前半第 {ctx['resolved_round']} 輪）→ {'、'.join(c['patterns'])}（已化解）", [
        f"化解檢視：Ⓒ 前半第 {ctx['resolved_round']} 輪的衝突 {c['no']}，畫在主圖 v{ctx['version']} 上，射進標著 C{c['no']} 的類別。主圖：{ctx['main']}；察覺紀錄：{ctx['record']} 第 {ctx['resolved_round']} 輪",
        "Force 依模式關鍵句分組，同一組同色、放在同一側；綠色＝已化解"])
    out += legend(groups)
    for cls in roles:
        out += class_block(cls, model, "#EAF5EA", None)
    out.append("")
    out += force_lines(groups, lambda gi, fi: roles[min(fi, len(roles) - 1)])
    out.append("")
    out += problem_note(c, roles[0])
    out.append("@enduml")
    return out


def diagram_stem(ctx: dict, conflict_no: str) -> str:
    """衝突圖的檔名（不含副檔名），也是 @startuml 的名稱。"""
    return f"v{ctx['version']}-C前-第{ctx['round']}輪-衝突{conflict_no}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="由主圖與察覺紀錄的一輪，為每組衝突各產生一張衝突圖，寫進 ood-<主題>-history/局部圖/。")
    parser.add_argument("main", help="主圖：需求檔旁的 ood-<主題>.puml")
    parser.add_argument("record", help="察覺紀錄 ood-<主題>-forces.md")
    parser.add_argument("--version", type=int, required=True,
                        help="這一輪看的那一版快照的版號 n（開始時 ood-<主題>-history/主圖/ 最新一版的 v<n>），寫進檔名開頭")
    parser.add_argument("--round", type=int, help="察覺紀錄的第幾輪，也寫進檔名；預設最後一輪")
    parser.add_argument("--resolved-round", type=int,
                        help="使用者要求標示已化解的 Force 時，上一輪的輪次；那一輪每組衝突各畫一張綠色的化解檢視")
    parser.add_argument("--baseline", help="關鍵句型基準；預設為本 skill 的 rules/baselines/關鍵句型.md")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    main_path, record_path = Path(args.main), Path(args.record)
    baseline = Path(args.baseline) if args.baseline else BASELINE
    for p, what in ((main_path, "主圖"), (record_path, "察覺紀錄"), (baseline, "關鍵句型基準")):
        if not p.is_file():
            print(f"錯誤：找不到{what} {p}。用法：uv run <skill>/scripts/gen_forces_diagram.py docs/ood-<主題>.puml "
                  "docs/ood-<主題>-forces.md --version <n>", file=sys.stderr)
            return 1
    topic = scan.main_topic(main_path)
    if topic is None:
        print(f"錯誤：{main_path} 不是主圖。請傳入需求檔旁的 ood-<主題>.puml（不是 -history 裡的快照或局部圖）。", file=sys.stderr)
        return 1
    if args.version < 1:
        print(f"錯誤：--version 要是看的那一版快照的版號（1 以上的整數），收到 {args.version}。", file=sys.stderr)
        return 1
    model = scan.parse_blueprint(main_path)
    if model["unparsed"]:
        for message in scan.unparsed_messages(model):
            print(f"錯誤：主圖 {main_path.name} 的{message}", file=sys.stderr)
        print("主圖有讀不到的寫法，本 skill 的腳本都不會放行；請修正主圖（交回改它的步驟）後重跑。", file=sys.stderr)
        return 1
    out_dir = main_path.parent / f"ood-{topic}-history" / "局部圖"
    templates = load_templates(baseline)
    palette = {"i": 0, "warnings": []}
    try:
        round_no, data = read_round(record_path, args.round)
        ctx = {"round": round_no, "version": args.version, "main": main_path.name,
               "record": record_path.name, "resolved_round": args.resolved_round}
        diagrams: list[tuple[dict, list[str]]] = []
        for c in data["conflicts"]:
            forces = [dict(f) for f in data["forces"] if f["no"] == c["no"]]
            if not forces:
                raise GenError(f"第 {round_no} 輪衝突表有衝突 {c['no']}，察覺表卻沒有它的 Force。")
            diagrams.append((c, conflict_diagram(c, forces, model, templates, palette, ctx)))
        if args.resolved_round:
            _, previous = read_round(record_path, args.resolved_round)
            for c in previous["conflicts"]:
                if c["resolved"]:
                    continue
                forces = [dict(f) for f in previous["forces"] if f["no"] == c["no"]]
                if not forces:
                    raise GenError(f"第 {args.resolved_round} 輪衝突表有衝突 {c['no']}，察覺表卻沒有它的 Force。")
                diagrams.append((c, resolved_diagram(c, forces, model, templates, ctx)))
        if not diagrams:
            raise GenError(f"第 {round_no} 輪的衝突表沒有衝突，也沒有指定 --resolved-round；這一輪不畫衝突圖。")
    except GenError as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for c, lines in diagrams:
        path = out_dir / f"{diagram_stem(ctx, c['no'])}.puml"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append({"file": str(path), "conflict": c["title"]})
    for w in palette["warnings"]:
        print(w, file=sys.stderr)
    print(json.dumps({"ok": True, "round": round_no, "version": args.version, "diagrams": written, "warnings": palette["warnings"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
