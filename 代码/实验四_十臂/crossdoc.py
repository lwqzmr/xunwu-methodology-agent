# -*- coding: utf-8 -*-
"""crossdoc.py —— C 组：跨文档调查（语料量超过上下文）

三臂：
  C0 硬塞：8 篇拼起来，按上下文预算截断 → 一次作答（装不下的篇目只能写"未读"）
  C1 分篇自由笔记：逐篇读，每篇写一段自由格式笔记 → 汇总
  C2 分篇按纲目登记：逐篇读，每篇按固定格式登记 → 汇总

C0 vs C1 = 调查（分批）是否必要
C1 vs C2 = 调查纲目（统一登记格式）是否必要
"""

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

import argparse
import json
import os
import re
import sys
import time

import local_llm

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")

KEYS = ["Z13", "C12", "W15", "C22", "K15", "L13", "B14", "D14"]

TABLE_SPEC = """输出一个 JSON 对象，键为论文代号，值为该篇的记录：
{
  "Z13": {"best_responsivity_aw": 数字或 null, "wavelength_nm": 数字或 null, "layer_count": "单层/双层/少层/多层/未说明/未读"},
  ...（八篇全部列出）
}
另外在 "visible_over_1aw" 键下给出数组：在 400-700 nm 可见光范围内、最高响应度大于 1 A/W 的论文代号。"""

ONE_CALL_PROMPT = """下面是把多篇论文拼在一起的文本（受上下文长度限制，可能只有前几篇是完整的）。

请为每一篇给出记录。

""" + TABLE_SPEC + """

规则：
1. 只依据给你的文本作答；
2. 文本里完全没有出现的论文，layer_count 填"未读"，其余填 null；
3. 数值不带单位；
4. 只输出 JSON，不要解释。

【论文文本】
@@CORPUS@@
"""

NOTE_PROMPT = """读下面这一篇论文，写一段不超过 200 字的中文笔记。

笔记必须写清三件事：
1. 论文声称的最高光响应度是多少（A/W）；
2. 这个数值是在什么波长下测得的（nm）；
3. 材料是几层。

原文没有明确给出的，就写"未报告"，不要推算。

只输出笔记本身。

【论文代号】@@KEY@@

【论文原文】
@@PAPER@@
"""

FORM_PROMPT = """读下面这一篇论文，按固定格式登记一行记录。

输出一个 JSON 对象：
{"key": "@@KEY@@", "best_responsivity_aw": 数字或 null, "wavelength_nm": 数字或 null, "layer_count": "单层/双层/少层/多层/未说明"}

规则：
1. 只依据论文原文作答；
2. 原文没有明确给出的填 null 或"未说明"，禁止推算；
3. 若原文响应度单位是 mA/W，必须除以 1000 换算成 A/W；
4. 只输出 JSON，不要解释。

【论文原文】
@@PAPER@@
"""

AGG_PROMPT = """下面是调查员对八篇论文的逐篇记录。请据此完成汇总。

""" + TABLE_SPEC + """

规则：只依据下面的记录作答，不要引入外部知识；记录里没有的填 null 或"未读"。只输出 JSON。

【逐篇记录】
@@RECORDS@@
"""


