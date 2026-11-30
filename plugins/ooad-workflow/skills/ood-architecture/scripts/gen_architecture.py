# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Ⓓ 架構圖產生器：依架構設定檔，從最新的總版本（設計藍圖）產生模型檔（.iuml）與檢視檔（.puml）。

設定檔欄位（範例見 templates/architecture-config.example.json）：
    base            藍圖所在的資料夾，相對於設定檔（設定檔放在藍圖旁時寫 "."）
    blueprint       最新的總版本 ood-<主題>-v<n>.puml
    model_out       模型檔檔名 ood-<主題>-v<n>-architecture-model.iuml
    views_out       檢視檔檔名 ood-<主題>-v<n>-architecture.puml
    view_prefix     各張檢視 @startuml 後的名稱前綴 ood-<主題>-v<n>-architecture
    title_prefix    各張檢視標題的前綴
    overview_title  總覽圖標題在前綴之後的部分（可省略，預設「模組總覽」）
    modules         [{id, title, desc, classes, nodesep?, layout?}]，依序；標題以「Level 0」開頭的是核心概念模組（每個設計需求的主體一個），其餘是插件
    pair_owner      {"<模組>_<模組>": 依賴者模組}，每一組有關聯的模組配對都要寫（同模組寫 "L0_L0": "L0"）
    extra_relations Ⓓ 新畫的線（藍圖只寫在附註裡的依賴），每行一條，標 [Ⓓ]
    model_header    模型檔檔頭的註解行（不含開頭的 '）
    views_header    檢視檔第一張圖（總覽）檔頭的註解行（不含開頭的 '）
    overview        {lines}：總覽圖在模組框之後的內容（Client、模組之間的線、附註）

產生的內容：
    模型檔：C_<類別> 完整定義、D_<類別> 只有宣告、N_<類別> 附註、R_<模組>_<模組> 關聯；每條關聯只出現在一段
    檢視檔：第一張是總覽；其後每個模組一張，只畫本模組往外的依賴（pair_owner 指定的依賴者那一張；pair_owner 為 null 的循環配對兩端各一張），
            本模組引進 C_ 與 N_（N_ 寫在模組框裡），依賴另一端的類別只引進 D_
    藍圖的隱藏線不搬進模型檔；版面用的隱藏線寫在設定檔的 layout，只放進該張檢視
