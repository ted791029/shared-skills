# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""檢查學技術筆記的內容（notes.json），通過後填進 templates/notes.html，在同一個資料夾產出可離線開啟的 notes.html。
檢查欄位、字數、固定句型有沒有照推導紀錄，以及每個畫面的圖有沒有超出、重疊或被箭頭穿過；箭頭的字重疊時自動換邊。
缺少必要內容、網頁打不開時才不產出；其他錯誤照樣產出網頁，並列在 errors。"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "notes.html"
WIDTH, HEIGHT = 1000, 620
KINDS = ("actor", "box", "card", "chip", "note")
STATES = ("new", "changed", "bad", "dim")
FORCE_TYPES = ("限制", "要求")
OFFICIAL = "官方文件"
SCRIPT_FILE = "video-script.md"
MIN_FONT = 15
STEP_LIMITS = {"label": 8, "name": 8, "title": 18, "context": 90, "problem": 60, "ask": 26, "official": 20, "next": 40}
LAYOUT_HINT = "改 parts 的 x、y、w、h（整張圖是 1000×620）"


class InputError(Exception):
    pass


def em(text: str) -> float:
    """與網頁相同的字寬估計：中文 1、其他 0.6。"""
    return sum(1 if ch > "\u2e80" else 0.6 for ch in text)


def plain(text: str) -> str:
    return re.sub(r"\*\*|`|[〈〉]", "", text)


def skeleton(text: str) -> str:
    """把 〈…〉 換成空格並去掉空白；連續列舉的空格視為一個，標點全形半形視為相同。"""
    text = re.sub(r"〈[^〈〉]*〉", "〈〉", re.sub(r"\s+", "", text))
    text = text.translate(str.maketrans(",;:()", "，；：（）"))
    return re.sub(r"〈〉(?:[，、…和與]*〈〉)+", "〈〉", text)


