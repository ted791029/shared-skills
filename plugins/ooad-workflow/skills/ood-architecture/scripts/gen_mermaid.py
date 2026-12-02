# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Ⓓ 每一輪由主圖（ood-<主題>.puml）與本輪的架構設定檔（ood-<主題>-history/局部圖/v<n>-D-第<輪>輪-architecture.json）
產出看結構用的 Mermaid 圖，和設定檔放在同一個 局部圖/ 資料夾，檔名開頭照設定檔的 v<n>-D-第<輪>輪，每一輪都產生：
    v<n>-D-第<輪>輪-模組總覽.mmd          模組總覽（flowchart）：每個模組一個方框，依設定檔 overview.lines 畫出實作線、依賴線、Client 的組裝線與說明；
                                         版面用的隱藏線略過；灰色與綠色的線以 linkStyle 上色；圖例與配色寫在本腳本
    v<n>-D-第<輪>輪-模組<k>-<模組代號>.mmd  第 k 個模組一張（classDiagram）：本模組的類別（含成員）放在模組框裡，本模組往外的依賴
                                   （兩端都在本模組的線直接畫在本模組；跨模組的線依設定檔 pair_owner 判定依賴者，
                                   pair_owner 為 null 的循環配對兩端各畫一次），
                                   設定檔 extra_relations 的線標「（Ⓓ：附註裡的依賴）」；其他模組的類別只畫名稱；骨架見 templates/structure-module.mmd
    v<n>-D-第<輪>輪-模組<k>-<代號>-視圖<i>-<區名>.mmd
                                   設定檔為模組寫了 views 時，另依分區產生視圖：視圖 0 名為「總覽」（flowchart，每區一個方框，
                                   箭頭上寫減線後區與區之間的線數）；視圖 1 起依 areas 的順序每區一張（classDiagram，骨架見
                                   templates/structure-view.mmd）：本區的類別含成員放在區框裡，其他區或其他模組的類別灰色虛框、只畫名稱。
區域視圖的減線規則（模組圖不套用，仍畫出全部）：
    1. 兩端有列舉的線不畫，列舉值照樣列在列舉的類別裡（Ambler, The Elements of UML 2.0 Style：Replace Relationships By Indicating Attribute Types）
    2. 指向 value_types 的線不畫，改成來源類別的屬性「-<角色或標籤>: <值型別>」，多重性大於 1 時加 []（同上）
    3. 父類別（含祖先）已有同一個目標的線時，子類別的依賴不畫（Redraw Inherited Associations Only When Something Changes）
    4. 同一對類別已有同方向的關聯時，依賴不畫（Do Not Model Implied Relationships）
    5. 子類別不重列祖先宣告為抽象的操作（本 skill 補充：實作抽象操作屬於繼承得來的介面，父類別已列出）
    6. 依賴只畫兩端都在本區的；關聯與繼承一端在本區就畫（Do Not Model Every Single Dependency；跨區的往來見視圖 0）
