# -*- coding: utf-8 -*-
"""retrieval.py —— B4：检索式调查（给模型"去查"的能力）

三段：
  1) 规划：只看题录 + 字段清单 → 输出每个字段的检索词（禁止写答案）
  2) 检索：脚本按检索词在 paper.txt 里抓命中行，组成该字段的证据包
  3) 执行：逐字段，只喂证据包（不喂全文）→ 输出该字段

对照逻辑：
  B0 不许查，凭注意力从全文找
  B1 不许查，但按纲目逐项问        → 证明"问得细"无效
  B4 允许查，检索证据包后作答      → 检验"能获取新信息"是否有效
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
import prompts
from perfield import FIELDS, FIELD_KEYS, SYS, clean, merge

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")

FIELD_DESC = "\n".join(f"{i + 1}. {f[0]}（{f[1]}）：{f[2]}" for i, f in enumerate(FIELDS))

PLAN_PROMPT = """下面是一篇论文的题录信息与摘要开头。你要为 11 个字段分别设计检索词，供后续在论文全文里做字面检索。

{field_desc}

输出一个 JSON 对象，键为字段名，值为 1-3 个检索词组成的数组。检索词要求：
1. 用论文里最可能原样出现的英文词或符号，不要写中文，不要写句子；
2. 不要写具体数值答案（你不知道答案）；
3. 优先用领域固定搭配，例如 "thickness"、"monolayer"、"Ti/Au"、"A W"、"response time"。

只输出 JSON，不要解释。

【题录与开头】
@@HEAD@@
"""

EXTRACT_PROMPT = """下面是从一篇论文里检索出来的若干行原文（可能不完整，含噪音）。

本次只问一个字段：{name}
定义：{definition}

判定规则：
1. 只根据给你的原文行作答；
2. 原文没有明确给出的，填 null 或"未说明"，禁止推算；
3. 数值不带单位；
4. 只输出一个 JSON 对象，形如：{contract}

【检索到的原文行】
@@EVIDENCE@@
"""

# 当模型给的检索词命中太少时，用领域锚点兜底
ANCHORS = {
    "doi": [r"10\.\d{4,9}"],
    "journal_year": [r"20\d\d", r"doi"],
    "material_thickness_nm": [r"\d+(\.\d+)?\s*nm", r"thickness"],
    "layer_count": [r"monolayer|bilayer|few-layer|multilayer|layer"],
    "channel_lw_um": [r"(μ|µ)m", r"channel"],
    "electrode": [r"(Ti|Au|Ni|Ag|Cr|Pt|Al)\s*/\s*(Au|Ti|Ni|Ag|Cr|Pt|Al)", r"nm\)"],
    "best_responsivity_aw": [r"A\s*W|A/W", r"responsivity"],
    "responsivity_conditions": [r"\d+\s*nm", r"V\s*ds|Vds", r"V\s*g\b|Vg"],
    "zero_gate_responsivity_aw": [r"V\s*g\s*=\s*0|zero\s*gate|gate"],
    "response_time": [r"μs|µs|ms\b|ns\b|\bs\b", r"rise|fall|response time"],
    "device_count_and_attribution": [r"device"],
}


def search(lines, queries, max_hits=14):
    """按字面检索，返回 [(行号, 行文本)]"""
    hits, seen = [], set()
    for q in queries:
        q = (q or "").strip()
        if len(q) < 2:
            continue
        try:
            pat = re.compile(re.escape(q), re.I)
        except re.error:
            continue
        for i, ln in enumerate(lines):
            if pat.search(ln) and i not in seen and ln.strip():
                seen.add(i)
                hits.append((i, ln.strip()[:260]))
                if len(hits) >= max_hits:
                    return hits
    return hits


def pack(hits):
    return "\n".join(f"[L{i + 1}] {t}" for i, t in hits)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="Z13,C12,W15,C22,K15")
    ap.add_argument("--arm", default="B4")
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

        # --- 1) 规划检索词 ---
        head = text[:900]
        pu = PLAN_PROMPT.replace("{field_desc}", FIELD_DESC).replace("@@HEAD@@", head)
        t0 = time.time()
        r = local_llm.chat(args.model, SYS, pu, max_tokens=800)
        dt = time.time() - t0
        plan = local_llm.parse_json(clean(r.get("content", ""))) or {}
        if "error" in r:
            print("  规划失败:", r["error"], flush=True)
        print(f"  规划 {dt:.1f}s  字段数={len(plan)}", flush=True)
        lf.write(f"{key},{args.arm}-plan,{args.model},{len(head)},{r.get('prompt_tokens', 0)},"
                 f"{r.get('completion_tokens', 0)},{dt:.1f},{r.get('finish_reason', 'err')}\n")
        lf.flush()

        ip = os.path.join(OUT, key)
        os.makedirs(ip, exist_ok=True)
        json.dump(plan, open(os.path.join(ip, "B4_plan.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

        parts, stat = {}, {}
        t_all = time.time()
        for fk, name, definition, _hint, contract in FIELDS:
            qs = plan.get(fk) or []
            if isinstance(qs, str):
                qs = [qs]
            hits = search(lines, qs, max_hits=10)
            used_anchor = False
            if len(hits) < 3:
                hits = search(lines, list(qs) + ANCHORS.get(fk, []), max_hits=14)
                used_anchor = True
            stat[fk] = (len(qs), len(hits), used_anchor)

            if not hits:
                parts[fk] = {}
                print(f"   {fk:<28} 无命中 → 跳过", flush=True)
                continue

            ev = pack(hits)
            xu = EXTRACT_PROMPT.format(name=name, definition=definition, contract=contract)
            xu = xu.replace("@@EVIDENCE@@", ev)
            t0 = time.time()
            rr = local_llm.chat(args.model, SYS, xu, max_tokens=400)
            dt = time.time() - t0
            obj = local_llm.parse_json(clean(rr.get("content", ""))) if "error" not in rr else None
            parts[fk] = obj or {}
            print(f"   {fk:<28} 命中{len(hits):<3} {dt:.1f}s  "
                  f"{json.dumps(obj, ensure_ascii=False)[:80] if obj else '失败'}", flush=True)
            lf.write(f"{key},{args.arm}-{fk},{args.model},{len(ev)},"
                     f"{rr.get('prompt_tokens', 0)},{rr.get('completion_tokens', 0)},{dt:.1f},"
                     f"{rr.get('finish_reason', 'err')}\n")
            lf.flush()

        data = merge(parts)
        json.dump({"model": args.model, "arm": args.arm, "key": key, "data": data,
                   "_parts": parts, "_plan": plan, "_stat": stat},
                  open(os.path.join(ip, f"{args.arm}_{args.model}_r1.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(f"  → 合计 {time.time() - t_all:.1f}s", flush=True)

    lf.close()
    print("\n完成。")


if __name__ == "__main__":
    sys.exit(main())