class Checker:
    def __init__(self, data: dict, records: str):
        self.data, self.records = data, records
        self.errors: list[str] = []
        self.broken = False

    def add(self, where: str, message: str, broken: bool = False) -> None:
        """broken 表示照這份內容產出的網頁會打不開或缺畫面。"""
        self.errors.append(f"{where}：{message}")
        self.broken = self.broken or broken

    def text(self, where: str, holder: dict, key: str, limit: float | None = None, required: bool = True) -> str:
        value = holder.get(key)
        if not isinstance(value, str) or (required and not value.strip()):
            if required or value is not None:
                self.add(where, f"{key} 必須是文字" + ("，不得空白" if required else ""), broken=not isinstance(value, str))
            return ""
        if "{{" in value:
            self.add(where, f"{key} 還留著填位符號「{value}」")
        size = em(plain(value))
        if limit and size > limit:
            self.add(where, f"{key} 約 {size:.0f} 個字，超過 {limit:.0f} 個字，請寫短或拆成兩步")
        return value

    def run(self) -> None:
        self.text("筆記", self.data, "title", 24)
        self.text("筆記", self.data, "one_line", 60)
        self.text("筆記", self.data, "remark", 160)
        self.parts()
        steps = self.data.get("steps")
        if not isinstance(steps, list) or len(steps) < 2:
            self.add("steps", "至少要有起點與一個步驟", broken=True)
            return
        for index, step in enumerate(steps):
            self.step(index, step, len(steps))
        self.lists()

    def parts(self) -> None:
        parts = self.data.get("parts")
        if not isinstance(parts, dict) or not parts:
            self.data["parts"] = {}
            self.add("parts", "必須列出圖中會出現的東西", broken=True)
            return
        for key, part in parts.items():
            where = f"parts「{key}」"
            if part.get("kind") not in KINDS:
                self.add(where, f"kind 必須是 {'、'.join(KINDS)} 其中之一", broken=True)
                part["kind"] = "box"
            need = ("x", "y") if part["kind"] == "note" else ("x", "y", "w", "h")
            for name in need:
                if not isinstance(part.get(name), (int, float)):
                    self.add(where, f"{name} 必須是數字", broken=True)
                    part[name] = 100
            self.text(where, part, "text")

    def step(self, index: int, step: dict, total: int) -> None:
        where = f"第 {index + 1} 步"
        middle = 0 < index < total - 1
        full = "before" in step
        if middle and not full:
            self.add(where, "只有第一步（還沒有這門技術）與最後一步（合起來看）可以沒有 before、forces 與 problem", broken=True)
        if index == 0 and full:
            self.add(where, "第一步是還沒有這門技術的起點，不寫 before、forces 與 problem", broken=True)
        for key in ("label", "name", "title", "context"):
            self.text(where, step, key, STEP_LIMITS[key])
        self.text(where, step, "next", STEP_LIMITS["next"], required=False)
        solution = step.get("solution") if isinstance(step.get("solution"), dict) else {}
        self.text(f"{where} solution", solution, "text", 30)
        how = step.get("how", [])
        if not isinstance(how, list) or any(not isinstance(x, str) for x in how):
            self.add(where, "how 必須是文字的清單", broken=True)
        elif em(plain("".join(how))) > 150:
            self.add(where, f"how 合計約 {em(plain(''.join(how))):.0f} 個字，超過 150 個字，請寫短或拆成兩步")
        if full:
            self.problem(where, step, solution)
            self.scene(f"{where} before", step["before"])
        self.scene(f"{where} after", step.get("after"))

    def problem(self, where: str, step: dict, solution: dict) -> None:
        for key in ("problem", "ask", "official"):
            self.text(where, step, key, STEP_LIMITS[key], required=key != "official")
        source = self.text(where, step, "derived_by")
        pattern = solution.get("pattern")
        if source == OFFICIAL and pattern:
            self.add(where, f"derived_by 是「{OFFICIAL}」時沒有固定句型，solution.pattern 必須是空字串")
        if source and source != OFFICIAL and (not pattern or pattern.startswith("無")):
            self.add(where, f"derived_by 是「{source}」時要寫 solution.pattern；推導沒有對應的模式時 derived_by 改為「{OFFICIAL}」，Force 用白話寫")
        forces = step.get("forces")
        if not isinstance(forces, list) or not forces:
            self.add(where, "forces 至少要有一個", broken=True)
            return
        for number, force in enumerate(forces, start=1):
            spot = f"{where} Force {number}"
            if force.get("type") not in FORCE_TYPES:
                self.add(spot, "type 必須是「限制」（擺脫不了的事實）或「要求」（想達成的事）")
            sentence = self.text(spot, force, "text", 80)
            if sentence and source and source != OFFICIAL and skeleton(sentence).strip("。") not in self.records:
                self.add(spot, f"「{sentence}」的固定文字在推導紀錄裡找不到，請照推導紀錄的句型逐字寫，只改〈〉裡的詞")

    def scene(self, where: str, scene: dict | None) -> None:
        if not isinstance(scene, dict) or not isinstance(scene.get("show"), list) or not scene["show"]:
            self.add(where, "必須有 show，列出這個畫面要畫的東西", broken=True)
            return
        nodes: dict[str, dict] = {}
        for item in scene["show"]:
            item = {"id": item} if isinstance(item, str) else item
            key = item.get("id")
            if key not in self.data["parts"]:
                self.add(where, f"show 的「{key}」不在 parts 裡", broken=True)
                continue
            node = {**self.data["parts"][key], **item}
            if node.get("state") not in (None, *STATES):
                self.add(where, f"「{key}」的 state 必須是 {'、'.join(STATES)} 其中之一，或不寫")
            nodes[key] = node
            self.fit(where, key, node)
        boxes = {key: outline(node) for key, node in nodes.items()}
        self.overlap(where, nodes, boxes)
        self.arrows(where, scene.get("arrows") or [], nodes, boxes)

    def fit(self, where: str, key: str, node: dict) -> None:
        left, top, right, bottom = outline(node)
        if left < 0 or top < 0 or right > WIDTH or bottom > HEIGHT:
            self.add(where, f"「{key}」超出圖的範圍，{LAYOUT_HINT}")
        if node["kind"] == "note":
            return
        lines, w, h = node["text"].split("\n"), node["w"], node["h"]
        if node.get("sub") and node["kind"] != "box":
            self.add(where, f"「{key}」不是 box，sub 不會顯示，請把字寫進 text，用 \\n 換行")
        if node["kind"] == "box":
            lines[0] += "　新" if node.get("state") == "new" else ""
            pairs = [(lines, w - 16, 40, 30)]
            if node.get("sub"):
                pairs.append((node["sub"].split("\n"), w - 14, h - 53 - (32 if node.get("fill") else 12), 25))
        else:
            pairs = [(lines, w - (30 if node["kind"] == "actor" else 14), h - 18 if node["kind"] != "chip" else h - 9, 25)]
        for texts, room_w, room_h, size in pairs:
            font = min(size, room_w / max(em(t) for t in texts), room_h / len(texts) / 1.15)
            if font < MIN_FONT:
                self.add(where, f"「{key}」的字「{'／'.join(texts)}」放不下，會小到看不清楚，請寫短、換行或把方塊加大")

    def overlap(self, where: str, nodes: dict, boxes: dict) -> None:
        keys = list(nodes)
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                if not hit(boxes[a], boxes[b], 2):
                    continue
                kinds = {nodes[a]["kind"], nodes[b]["kind"]}
                inside = contains(boxes[a], boxes[b]) or contains(boxes[b], boxes[a])
                if kinds == {"box", "chip"} and inside:
                    box, chip = (a, b) if nodes[a]["kind"] == "box" else (b, a)
                    if hit(sub_box(nodes[box]), boxes[chip], 2):
                        self.add(where, f"「{chip}」蓋住「{box}」的 sub 文字，請移開或拿掉 sub")
                    continue
                self.add(where, f"「{a}」和「{b}」重疊，{LAYOUT_HINT}")

    def arrows(self, where: str, arrows: list, nodes: dict, boxes: dict) -> None:
        labels: list[tuple[str, dict]] = []
        lines: list[tuple[str, list]] = []
        for arrow in arrows:
            a, b = arrow.get("from"), arrow.get("to")
            missing = [k for k in (a, b) if k not in nodes]
            if missing:
                self.add(where, f"箭頭連到這個畫面沒有的「{'、'.join(map(str, missing))}」", broken=True)
                continue
            name = f"箭頭「{a} → {b}」"
            points = route(nodes[a], nodes[b], arrow)[0]
            if len(points) == 2 and abs(points[0][0] - points[1][0]) + abs(points[0][1] - points[1][1]) < 24:
                self.add(where, f"{name}太短，看不出方向，請讓兩者相距至少 60")
            for key, box in boxes.items():
                if key in (a, b) or contains(boxes[a], box) or contains(boxes[b], box):
                    continue
                if any(box[0] + 3 < x < box[2] - 3 and box[1] + 3 < y < box[3] - 3 for x, y in samples(points)):
                    advice = ("箭頭不能接到方塊裡的小卡，請改接外面的方塊" if contains(box, boxes[a]) or contains(box, boxes[b])
                              else "請換位置，或同一排的東西改用 arc 從上方繞過去")
                    self.add(where, f"{name}穿過「{key}」，{advice}")
            lines.append((name, points))
            if arrow.get("text"):
                labels.append((name, arrow))
        placed: list[tuple] = []
        for name, arrow in labels:
            others = [points for line, points in lines if line != name]
            problem = ""
            for side in dict.fromkeys((arrow.get("side"), None, "left", "right")):
                spot = {**arrow, "side": side}
                box = label_box(spot, route(nodes[arrow["from"]], nodes[arrow["to"]], spot)[1])
                found = label_problem(box, boxes, others, placed)
                if not found:
                    arrow["side"], problem = side, ""
                    break
                problem = problem or found
            placed.append(box)
            if problem:
                self.add(where, f"{name}的字「{arrow['text']}」{problem}，放左邊、中間、右邊都不行，請寫短或把兩端拉開")

    def lists(self) -> None:
        for key, fields in (("not_needed", ("when", "instead")), ("quiz", ("q", "a")), ("sources", ("name", "url"))):
            rows = self.data.get(key)
            if not isinstance(rows, list) or not rows:
                self.add(key, "至少要有一項", broken=True)
                continue
            for number, row in enumerate(rows, start=1):
                for field in fields:
                    self.text(f"{key} 第 {number} 項", row, field)
        for row in self.data.get("sources") or []:
            if not str(row.get("url", "")).startswith("https://"):
                self.add("sources", f"「{row.get('name')}」的 url 必須是 https:// 開頭的官方文件連結")
        compare = self.data.get("compare")
        if compare is not None:
            width = len(compare.get("columns", [])) + 1
            if width < 3 or any(len(row) != width for row in compare.get("rows", [])) or not compare.get("rows"):
                self.add("compare", "每一列要有比較的面向，加上每個欄位各一格；沒有容易搞混的東西時整個 compare 不寫", broken=True)


