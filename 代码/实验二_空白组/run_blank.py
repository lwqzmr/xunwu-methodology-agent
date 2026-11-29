# -*- coding: utf-8 -*-
"""空白对照组：单次调用直填三表，无流程设计"""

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

import csv, importlib.util, json, os, re, sys, time
import urllib.request
import fitz
from openpyxl import Workbook

BASE = r"C:\Users\lwqzmr\Desktop\作业类\agent实践作业\寻乌调查\空白对照"
OBJ = os.path.join(BASE, "调查对象")
OUT = os.path.join(BASE, "产出")
RAW = os.path.join(OUT, "_raw")
os.makedirs(RAW, exist_ok=True)

spec = importlib.util.spec_from_file_location("fields", os.path.join(OBJ, "字段定义.py"))
F = importlib.util.module_from_spec(spec); spec.loader.exec_module(F)

API = {
    "url": "https://api.deepseek.com/v1/chat/completions",
    "key": os.environ.get("DEEPSEEK_API_KEY", ""),
    "model": "deepseek-flash",
}
if not API["key"]:
    raise SystemExit("未设置环境变量 DEEPSEEK_API_KEY，拒绝运行。")

PAPERS = [
    ("L13", "2013_LopezSanchez_NatNano", "2013 Lopez-Sanchez, Nat. Nanotechnol."),
    ("B14", "2014_Buscema_NanoLett", "2014 Buscema, Nano Lett."),
    ("D14", "2014_Deng_ACSNano", "2014 Deng, ACS Nano"),
]

def read_pdf(path, tag):
    d = fitz.open(path)
    out = []
    for i, pg in enumerate(d, 1):
        t = pg.get_text().strip()
        if t:
            out.append(f"[{tag} p{i}]\n{t}")
    return "\n".join(out)

def schema_text():
    lines = []
    lines.append("【文献表】字段（一行）：" + "、".join(F.DOC_FIELDS))
    lines.append("【器件表】字段（每个器件一行）：" + "、".join(F.DEVICE_FIELDS))
    lines.append("【性能表】字段（每条性能一行）：" + "、".join(F.PERF_FIELDS))
    lines.append("")
    lines.append("【可选值】")
    for k, v in F.CHOICES.items():
        lines.append(f"- {k}: " + " / ".join(v))
    for k, v in F.MULTI.items():
        lines.append(f"- {k}（多选，英文逗号分隔）: " + " / ".join(v))
    return "\n".join(lines)

SYSTEM = ("你是二维材料光电器件文献的数据抽取助手。只依据用户给出的原文抽取，"
          "严禁使用外部知识或常识补值。原文未给出的字段一律写“未获取（文中没有）”。"
          "只输出一个 JSON 对象，不要解释、不要 markdown 代码块。")

def build_prompt(title, text):
    return f"""论文：{title}

任务：把这篇论文的信息抽成三张表，输出 JSON，顶层键固定为 "文献表"、"器件表"、"性能表"，每个值都是对象数组。

{schema_text()}

硬要求：
1. 一个器件一行；论文里出现多个器件（含补充材料中的）就分别建行，不得把不同器件的数据并到一行。
2. 一条性能记录 = 一个器件在一个测量条件下的一组数值；同一器件不同条件分多行。
3. 每条性能必须写清 波长_nm、偏压Vds_V、栅压Vg_V、原文光功率表述；原文没给的写“未获取（文中没有）”，并在“缺失条件”里列出。
4. 数值只填数字（不带单位）；单位按字段名约定换算（如 mA/W → A/W）。
5. 数据出处写到能复核的粒度（Fig./Table/页码）。
6. 文献简称格式：年份_第一作者姓_期刊缩写。
7. 器件/性能编号自行编号并在表内保持引用一致。

原文如下：
{text}
"""

def call(prompt, max_tokens=16000):
    body = {
        "model": API["model"],
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "temperature": 0.0,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        API["url"], data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + API["key"]},
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        data = json.loads(r.read().decode("utf-8"))
    msg = data["choices"][0]["message"]
    usage = data.get("usage", {})
    return msg.get("content", ""), usage

