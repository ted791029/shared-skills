# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""在 specs/truth/domain/ 與 plan 資料夾的 domain/ 之間同步主圖、架構設定檔與模組圖，並算出下一個句號 S#。

產出的位置（<主題> 是主圖檔名 ood-<主題>.puml 的主題；路徑相對於 domain/）：
  主圖        ood-<主題>.puml
  架構設定檔  ood-<主題>-architecture.json
  模組總覽    模組/總覽.mmd
  模組圖      模組/<Level 資料夾>/<模組名>.mmd（Level 資料夾是 L0-核心概念、L1-插件、L2-門面、L3-應用）
  舊結構只為了刪除而認得：外層的 ood-<主題>-模組總覽.mmd、平鋪的 ood-<主題>-模組<k>-<代號>.mmd，以及 模組/模組<k>-<代號>/ 底下的
  模組圖.mmd 與視圖。push 時 truth 裡的舊結構刪除（舊模組圖的類別與成員仍算進新舊比對），domain/ 裡還有時拒絕發布。

子命令：
  next-id  掃 truth 的主圖與 plan 的 domain/（主圖、需求.md、ooa-*.md）中出現的 S#，輸出下一個號碼。
  pull     domain/ 還沒有主圖時，把 truth 的產出照資料夾結構、去掉標色後複製到 domain/ 當這次的起點。已有主圖時沿用這次 plan 的進度；
           truth 在上次同步之後被改過（例如併入 main）而 domain/ 沒有還沒發布的修改時，換成 truth 現在的內容。兩邊都改過時拒絕，
           把 truth 的修改套進 domain/ 之後以 --merged 記下。
  push     把 domain/ 的產出照資料夾結構發布到 truth，刪除 truth 中不再產生的檔案（含舊結構）與變空的資料夾，
           並在模組圖標出這次 plan 新增的類別與成員；--dry-run 只列出異動，只有標色不同的圖註明「只有標色變動」。
           truth 在上次同步之後被改過時拒絕，否則會蓋掉別人的設計。

上次同步的內容：domain/.truth-sync.json 記下 pull 或 push 之後 truth 每個產出去掉標色的摘要，用來判斷 truth 與 domain/ 之後有沒有各自改過。

標色（只標模組圖；主圖與模組總覽不標）：
  新舊  以 truth 全部模組圖去色後的類別（名稱）與成員（類別＋屬性或操作的名稱，只改參數、型別或回傳值不算新）為舊，
        plan 的模組圖多出來的為新；關係不標。truth 的標色屬於同一個 plan 時（同一個 plan 再發布），那些元素仍算新。
        其他模組的類別只畫名稱，是新類別時一樣加藍框。
        truth 還沒有任何模組圖時（第一個建模的 plan）不標色，只留一行看不到的 %% 註解，讓這個 plan 再發布時也不標色。
  寫法  只用 Mermaid classDiagram 本身的語法與一般字元，不用 frontmatter 或 themeCSS（不支援的預覽器會看不到或畫不出圖）：
        新類別  檔尾加一行 style <類別> stroke:藍,stroke-width:4px（排在既有 style 行之後才蓋得過框線，底色照舊）。
        新成員  既有類別中新增的屬性與方法，在可見性符號後面加 🔵（例如 +🔵pause()）；新類別裡的成員不加。
                classDiagram 不支援替單一成員上色（成員裡的 <span> 照字顯示），所以用字元本身帶顏色的 🔵。
        另加一張圖例便條寫出 plan 名稱與兩種標法（便條裡 ; 會被當成語句結尾，不寫 ; 與 &nbsp;），
        與一行 %% 註解記下標色的 plan 與元素。
        去色＝拿掉 %% 註解、圖例便條、加的 style 行與 🔵；舊版寫在 frontmatter themeCSS 的標色與舊版圖例也認得。
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

MAIN_RE = re.compile(r"^ood-(?P<topic>[a-z0-9][a-z0-9-]*)\.puml$")
SYNC_FILE = ".truth-sync.json"
SENTENCE_RE = re.compile(r"(?<![A-Za-z0-9])S(\d+)")

