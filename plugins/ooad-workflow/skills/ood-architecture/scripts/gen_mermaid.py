# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Ⓓ 每一輪由主圖（ood-<主題>.puml）與本輪的架構設定檔（ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json）
產出看結構用的 Mermaid 圖，寫在設定檔所在的本輪資料夾，每一輪都產生：
    模組/總覽.mmd                   模組總覽（flowchart）：思路圖Ⓓ 的四層各一個層框，由上到下是 Level 0～3、Client 在最下面，
                                    每個模組一個方框放進它的層框；沒有模組的層也畫層框，框裡寫「（無）」與理由
                                    （理由取自 Client 附註以「沒有 Level <n>」開頭那一行冒號後的文字，取用後不再留在附註；
                                    沒有這一行時寫該層分出條件的否定句）；
                                    依設定檔 overview.lines 畫出實作線、依賴線、Client 的組裝線與說明，Client 的組裝線改連到
                                    模組所在的層框，同一層只畫一條；版面用的隱藏線略過；灰色與綠色的線以 linkStyle 上色；
                                    層名、空層的否定句、圖例與配色寫在本腳本
    模組/<Level 資料夾>/<name>.mmd   每個模組一張（classDiagram）：本模組的類別（含成員）放在模組框裡，本模組往外的依賴
                                   （兩端都在本模組的線直接畫在本模組；跨模組的線依設定檔 pair_owner 判定依賴者，
                                   pair_owner 為 null 的循環配對兩端各畫一次），
                                   設定檔 extra_relations 的線標「（Ⓓ：附註裡的依賴）」；其他模組的類別只畫名稱；骨架見 templates/structure-module.mmd
Level 資料夾依模組 title 開頭的 Level 0～3（L0-核心概念、L1-插件、L2-門面、L3-應用），沒有模組的 Level 不開；檔名是模組的 name。
title 不是 Level 開頭、name 缺少、不能當檔名或同一個 Level 重名、模組還有 views 時列為問題，不產生任何 .mmd（規則定義在 list_dependencies.py）。
本輪資料夾 模組/ 底下這次沒有產生的 .mmd（例如模組改名或刪除後重跑）刪除，變空的資料夾一併刪除。
--publish 時另把 模組/ 與設定檔照同一結構複製到主圖旁（ood-<主題>-architecture.json，base 改成 .），
並刪除主圖旁舊的 ood-<主題>-模組*.mmd 與 模組/ 底下不再產生的 .mmd（含舊的 模組/模組<k>-<代號>/ 與視圖）。
類別只含類別、操作與關係，拿掉行為附註、類別附註、檔頭註解、追溯標籤、版面用的隱藏線，以及 get 開頭、沒有參數的操作（getter）；
關係兩端只寫數量，PlantUML 寫在數量前的角色名（例如 "- state\n1"）移到關係標籤；標籤裡的 <<…>> 換成 «…»（Mermaid 會吃掉角括號）；
線的版面寫法（加長、方向提示、顏色與樣式）換成 Mermaid 的 -- 或 ..，轉不成 Mermaid 的線列為問題、不產生任何 .mmd；
類別依種類上色（抽象類別與介面黃底粗框、具體類別與列舉白底），種類（«abstract» 等）寫進類別標題。
產出後檢查：每個類別與成員（getter 除外）都在它的模組圖，每條關係至少在一張模組圖。"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import list_dependencies as ld  # noqa: E402

CLASS_RE = re.compile(r'^(abstract\s+class|class|interface|enum)\s+(?:"[^"]*"\s+as\s+)?([A-Za-z_]\w*)((?:\s*<<[^>]*>>)*)\s*(#[0-9A-Fa-f]{6})?\s*\{\s*$')
# 看起來是類別宣告、卻不是 CLASS_RE 認得的寫法（例如單行 `class Foo`、`class Foo {}`、`abstract Foo {`）
DECL_RE = re.compile(r"^(abstract|class|interface|enum|annotation|entity|protocol|struct|exception)\b")
STEREO_RE = re.compile(r"<<([^>]*)>>")
# PlantUML 的線：兩端符號可有可無，中間是任意長度的 - 或 .，可夾樣式括號（[#red,dashed]、[hidden]）與方向提示（up、do、le…）
ARROW = (r"(?P<left><\||\(\)|[<^*o])?"
         r"(?P<body>[-.](?:[-.]|\[[^\]]*\]|(?i:up|u|down|do|d|left|le|l|right|ri|r)(?=[-.\[]))*)"
         r"(?P<right>\|>|\(\)|[>^*o])?")