產生前檢查分區：類別超過 VIEW_LIMIT 個的模組必須有 views；areas 至少兩區，每區不超過 VIEW_LIMIT 個類別，
模組的每個類別（含列舉）恰好在一區；value_types 是模組裡的類別、不是列舉；區名不重複、不是「總覽」、可當檔名。
--publish 時改成資料夾結構：模組總覽 ood-<主題>-模組總覽.mmd 留在主圖旁，模組圖放 模組/模組<k>-<代號>/模組圖.mmd，
視圖放 模組/模組<k>-<代號>/視圖/<i>-<區名>.mmd；主圖旁舊的平鋪模組圖 ood-<主題>-模組<k>-<代號>.mmd 與 模組/ 底下不再產生的 .mmd 刪除。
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
# 檔名約定（ooad 版本判準 Rule 1、3）：主圖不帶版號；Ⓓ 的設定檔與模組圖在 ood-<主題>-history/局部圖/
MAIN_RE = re.compile(r"^ood-(.+)\.puml$")
MAIN_VERSIONED = re.compile(r"^ood-.+-v\d+\.puml$")
CONFIG_RE = re.compile(r"^(v\d+-D-第\d+輪)-architecture\.json$")
KIND = {"abstract class": "abstract", "class": "", "interface": "interface", "enum": "enumeration"}
SKELETON = Path(__file__).resolve().parent.parent / "templates" / "structure-module.mmd"
OVERVIEW_COLORS = {"green": "#16a34a", "gray": "#9ca3af"}
NOTE_LINK_STYLE = "stroke:#b59f3b,stroke-dasharray:3 3"
NOTE_STYLE = "fill:#fff8c4,stroke:#b59f3b,color:#111827,text-align:left"
MODULE_STYLE = "fill:#f3f4f6,stroke:#6b7280,color:#111827"
# 圖例畫進圖裡（%% 註解在預覽與轉圖時看不到）；模組總覽的圖例與配色只定義在這裡
OVERVIEW_LEGEND = 'legend["<b>圖例</b><br>方框＝模組，箭頭指向被依賴的一方<br>虛線＝擴充實作或使用<br>灰色線＝插件之間依賴穩定的具體類別<br>綠色線＝Client 組裝<br>黃色便條＝說明"]'
OVERVIEW_LEGEND_STYLE = "style legend fill:#ffffff,stroke:#9ca3af,stroke-dasharray:4 4,color:#111827,text-align:left"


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

VIEW_LIMIT = 15   # 一張圖的框內類別上限：超過就要分區，每區也不超過
VIEW_SKELETON = Path(__file__).resolve().parent.parent / "templates" / "structure-view.mmd"
BAD_NAME_RE = re.compile(r'[\\/:*?"<>|\s]')
VIEW_OVERVIEW_LEGEND = ('legend["<b>圖例</b><br>方框＝一個分區（不是模組），列出區裡的類別<br>'
                        '箭頭上的數字＝減線後由一區指向另一區的線數"]')


def load_view_skeleton(path: Path) -> dict:
    """從視圖骨架讀出圖例與三種配色（本區具體、本區抽象、其他區）。"""
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    legend = next((l for l in lines if l.startswith('note "<b>圖例</b>')), None)
    styles, last_comment = {}, ""
    for l in lines:
        if l.startswith("%% 重複開始"):
            last_comment = l
        m = re.match(r"^style \{\{class_name\}\} (.+)$", l)
        if m:
            key = "outside" if "其他區" in last_comment else "abstract" if "抽象" in last_comment else "concrete"
            styles[key] = m.group(1)
    if not (legend and {"abstract", "concrete", "outside"} <= styles.keys()):
        raise ValueError(f"視圖骨架 {path} 缺少圖例或三種 style 行（本區具體、本區抽象、其他區）")
    return {"legend": legend, "styles": styles}


try:
    VSK = load_view_skeleton(VIEW_SKELETON)
