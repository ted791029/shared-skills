# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""由最終版設計藍圖（ood-<主題>-v<n>.puml）與它的架構設定檔（ood-<主題>-v<n>-architecture.json）在藍圖旁產出唯一的
Mermaid 類別圖 ood-<主題>.mmd（固定檔名，每次結束都覆寫）：只含類別、操作與關係，拿掉行為附註、類別附註、檔頭註解、
追溯標籤、版面用的隱藏線，以及 get 開頭、沒有參數的操作（getter）；
類別依設定檔的模組分組，每個模組一個框，框名只留模組標題第一個全形括號之前的層級與模組名，括號裡的 S# 與變化方式寫成框前的 %% 註解；
關係兩端只寫數量，PlantUML 寫在數量前的角色名（例如 "- state\\n1"）移到關係標籤；
圖例、類別標題與配色取自 templates/structure-diagram.mmd 骨架；類別依種類上色（抽象類別與介面黃底粗框、具體類別與列舉白底），不標 «C# 角色»，種類（«abstract» 等）寫進類別標題讓深色預覽也看得清楚。
產出後檢查 .mmd 的類別、成員（getter 除外）、關係和 .puml 一致。"""

import argparse
import json
import re
import sys
from pathlib import Path

CLASS_RE = re.compile(r'^(abstract\s+class|class|interface|enum)\s+(?:"[^"]*"\s+as\s+)?([A-Za-z_]\w*)((?:\s*<<[^>]*>>)*)\s*(#[0-9A-Fa-f]{6})?\s*\{\s*$')
STEREO_RE = re.compile(r"<<([^>]*)>>")
REL_RE = re.compile(r'^([A-Za-z_]\w*)\s+(?:"([^"]*)"\s+)?(\S*?(?:--|\.\.|-\[[^\]]*\]-)\S*)\s+(?:"([^"]*)"\s+)?([A-Za-z_]\w*)\s*(?::\s*(.*))?$')
TRACE_RE = re.compile(r"\s*\[[^\]]*\]\s*$")
GETTER_RE = re.compile(r"^[+#~-]?\s*get[A-Z0-9_]\w*\(\s*\)")
MULTIPLICITY_RE = re.compile(r"^(?:\*|\d+|\d+\.\.(?:\d+|\*))$")
TOPIC_RE = re.compile(r"^ood-(.+)-v\d+$")
KIND = {"abstract class": "abstract", "class": "", "interface": "interface", "enum": "enumeration"}
SKELETON = Path(__file__).resolve().parent.parent / "templates" / "structure-diagram.mmd"


def load_skeleton(path: Path) -> dict:
    """從骨架讀出圖例、抽象種類的類別標題寫法，以及具體與抽象兩種配色。"""
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    legend = next((l for l in lines if l.startswith("%% 圖例")), None)
    title = next((m.group(1) for l in lines if (m := re.match(r"^class \{\{class_name\}\}(\[.+\]) \{$", l))), None)
    styles, last_comment = {}, ""
    for l in lines:
        if l.startswith("%% 重複開始"):
            last_comment = l
        m = re.match(r"^style \{\{class_name\}\} (.+)$", l)
        if m:
            styles["abstract" if "抽象" in last_comment else "concrete"] = m.group(1)
    if not (legend and title and {"abstract", "concrete"} <= styles.keys()):
        raise ValueError(f"骨架 {path} 缺少圖例、抽象種類的類別標題或兩種 style 行")
    return {"legend": legend, "title": title, "styles": styles}


try:
    SK = load_skeleton(SKELETON)
except (OSError, ValueError) as exc:
    sys.stderr.reconfigure(encoding="utf-8")
    print(f"錯誤：讀不到 .mmd 骨架（{exc}）。請確認 ooad/templates/structure-diagram.mmd 存在，且有圖例、抽象種類的類別標題與兩種 style 行。", file=sys.stderr)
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
    """解析 PlantUML 類別圖：類別（種類、stereotype、成員）與關係；附註、註解與指令都略過。"""
    classes, relations, order = {}, [], []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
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
        if m and "hidden" not in m.group(3):
            src, m1, arrow, m2, dst, label = m.groups()
            relations.append({"src": src, "m1": m1, "arrow": arrow, "m2": m2, "dst": dst, "label": label or ""})
    return {"classes": classes, "order": order, "relations": relations}


def mermaid_arrow(arrow: str) -> str:
    """把 PlantUML 的箭頭換成 Mermaid 認得的寫法：去掉顏色與方向提示，保留線型與兩端符號。"""
    a = re.sub(r"-\[[^\]]*\]-", "--", arrow)
    a = re.sub(r"-(?:up|down|left|right)-", "--", a)
    return a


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
    m1 = f' "{mult1}"' if mult1 else ""
    m2 = f' "{mult2}"' if mult2 else ""
    text = f'{indent}{rel["src"]}{m1} {mermaid_arrow(rel["arrow"])}{m2} {rel["dst"]}'
    return f"{text} : {label}" if label else text


def render(model: dict, modules: list[dict] | None) -> str:
    out = ["classDiagram", f"  {LEGEND}"]
    if modules:
        placed = set()
        for mod in modules:
            head, note = split_title(mod.get("title", ""))
            out.append(f"  %% {head}{'（' + note + '）' if note else ''}")
            out.append(f"  namespace {namespace_name(mod.get('title', ''), mod['id'])} {{")
            for name in mod["classes"]:
                if name in model["classes"]:
                    out += class_block(name, model["classes"][name], "    ")
                    placed.add(name)
            out.append("  }")
        for name in model["order"]:
            if name not in placed:
                out += class_block(name, model["classes"][name])
    else:
        for name in model["order"]:
            out += class_block(name, model["classes"][name])
    out += [relation_line(r) for r in model["relations"]]
    out += [f"  style {name} {KIND_STYLE[model['classes'][name]['kind']]}" for name in model["order"]]
    return "\n".join(out) + "\n"


def verify(model: dict, mmd: str) -> list[str]:
    """確認 .mmd 涵蓋 .puml 的每個類別、成員與關係。"""
    problems = []
    for name, info in model["classes"].items():
        if not re.search(rf"class {name}(?:\[\"[^\"]*\"\])? \{{", mmd):
            problems.append(f"類別 {name} 不在 .mmd")
        for member in info["members"]:
            if is_getter(member):
                continue
            if mermaid_member(member, info["kind"]) not in mmd:
                problems.append(f"{name} 的成員「{member}」不在 .mmd")
    for rel in model["relations"]:
        if relation_line(rel) not in mmd:
            problems.append(f"關係「{rel['src']} {rel['arrow']} {rel['dst']}」不在 .mmd")
    return problems


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="由最終版藍圖與架構設定檔在藍圖旁產出唯一的 Mermaid 類別圖 ood-<主題>.mmd。")
    parser.add_argument("blueprint", help="最終版設計藍圖 ood-<主題>-v<n>.puml")
    parser.add_argument("--config", required=True, help="最終版架構設定檔 ood-<主題>-v<n>-architecture.json；類別依它的模組分框")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    blueprint = Path(args.blueprint)
    if not blueprint.is_file():
        print(f"錯誤：找不到藍圖 {blueprint}。請傳入最終版的 ood-<主題>-v<n>.puml，例如 uv run <skill>/scripts/gen_mermaid.py docs/ood-<主題>-v<n>.puml", file=sys.stderr)
        return 1
    model = parse_puml(blueprint.read_text(encoding="utf-8"))
    if not model["classes"]:
        print(f"錯誤：{blueprint} 沒有可解析的類別。請確認它是 class、abstract class、interface 或 enum 宣告的 PlantUML 類別圖。", file=sys.stderr)
        return 1
    m = TOPIC_RE.match(blueprint.stem)
    if not m:
        print(f"錯誤：藍圖檔名 {blueprint.name} 不是 ood-<主題>-v<n>.puml，讀不出主題。請傳入最終版藍圖，例如 docs/ood-<主題>-v<n>.puml", file=sys.stderr)
        return 1
    config_path = Path(args.config)
    if not config_path.is_file():
        print(f"錯誤：找不到架構設定檔 {config_path}。請傳入最終版的 ood-<主題>-v<n>-architecture.json。", file=sys.stderr)
        return 1
    config = json.loads(config_path.read_text(encoding="utf-8"))
    modules = config.get("modules") or []
    problems = []
    unknown = [c for mod in modules for c in mod.get("classes", []) if c not in model["classes"]]
    if unknown:
        problems.append(f"{config_path.name}：模組列出的類別不在藍圖：{'、'.join(unknown)}")
    mmd = render(model, modules)
    target = blueprint.with_name(f"ood-{m.group(1)}.mmd")
    target.write_text(mmd, encoding="utf-8")
    outputs = [str(target)]
    problems += [f"{target.name}：{p}" for p in verify(model, mmd)]
    print(json.dumps({"ok": not problems, "outputs": outputs, "classes": len(model["classes"]), "relations": len(model["relations"]), "problems": problems}, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