ARROW_RE = re.compile(ARROW)
# 線的後面可以接線色與樣式（#red、#line:red;line.dashed），寫在標籤的冒號之前
REL_RE = re.compile(r'^(?P<src>[A-Za-z_]\w*)\s+(?:"(?P<m1>[^"]*)"\s+)?(?P<arrow>' + re.sub(r"\?P<\w+>", "?:", ARROW) + r')\s+'
                    r'(?:"(?P<m2>[^"]*)"\s+)?(?P<dst>[A-Za-z_]\w*)'
                    r'(?:\s+(?P<style>#(?:[^\s:]|(?<=line):|(?<=text):|(?<=back):)+))?\s*(?::\s*(?P<label>.*))?$')
# 看起來是一條線（開頭是名稱，接著是端點符號與 -、.、= 或 [）；REL_RE 讀不到時要回報，不能默默漏掉
LINK_LIKE_RE = re.compile(r'^(?:"[^"]*"|\([^()]*\)|[A-Za-z_]\w*(?:::\w+)?)\s*(?:"[^"]*"\s*)?[<>|*o^#+x{}()0]*(?:[-.=]|\[)')
TRACE_RE = re.compile(r"\s*\[[^\]]*\]\s*$")
GETTER_RE = re.compile(r"^[+#~-]?\s*get[A-Z0-9_]\w*\(\s*\)")
MULTIPLICITY_RE = re.compile(r"^(?:\*|\d+|\d+\.\.(?:\d+|\*))$")
# 檔名約定（ooad 版本判準）：主圖不帶版號；Ⓓ 的設定檔與模組圖在 ood-<主題>-history/局部圖/
MAIN_RE = re.compile(r"^ood-(.+)\.puml$")
MAIN_VERSIONED = re.compile(r"^ood-.+-v\d+\.puml$")
CONFIG = "architecture.json"
KIND = {"abstract class": "abstract", "class": "", "interface": "interface", "enum": "enumeration"}
SKELETON = Path(__file__).resolve().parent.parent / "templates" / "structure-module.mmd"
OVERVIEW_COLORS = {"green": "#16a34a", "gray": "#9ca3af"}
NOTE_LINK_STYLE = "stroke:#b59f3b,stroke-dasharray:3 3"
NOTE_STYLE = "fill:#fff8c4,stroke:#b59f3b,color:#111827,text-align:left"
MODULE_STYLE = "fill:#f3f4f6,stroke:#6b7280,color:#111827"
# 圖例畫進圖裡（%% 註解在預覽與轉圖時看不到）；模組總覽的圖例與配色只定義在這裡
OVERVIEW_LEGEND = ('legend["<b>圖例</b><br>大框＝層，由上到下是 Level 0～3<br>（無）＝這一層沒有模組，後面是理由<br>'
                   '方框＝模組，箭頭指向被依賴的一方<br>虛線＝擴充實作或使用<br>灰色線＝插件之間依賴穩定的具體類別<br>'
                   '綠色線＝Client 組裝這一層的模組<br>黃色便條＝說明"]')
OVERVIEW_LEGEND_STYLE = "style legend fill:#ffffff,stroke:#9ca3af,stroke-dasharray:4 4,color:#111827,text-align:left"
# 四層的名稱取自思路圖Ⓓ（rules/baselines/思路圖Ⓓ.md）；空層沒有附註說明時，寫該層分出條件（分模組判準 Rule 2、Rule 5）的否定句
LEVEL_NAMES = {0: "核心概念模組", 1: "插件模組", 2: "門面／使用案例模組", 3: "應用模組"}
EMPTY_LEVEL_REASONS = {0: "沒有設計需求點名的主體", 1: "沒有說要擴充或刪除一群類別的需求句",
                       2: "沒有直接要求簡化使用方式的需求句", 3: "沒有說輸入、輸出或 UI 方式會變的需求句"}
EMPTY_NOTE_RE = re.compile(r"^沒有\s*Level\s*([0-3])(?![0-9])[^：:]*[：:]\s*(.+)$")
LEVEL_BOX_ID = "level{}_box"
# 層框不填底色、不指定字色：框名的字色由預覽器的主題決定（亮色主題深字、暗色主題淺字），填了白底在暗色主題會變成白底淺字
LEVEL_BOX_STYLE = "fill:transparent,stroke:#9ca3af,stroke-width:1px"
EMPTY_LEVEL_STYLE = "fill:#ffffff,stroke:#9ca3af,stroke-dasharray:4 4,color:#4b5563"