NEW_BORDER = "#2563eb"
NEW_DOT = "🔵"
MARK_YAML = "# domain-design 標色"  # 舊版把標色寫在 frontmatter 的 themeCSS，去色時認得這行就拿掉整段 frontmatter
MARK_COMMENT = "%% domain-design 標色："
MARK_STYLE = f"stroke:{NEW_BORDER},stroke-width:4px"
MARK_NOTE = f"  note \"<b>{{plan}} 新增</b><br>藍色粗框＝新類別<br>{NEW_DOT}＝新屬性、新方法\""
# 現行與舊版的圖例便條（單行藍字、含新關係或藍字的多行）都要認得，去色時一併拿掉
MARK_NOTE_RE = re.compile(r"""^  note "(?:<span style='color:#[0-9a-f]{6}'><b>藍字、藍框、藍線＝[^<]* 新增</b></span>|<b>[^<]* 新增</b><br>.*(?:新關係|新方法))"$""")
MARK_STYLE_RE = re.compile(r"^  style \S+ " + re.escape(MARK_STYLE) + r"$")
MARK_DOT_RE = re.compile(r"^(\s*[+\-#~]?)" + NEW_DOT)
CLASS_HEAD_RE = re.compile(r"^\s*class\s+([^\s\[{]+)(?:\[.*\])?\s*(\{)?\s*$")
MEMBER_NAME_RE = re.compile(r"^[+\-#~]?\s*([^\s(:*]+)")


class Refused(Exception):
    pass


def truth_dir(plan_dir: Path) -> Path:
    return plan_dir.parent.parent / "truth" / "domain"


def main_diagrams(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and MAIN_RE.match(p.name))


def single_topic(folder: Path, label: str) -> str | None:
    found = main_diagrams(folder)
    if not found:
        return None
    if len(found) > 1:
        names = "、".join(p.name for p in found)
        raise Refused(f"{label} 有多張主圖：{names}；整個系統只能有一張主圖 ood-<主題>.puml，請刪除多餘的那張")
    return MAIN_RE.match(found[0].name).group("topic")


MODULE_DIAGRAM_RE = re.compile(r"^模組/L[0-3]-[^/]+/[^/]+\.mmd$")
OVERVIEW = "模組/總覽.mmd"
LEGACY_FOLDER_RE = re.compile(r"^模組/模組\d+-[^/]+/")
LEGACY_DIAGRAM_RE = re.compile(r"^模組/模組\d+-[^/]+/模組圖\.mmd$")


def artifacts(folder: Path, topic: str) -> dict[str, Path]:
    """回傳 folder 中屬於這個主題的產出（含舊的平鋪模組圖與 模組/ 底下所有 .mmd），鍵是相對於 folder 的路徑。"""
    result = {}
    for name in (f"ood-{topic}.puml", f"ood-{topic}-architecture.json"):
        path = folder / name
        if path.is_file():
            result[name] = path
    for path in sorted(folder.glob(f"ood-{topic}-模組*.mmd")):
        if path.is_file():
            result[path.name] = path
    module_dir = folder / "模組"
    if module_dir.is_dir():
        for path in sorted(module_dir.rglob("*.mmd")):
            if path.is_file():
                result[path.relative_to(folder).as_posix()] = path
    return result


def is_legacy(name: str, topic: str) -> bool:
    """舊結構：外層的 ood-<主題>-模組總覽.mmd、平鋪的 ood-<主題>-模組<k>-<代號>.mmd，與 模組/模組<k>-<代號>/ 底下的檔案（含視圖）。"""
    return re.fullmatch(rf"ood-{re.escape(topic)}-模組.+\.mmd", name) is not None or LEGACY_FOLDER_RE.match(name) is not None


def is_module_diagram(name: str, topic: str) -> bool:
    """要標色的模組圖：模組/<Level 資料夾>/<模組名>.mmd。"""
    return MODULE_DIAGRAM_RE.match(name) is not None


def is_old_module_diagram(name: str, topic: str) -> bool:
    """判斷新舊時 truth 裡算數的模組圖：現行的模組圖，以及舊結構的模組圖（舊的模組總覽與視圖不算）。"""
    flat = re.fullmatch(rf"ood-{re.escape(topic)}-模組\d+-.+\.mmd", name) is not None
    return is_module_diagram(name, topic) or flat or LEGACY_DIAGRAM_RE.match(name) is not None