def main():
    ledger = []
    results = {}
    for code, folder, title in PAPERS:
        main_pdf = os.path.join(OBJ, folder, "论文_正式版.pdf")
        text = read_pdf(main_pdf, "正文")
        for fn in os.listdir(os.path.join(OBJ, folder)):
            if fn.startswith("补充材料") and fn.lower().endswith(".pdf"):
                text += "\n" + read_pdf(os.path.join(OBJ, folder, fn), "SI")
        prompt = build_prompt(title, text)
        print(f"[{code}] 输入字符 {len(prompt)}，调用中…", flush=True)
        t0 = time.time()
        content, usage = call(prompt)
        dt = round(time.time() - t0, 1)
        print(f"[{code}] 完成 {dt}s，tokens in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')}", flush=True)

        open(os.path.join(RAW, f"{code}.json"), "w", encoding="utf-8").write(content)
        try:
            obj = json.loads(content)
        except Exception as e:
            print(f"[{code}] JSON 解析失败：{e}", flush=True)
            obj = {}
        results[code] = obj
        ledger.append({
            "时间": time.strftime("%Y-%m-%d %H:%M:%S"), "篇": code,
            "输入tokens": usage.get("prompt_tokens", 0),
            "输出tokens": usage.get("completion_tokens", 0),
            "合计tokens": usage.get("total_tokens", 0),
            "输入字符": len(prompt), "耗时s": dt,
            "finish_reason": "" if not content else "stop",
        })

    # 写 xlsx
    wb = Workbook()
    ws1 = wb.active; ws1.title = "文献表"
    ws1.append(F.DOC_FIELDS)
    ws2 = wb.create_sheet("器件表"); ws2.append(F.DEVICE_FIELDS)
    ws3 = wb.create_sheet("性能表"); ws3.append(F.PERF_FIELDS)

    def norm(v):
        if isinstance(v, (int, float)):
            return v
        if isinstance(v, list):
            return ",".join(str(x) for x in v)
        return v

    doc_n = dev_n = perf_n = 0
    for code, _, _ in PAPERS:
        obj = results.get(code, {})
        for row in obj.get("文献表", []) or []:
            r = dict(row)
            r.setdefault("文献简称", code)
            ws1.append([norm(r.get(f, "")) for f in F.DOC_FIELDS]); doc_n += 1
        for row in obj.get("器件表", []) or []:
            ws2.append([norm(dict(row).get(f, "")) for f in F.DEVICE_FIELDS]); dev_n += 1
        for row in obj.get("性能表", []) or []:
            ws3.append([norm(dict(row).get(f, "")) for f in F.PERF_FIELDS]); perf_n += 1

    wb.save(os.path.join(OUT, "01-三篇结果.xlsx"))

    with open(os.path.join(OUT, "02-抽取日志.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(ledger[0].keys()))
        w.writeheader(); w.writerows(ledger)

    tin = sum(x["输入tokens"] for x in ledger)
    tout = sum(x["输出tokens"] for x in ledger)
    open(os.path.join(OUT, "03-成本与token.md"), "w", encoding="utf-8").write(
        "# 03 成本与 token（空白对照）\n\n"
        f"| 项目 | 值 |\n|---|---|\n| 调用次数 | {len(ledger)} |\n"
        f"| 输入 tokens | {tin} |\n| 输出 tokens | {tout} |\n| token 合计 | {tin+tout} |\n\n"
        "| 篇 | 输入 | 输出 | 合计 |\n|---|---:|---:|---:|\n"
        + "\n".join(f"| {x['篇']} | {x['输入tokens']} | {x['输出tokens']} | {x['合计tokens']} |" for x in ledger)
        + "\n\n## 余额\n\n开跑前：____　跑完：____（由委托方人工填）\n"
    )
    print(f"行数：文献 {doc_n}，器件 {dev_n}，性能 {perf_n}")
    print(f"tokens：in {tin} + out {tout} = {tin+tout}")

if __name__ == "__main__":
    main()