def load_skeleton(path: Path) -> dict:
    """從骨架讀出圖例、抽象種類的類別標題寫法，以及具體與抽象兩種配色。"""
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    legend = next((l for l in lines if l.startswith('note "<b>圖例</b>')), None)
    title = next((m.group(1) for l in lines if (m := re.match(r"^class \{\{class_name\}\}(\[.+\]) \{$", l))), None)
    styles, last_comment = {}, ""
    for l in lines:
        if l.startswith("%% 重複開始"):
            last_comment = l
        m = re.match(r"^style \{\{class_name\}\} (.+)$", l)
        if m:
            styles["abstract" if "抽象" in last_comment else "concrete"] = m.group(1)
    if not (legend and title and {"abstract", "concrete"} <= styles.keys()):
        raise ValueError(f"骨架 {path} 缺少圖例（note \"<b>圖例</b>…\"）、抽象種類的類別標題或兩種 style 行")
    return {"legend": legend, "title": title, "styles": styles}


try:
    SK = load_skeleton(SKELETON)
except (OSError, ValueError) as exc:
    sys.stderr.reconfigure(encoding="utf-8")
    print(f"錯誤：讀不到 .mmd 骨架（{exc}）。請確認本 skill 的 templates/structure-module.mmd 存在，且有圖例、抽象種類的類別標題與兩種 style 行。", file=sys.stderr)
    sys.exit(1)
LEGEND = SK["legend"]
# 依類別種類上色：抽象類別與介面同一個顏色，具體類別與列舉另一個顏色；配色取自骨架
KIND_STYLE = {"abstract": SK["styles"]["abstract"], "interface": SK["styles"]["abstract"], "": SK["styles"]["concrete"], "enumeration": SK["styles"]["concrete"]}

def split_title(title: str) -> tuple[str, str]:
    """模組標題拆成框名（第一個全形括號之前）與括號裡的說明（S#、變化方式）。"""
    head, sep, rest = title.partition("（")
    return head.strip(), (rest.rstrip("）").strip() if sep else "")


def namespace_name(title: str, fallback: str) -> str:
    """Mermaid 的 namespace 名稱不能有空白與標點：只取框名，保留中英文與數字，其餘換成底線。"""
    name = re.sub(r"[^\w]+", "_", split_title(title)[0], flags=re.UNICODE).strip("_")
    return name or fallback


def is_getter(member: str) -> bool:
    return bool(GETTER_RE.match(member.replace("{abstract}", "").strip()))


def split_end(text: str | None) -> tuple[str, str]:
    """關係一端的字串拆成數量與角色名：PlantUML 以 \\n 分行時，數量那一行留在端點，其餘是角色名。"""
    if not text:
        return "", ""
    parts = [s.strip() for s in text.split("\\n") if s.strip()]
    mult = [s for s in parts if MULTIPLICITY_RE.match(s)]
    role = [re.sub(r"^[+#~-]\s*", "", s) for s in parts if not MULTIPLICITY_RE.match(s)]
    return (mult[-1] if mult else ""), " ".join(role)


def parse_puml(text: str) -> dict:
    """解析 PlantUML 類別圖：類別（種類、stereotype、成員）與關係；附註、註解與指令都略過。
    看起來是類別宣告卻讀不到的行記進 unparsed、看起來是線卻讀不到的行記進 bad_links（都是行號, 原文），不默默略過；隱藏線略過。"""
    classes, relations, order, unparsed, bad_links = {}, [], [], [], []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if DECL_RE.match(line) and not CLASS_RE.match(line):
            unparsed.append((i, line))
            continue
        if not line or line.startswith("'") or line.startswith(("@", "!", "skinparam", "hide", "show", "title", "allowmixing", "left to right", "top to bottom")):
            continue
        if line.startswith("note "):
            if not re.search(r"\s:\s", line) and " as " not in line:
                while i < len(lines) and lines[i].strip() != "end note":
                    i += 1
                i += 1
            continue
        m = CLASS_RE.match(line)
        if m:
            kind, name, stereos = m.group(1).split()[0] if m.group(1) != "abstract class" else "abstract class", m.group(2), m.group(3) or ""
            members = []
            while i < len(lines) and lines[i].strip() != "}":
                member = lines[i].strip()
                i += 1
                if member and not member.startswith("'"):
                    members.append(member)
            i += 1
            classes[name] = {"kind": KIND[kind], "stereotypes": STEREO_RE.findall(stereos), "members": members}
            order.append(name)
            continue
        m = REL_RE.match(line)
        if m:
            if "hidden" not in m.group("arrow").lower():
                relations.append({**m.groupdict(), "label": m.group("label") or "", "style": m.group("style") or "", "line": i})
        elif LINK_LIKE_RE.match(line) and not line.endswith("{") and not re.search(r"\[[^\]]*hidden[^\]]*\]", line, re.IGNORECASE):
            bad_links.append((i, line))
    return {"classes": classes, "order": order, "relations": relations, "unparsed": unparsed, "bad_links": bad_links}