def strip_marks(text: str) -> tuple[str, dict | None]:
    """拿掉標色（frontmatter、%% 註解、圖例便條、加的 style 行、🔵），回傳乾淨的內容與註解記下的標色（沒有時為 None）。"""
    lines = text.splitlines()
    if lines and lines[0] == "---" and "---" in lines[1:]:
        end = lines.index("---", 1)
        if MARK_YAML in lines[1:end]:
            lines = lines[end + 1:]
    marks, kept = None, []
    for line in lines:
        if line.startswith(MARK_COMMENT):
            marks = json.loads(line[len(MARK_COMMENT):])
            continue
        if MARK_NOTE_RE.match(line) or MARK_STYLE_RE.match(line):
            continue
        kept.append(MARK_DOT_RE.sub(r"\1", line))
    return "\n".join(kept) + ("\n" if text.endswith("\n") else ""), marks


def parse_diagram(text: str) -> dict:
    """讀出模組圖的類別與成員（含在成員區或操作區的第幾行、在檔案的第幾行）。"""
    classes, members = [], []
    current, counts = None, {}
    for number, line in enumerate(text.splitlines()):
        if current:
            body = line.strip()
            if body == "}":
                current = None
            elif body and not body.startswith("%%"):
                group = "methods" if "(" in body else "members"
                counts[group] += 1
                name = MEMBER_NAME_RE.match(body)
                members.append({"key": [current, group, name.group(1) if name else body],
                                "index": counts[group], "line": number})
            continue
        head = CLASS_HEAD_RE.match(line)
        if head:
            classes.append(head.group(1))
            if head.group(2):
                current, counts = head.group(1), {"members": 0, "methods": 0}
    return {"classes": classes, "members": members}


def element_keys(diagram: dict) -> dict[str, set]:
    return {"classes": set(diagram["classes"]), "members": {tuple(m["key"]) for m in diagram["members"]}}


def apply_marks(text: str, new: dict[str, set], plan: str) -> str:
    """替乾淨的模組圖加上這次新增的標色；這張圖沒有新增的元素時原樣回傳。"""
    diagram = parse_diagram(text)
    lines = text.splitlines()
    styles, marked = [], {"classes": [], "members": []}
    for name in dict.fromkeys(diagram["classes"]):
        if name in new["classes"]:
            styles.append(f"  style {name} {MARK_STYLE}")
            marked["classes"].append(name)
    for m in diagram["members"]:
        if tuple(m["key"]) in new["members"] and m["key"][0] not in new["classes"]:
            lines[m["line"]] = re.sub(r"^(\s*[+\-#~]?)", r"\g<1>" + NEW_DOT, lines[m["line"]], count=1)
            marked["members"].append(m["key"])
    if not marked["classes"] and not marked["members"]:
        return text
    # 加的 style 行排在最後一行內容之後（既有 style 行之後才蓋得過框線），檔尾的空行留在原位，去色時才能還原
    end = max((i for i, line in enumerate(lines) if line.strip()), default=0) + 1
    lines[end:end] = styles
    comment = MARK_COMMENT + json.dumps({"plan": plan, **marked}, ensure_ascii=False)
    note = MARK_NOTE.format(plan=plan)
    return "\n".join(lines[:1] + [comment, note] + lines[1:]) + ("\n" if text.endswith("\n") else "")


def first_plan_mark(text: str, plan: str) -> str:
    """第一個建模的 plan：不標色，只在 classDiagram 下一行留看不到的註解，讓同一個 plan 再發布時也不標色。"""
    lines = text.splitlines()
    comment = MARK_COMMENT + json.dumps({"plan": plan, "first": True}, ensure_ascii=False)
    return "\n".join(lines[:1] + [comment] + lines[1:]) + ("\n" if text.endswith("\n") else "")