stdout 輸出 JSON：產生時是兩個檔的路徑；--dry 時是沒有分類的行與關聯的分組，不寫檔。"""

import argparse
import json
import re
import sys
from pathlib import Path

PAT_CLS = re.compile(r'^(abstract class|class|interface|enum)\s+(\w+)(.*?)\s*(\{)?\s*$')
PAT_NOTE = re.compile(r'^note\s+(left|right|top|bottom)\s+of\s+(\w+)(::\w+)?\s*(:.*)?$')
PAT_ARROW = re.compile(r'(--|\.\.|->|<-|<\||\|>|<\.|\.>|\]\.|\.\[|\]-|-\[)')
COMMON = ['!pragma layout smetana', 'hide empty members', 'skinparam classAttributeIconSize 0',
          'skinparam shadowing false', 'skinparam nodesep {nodesep}', 'skinparam ranksep 60',
          'skinparam packageStyle rectangle']
REQUIRED = ('base', 'blueprint', 'model_out', 'views_out', 'view_prefix', 'title_prefix', 'modules', 'pair_owner',
            'model_header', 'views_header', 'overview')


class ConfigError(Exception):
    pass


def parse_blueprint(lines, classes):
    cls_full, cls_decl, notes, rels, skipped = {}, {}, {c: [] for c in classes}, [], []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s or s.startswith(("'", '@', '!', 'skinparam', 'hide', 'title')):
            i += 1
            continue
        m = PAT_CLS.match(s)
        if m:
            kind, name, rest, brace = m.groups()
            cls_decl[name] = [f'{kind} {name}{rest}'.rstrip()]
            if brace:
                k = i
                while lines[k].strip() != '}':
                    k += 1
                cls_full[name] = lines[i:k + 1]
                i = k + 1
            else:
                cls_full[name] = [line]
                i += 1
            continue
        m = PAT_NOTE.match(s)
        if m:
            name = m.group(2)
            if name not in notes:
                raise ConfigError(f'錯誤：藍圖的附註掛在模組表沒有的類別 {name}：{s}。請把 {name} 分進一個模組。')
            if m.group(4):
                notes[name].append(line)
                i += 1
            else:
                k = i
                while lines[k].strip() != 'end note':
                    k += 1
                notes[name] += lines[i:k + 1]
                i = k + 1
            continue
        if s.startswith('note on link'):
            k = i
            while lines[k].strip() != 'end note':
                k += 1
            rels[-1][1].extend(lines[i:k + 1])
            i = k + 1
            continue
        if '-[hidden]' in s:
            i += 1
            continue
        ends = relation_ends(s, classes)
        if ends:
            rels.append((ends, [line]))
            i += 1
            continue
        skipped.append(line)
        i += 1
    return cls_full, cls_decl, notes, rels, skipped


def relation_ends(s, classes):
    body = s.split(' : ')[0]
    ends = [w for w in re.findall(r'\b\w+\b', body) if w in classes]
    if ends and PAT_ARROW.search(body):
        return ends[0], ends[-1]
    return None


def load_config(cfg_path: Path) -> dict:
    cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
    missing = [key for key in REQUIRED if key not in cfg]
    if missing:
        raise ConfigError(f'錯誤：設定檔缺少欄位 {missing}。欄位的寫法見 templates/architecture-config.json。')
    return cfg


def build(cfg_path: Path) -> dict:
    """回傳 {model_path, views_path, model_text, views_text, skipped, groups, owner}；設定檔或藍圖有錯時丟 ConfigError。"""
    cfg = load_config(cfg_path)
    base = (cfg_path.parent / cfg['base']).resolve()
    modules = cfg['modules']
    order = [m['id'] for m in modules]
    mod_of = {c: m['id'] for m in modules for c in m['classes']}
    classes = set(mod_of)
    if len(classes) != sum(len(m['classes']) for m in modules):
        raise ConfigError('錯誤：有類別被分到兩個模組。每個類別只能出現在一個模組的 classes 裡。')

    blueprint = base / cfg['blueprint']
    if not blueprint.is_file():
        raise ConfigError(f'錯誤：找不到藍圖 {blueprint}。base 是藍圖所在的資料夾，相對於設定檔。')
    lines = blueprint.read_text(encoding='utf-8').split('\n')
    cls_full, cls_decl, notes, rels, skipped = parse_blueprint(lines, classes)
    missing = classes ^ set(cls_full)
    if missing:
        raise ConfigError(f'錯誤：藍圖和模組表的類別不一致：{sorted(missing)}。藍圖的每個類別都要分進一個模組，模組表不得有藍圖沒有的類別。')
    for e in cfg.get('extra_relations', []):
        ends = relation_ends(e, classes)
        if not ends:
            raise ConfigError(f'錯誤：extra_relations 讀不出兩端：{e}。兩端都要是模組表裡的類別。')
        rels.append((ends, [e]))

    def pair(a, b):
        x, y = sorted([mod_of[a], mod_of[b]], key=order.index)
        return f'{x}_{y}'

    groups = {}
    for (a, b), block in rels:
        groups.setdefault(pair(a, b), []).append(((a, b), block))
    owner = cfg['pair_owner']

    def keyorder(k):
        return order.index(k.split('_')[0]), order.index(k.split('_')[1])

    result = {'skipped': skipped, 'owner': owner, 'mod_of': mod_of,
              'groups': {k: [list(e) for e, _ in groups[k]] for k in sorted(groups, key=keyorder)}}
    if set(owner) != set(groups):
        result['owner_error'] = sorted(set(owner) ^ set(groups))
        return result
    if skipped:
        return result

    model = cfg['model_out']
    M = [f"' {h}" for h in cfg['model_header']]
    M.append('')
    for m in modules:
        M.append(f"' ===== {m['id']} {m['title']} =====")
        for c in m['classes']:
            M += [f'!startsub C_{c}'] + cls_full[c] + ['!endsub']
            M += [f'!startsub D_{c}'] + cls_decl[c] + ['!endsub']
            if notes[c]:
                M += [f'!startsub N_{c}'] + notes[c] + ['!endsub']
        M.append('')
    M.append("' ===== 關聯 =====")
    for k in sorted(groups, key=keyorder):
        M.append(f'!startsub R_{k}')
        for _, block in groups[k]:
            M += block
        M.append('!endsub')

    prefix, tprefix = cfg['view_prefix'], cfg['title_prefix']
    V = [f'@startuml {prefix}-overview'] + [f"' {h}" for h in cfg['views_header']]
    V += ['!pragma layout smetana', 'allowmixing', 'skinparam shadowing false', 'skinparam packageStyle rectangle',
          f'title {tprefix}：{cfg.get("overview_title", "模組總覽")}']
    for m in modules:
        V += [f'package "{m["title"]}" as {m["id"]} #FAFAFA {{', f'  rectangle "{m["desc"]}" as {m["id"]}x', '}']
    V += cfg['overview']['lines'] + ['@enduml', '']

    for m in modules:
        mid = m['id']
        keys = sorted([k for k in groups if owner[k] == mid or (owner[k] is None and mid in k.split('_'))],
                      key=keyorder)
        neighbors = {c for k in keys for e, _ in groups[k] for c in e if mod_of[c] != mid}
        V.append(f'@startuml {prefix}-{mid}')
        V.append(f"' {m['title']}：本模組的類別（含成員、附註）＋本模組往外的依賴＋依賴另一端的類別（只有宣告）。說明見本檔第一張圖的檔頭")
        V += [x.format(nodesep=m.get('nodesep', 30)) for x in COMMON]
        V.append(f'title {tprefix}：{m["title"]}')
        for mm in modules:
            own = mm['id'] == mid
            inc = [c for c in mm['classes'] if own or c in neighbors]
            if not inc:
                continue
            label = mm['title'] if own else f'{mm["title"]}（鄰近模組，只列宣告）'
            V.append(f'package "{label}" as {mm["id"]} {"#FAFAFA" if own else "#F0F0F0"} {{')
            V += [f'!includesub {model}!{"C" if own else "D"}_{c}' for c in inc]
            if own:
                V += [f'!includesub {model}!N_{c}' for c in mm['classes'] if notes[c]]
            V.append('}')
        V += [f'!includesub {model}!R_{k}' for k in keys]
        V += m.get('layout', [])
        V += ['@enduml', '']
    result.update({'model_path': base / model, 'views_path': base / cfg['views_out'],
                   'model_text': '\n'.join(M) + '\n', 'views_text': '\n'.join(V)})
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="依架構設定檔，從最新的總版本產生 Ⓓ 的模型檔與檢視檔。")
    parser.add_argument("config", help="架構設定檔 ood-<主題>-v<n>-architecture.json")
    parser.add_argument("--dry", action="store_true", help="只列出沒有分類的行與關聯的分組，不寫檔")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = parse_args()
    cfg_path = Path(args.config).resolve()
    if not cfg_path.is_file():
        print(f"錯誤：找不到設定檔 {cfg_path}。請傳入 ood-<主題>-v<n>-architecture.json 的路徑。", file=sys.stderr)
        return 1
    try:
        result = build(cfg_path)
    except (ConfigError, json.JSONDecodeError) as error:
        print(str(error) if isinstance(error, ConfigError) else f"錯誤：設定檔不是合法的 JSON：{error}。", file=sys.stderr)
        return 1
    if args.dry:
        print(json.dumps({"skipped": result["skipped"],
                          "groups": {f"R_{k}": {"owner": result["owner"].get(k), "relations": v}
                                     for k, v in result["groups"].items()}}, ensure_ascii=False, indent=2))
        return 0
    if "owner_error" in result:
        print(f"錯誤：pair_owner 和實際的模組配對不一致：{result['owner_error']}。每一組有關聯的模組配對都要寫依賴者，"
              "沒有關聯的配對不寫；依賴者可用 list_dependencies.py --config 列出。", file=sys.stderr)
        return 1
    if result["skipped"]:
        print(f"錯誤：藍圖有沒有分類的行：{result['skipped']}。請改成類別、成員、線或附註的寫法。", file=sys.stderr)
        return 1
    result["model_path"].write_text(result["model_text"], encoding="utf-8")
    result["views_path"].write_text(result["views_text"], encoding="utf-8")
    print(f"已產生 {result['model_path'].name}、{result['views_path'].name}", file=sys.stderr)
    print(json.dumps({"model": str(result["model_path"]), "views": str(result["views_path"])}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
