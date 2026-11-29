# -*- coding: utf-8 -*-
"""b8_fill_gaps.py —— B8：首轮作答 + 对"填 null 的字段"做定向补查

机制：把"不知道"当成一个待办，而不是终点。
  1) 首轮：全文 → 11 字段（与 B0 完全一致，直接复用 B0 结果）
  2) 补查：只对首轮填 null / "未说明" 的字段，检索原文相关行（取头尾，避免漏掉文末图注）
  3) 定稿：补查有直接依据句才采纳，否则维持 null

对应寻乌调查的"追问到没有为止"：一次没问到，换一种问法再问。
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
from perfield import FIELDS, SYS, clean, merge
from retrieval2 import NET
from retrieval import pack

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")

FILL_PROMPT = """你上一轮通读了这篇论文的全文，但对下面这个字段没有找到依据，填了空值。

本次只问一个字段：{name}
定义：{definition}

调查员又在原文里检索了一遍，把可能相关的行放在下面。请重新判断：
1. 如果这些行里存在**直接依据**，请填上，并把那一句逐字抄进 "quote"；
2. 如果确实没有直接依据（需要推算、需要常识补全），"quote" 留空，值填 null 或"未说明"；
3. 数值不带单位；
4. 只输出一个 JSON 对象，形如：{contract_with_quote}

【检索到的原文行】
@@EV@@
"""

REASK_FIELDS = [
    "material_thickness_nm", "electrode", "best_responsivity_aw",
    "responsivity_conditions", "zero_gate_responsivity_aw", "response_time",
    "channel_lw_um", "device_count_and_attribution", "layer_count",
]


def broad_collect(lines, pats, per_pat=10, total=34):
    """头尾各取一半，避免只取到开头几条而漏掉文末图注/实验部分"""
    buckets = []
    for p in pats:
        try:
            rx = re.compile(p, re.I)
        except re.error:
            continue
        idx = [i for i, ln in enumerate(lines) if ln.strip() and rx.search(ln)]
        if not idx:
            continue
        half = max(1, per_pat // 2)
        pick = idx[:half] + (idx[-half:] if len(idx) > half else [])
        seen, b = set(), []
        for i in pick:
            if i in seen:
                continue
            seen.add(i)
            b.append((i, lines[i].strip()[:230]))
        buckets.append(b)

    out, seen = [], set()
    for r in range(per_pat):
        for b in buckets:
            if r < len(b):
                i, t = b[r]
                if i not in seen:
                    seen.add(i)
                    out.append((i, t))
                    if len(out) >= total:
                        return sorted(out)
    return sorted(out)


def is_empty(v):
    if v is None:
        return True
    if isinstance(v, str) and v.strip() in ("", "未说明", "未报告", "null", "None", "无"):
        return True
    if isinstance(v, dict):
        return all(is_empty(x) for x in v.values())
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="Z13,C12,W15,C22,K15")
    ap.add_argument("--src-arm", default="B0")
    ap.add_argument("--arm", default="B8")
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
        src = json.load(open(os.path.join(OUT, key, f"{args.src_arm}_{args.model}_r1.json"),
                             encoding="utf-8"))["data"]
        print(f"\n[{key}] 首轮 {args.src_arm} 载入", flush=True)

        gaps = [fk for fk in REASK_FIELDS if is_empty(src.get(fk))]
        print(f"  空值字段 {len(gaps)} 个：{', '.join(gaps)}", flush=True)

        fixed = dict(src)
        log = {}
        for fk in gaps:
            spec = next(f for f in FIELDS if f[0] == fk)
            _, name, definition, _h, contract = spec
            hits = broad_collect(lines, NET.get(fk, []))
            if not hits:
                print(f"   {fk:<28} 无相关行，跳过", flush=True)
                continue
            cw = contract[:-1] + ', "quote": "原文原句，逐字抄写；没有就填空字符串"}'
            xu = FILL_PROMPT.format(name=name, definition=definition, contract_with_quote=cw)
            xu = xu.replace("@@EV@@", pack(hits))
            t0 = time.time()
            r = local_llm.chat(args.model, SYS, xu, max_tokens=700)
            dt = time.time() - t0
            obj = local_llm.parse_json(clean(r.get("content", ""))) if "error" not in r else None
            q = ""
            if isinstance(obj, dict):
                q = obj.pop("quote", "")
            ok = bool(obj) and q.strip() and not is_empty(obj)
            print(f"   {fk:<28} {dt:.1f}s  {'采纳' if ok else '维持空'}  "
                  f"{json.dumps(obj, ensure_ascii=False)[:60] if obj else '失败'}", flush=True)
            if ok:
                fixed[fk] = obj
            log[fk] = {"hits": len(hits), "answer": obj, "quote": q, "accepted": ok}
            lf.write(f"{key},{args.arm}-{fk},{args.model},{len(xu)},{r.get('prompt_tokens', 0)},"
                     f"{r.get('completion_tokens', 0)},{dt:.1f},{r.get('finish_reason', 'err')}\n")
            lf.flush()

        ip = os.path.join(OUT, key)
        json.dump({"model": args.model, "arm": args.arm, "key": key, "data": fixed,
                   "_log": log, "_gap_fields": gaps},
                  open(os.path.join(ip, f"{args.arm}_{args.model}_r1.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print("  → 已写", flush=True)

    lf.close()
    print("\n完成。")


if __name__ == "__main__":
    sys.exit(main())
