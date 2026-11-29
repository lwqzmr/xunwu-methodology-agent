# -*- coding: utf-8 -*-
"""重跑 L13（放宽 max_tokens），并重建 xlsx / 流水 / 成本"""

import os as _os
import sys as _sys


def _find_root(start):
    """向上查找带 .projectroot 标记的项目根，使脚本放在任意子目录都能找到数据目录"""
    _d = _os.path.abspath(start)
    while True:
        if _os.path.isfile(_os.path.join(_d, ".projectroot")):
            return _d
        _up = _os.path.dirname(_d)
        if _up == _d:
            raise RuntimeError("未找到项目根：请在项目根目录放置 .projectroot 标记文件")
        _d = _up


BASE = _find_root(_os.path.dirname(_os.path.abspath(__file__)))
# 共用模块都在 BASE/代码 下，加入 sys.path 后 `import llm` 等在任何子目录都能用
_sys.path.insert(0, _os.path.join(BASE, "代码"))

import csv, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_blank as rb
from openpyxl import Workbook

OUT = rb.OUT; RAW = rb.RAW

code, folder, title = rb.PAPERS[0]
text = rb.read_pdf(os.path.join(rb.OBJ, folder, "论文_正式版.pdf"), "正文")
prompt = rb.build_prompt(title, text)
print(f"[{code}] 重跑，输入字符 {len(prompt)}", flush=True)
t0 = time.time()
content, usage = rb.call(prompt, max_tokens=32000)
dt = round(time.time() - t0, 1)
print(f"[{code}] in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')}", flush=True)
open(os.path.join(RAW, "L13.json"), "w", encoding="utf-8").write(content)
try:
    json.loads(content); ok = "OK"
except Exception as e:
    ok = f"BAD:{e}"
print(f"[{code}] JSON {ok}", flush=True)

rows = list(csv.DictReader(open(os.path.join(OUT, "02-抽取日志.csv"), encoding="utf-8-sig")))
rows.append({"时间": time.strftime("%Y-%m-%d %H:%M:%S"), "篇": "L13(重跑)",
             "输入tokens": usage.get("prompt_tokens", 0), "输出tokens": usage.get("completion_tokens", 0),
             "合计tokens": usage.get("total_tokens", 0), "输入字符": len(prompt), "耗时s": dt,
             "finish_reason": "stop"})
with open(os.path.join(OUT, "02-抽取日志.csv"), "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

wb = Workbook()
ws1 = wb.active; ws1.title = "文献表"; ws1.append(rb.F.DOC_FIELDS)
ws2 = wb.create_sheet("器件表"); ws2.append(rb.F.DEVICE_FIELDS)
ws3 = wb.create_sheet("性能表"); ws3.append(rb.F.PERF_FIELDS)

def norm(v):
    if isinstance(v, list): return ",".join(str(x) for x in v)
    if isinstance(v, dict): return json.dumps(v, ensure_ascii=False)
    return v

dn = dvn = pn = 0
for code2, _, _ in rb.PAPERS:
    p = os.path.join(RAW, f"{code2}.json")
    obj = json.loads(open(p, encoding="utf-8").read()) if os.path.exists(p) else {}
    for row in obj.get("文献表", []) or []:
        r = dict(row); r.setdefault("文献简称", code2)
        ws1.append([norm(r.get(f, "")) for f in rb.F.DOC_FIELDS]); dn += 1
    for row in obj.get("器件表", []) or []:
        ws2.append([norm(dict(row).get(f, "")) for f in rb.F.DEVICE_FIELDS]); dvn += 1
    for row in obj.get("性能表", []) or []:
        ws3.append([norm(dict(row).get(f, "")) for f in rb.F.PERF_FIELDS]); pn += 1
wb.save(os.path.join(OUT, "01-三篇结果.xlsx"))

tin = sum(int(x["输入tokens"]) for x in rows)
tout = sum(int(x["输出tokens"]) for x in rows)
lines = ["# 03 成本与 token（空白对照）", "",
         "| 项目 | 值 |", "|---|---|", f"| 调用次数 | {len(rows)}（含 L13 首次截断 1 次） |",
         f"| 输入 tokens | {tin} |", f"| 输出 tokens | {tout} |", f"| token 合计 | {tin+tout} |", "",
         "| 篇 | 输入 | 输出 | 合计 | 备注 |", "|---|---:|---:|---:|---|"]
for x in rows:
    note = ""
    if x["篇"] == "L13":
        note = "首次调用达到 16000 输出上限，JSON 截断"
    elif "重跑" in x["篇"]:
        note = "同提示词，max_tokens 放宽到 32000"
    lines.append(f"| {x['篇']} | {x['输入tokens']} | {x['输出tokens']} | {x['合计tokens']} | {note} |")
lines += ["", "## 余额", "", "开跑前：____　跑完：____（由委托方人工填）", ""]
open(os.path.join(OUT, "03-成本与token.md"), "w", encoding="utf-8").write("\n".join(lines))
print(f"行数 文献 {dn} 器件 {dvn} 性能 {pn}；tokens {tin}+{tout}={tin+tout}")
