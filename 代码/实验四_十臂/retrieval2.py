# -*- coding: utf-8 -*-
"""retrieval2.py —— B5：人工纲目 + 检索 + 逐项作答

与 B4 的唯一差别：检索词不由模型生成，改用领域经验纲目（调查员拟纲目，被调查方只作答）。
这与寻乌调查的做法一致：纲目是调查者事先拟好的，不是让受访者自己列问题。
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
from retrieval import EXTRACT_PROMPT, pack

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")

# 领域经验纲目：每条是"这类信息在论文里长什么样"的正则，不是本篇答案
NET = {
    "doi": [r"10\.\d{4,9}/[-._;()/:a-z0-9]+"],
    "journal_year": [r"(adv\.?\s*mater|adv\.?\s*funct\.?\s*mater|nano\s*lett|sci\s*china\s*mater|nature\s*nanotechnol|acs\s*nano)", r"\b20\d\d\b"],
    "material_thickness_nm": [r"\d+(\.\d+)?\s*nm", r"thickness"],
    "layer_count": [r"monolayer|mono-layer|bilayer|few-layer|multilayer|single layer|layer"],
    "channel_lw_um": [r"(μ|µ)m", r"channel\s*(length|width)", r"\bL\s*=\s*\d"],
    "electrode": [r"(Ti|Au|Ni|Ag|Cr|Pt|Al|Pd|Sc)\s*/\s*(Au|Ti|Ni|Ag|Cr|Pt|Al|Pd|Sc)", r"electrode", r"nm\)"],
    "best_responsivity_aw": [r"\d+(\.\d+)?\s*(A\s*W|A/W|mA\s*W|mA/W)", r"responsivity"],
    "responsivity_conditions": [r"\d{3}\s*nm", r"(V\s*ds|Vds|V\s*DS|bias)", r"(V\s*g|Vg|V\s*GS|gate)"],
    "zero_gate_responsivity_aw": [r"V\s*g\s*=\s*0", r"zero\s*-?\s*gate", r"gate\s*(voltage)?\s*(of\s*)?0"],
    "response_time": [r"\d+(\.\d+)?\s*(μ|µ|n|m)?s\b", r"(rise|fall|decay|response)\s*time"],
    "device_count_and_attribution": [r"device\s*#?\s*\d", r"(in\s*(air|vacuum))", r"different\s*devices?"],
}


def collect(lines, pats, per_pat=5, total=26):
    """每个正则最多取 per_pat 条，轮流取，避免被第一个宽泛规则吃满预算"""
    buckets = []
    for p in pats:
        try:
            rx = re.compile(p, re.I)
        except re.error:
            continue
        b, seen = [], set()
        for i, ln in enumerate(lines):
            if i in seen or not ln.strip():
                continue
            if rx.search(ln):
                seen.add(i)
                b.append((i, ln.strip()[:240]))
                if len(b) >= per_pat:
                    break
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="Z13,C12,W15,C22,K15")
    ap.add_argument("--arm", default="B5")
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
        print(f"\n[{key}] {len(text)} 字符 / {len(lines)} 行", flush=True)

        parts, stat = {}, {}
        t_all = time.time()
        for fk, name, definition, _hint, contract in FIELDS:
            hits = collect(lines, NET.get(fk, []))
            stat[fk] = len(hits)
            if not hits:
                parts[fk] = {}
                print(f"   {fk:<28} 无命中", flush=True)
                continue
            ev = pack(hits)
            xu = EXTRACT_PROMPT.format(name=name, definition=definition, contract=contract)
            xu = xu.replace("@@EVIDENCE@@", ev)
            if fk in ("material_thickness_nm", "best_responsivity_aw", "zero_gate_responsivity_aw"):
                xu += "\n注意：若检索行里出现多个候选数值，选与目标材料/目标条件在同一句里的那个；找不到就填 null。"
            t0 = time.time()
            r = local_llm.chat(args.model, SYS, xu, max_tokens=600)
            dt = time.time() - t0
            obj = local_llm.parse_json(clean(r.get("content", ""))) if "error" not in r else None
            parts[fk] = obj or {}
            print(f"   {fk:<28} 命中{len(hits):<3} {dt:.1f}s  "
                  f"{json.dumps(obj, ensure_ascii=False)[:80] if obj else '失败'}", flush=True)
            lf.write(f"{key},{args.arm}-{fk},{args.model},{len(ev)},{r.get('prompt_tokens', 0)},"
                     f"{r.get('completion_tokens', 0)},{dt:.1f},{r.get('finish_reason', 'err')}\n")
            lf.flush()

        data = merge(parts)
        ip = os.path.join(OUT, key)
        os.makedirs(ip, exist_ok=True)
        json.dump({"model": args.model, "arm": args.arm, "key": key, "data": data,
                   "_parts": parts, "_stat": stat},
                  open(os.path.join(ip, f"{args.arm}_{args.model}_r1.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(f"  → 合计 {time.time() - t_all:.1f}s", flush=True)

    lf.close()
    print("\n完成。")


if __name__ == "__main__":
    sys.exit(main())