def parse_problems(model: dict, name: str) -> list[str]:
    """讀不到的類別宣告與線，以及兩端不是已宣告類別的關係（Mermaid 會把它畫成空的類別，和主圖對不上）。"""
    problems = [f"{name} 第 {no} 行「{line}」讀不到：類別宣告要寫成 `class 名稱 {{` 開頭（abstract class、interface、enum 同理），"
                f"成員逐行寫，最後 `}}` 獨立一行；沒有成員也要寫 `{{` 與 `}}` 兩行" for no, line in model["unparsed"]]
    problems += [f"{name} 第 {no} 行「{line}」的線轉不成 Mermaid：寫成 `A \"多重性\" --> \"多重性\" B : 標籤`，名稱與箭頭之間留空白，"
                 "兩端符號只用 <、>、<|、|>、^、*、o、()" for no, line in model["bad_links"]]
    for rel in model["relations"]:
        missing = [c for c in (rel["src"], rel["dst"]) if c not in model["classes"]]
        if missing:
            problems.append(f"{name} 第 {rel['line']} 行的關係用到沒有宣告（或宣告讀不到）的類別 {'、'.join(missing)}：主圖要先宣告這些類別（直接改主圖）")
    return problems


def mermaid_arrow(arrow: str, style: str = "") -> str:
    """把 PlantUML 的線換成 Mermaid 認得的寫法：兩端符號照留（^ 改成同義的三角形），中間一律是 -- 或 ..。
    長度、方向提示、顏色與粗細只影響版面，拿掉；線身含 .，或樣式指定 dashed、dotted 的是虛線。"""
    left, body, right = ARROW_RE.fullmatch(arrow).group("left", "body", "right")
    options = [o.strip().lower() for group in re.findall(r"\[([^\]]*)\]", body) for o in group.split(",")]
    dotted = ("." in re.sub(r"\[[^\]]*\]", "", body) or any(o in ("dashed", "dotted") for o in options)
              or bool(re.search(r"line\.(?:dashed|dotted)", style, re.IGNORECASE)))
    left = "<|" if left == "^" else left or ""
    right = "|>" if right == "^" else right or ""
    return f"{left}{'..' if dotted else '--'}{right}"


def mermaid_member(member: str, kind: str) -> str:
    """把一個成員轉成 Mermaid：{abstract} 改成結尾的 *，回傳型別前的「:」改成空白。"""
    abstract = "{abstract}" in member
    member = member.replace("{abstract}", "").strip()
    if kind == "enumeration":
        return member
    m = re.match(r"^(.*\))\s*:\s*(.+)$", member)
    if m:
        member = f"{m.group(1)} {m.group(2)}"
    if abstract and "(" in member:
        head, _, ret = member.partition(")")
        member = f"{head})*{(' ' + ret.strip()) if ret.strip() else ''}"
    return member.replace("[*]", "[]")


def class_block(name: str, info: dict, indent: str = "  ") -> list[str]:
    # 種類寫進類別標題，不用 <<annotation>>：預覽器的深色主題會把 annotation 畫成白字，style 的 color 只套得到標題與成員
    label = SK["title"].replace("{{class_kind}}", info["kind"]).replace("{{class_name}}", name) if info["kind"] else ""
    out = [f"{indent}class {name}{label} {{"]
    out += [f"{indent}  {mermaid_member(m, info['kind'])}" for m in info["members"] if not is_getter(m)]
    out.append(f"{indent}}}")
    return out


def relation_line(rel: dict, indent: str = "  ") -> str:
    mult1, role1 = split_end(rel["m1"])
    mult2, role2 = split_end(rel["m2"])
    label = " ".join(s for s in (role1, role2, TRACE_RE.sub("", rel["label"]).strip()) if s)
    label = (label.replace("<<", "«").replace(">>", "»") + rel.get("suffix", "")).strip()
    m1 = f' "{mult1}"' if mult1 else ""
    m2 = f' "{mult2}"' if mult2 else ""
    text = f'{indent}{rel["src"]}{m1} {mermaid_arrow(rel["arrow"], rel["style"])}{m2} {rel["dst"]}'
    return f"{text} : {label}" if label else text