def outline(node: dict) -> tuple[float, float, float, float]:
    if node["kind"] != "note":
        return node["x"], node["y"], node["x"] + node["w"], node["y"] + node["h"]
    lines = node["text"].split("\n")
    size = node.get("size", 24)
    wide, high = max(em(t) for t in lines) * size, len(lines) * size * 1.15
    left = node["x"] if node.get("align") == "left" else node["x"] - wide / 2
    return left, node["y"] - high / 2, left + wide, node["y"] + high / 2


def sub_box(node: dict) -> tuple[float, float, float, float]:
    """box 裡 sub 文字的位置，與網頁相同；沒有 sub 時是空的範圍。"""
    if not node.get("sub"):
        return node["x"], node["y"], node["x"], node["y"]
    lines, low = node["sub"].split("\n"), node["h"] - 9
    room = low - 44 - (32 if node.get("fill") else 12)
    wide = max(em(t) for t in lines)
    size = min(25, (node["w"] - 14) / wide, room / len(lines) / 1.15)
    x, y = node["x"] + node["w"] / 2, node["y"] + (44 + low - (28 if node.get("fill") else 0)) / 2
    half = len(lines) * size * 0.575
    return x - wide * size / 2, y - half, x + wide * size / 2, y + half


def hit(a: tuple, b: tuple, slack: float) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > slack and min(a[3], b[3]) - max(a[1], b[1]) > slack