except (OSError, ValueError) as exc:
    sys.stderr.reconfigure(encoding="utf-8")
    print(f"錯誤：讀不到視圖骨架（{exc}）。請確認本 skill 的 templates/structure-view.mmd 存在，且有圖例與三種 style 行。", file=sys.stderr)
    sys.exit(1)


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
            problems.append(f"{name} 第 {rel['line']} 行的關係用到沒有宣告（或宣告讀不到）的類別 {'、'.join(missing)}：主圖要先宣告這些類別（Ⓓ 不改主圖，寫成本步的發現交回產生它的步驟）")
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
    """模組總覽：每個模組一個方框，overview.lines 的實作線、依賴線、Client 與說明照骨架轉成 flowchart。"""
    modules = config["modules"]
    out = ["flowchart BT"]
    for mod in modules:
        head, note = split_title(mod.get("title", ""))
        desc = mod.get("desc", "").replace("\\n", "<br>")
        out.append(f'  {mod["id"]}["<b>{head}</b>{"（" + note + "）" if note else ""}{"<br>" + desc if desc else ""}"]')
    links, notes, current, problems = [], [], None, []
    for line in config.get("overview", {}).get("lines", []):
        text = line.strip()
        if current is not None:
            if text == "end note":
                notes.append(current)
                current = None
            else:
                current[1].append(text)
        elif m := re.match(r"^actor\s+(\w+)$", text):
            out.append(f'  {m.group(1)}(["{m.group(1)}"])')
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
    out.append(f"  {OVERVIEW_LEGEND}")
    styles = []
    for i, (src, dst, label, color) in enumerate(links):
        out.append(f'  {src} -. "{label}" .-> {dst}' if label else f"  {src} -.-> {dst}")
        if color in OVERVIEW_COLORS:
            styles.append(f"  linkStyle {i} stroke:{OVERVIEW_COLORS[color]},stroke-width:2px")
    for k, (target, text) in enumerate(notes, 1):
        nid = f"{target}_note{k}"
        out.append(f'  {nid}["{"<br>".join(text)}"]')
        out.append(f"  {target} --- {nid}")
        styles.append(f"  linkStyle {len(links) + k - 1} {NOTE_LINK_STYLE}")
        styles.append(f"  style {nid} {NOTE_STYLE}")
    out += styles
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


def rel_shape(rel: dict) -> tuple[str, str, str]:
    """回傳 (種類, 起點, 終點)：inherit 的起點是子類別、終點是父類別；dep、assoc 的起點是依賴者、終點是被依賴者。"""
    left, _, right = ARROW_RE.fullmatch(rel["arrow"]).group("left", "body", "right")
    if left in ("<|", "^"):
        return "inherit", rel["dst"], rel["src"]
    if right in ("|>", "^"):
        return "inherit", rel["src"], rel["dst"]
    kind = "dep" if ".." in mermaid_arrow(rel["arrow"], rel["style"]) else "assoc"
    if left == "<" and not right:
        return kind, rel["dst"], rel["src"]
    return kind, rel["src"], rel["dst"]


def ancestors(name: str, parents: dict[str, list[str]]) -> list[str]:
    out, todo = [], list(parents.get(name, []))
    while todo:
        p = todo.pop()
        if p not in out:
            out.append(p)
            todo += parents.get(p, [])
    return out


def op_name(member: str) -> str | None:
    m = re.match(r"^[+#~-]?\s*(\w+)\s*\(", member.replace("{abstract}", "").strip())
    return m.group(1) if m else None


def is_many(mult: str) -> bool:
    upper = mult.split("..")[-1]
    return upper == "*" or (upper.isdigit() and int(upper) > 1)


def reduce_relations(model: dict, relations: list[dict], value_types: set[str]):
    """套用減線規則 1～4；回傳 (留下的 (rel, 種類, 起點, 終點)、值型別改成的屬性 {類別: [屬性]}、父類別表)。"""
    enums = {c for c, info in model["classes"].items() if info["kind"] == "enumeration"}
    shapes = [(rel, *rel_shape(rel)) for rel in relations]
    parents: dict[str, list[str]] = {}
    for _, kind, a, b in shapes:
        if kind == "inherit":
            parents.setdefault(a, []).append(b)
    links = {(a, b) for _, kind, a, b in shapes if kind != "inherit"}
    assocs = {(a, b) for _, kind, a, b in shapes if kind == "assoc"}
    kept, attrs = [], {}
    for rel, kind, a, b in shapes:
        if kind != "inherit" and (a in enums or b in enums):
            continue
        if kind != "inherit" and b in value_types:
            if a != b:
                mult, role = split_end(rel["m2"] if b == rel["dst"] else rel["m1"])
                name = role or TRACE_RE.sub("", rel["label"]).strip() or b[0].lower() + b[1:]
                attrs.setdefault(a, []).append(f"-{name}: {b}{'[]' if is_many(mult) else ''}")
            continue
        if kind == "dep" and (any((p, b) in links for p in ancestors(a, parents)) or (a, b) in assocs):
            continue
        kept.append((rel, kind, a, b))
    return kept, attrs, parents


