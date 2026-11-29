# -*- coding: utf-8 -*-
"""baseline_local.py —— 7B 全文直填基线：跑指定篇目，存成 score.py 认识的格式"""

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

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "输出")
LEDGER = os.path.join(BASE, "账本")


def load_paper(key):
    p = os.path.join(MAT, key, "paper.txt")
    return open(p, encoding="utf-8").read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="Z13")
    ap.add_argument("--arm", default="B0")
    ap.add_argument("--model", default=local_llm.DEFAULT_MODEL)
    ap.add_argument("--max-chars", type=int, default=60000)
    args = ap.parse_args()

    keys = [s.strip() for s in args.papers.split(",") if s.strip()]
    os.makedirs(LEDGER, exist_ok=True)
    ledger_path = os.path.join(LEDGER, "local_ledger.csv")
    new = not os.path.exists(ledger_path)
    lf = open(ledger_path, "a", encoding="utf-8", newline="")
    if new:
        lf.write("篇,臂,模型,输入字符,prompt_tokens,completion_tokens,耗时s,finish\n")

    for key in keys:
        paper = load_paper(key)
        if len(paper) > args.max_chars:
            paper = paper[: args.max_chars]
        user = prompts.A0_USER.replace("@@PAPER@@", paper)
        print(f"[{key}] 输入 {len(paper)} 字符，调用中……", flush=True)
        t0 = time.time()
        r = local_llm.chat(args.model, prompts.TASK_SYSTEM, user, max_tokens=1500)
        dt = time.time() - t0
        if "error" in r:
            print(f"  失败: {r['error']}", flush=True)
            continue
        obj = local_llm.parse_json(r["content"])
        d = os.path.join(OUT, key)
        os.makedirs(d, exist_ok=True)
        fn = os.path.join(d, f"{args.arm}_{args.model}_r1.json")
        payload = {"model": args.model, "arm": args.arm, "key": key,
                   "data": obj if obj else None, "_raw": None if obj else r["content"]}
        json.dump(payload, open(fn, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        lf.write(f"{key},{args.arm},{args.model},{len(paper)},{r['prompt_tokens']},"
                 f"{r['completion_tokens']},{dt:.1f},{r['finish_reason']}\n")
        lf.flush()
        print(f"  {dt:.1f}s  in={r['prompt_tokens']} out={r['completion_tokens']} "
              f"JSON={'OK' if obj else '失败'} finish={r['finish_reason']}", flush=True)
        if not obj:
            print("  原始输出前 400 字：", r["content"][:400].replace("\n", " "), flush=True)

    lf.close()
    print("完成。")


if __name__ == "__main__":
    sys.exit(main())