def class_label(name: str, info: dict) -> str:
    return SK["title"].replace("{{class_kind}}", info["kind"]).replace("{{class_name}}", name) if info["kind"] else ""


def extra_relations(config: dict) -> tuple[list[dict], list[str]]:
    """設定檔 extra_relations 的每條線（主圖只寫在附註裡的依賴），標籤後加「（Ⓓ：附註裡的依賴）」。"""
    relations, problems = [], []
    for line in config.get("extra_relations", []):
        m = REL_RE.match(line.strip())
        if not m:
            problems.append(f"extra_relations 的「{line}」讀不到：寫成 `A <.[#gray]. B : 標籤 [Ⓓ]`")
            continue
        relations.append({**m.groupdict(), "label": m.group("label") or "", "style": m.group("style") or "",
                          "suffix": "（Ⓓ：附註裡的依賴）"})
    return relations, problems


def render_overview(config: dict) -> tuple[str, list[str]]:
    """模組總覽：四層各一個層框（由上到下 Level 0～3，Client 在最下面），每個模組一個方框放進它的層框，
    沒有模組的層框裡寫「（無）」與理由；overview.lines 的實作線、依賴線、Client 與說明照骨架轉成 flowchart，
    Client（actor）的組裝線改連到模組所在的層框，同一層只畫一條。"""
    modules = config["modules"]
    level_of = {mod["id"]: ld.module_level(mod) for mod in modules}
    actors, links, notes, current, problems = [], [], [], None, []
    for line in config.get("overview", {}).get("lines", []):
        text = line.strip()
        if current is not None:
            if text == "end note":
                notes.append(current)
                current = None
            else:
                current[1].append(text)
        elif m := re.match(r"^actor\s+(\w+)$", text):
            actors.append(m.group(1))
        elif "hidden" in text or not text:
            continue
        elif m := re.match(r"^(\w+)\s+<\|\.\.\s+(\w+)(?:\s*:\s*(.+))?$", text):
            links.append((m.group(2), m.group(1), m.group(3), None))
        elif m := re.match(r"^(\w+)\s+<\.(?:\[#(\w+)\])?\.\s+(\w+)(?:\s*:\s*(.+))?$", text):
            links.append((m.group(3), m.group(1), m.group(4), m.group(2)))
        elif m := re.match(r"^note\s+(?:right|left|top|bottom)\s+of\s+(\w+)$", text):
            current = (m.group(1), [])
        elif m := re.match(r"^note\s+(?:right|left|top|bottom)\s+of\s+(\w+)\s*:\s*(.+)$", text):
            notes.append((m.group(1), [m.group(2)]))
        else:
            problems.append(f"overview.lines 的「{text}」轉不成總覽：只認 actor、`A <|.. B : 標籤`、`A <.[#顏色]. B : 標籤`、"
                            "note … of X 與隱藏線")
    used = {level for level in level_of.values() if level is not None}
    empty = [level for level in LEVEL_NAMES if level not in used]
    # 空層的理由：Client 附註裡「沒有 Level <n>…：理由」那一行，取用後從附註拿掉，避免同一句寫兩處
    reasons = {}
    for _, texts in notes:
        for text in list(texts):
            m = EMPTY_NOTE_RE.match(text)
            if m and int(m.group(1)) in empty and int(m.group(1)) not in reasons:
                reasons[int(m.group(1))] = m.group(2).strip()
                texts.remove(text)
    notes = [(target, texts) for target, texts in notes if texts]
    # Client 的組裝線改連到層框；同一個 actor 連同一層只留一條
    drawn, seen = [], set()
    for src, dst, label, color in links:
        if src in actors and level_of.get(dst) is not None:
            dst = LEVEL_BOX_ID.format(level_of[dst])
            if (src, dst, label, color) in seen:
                continue
            seen.add((src, dst, label, color))
        drawn.append((src, dst, label, color))
    out = ["flowchart BT"]
    for level in sorted(LEVEL_NAMES, reverse=True):
        box = LEVEL_BOX_ID.format(level)
        out.append(f'  subgraph {box}["<b>Level {level} {LEVEL_NAMES[level]}</b>"]')
        if level in empty:
            reason = reasons.get(level, EMPTY_LEVEL_REASONS[level]).replace('"', "#quot;")
            out.append(f'    {box}_none["（無）{reason}"]')
        for mod in modules:
            if level_of[mod["id"]] == level:
                head, note = split_title(mod.get("title", ""))
                desc = mod.get("desc", "").replace("\\n", "<br>")
                out.append(f'    {mod["id"]}["<b>{head}</b>{"（" + note + "）" if note else ""}{"<br>" + desc if desc else ""}"]')
        out.append("  end")
    for actor in actors:
        out.append(f'  {actor}(["{actor}"])')
    out.append(f"  {OVERVIEW_LEGEND}")
    styles = []
    edges = []
    for src, dst, label, color in drawn:
        edges.append(f'  {src} -. "{label}" .-> {dst}' if label else f"  {src} -.-> {dst}")
        if color in OVERVIEW_COLORS:
            styles.append(f"  linkStyle {len(edges) - 1} stroke:{OVERVIEW_COLORS[color]},stroke-width:2px")
    for k, (target, text) in enumerate(notes, 1):
        nid = f"{target}_note{k}"
        out.append(f'  {nid}["{"<br>".join(text)}"]')
        edges.append(f"  {target} --- {nid}")
        styles.append(f"  linkStyle {len(edges) - 1} {NOTE_LINK_STYLE}")
        styles.append(f"  style {nid} {NOTE_STYLE}")
    # 隱藏線固定上下順序：Level 3 在 Level 2 之下……Client 在 Level 3 之下（空層沒有其他線，要靠它排位置）
    order = [LEVEL_BOX_ID.format(level) for level in sorted(LEVEL_NAMES, reverse=True)]
    edges += [f"  {low} ~~~ {high}" for low, high in zip(order, order[1:])]
    edges += [f"  {actor} ~~~ {order[0]}" for actor in actors]
    out += edges + styles
    out += [f"  style {LEVEL_BOX_ID.format(level)} {LEVEL_BOX_STYLE}" for level in LEVEL_NAMES]
    out += [f"  style {LEVEL_BOX_ID.format(level)}_none {EMPTY_LEVEL_STYLE}" for level in empty]
    out += [f"  style {mod['id']} {MODULE_STYLE}" for mod in modules]
    out.append(f"  {OVERVIEW_LEGEND_STYLE}")
    return "\n".join(out) + "\n", problems