def view_members(name: str, info: dict, model: dict, parents: dict, extra: list[str]) -> list[str]:
    """區域視圖裡的成員：拿掉 getter 與祖先宣告為抽象的操作（減線規則 5），屬性在前、值型別改成的屬性接在屬性後、操作在後。"""
    inherited = {op_name(m) for p in ancestors(name, parents) for m in model["classes"].get(p, {}).get("members", [])
                 if "{abstract}" in m and "(" in m}
    members = [m for m in info["members"] if not is_getter(m)]
    if info["kind"] != "enumeration":
        members = [m for m in members if not ("(" in m and op_name(m) in inherited)]
    converted = [mermaid_member(m, info["kind"]) for m in members]
    return [m for m in converted if "(" not in m] + extra + [m for m in converted if "(" in m]


def render_area_view(mod: dict, index: int, area: dict, model: dict, kept: list, attrs: dict, parents: dict) -> str:
    own = [c for c in area["classes"] if c in model["classes"]]
    inside = set(own)
    rels = [r for r in kept if (r[2] in inside and r[3] in inside) or (r[1] != "dep" and (r[2] in inside or r[3] in inside))]
    outside = [c for c in dict.fromkeys(e for rel, *_ in rels for e in (rel["src"], rel["dst"])) if c not in inside]
    head, _ = split_title(mod.get("title", ""))
    out = ["classDiagram",
           f"  %% {head} 視圖 {index}：{area['name']}（本區的類別含成員；其他區或其他模組的類別只畫名稱）",
           f"  {VSK['legend']}", f"  namespace {namespace_name(area['name'], f'Area{index}')} {{"]
    for name in own:
        info = model["classes"][name]
        out.append(f"    class {name}{class_label(name, info)} {{")
        out += [f"      {m}" for m in view_members(name, info, model, parents, attrs.get(name, []))]
        out.append("    }")
    out.append("  }")
    out += [f"  class {name}{class_label(name, model['classes'][name])}" for name in outside]
    out += [relation_line(rel) for rel, *_ in rels]
    out += [f"  style {name} {VSK['styles']['abstract' if model['classes'][name]['kind'] in ('abstract', 'interface') else 'concrete']}"
            for name in own]
    out += [f"  style {name} {VSK['styles']['outside']}" for name in outside]
    return "\n".join(out) + "\n"


def render_view_overview(mod: dict, model: dict, kept: list) -> str:
    """視圖 0：每區一個方框列出區裡的類別（列舉不列），箭頭上寫減線後由一區指向另一區的線數。"""
    areas = mod["views"]["areas"]
    area_of = {c: i for i, area in enumerate(areas, 1) for c in area["classes"]}
    head, _ = split_title(mod.get("title", ""))
    out = ["flowchart LR", f"  %% {head} 視圖 0：總覽（各區之間的往來）"]
    for i, area in enumerate(areas, 1):
        names = [c for c in area["classes"] if model["classes"].get(c, {}).get("kind") != "enumeration"]
        out.append(f'  A{i}["<b>{area["name"]}</b><br>{"<br>".join(names)}"]')
    counts: dict[tuple[int, int], int] = {}
    for _, _, a, b in kept:
        x, y = area_of.get(a), area_of.get(b)
        if x and y and x != y:
            counts[(x, y)] = counts.get((x, y), 0) + 1
    out += [f"  A{x} -->|{n}| A{y}" for (x, y), n in sorted(counts.items())]
    out.append(f"  {VIEW_OVERVIEW_LEGEND}")
    out.append(f"  {OVERVIEW_LEGEND_STYLE}")
    out += [f"  style A{i} {MODULE_STYLE}" for i in range(1, len(areas) + 1)]
    return "\n".join(out) + "\n"