def marked_texts(source: dict[str, Path], target: dict[str, Path], topic: str, plan: str) -> dict[str, str]:
    """算出要發布的每張模組圖（含標色）的內容；其他檔案不在回傳裡。"""
    old = {"classes": set(), "members": set()}
    carried = {"classes": set(), "members": set()}
    first = True
    for name, path in target.items():
        if not is_old_module_diagram(name, topic):
            continue
        clean, marks = strip_marks(path.read_text(encoding="utf-8"))
        for kind, keys in element_keys(parse_diagram(clean)).items():
            old[kind] |= keys
        if marks and marks.get("plan") == plan:
            if marks.get("first"):
                continue
            first = False
            carried["classes"] |= set(marks.get("classes", []))
            carried["members"] |= {tuple(k) for k in marks.get("members", [])}
        else:
            first = False
    current = {"classes": set(), "members": set()}
    for name, path in source.items():
        if is_module_diagram(name, topic):
            for kind, keys in element_keys(parse_diagram(strip_marks(path.read_text(encoding="utf-8"))[0])).items():
                current[kind] |= keys
    new = {kind: (current[kind] - old[kind]) | (current[kind] & carried[kind]) for kind in current}
    texts = {}
    for name, path in source.items():
        if not is_module_diagram(name, topic):
            continue
        clean, _ = strip_marks(path.read_text(encoding="utf-8"))
        texts[name] = first_plan_mark(clean, plan) if first else apply_marks(clean, new, plan)
    return texts