def module_relations(model: dict, config: dict, extra: list[dict]) -> tuple[dict[str, list[dict]], list[str]]:
    """兩端在同一模組的關係（含自環線）直接放進那個模組；跨模組的關係放進依賴者模組那一張（pair_owner），
    pair_owner 為 null 的循環配對兩端各放一次。"""
    modules = config["modules"]
    order = [mod["id"] for mod in modules]
    module_of = {c: mod["id"] for mod in modules for c in mod.get("classes", [])}
    owners = config.get("pair_owner") or {}
    placed: dict[str, list[dict]] = {mid: [] for mid in order}
    problems = []
    for rel in model["relations"] + extra:
        ends = [module_of.get(rel["src"]), module_of.get(rel["dst"])]
        if None in ends:
            missing = [c for c, mid in zip((rel["src"], rel["dst"]), ends) if mid is None]
            problems.append(f"關係「{rel['src']} {rel['arrow']} {rel['dst']}」的 {'、'.join(missing)} 不在設定檔的任何模組")
            continue
        if ends[0] == ends[1]:  # 同一模組的線不是模組配對：list_dependencies.py 不算依賴，pair_owner 不會有 X_X
            placed[ends[0]].append(rel)
            continue
        a, b = sorted(ends, key=order.index)
        key = f"{a}_{b}"
        if key not in owners:
            problems.append(f"設定檔的 pair_owner 沒有 {key}：每一組有關聯的模組配對都要寫依賴者")
            continue
        targets = [owners[key]] if owners[key] else list(dict.fromkeys(ends))
        for mid in targets:
            placed[mid].append(rel)
    return placed, problems


def render_module(mod: dict, model: dict, relations: list[dict], module_of: dict) -> str:
    head, note = split_title(mod.get("title", ""))
    own = [c for c in mod.get("classes", []) if c in model["classes"]]
    outside = [c for c in dict.fromkeys(e for r in relations for e in (r["src"], r["dst"])) if module_of.get(c) != mod["id"]]
    out = ["classDiagram",
           f"  %% {head}{'（' + note + '）' if note else ''}：本模組的類別（含成員）、本模組往外的依賴；其他模組的類別只畫名稱",
           f"  {LEGEND}", f"  namespace {namespace_name(mod.get('title', ''), mod['id'])} {{"]
    for name in own:
        out += class_block(name, model["classes"][name], "    ")
    out.append("  }")
    out += [f"  class {name}{class_label(name, model['classes'][name])}" for name in outside]
    out += [relation_line(r) for r in relations]
    out += [f"  style {name} {KIND_STYLE[model['classes'][name]['kind']]}" for name in own + outside]
    return "\n".join(out) + "\n"