def view_problems(config: dict, model: dict) -> tuple[list[str], list[str]]:
    """分區的檢查：回傳 (問題, 提醒)。"""
    problems, warnings = [], []
    for mod in config["modules"]:
        classes = [c for c in mod.get("classes", []) if c in model["classes"]]
        views = mod.get("views")
        where = f"模組 {mod['id']}"
        if not views:
            if len(classes) > VIEW_LIMIT:
                problems.append(f"{where} 有 {len(classes)} 個類別，超過 {VIEW_LIMIT} 個：照 templates/module-views.json 在該模組寫 views，"
                                f"每區是一段使用情境、至少兩區、每區不超過 {VIEW_LIMIT} 個，每個類別恰好在一區，value_types 依架構圖判準；"
                                "分區只寫在 views，不改 modules、pair_owner 與總覽")
            continue
        if len(classes) <= VIEW_LIMIT:
            warnings.append(f"{where} 只有 {len(classes)} 個類別，不超過 {VIEW_LIMIT} 個，不必寫 views，拿掉它")
        areas = views.get("areas") or []
        if len(areas) < 2:
            problems.append(f"{where} 的 views.areas 要至少兩區")
        names = [str(a.get("name", "")) for a in areas]
        for name in names:
            if not name or BAD_NAME_RE.search(name) or name == "總覽":
                problems.append(f"{where} 的區名「{name}」不能當檔名：不可空白、不可含空白與 \\ / : * ? \" < > |，也不可叫「總覽」（視圖 0 已用）")
        for name in {n for n in names if names.count(n) > 1}:
            problems.append(f"{where} 的區名「{name}」重複")
        seen: dict[str, int] = {}
        for area in areas:
            members = area.get("classes") or []
            if len(members) > VIEW_LIMIT:
                problems.append(f"{where} 的「{area.get('name')}」有 {len(members)} 個類別，超過 {VIEW_LIMIT} 個：再分成兩區")
            for c in members:
                seen[c] = seen.get(c, 0) + 1
        missing = [c for c in classes if c not in seen]
        if missing:
            problems.append(f"{where} 的分區沒有涵蓋：{'、'.join(missing)}；模組的每個類別（含列舉）都要恰好在一區")
        dup = [c for c, n in seen.items() if n > 1]
        if dup:
            problems.append(f"{where} 的分區有類別重複出現：{'、'.join(dup)}")
        foreign = [c for c in seen if c not in mod.get("classes", [])]
        if foreign:
            problems.append(f"{where} 的分區列了不屬於本模組的類別：{'、'.join(foreign)}")
        for v in views.get("value_types") or []:
            if v not in mod.get("classes", []) or model["classes"].get(v, {}).get("kind") == "enumeration":
                problems.append(f"{where} 的 value_types「{v}」要是本模組裡的類別、不是列舉（列舉的線本來就不畫）")
    return problems, warnings


def view_texts(config: dict, model: dict, relations: list[dict]) -> list[tuple[int, dict, int, str, str]]:
    """有 views 的每個模組：回傳 [(k, 模組, 視圖編號, 區名, 內容)]，視圖 0 是總覽。"""
    out = []
    for k, mod in enumerate(config["modules"], 1):
        views = mod.get("views")
        if not views:
            continue
        kept, attrs, parents = reduce_relations(model, relations, set(views.get("value_types") or []))
        out.append((k, mod, 0, "總覽", render_view_overview(mod, model, kept)))
        for i, area in enumerate(views["areas"], 1):
            out.append((k, mod, i, area["name"], render_area_view(mod, i, area, model, kept, attrs, parents)))
    return out