def contains(a: tuple, b: tuple) -> bool:
    return a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3]


def route(a: dict, b: dict, arrow: dict) -> tuple[list, tuple]:
    """與網頁相同的箭頭走法：回傳經過的點與文字的位置。"""
    (al, at, ar, ab), (bl, bt, br, bb) = outline(a), outline(b)
    ax, ay, bx, by, gap = (al + ar) / 2, (at + ab) / 2, (bl + br) / 2, (bt + bb) / 2, 7
    if arrow.get("arc"):
        y = at - 5
        return [(ax, y), ((ax + bx) / 2, y - 2 * arrow["arc"]), (bx, y)], ((ax + bx) / 2, y - arrow["arc"])
    if bt >= ab:
        start, end = (ax, ab + gap), (bx, bt - gap)
    elif at >= bb:
        start, end = (ax, at - gap), (bx, bb + gap)
    elif bl >= ar:
        start, end = (ar + gap, ay), (bl - gap, by)
    else:
        start, end = (al - gap, ay), (br + gap, by)
    length = ((end[0] - start[0]) ** 2 + (end[1] - start[1]) ** 2) ** 0.5 or 1
    shift = arrow.get("shift", 0)
    ox, oy = -(end[1] - start[1]) / length * shift, (end[0] - start[0]) / length * shift
    points = [(start[0] + ox, start[1] + oy), (end[0] + ox, end[1] + oy)]
    x, y = (points[0][0] + points[1][0]) / 2, (points[0][1] + points[1][1]) / 2
    if not arrow.get("side") and abs(end[1] - start[1]) < abs(end[0] - start[0]) * 0.2:
        y += 20 if oy > 0 else -20
    return points, (x, y)