def verify(model: dict, config: dict, texts: dict[str, str], placed: dict[str, list[dict]]) -> list[str]:
    """每個類別與成員都在它的模組圖；每條關係至少在一張模組圖。"""
    problems = []
    by_module = {mod["id"]: name for name, mod in zip(list(texts)[1:], config["modules"])}
    for mod in config["modules"]:
        mmd = texts[by_module[mod["id"]]]
        for name in mod.get("classes", []):
            info = model["classes"].get(name)
            if info is None:
                continue
            if not re.search(rf"class {name}(?:\[\"[^\"]*\"\])? \{{", mmd):
                problems.append(f"{by_module[mod['id']]}：類別 {name} 不在它的模組圖")
                continue
            for member in info["members"]:
                if not is_getter(member) and mermaid_member(member, info["kind"]) not in mmd:
                    problems.append(f"{by_module[mod['id']]}：{name} 的成員「{member}」不在模組圖")
    everything = "".join(texts.values())
    for rel in model["relations"]:
        if relation_line(rel) not in everything:
            problems.append(f"關係「{rel['src']} {rel['arrow']} {rel['dst']}」不在任何一張模組圖")
    return problems


def write_tree(folder: Path, texts: dict[str, str]) -> list[str]:
    """把 {相對路徑: 內容} 寫進 folder，刪除 folder/模組/ 底下這次沒有產生的 .mmd 與變空的資料夾；回傳刪除的相對路徑。"""
    for rel, text in texts.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))  # write_text 在 Windows 會把換行改成 CRLF
    deleted = []
    module_dir = folder / ld.MODULE_DIR
    for path in sorted(module_dir.rglob("*.mmd")):
        rel = path.relative_to(folder).as_posix()
        if rel not in texts:
            path.unlink()
            deleted.append(rel)
    for sub in sorted((p for p in module_dir.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(sub.iterdir()):
            sub.rmdir()
    return deleted


def publish(main_path: Path, topic: str, texts: dict[str, str], config: dict) -> tuple[list[str], list[str]]:
    """把 模組/ 與設定檔照同一結構複製到主圖旁，刪除舊結構（外層的 ood-<主題>-模組*.mmd、模組/ 底下不再產生的 .mmd）。"""
    outer = main_path.parent
    notes = []
    flat_re = re.compile(rf"^ood-{re.escape(topic)}-模組.+\.mmd$")
    for path in sorted(outer.iterdir()):
        if path.is_file() and flat_re.match(path.name):
            path.unlink()
            notes.append(f"刪除主圖旁舊的模組總覽或平鋪模組圖 {path.name}（改放 模組/）")
    notes += [f"刪除不再產生的 {rel}" for rel in write_tree(outer, texts)]
    outer_config = dict(config)
    outer_config["base"] = "."
    config_target = main_path.with_name(f"ood-{topic}-architecture.json")
    config_target.write_bytes((json.dumps(outer_config, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return list(texts) + [config_target.name], notes


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ⓓ 每一輪由主圖與本輪的架構設定檔，在本輪資料夾產出 模組/總覽.mmd 與每個模組一張、依 Level 分資料夾的 Mermaid 模組圖。")
    parser.add_argument("main", help="主圖 ood-<主題>.puml（需求檔旁）")
    parser.add_argument("--config", required=True, help="本輪的架構設定檔 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json；"
                                                        "依它的模組、pair_owner 與 overview 分圖，圖寫在它所在的資料夾")
    parser.add_argument("--publish", action="store_true", help="另把 模組/ 與設定檔照同一結構複製到主圖旁（ood-<主題>-architecture.json 的 base 改成 .），"
                                                               "並刪除舊的 ood-<主題>-模組*.mmd 與 模組/ 底下不再產生的 .mmd；主圖在 Ⓓ 之後又改過時，重跑同一道指令就會更新")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    main_path = Path(args.main)
    usage = ("例如 uv run <skill>/scripts/gen_mermaid.py docs/ood-<主題>.puml "
             "--config docs/ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json")
    if not main_path.is_file():
        print(f"錯誤：找不到主圖 {main_path}。請傳入需求檔旁的 ood-<主題>.puml，{usage}", file=sys.stderr)
        return 1
    m = MAIN_RE.match(main_path.name)
    if not m or MAIN_VERSIONED.match(main_path.name) or any(p.name.endswith("-history") for p in main_path.resolve().parents):
        print(f"錯誤：{main_path} 不是主圖：主圖是需求檔旁不帶版號的 ood-<主題>.puml，不是快照或舊的 ood-<主題>-v<n>.puml。{usage}", file=sys.stderr)
        return 1
    model = parse_puml(main_path.read_text(encoding="utf-8"))
    if not model["classes"]:
        print(f"錯誤：{main_path} 沒有可解析的類別。請確認它是 class、abstract class、interface 或 enum 宣告的 PlantUML 類別圖。", file=sys.stderr)
        return 1
    topic = m.group(1)
    config_path = Path(args.config)
    if not config_path.is_file():
        print(f"錯誤：找不到架構設定檔 {config_path}。請傳入本輪的 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪/architecture.json。", file=sys.stderr)
        return 1
    if ld.config_round(config_path) is None:
        print(f"錯誤：設定檔 {config_path} 不是 局部圖/v<n>-D-第<輪>輪/architecture.json：每一輪 Ⓓ 一個資料夾，設定檔與模組圖都放在裡面。"
              "請照架構圖判準 Rule 1 放（v<n> 是 Ⓓ 看的那一版快照）。", file=sys.stderr)
        return 1
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"錯誤：架構設定檔 {config_path} 不是合法的 JSON（{exc}）。", file=sys.stderr)
        return 1
    if not config.get("modules"):
        print(f"錯誤：架構設定檔 {config_path} 沒有 modules。", file=sys.stderr)
        return 1
    warnings = []
    local = config_path.parent.parent
    if local.name != "局部圖" or local.parent.name != f"ood-{topic}-history":
        warnings.append(f"本輪資料夾不在 ood-{topic}-history/局部圖/：模組圖照樣寫在設定檔旁，請確認放對資料夾（ooad 版本判準）")
    if config.get("main") and Path(config["main"]).name != main_path.name:
        warnings.append(f"設定檔的 main 是 {config['main']}，和傳入的主圖 {main_path.name} 不同")
    problems = parse_problems(model, main_path.name)
    problems += [f"{CONFIG}：{p}" for p in ld.layout_problems(config["modules"])]
    extra, extra_problems = extra_relations(config)
    problems += [f"{CONFIG}：{p}" for p in extra_problems]
    unknown = [c for mod in config["modules"] for c in mod.get("classes", []) if c not in model["classes"]]
    if unknown:
        problems.append(f"{CONFIG}：模組列出的類別不在主圖：{'、'.join(unknown)}")
    placed, placing_problems = module_relations(model, config, extra)
    problems += [f"{CONFIG}：{p}" for p in placing_problems]
    overview, overview_problems = render_overview(config)
    problems += [f"{CONFIG}：{p}" for p in overview_problems]
    if problems:
        # 讀不到的寫法與排不出的檔名不產生 .mmd：產出會少類別、少關係、多出空的類別，或兩個模組寫到同一個檔
        print(json.dumps({"ok": False, "outputs": [], "problems": problems, "warnings": warnings}, ensure_ascii=False, indent=2))
        return 1
    module_of = {c: mod["id"] for mod in config["modules"] for c in mod.get("classes", [])}
    texts = {f"{ld.MODULE_DIR}/{ld.OVERVIEW_NAME}": overview}
    for mod in config["modules"]:
        texts[ld.module_diagram_path(mod)] = render_module(mod, model, placed[mod["id"]], module_of)
    problems = verify(model, config, texts, placed)
    folder = config_path.parent
    deleted = write_tree(folder, texts)
    warnings += [f"刪除本輪資料夾裡不再產生的 {rel}" for rel in deleted]
    outputs = [str(folder / rel) for rel in texts]
    published = []
    if args.publish and not problems:
        published, notes = publish(main_path, topic, texts, config)
        warnings += notes
    old = main_path.with_name(f"ood-{topic}.mmd")
    if old.exists():
        warnings.append(f"{old.name} 是舊的整張結構圖，已不再產生；看結構請改看本輪資料夾的 {ld.MODULE_DIR}/")
    print(json.dumps({"ok": not problems, "outputs": outputs, "published": published, "classes": len(model["classes"]),
                      "relations": len(model["relations"]) + len(extra), "problems": problems, "warnings": warnings},
                     ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