def clean(txt):
    if not txt:
        return ""
    s = txt.strip()
    if "```" in s:
        parts = s.split("```")
        if len(parts) > 1:
            s = parts[1]
            if s.lstrip().lower().startswith("json"):
                s = s.lstrip()[4:]
    return s.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["C0", "C1", "C2"])
    ap.add_argument("--model", default=local_llm.DEFAULT_MODEL)
    ap.add_argument("--max-chars", type=int, default=76000)
    args = ap.parse_args()

    os.makedirs(LEDGER, exist_ok=True)
    lp = os.path.join(LEDGER, "local_ledger.csv")
    new = not os.path.exists(lp)
    lf = open(lp, "a", encoding="utf-8", newline="")
    if new:
        lf.write("篇,臂,模型,输入字符,prompt_tokens,completion_tokens,耗时s,finish\n")

    t_all = time.time()
    out = {}

    if args.arm == "C0":
        parts, covered = [], []
        used = 0
        for k in KEYS:
            t = open(os.path.join(MAT, k, "paper.txt"), encoding="utf-8").read()
            block = f"\n\n===== 论文 {k} =====\n" + t
            if used + len(block) > args.max_chars:
                break
            parts.append(block)
            covered.append(k)
            used += len(block)
        corpus = "".join(parts)
        print(f"[C0] 装入 {covered}  共 {used} 字符", flush=True)
        user = ONE_CALL_PROMPT.replace("@@CORPUS@@", corpus)
        t0 = time.time()
        r = local_llm.chat(args.model, "你是二维材料光电器件文献的调查员。", user, max_tokens=1200)
        dt = time.time() - t0
        out = local_llm.parse_json(clean(r.get("content", ""))) or {"_raw": r.get("content")}
        lf.write(f"ALL,C0,{args.model},{used},{r.get('prompt_tokens', 0)},{r.get('completion_tokens', 0)},{dt:.1f},{r.get('finish_reason', 'err')}\n")
        print(f"  {dt:.1f}s in={r.get('prompt_tokens')} out={r.get('completion_tokens')}", flush=True)
        out["_covered"] = covered

    else:
        records, kind = [], ("note" if args.arm == "C1" else "form")
        for k in KEYS:
            paper = open(os.path.join(MAT, k, "paper.txt"), encoding="utf-8").read()
            tpl = NOTE_PROMPT if kind == "note" else FORM_PROMPT
            user = tpl.replace("@@KEY@@", k).replace("@@PAPER@@", paper)
            t0 = time.time()
            r = local_llm.chat(args.model, "你是二维材料光电器件文献的调查员。", user, max_tokens=700)
            dt = time.time() - t0
            txt = clean(r.get("content", "")) if "error" not in r else ""
            if kind == "note":
                records.append(f"【{k}】{txt}")
                print(f"  {k} 笔记 {dt:.1f}s  {txt[:70]}", flush=True)
            else:
                obj = local_llm.parse_json(txt) or {}
                obj.setdefault("key", k)
                records.append(f"【{k}】{json.dumps(obj, ensure_ascii=False)}")
                print(f"  {k} 登记 {dt:.1f}s  {json.dumps(obj, ensure_ascii=False)[:80]}", flush=True)
            lf.write(f"{k},{args.arm},{args.model},{len(user)},{r.get('prompt_tokens', 0)},"
                     f"{r.get('completion_tokens', 0)},{dt:.1f},{r.get('finish_reason', 'err')}\n")
            lf.flush()

        rec = "\n".join(records)
        user = AGG_PROMPT.replace("@@RECORDS@@", rec)
        t0 = time.time()
        r = local_llm.chat(args.model, "你是二维材料光电器件文献的调查员。", user, max_tokens=1200)
        dt = time.time() - t0
        out = local_llm.parse_json(clean(r.get("content", ""))) or {"_raw": r.get("content")}
        lf.write(f"ALL,{args.arm}-agg,{args.model},{len(rec)},{r.get('prompt_tokens', 0)},"
                 f"{r.get('completion_tokens', 0)},{dt:.1f},{r.get('finish_reason', 'err')}\n")
        print(f"  汇总 {dt:.1f}s in={r.get('prompt_tokens')} out={r.get('completion_tokens')}", flush=True)
        out["_records"] = rec

    os.makedirs(os.path.join(OUT, "crossdoc"), exist_ok=True)
    json.dump({"model": args.model, "arm": args.arm, "result": out},
              open(os.path.join(OUT, "crossdoc", f"{args.arm}_{args.model}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"总耗时 {time.time() - t_all:.1f}s", flush=True)
    lf.close()


if __name__ == "__main__":
    sys.exit(main())
