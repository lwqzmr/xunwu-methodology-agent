# -*- coding: utf-8 -*-
"""fulltext_plus.py —— B6：全文 + 调查员标出的重点行（导航层）

相对 B0 的唯一差别：在原文之前插入一段"重点行"。其余提示词逐字一致。
设计意图：检验"调查的价值是给原文叠加一层注意力引导"，而不是替代原文。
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
import prompts
from retrieval2 import NET, collect
from retrieval import pack

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")

NAV_HEAD = """下面是一篇论文的正文与补充材料（纯文本，来自 PDF 字符层）。

请按固定契约抽取字段。

"""

NAV_BLOCK = """
【调查员预先标出的重点行（按字段分组，可能有噪音，仅供定位参考；仍以原文为准）】

@@NAV@@

"""


def build_nav(lines):
    out = []
    for fk, name, _d, _h, _c in [(f[0], f[1], f[2], f[3], f[4]) for f in
                                 __import__("perfield").FIELDS]:
        hits = collect(lines, NET.get(fk, []), per_pat=3, total=12)
        if not hits:
            continue
        out.append(f"— {name}（{fk}）—")
        out.extend(f"[L{i + 1}] {t}" for i, t in hits)
        out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="Z13,C12,W15,C22,K15")
    ap.add_argument("--arm", default="B6")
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
        nav = build_nav(lines)
        print(f"\n[{key}] 全文 {len(text)} 字符，导航 {len(nav)} 字符", flush=True)

        user = NAV_HEAD + prompts.SCHEMA_BLOCK + NAV_BLOCK.replace("@@NAV@@", nav) + \
               "【论文原文】\n\n" + text
        t0 = time.time()
        r = local_llm.chat(args.model, prompts.TASK_SYSTEM, user, max_tokens=1500)
        dt = time.time() - t0
        if "error" in r:
            print("  失败:", r["error"], flush=True)
            continue
        obj = local_llm.parse_json(r["content"])
        ip = os.path.join(OUT, key)
        os.makedirs(ip, exist_ok=True)
        json.dump({"model": args.model, "arm": args.arm, "key": key, "data": obj,
                   "_raw": None if obj else r["content"], "_nav_chars": len(nav)},
                  open(os.path.join(ip, f"{args.arm}_{args.model}_r1.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        lf.write(f"{key},{args.arm},{args.model},{len(user)},{r['prompt_tokens']},"
                 f"{r['completion_tokens']},{dt:.1f},{r['finish_reason']}\n")
        lf.flush()
        print(f"  {dt:.1f}s in={r['prompt_tokens']} out={r['completion_tokens']} "
              f"JSON={'OK' if obj else '失败'}", flush=True)

    lf.close()
    print("\n完成。")


if __name__ == "__main__":
    sys.exit(main())