def publish(main_path: Path, topic: str, overview: str, modules: list[tuple[int, dict, str]], views: list, config: dict) -> tuple[list[str], list[str]]:
    """把模組總覽、模組圖、視圖與設定檔複製到主圖旁的資料夾結構，刪除舊的平鋪模組圖與 模組/ 底下不再產生的 .mmd。"""
    outer = main_path.parent
    targets = {f"ood-{topic}-模組總覽.mmd": overview}
    for k, mod, text in modules:
        targets[f"模組/模組{k}-{mod['id']}/模組圖.mmd"] = text
    for k, mod, i, name, text in views:
        targets[f"模組/模組{k}-{mod['id']}/視圖/{i}-{name}.mmd"] = text
    for rel, text in targets.items():
        path = outer / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    notes = []
    flat_re = re.compile(rf"^ood-{re.escape(topic)}-模組\d+-.+\.mmd$")
    for path in sorted(outer.iterdir()):
        if path.is_file() and flat_re.match(path.name):
            path.unlink()
            notes.append(f"刪除主圖旁舊的平鋪模組圖 {path.name}（改放 模組/ 資料夾）")
    module_dir = outer / "模組"
    for path in sorted(module_dir.rglob("*.mmd")):
        rel = path.relative_to(outer).as_posix()
        if rel not in targets:
            path.unlink()
            notes.append(f"刪除不再產生的 {rel}")
    for folder in sorted((p for p in module_dir.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    outer_config = dict(config)
    outer_config["base"] = "."
    config_target = main_path.with_name(f"ood-{topic}-architecture.json")
    config_target.write_text(json.dumps(outer_config, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return list(targets) + [config_target.name], notes


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ⓓ 每一輪由主圖與本輪的架構設定檔，在設定檔所在的 局部圖/ 產出模組總覽與每個模組一張的 Mermaid 圖。")
    parser.add_argument("main", help="主圖 ood-<主題>.puml（需求檔旁）")
    parser.add_argument("--config", required=True, help="本輪的架構設定檔 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪-architecture.json；"
                                                        "依它的模組、pair_owner 與 overview 分圖，輸出檔名的 v<n>-D-第<輪>輪 取自它的檔名")
    parser.add_argument("--publish", action="store_true", help="另把模組圖、視圖與設定檔複製到主圖旁：ood-<主題>-模組總覽.mmd、"
                                                               "模組/模組<k>-<代號>/模組圖.mmd、模組/模組<k>-<代號>/視圖/<i>-<區名>.mmd、"
                                                               "ood-<主題>-architecture.json（base 改成 .），並刪除舊的平鋪模組圖與不再產生的 .mmd；"
                                                               "只用在呼叫者給定模組劃分、不跑迴圈的入口")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    main_path = Path(args.main)
    usage = ("例如 uv run <skill>/scripts/gen_mermaid.py docs/ood-<主題>.puml "
             "--config docs/ood-<主題>-history/局部圖/v<n>-D-第<輪>輪-architecture.json")
    if not main_path.is_file():
        print(f"錯誤：找不到主圖 {main_path}。請傳入需求檔旁的 ood-<主題>.puml，{usage}", file=sys.stderr)
        return 1
    m = MAIN_RE.match(main_path.name)
    if not m or MAIN_VERSIONED.match(main_path.name) or main_path.parent.name.endswith("-history") or main_path.parent.parent.name.endswith("-history"):
        print(f"錯誤：{main_path} 不是主圖：主圖是需求檔旁不帶版號的 ood-<主題>.puml，不是快照或舊的 ood-<主題>-v<n>.puml。{usage}", file=sys.stderr)
        return 1
    model = parse_puml(main_path.read_text(encoding="utf-8"))
    if not model["classes"]:
        print(f"錯誤：{main_path} 沒有可解析的類別。請確認它是 class、abstract class、interface 或 enum 宣告的 PlantUML 類別圖。", file=sys.stderr)
        return 1
    topic = m.group(1)
    config_path = Path(args.config)
    if not config_path.is_file():
        print(f"錯誤：找不到架構設定檔 {config_path}。請傳入本輪的 ood-<主題>-history/局部圖/v<n>-D-第<輪>輪-architecture.json。", file=sys.stderr)
        return 1
    c = CONFIG_RE.match(config_path.name)
    if not c:
        print(f"錯誤：設定檔檔名 {config_path.name} 不是 v<n>-D-第<輪>輪-architecture.json，讀不出模組圖的檔名開頭。"
              "請照架構圖判準 Rule 1 命名（v<n> 是 Ⓓ 看的那一版快照）。", file=sys.stderr)
        return 1
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"錯誤：架構設定檔 {config_path.name} 不是合法的 JSON（{exc}）。", file=sys.stderr)
        return 1
    if not config.get("modules"):
        print(f"錯誤：架構設定檔 {config_path.name} 沒有 modules。", file=sys.stderr)
        return 1
    warnings = []
    if config_path.parent.name != "局部圖" or config_path.parent.parent.name != f"ood-{topic}-history":
        warnings.append(f"設定檔不在 ood-{topic}-history/局部圖/：模組圖照樣寫在設定檔旁，請確認放對資料夾（ooad 版本判準 Rule 3）")
    if config.get("main") and Path(config["main"]).name != main_path.name:
        warnings.append(f"設定檔的 main 是 {config['main']}，和傳入的主圖 {main_path.name} 不同")
    problems = parse_problems(model, main_path.name)
    extra, extra_problems = extra_relations(config)
    problems += [f"{config_path.name}：{p}" for p in extra_problems]
    unknown = [c for mod in config["modules"] for c in mod.get("classes", []) if c not in model["classes"]]
    if unknown:
        problems.append(f"{config_path.name}：模組列出的類別不在主圖：{'、'.join(unknown)}")
    placed, placing_problems = module_relations(model, config, extra)
    problems += [f"{config_path.name}：{p}" for p in placing_problems]
    overview, overview_problems = render_overview(config)
    problems += [f"{config_path.name}：{p}" for p in overview_problems]
    v_problems, v_warnings = view_problems(config, model)
    problems += [f"{config_path.name}：{p}" for p in v_problems]
    warnings += [f"{config_path.name}：{w}" for w in v_warnings]
    if problems:
        # 讀不到的寫法不產生 .mmd：產出會少類別、少關係或多出空的類別
        print(json.dumps({"ok": False, "outputs": [], "problems": problems, "warnings": warnings}, ensure_ascii=False, indent=2))
        return 1
    prefix = c.group(1)
    module_of = {c: mod["id"] for mod in config["modules"] for c in mod.get("classes", [])}
    texts = {f"{prefix}-模組總覽.mmd": overview}
    for k, mod in enumerate(config["modules"], 1):
        texts[f"{prefix}-模組{k}-{mod['id']}.mmd"] = render_module(mod, model, placed[mod["id"]], module_of)
    problems = verify(model, config, texts, placed)
    views = view_texts(config, model, model["relations"] + extra)
    outputs = []
    local = dict(texts)
    local.update({f"{prefix}-模組{k}-{mod['id']}-視圖{i}-{name}.mmd": text for k, mod, i, name, text in views})
    for name, text in local.items():
        target = config_path.with_name(name)
        target.write_text(text, encoding="utf-8")
        outputs.append(str(target))
    published = []
    if args.publish and not problems:
        modules = [(k, mod, texts[f"{prefix}-模組{k}-{mod['id']}.mmd"]) for k, mod in enumerate(config["modules"], 1)]
        published, notes = publish(main_path, topic, overview, modules, views, config)
        warnings += notes
    old = main_path.with_name(f"ood-{topic}.mmd")
    if old.exists():
        warnings.append(f"{old.name} 是舊的整張結構圖，已不再產生；看結構請改看 局部圖/ 的 {'、'.join(texts)}")
    print(json.dumps({"ok": not problems, "outputs": outputs, "published": published, "classes": len(model["classes"]),
                      "relations": len(model["relations"]) + len(extra), "problems": problems, "warnings": warnings},
                     ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