def remove_empty_dirs(folder: Path) -> None:
    module_dir = folder / "模組"
    if module_dir.is_dir():
        for sub in sorted((p for p in module_dir.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            if not any(sub.iterdir()):
                sub.rmdir()
        if not any(module_dir.iterdir()):
            module_dir.rmdir()


def check_plan_dir(plan_dir: Path) -> None:
    if not plan_dir.is_dir() or plan_dir.parent.name != "plans":
        raise Refused(
            f"找不到 plan 資料夾 {plan_dir.as_posix()}。請在專案根目錄執行，並傳入 specs/plans/<plan 資料夾名>，"
            "例如 specs/plans/20261212-093000-ranking"
        )


def digests(folder: Path) -> dict[str, str]:
    """folder 中每個產出去掉標色、統一換行之後的摘要；沒有主圖時是空的。"""
    topic = single_topic(folder, folder.as_posix())
    result = {}
    for name, path in artifacts(folder, topic).items() if topic else ():
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        clean = strip_marks(text)[0] if name.endswith(".mmd") else text
        result[name] = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:16]
    return result


def changed_names(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(name for name in {*before, *after} if before.get(name) != after.get(name))


def read_sync(domain: Path) -> dict[str, str] | None:
    """上次同步時 truth 的摘要；沒有紀錄時是 None。"""
    path = domain / SYNC_FILE
    if not path.is_file():
        return None
    try:
        return dict(json.loads(path.read_text(encoding="utf-8"))["files"])
    except (ValueError, KeyError, TypeError):
        raise Refused(f"{path.as_posix()} 讀不出內容，無法判斷 truth 之後有沒有被改過；請對照 truth 與 domain/ 的主圖，"
                      "把 truth 多出來的修改套進 domain/ 之後，執行 pull --merged 重新記錄")


def write_sync(domain: Path, files: dict[str, str]) -> None:
    text = json.dumps({"files": files}, ensure_ascii=False, indent=2) + "\n"
    (domain / SYNC_FILE).write_bytes(text.encode("utf-8"))


def copy_truth(truth: Path, domain: Path, topic: str) -> dict:
    """把 truth 的產出去掉標色後複製到 domain/，並記下這次同步的內容。"""
    domain.mkdir(parents=True, exist_ok=True)
    copied, unmarked = [], []
    for name, path in artifacts(truth, topic).items():
        (domain / name).parent.mkdir(parents=True, exist_ok=True)
        if name.endswith(".mmd"):
            text = path.read_text(encoding="utf-8")
            clean, _ = strip_marks(text)
            (domain / name).write_bytes(clean.encode("utf-8"))  # write_text 在 Windows 會把換行改成 CRLF
            if clean != text:
                unmarked.append(name)
        else:
            shutil.copy2(path, domain / name)
        copied.append((domain / name).as_posix())
    write_sync(domain, digests(truth))
    return {"topic": topic, "copied": copied, "unmarked": unmarked}


def run_next_id(plan_dir: Path) -> dict:
    domain = plan_dir / "domain"
    sources = list(main_diagrams(truth_dir(plan_dir))) + list(main_diagrams(domain))
    if domain.is_dir():
        sources += [p for p in sorted(domain.glob("*.md")) if p.name == "需求.md" or p.name.startswith("ooa-")]
    numbers = []
    for path in sources:
        numbers += [int(n) for n in SENTENCE_RE.findall(path.read_text(encoding="utf-8"))]
    current = max(numbers, default=0)
    return {"max": current, "next": current + 1, "scanned": [p.as_posix() for p in sources]}


def run_pull(plan_dir: Path, merged: bool) -> dict:
    domain, truth = plan_dir / "domain", truth_dir(plan_dir)
    existing, topic = single_topic(domain, domain.as_posix()), single_topic(truth, truth.as_posix())
    if merged:
        if not existing:
            raise Refused(f"{domain.as_posix()} 沒有主圖，沒有東西可以記錄；第一次請直接執行 pull")
        write_sync(domain, digests(truth))
        return {"copied": [], "note": "已記下 truth 現在的內容都套進 domain/ 了"}
    if not topic:
        if not existing:
            domain.mkdir(parents=True, exist_ok=True)
            write_sync(domain, {})
            return {"copied": [], "note": "truth 還沒有主圖，這次從空白開始"}
        return {"copied": [], "note": f"truth 還沒有主圖，沿用 domain/ 的 ood-{existing}.puml"}
    if not existing:
        return copy_truth(truth, domain, topic)
    kept = f"domain/ 已有主圖 ood-{existing}.puml，沿用這次 plan 的進度，不從 truth 複製"
    now, own, synced = digests(truth), digests(domain), read_sync(domain)
    if synced is None:
        return {"copied": [], "note": kept, "warnings": [] if now == own else [no_sync_warning(now, own)]}
    theirs, mine = changed_names(synced, now), changed_names(synced, own)
    if not theirs or now == own:
        return {"copied": [], "note": kept}
    if mine:
        raise Refused(f"truth 在上次同步之後被改過（{'、'.join(theirs)}），domain/ 也有還沒發布的修改（{'、'.join(mine)}）。"
                      "請以 truth 現在的主圖為底，把 domain/ 還沒發布的修改套上去存回 domain/，再執行 pull --merged 記下")
    for name in own.keys() - now.keys():
        (domain / name).unlink()
    remove_empty_dirs(domain)
    return copy_truth(truth, domain, topic) | {"note": f"truth 在上次同步之後被改過（{'、'.join(theirs)}），domain/ 沒有還沒發布的修改，已換成 truth 現在的內容"}


def no_sync_warning(truth: dict[str, str], domain: dict[str, str]) -> str:
    return (f"沒有上次同步的紀錄，無法判斷 truth 有沒有被別人改過。truth 與 domain/ 不同的檔案：{'、'.join(changed_names(truth, domain))}。"
            "發布前請確認這些差異都是這個 plan 的修改")


def run_push(plan_dir: Path, dry_run: bool) -> dict:
    domain = plan_dir / "domain"
    topic = single_topic(domain, domain.as_posix())
    if not topic:
        raise Refused(f"{domain.as_posix()} 沒有主圖 ood-<主題>.puml，沒有可以發布的設計；請先完成這次的設計")
    truth = truth_dir(plan_dir)
    truth_topic = single_topic(truth, truth.as_posix())
    if truth_topic and truth_topic != topic:
        raise Refused(
            f"domain/ 的主題 {topic} 與 truth 的主題 {truth_topic} 不同；整個系統只有一張主圖，"
            f"請把 domain/ 的檔名改回 ood-{truth_topic}*"
        )
    source = artifacts(domain, topic)
    legacy = [name for name in source if is_legacy(name, topic)]
    if legacy:
        raise Refused(f"domain/ 還有舊結構 {'、'.join(legacy)}；模組總覽與模組圖現在放在 模組/總覽.mmd 與 模組/<Level 資料夾>/<模組名>.mmd。"
                      "請以 ood-architecture 的 gen_mermaid.py --publish 重新發布到 domain/，"
                      "它會換成新結構並刪除舊檔，再發布到 truth")
    missing = [name for name in (f"ood-{topic}.puml", f"ood-{topic}-architecture.json", OVERVIEW) if name not in source]
    if missing or not any(MODULE_DIAGRAM_RE.match(name) for name in source):
        lacking = "、".join(missing) or "模組/<Level 資料夾>/<模組名>.mmd"
        raise Refused(f"domain/ 缺少 {lacking}；請先完成分模組，產出架構設定檔、模組總覽與模組圖後再發布")
    now, own, synced = digests(truth), digests(domain), read_sync(domain)
    theirs = changed_names(synced, now) if synced is not None else []
    if theirs and now != own:
        raise Refused(f"truth 在上次同步之後被改過：{'、'.join(theirs)}（通常是併入 main 帶進來的）。直接發布會蓋掉這些修改；"
                      "請先執行 pull 把它們帶進 domain/，重新核對設計後再發布")
    warnings = [no_sync_warning(now, own)] if synced is None and now and now != own else []
    target = artifacts(truth, topic) if truth_topic else {}
    plan = plan_dir.resolve().name
    texts = marked_texts(source, target, topic, plan)
    published = {name: texts[name].encode("utf-8") if name in texts else path.read_bytes() for name, path in source.items()}
    changes, marked = [], {}
    for name, content in published.items():
        if name in texts:
            _, marks = strip_marks(texts[name])
            if marks and not marks.get("first"):
                marked[name] = {kind: marks[kind] for kind in ("classes", "members")}
        if name not in target:
            changes.append({"change": "ADD", "target": f"domain/{name}"})
        elif content != target[name].read_bytes():
            item = {"change": "MOD", "target": f"domain/{name}"}
            if name in texts and strip_marks(texts[name])[0] == strip_marks(target[name].read_text(encoding="utf-8"))[0]:
                item["note"] = "只有標色變動"
            changes.append(item)
    for name in target:
        if name not in source:
            changes.append({"change": "DEL", "target": f"domain/{name}"})
    if not dry_run:
        truth.mkdir(parents=True, exist_ok=True)
        for item in changes:
            name = item["target"].split("/", 1)[1]
            if item["change"] == "DEL":
                (truth / name).unlink()
            else:
                (truth / name).parent.mkdir(parents=True, exist_ok=True)
                (truth / name).write_bytes(published[name])
        remove_empty_dirs(truth)
        write_sync(domain, digests(truth))
    return {"topic": topic, "dry_run": dry_run, "plan": plan, "changes": changes, "marked": marked, "warnings": warnings}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="在 specs/truth/domain/ 與 plan 的 domain/ 之間同步主圖、架構設定檔與模組圖，並算出下一個 S#。")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (("next-id", "輸出下一個句號 S#"), ("pull", "把 truth 的產出去掉標色後複製到 domain/ 當起點；已有主圖時，只在 truth 之後被改過、domain/ 又沒有還沒發布的修改時更新"),
                       ("push", "把 domain/ 的產出發布到 truth，並在模組圖標出這次 plan 新增的類別與成員")):
        cmd = sub.add_parser(name, help=text)
        cmd.add_argument("plan", help="plan 資料夾，例如 specs/plans/20261212-093000-ranking（在專案根目錄執行）；資料夾名就是標色寫出的 plan 名稱")
        if name == "pull":
            cmd.add_argument("--merged", action="store_true", help="兩邊都改過時，已把 truth 的修改套進 domain/ 之後使用：只記下 truth 現在的內容，不複製")
        if name == "push":
            cmd.add_argument("--dry-run", action="store_true", help="只列出對 truth 的 ADD、MOD、DEL（只有標色不同的註明「只有標色變動」），不寫入")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    plan_dir = Path(args.plan)
    try:
        check_plan_dir(plan_dir)
        if args.command == "next-id":
            result = run_next_id(plan_dir)
        elif args.command == "pull":
            result = run_pull(plan_dir, args.merged)
        else:
            result = run_push(plan_dir, args.dry_run)
    except Refused as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