def samples(points: list) -> list:
    steps = [i / 40 for i in range(1, 40)]
    if len(points) == 2:
        (x1, y1), (x2, y2) = points
        return [(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t) for t in steps]
    (x1, y1), (cx, cy), (x2, y2) = points
    return [((1 - t) ** 2 * x1 + 2 * t * (1 - t) * cx + t * t * x2, (1 - t) ** 2 * y1 + 2 * t * (1 - t) * cy + t * t * y2) for t in steps]


def label_problem(box: tuple, boxes: dict, lines: list, placed: list) -> str:
    """箭頭的字放在 box 時撞到什麼；沒有就是空字串。"""
    if box[0] < 0 or box[1] < 0 or box[2] > WIDTH or box[3] > HEIGHT:
        return "超出圖的範圍"
    for key, other in boxes.items():
        if hit(box, other, 3):
            return f"和「{key}」重疊"
    if any(box[0] < x < box[2] and box[1] + 4 < y < box[3] - 4 for points in lines for x, y in samples(points)):
        return "被另一枝箭頭壓到"
    return "和另一枝箭頭的字重疊" if any(hit(box, other, 3) for other in placed) else ""


def label_box(arrow: dict, middle: tuple) -> tuple:
    wide, side = em(arrow["text"]) * 25, arrow.get("side")
    x = middle[0] - 26 - wide if side == "left" else middle[0] + 26 if side == "right" else middle[0] - wide / 2
    y = middle[1] - (4 if side else 0)
    return x, y - 14, x + wide, y + 14


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="檢查 notes.json，並在同一個資料夾產出 notes.html；有錯誤時結束碼為 1，輸出有 out 表示網頁仍已產出。")
    parser.add_argument("notes", help="notes.json 的路徑；同一個資料夾（含子資料夾）的 .md 會當成推導紀錄，用來核對固定句型")
    args = parser.parse_args()
    source = Path(args.notes)
    try:
        if not source.is_file():
            raise InputError(f"找不到 {source}，請確認 notes.json 的路徑。")
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise InputError(f"{source} 不是合法的 JSON（第 {error.lineno} 行第 {error.colno} 欄：{error.msg}），請修正後重試。")
        if not isinstance(data, dict):
            raise InputError(f"{source} 的最外層必須是物件，請照 templates/notes.json 的欄位撰寫。")
        records = "".join(skeleton(p.read_text(encoding="utf-8")) for p in sorted(source.parent.rglob("*.md")) if p.name != SCRIPT_FILE)
        checker = Checker(data, records)
        checker.run()
        if checker.broken:
            print(json.dumps({"ok": False, "errors": checker.errors}, ensure_ascii=False, indent=1))
            return 1
        page = TEMPLATE.read_text(encoding="utf-8")
        page = page.replace("{{page_title}}", html.escape(f"{data['title']} 從無到有"))
        page = page.replace("{{notes_json}}", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
        out = source.with_name("notes.html")
        out.write_text(page, encoding="utf-8", newline="\n")
    except InputError as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 2
    print(json.dumps({"ok": not checker.errors, "out": str(out.resolve()), "errors": checker.errors, "steps": len(data["steps"]),
                      "no_fixed_sentence": [s["name"] for s in data["steps"] if s.get("derived_by") == OFFICIAL]},
                     ensure_ascii=False, indent=1))
    return 1 if checker.errors else 0


if __name__ == "__main__":
    sys.exit(main())
