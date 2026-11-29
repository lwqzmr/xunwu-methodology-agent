# -*- coding: utf-8 -*-
"""quote_first.py —— B7：全文 + 该字段重点行 + 强制"先抄原句再填值"

机制：不允许直接给值，必须先原样抄出依据句；抄不出就填 null。
对应寻乌调查的"记原话"纪律，直接打击幻觉与错配。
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
import sys
import time

import local_llm
from perfield import FIELDS, SYS, clean, merge
from retrieval2 import NET, collect
from retrieval import pack

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")

TPL = """下面是一篇论文的正文与补充材料（纯文本），以及调查员为该字段预先标出的重点行。

本次只问一个字段：{name}
定义：{definition}

工作要求（必须严格遵守）：
1. 先在原文里找出直接依据的那一句，把原句**逐字抄下来**放进 "quote"；
2. 再依据这句原句给出该字段的值；
3. 如果原文没有直接依据句（需要推算、需要常识补全），"quote" 必须为空字符串，值必须填 null 或"未说明"；
4. 数值不带单位；
5. 只输出一个 JSON 对象，形如：{contract_with_quote}

【调查员标出的重点行（可能有噪音）】
@@NAV@@

【论文原文】

@@PAPER@@
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="Z13,C12,W15,C22,K15")
    ap.add_argument("--arm", default="B7")
    ap.add_argument("--model", default=local_llm.DEFAULT_MODEL)
    args = ap.parse_args()

    os.makedirs(LEDGER, exist_ok=True)
    lp = os.path.join(LEDGER, "local_ledger.csv")
    new = not os.path.exists(lp)
    lf = open(lp, "a", encoding="utf-8", newline="")
    if new:
        lf.write("篇,臂,模型,输入字符,prompt_tokens,completion_tokens,耗时s,finish\n")

    for key in [s.strip() for s in args.papers.split(",") if s.strip()]:
        text = open(os.path.join(MAT, key, "paper.txt"), encoding="utf-8").read()
        lines = text.splitlines()
        print(f"\n[{key}]", flush=True)
        parts, quotes = {}, {}
        t_all = time.time()

        for fk, name, definition, _hint, contract in FIELDS:
            hits = collect(lines, NET.get(fk, []), per_pat=3, total=12)
            nav = pack(hits) if hits else "（本字段无重点行）"
            cw = contract[:-1] + ', "quote": "原文原句，逐字抄写；没有就填空字符串"}'
            xu = TPL.format(name=name, definition=definition, contract_with_quote=cw)
            xu = xu.replace("@@NAV@@", nav).replace("@@PAPER@@", text)
            t0 = time.time()
            r = local_llm.chat(args.model, SYS, xu, max_tokens=700)
            dt = time.time() - t0
            obj = local_llm.parse_json(clean(r.get("content", ""))) if "error" not in r else None
            if isinstance(obj, dict):
                quotes[fk] = obj.pop("quote", "")
                parts[fk] = obj
            else:
                parts[fk] = {}
            print(f"   {fk:<28} {dt:.1f}s  "
                  f"{json.dumps(parts[fk], ensure_ascii=False)[:70]} | 引={str(quotes.get(fk, ''))[:40]}", flush=True)
            lf.write(f"{key},{args.arm}-{fk},{args.model},{len(xu)},{r.get('prompt_tokens', 0)},"
                     f"{r.get('completion_tokens', 0)},{dt:.1f},{r.get('finish_reason', 'err')}\n")
            lf.flush()

        data = merge(parts)
        ip = os.path.join(OUT, key)
        os.makedirs(ip, exist_ok=True)
        json.dump({"model": args.model, "arm": args.arm, "key": key, "data": data,
                   "_parts": parts, "_quotes": quotes},
                  open(os.path.join(ip, f"{args.arm}_{args.model}_r1.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(f"  → 合计 {time.time() - t_all:.1f}s", flush=True)

    lf.close()
    print("\n完成。")


if __name__ == "__main__":
    sys.exit(main())
