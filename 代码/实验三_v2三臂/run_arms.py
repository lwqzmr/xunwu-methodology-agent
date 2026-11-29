# -*- coding: utf-8 -*-
"""run_arms.py —— 三臂 × 多模型 × 多篇 × 多次重复，统一落盘

用法：
  python run_arms.py --papers L13,B14,D14 --arms A0,A1,A2 --models flash --rep 1
结果：输出/<key>/<arm>_<model>_r<rep>.json（含 content 与解析后的 data）
账本：账本/token_ledger.csv（每次调用一行）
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
import csv
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm
import prompts

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
ART = os.path.join(BASE, "产物")
OUT = os.path.join(BASE, "输出")
LED = os.path.join(BASE, "账本", "token_ledger.csv")

MODELS = {"flash": "deepseek-flash", "pro": "deepseek-v4-pro"}
ARMS = {"A0": None, "A1": "A1_证据地图.md", "A2": "A2_事实清单.md"}

LED_HEADER = ["时间", "篇", "臂", "模型", "重复", "输入tokens", "输出tokens",
              "推理tokens", "finish", "解析", "字符数", "耗时s", "备注"]


def one(key, arm, model_tag, rep):
    paper = open(os.path.join(MAT, key, "paper.txt"), encoding="utf-8").read()
    model = MODELS[model_tag]
    t0 = time.time()
    if arm == "A0":
        user = prompts.A0_USER.replace("@@PAPER@@", paper)
        art = None
    else:
        ap = os.path.join(ART, key, ARMS[arm])
        art = open(ap, encoding="utf-8").read()
        user = prompts.ARM_USER.replace("@@ARTIFACT@@", art).replace("@@PAPER@@", paper)
    r = llm.chat(model, prompts.TASK_SYSTEM, user, max_tokens=12000)
    dt = round(time.time() - t0, 1)
    data = llm.parse_json(r.get("content", ""))
    return {
        "key": key, "arm": arm, "model": model_tag, "rep": rep,
        "raw": r.get("content", ""), "data": data,
        "finish_reason": r.get("finish_reason"),
        "prompt_tokens": r.get("prompt_tokens", 0),
        "completion_tokens": r.get("completion_tokens", 0),
        "reasoning_tokens": r.get("reasoning_tokens", 0),
        "error": r.get("error"), "seconds": dt,
        "artifact_sha": None if art is None else __import__("hashlib").sha256(art.encode()).hexdigest()[:16],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", required=True)
    ap.add_argument("--arms", default="A0,A1,A2")
    ap.add_argument("--models", default="flash")
    ap.add_argument("--rep", type=int, default=1, help="重复次数（稳定性用 2）")
    ap.add_argument("--tag", default="", help="写出文件名后缀，便于区分阶段")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    keys = [k.strip() for k in args.papers.split(",") if k.strip()]
    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    models = [m.strip() for m in args.models.split(",") if m.strip()]

    jobs = [(k, a, m, r) for k in keys for a in arms for m in models
            for r in range(1, args.rep + 1)]
    res = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for out in ex.map(lambda j: one(*j), jobs):
            res.append(out)
            ok = "OK " if out["data"] else "BAD"
            print(f"[{ok}] {out['key']:<4}{out['arm']} {out['model']:<5} r{out['rep']}  "
                  f"{out['prompt_tokens']:>6}+{out['completion_tokens']:<5} tok  "
                  f"推理{out['reasoning_tokens']:<5} {out['finish_reason']}  {out['seconds']}s"
                  + (f"  ERR={out['error'][:80]}" if out["error"] else ""))

    os.makedirs(os.path.dirname(LED), exist_ok=True)
    new_file = not os.path.exists(LED)
    with open(LED, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(LED_HEADER)
        for o in res:
            d = o["data"]
            note = o["error"] or ("" if d else "解析失败")
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), o["key"], o["arm"], o["model"],
                        o["rep"], o["prompt_tokens"], o["completion_tokens"],
                        o["reasoning_tokens"], o["finish_reason"], "是" if d else "否",
                        len(o["raw"]), o["seconds"], note])

    for o in res:
        d = os.path.join(OUT, o["key"])
        os.makedirs(d, exist_ok=True)
        fn = f"{o['arm']}_{o['model']}_r{o['rep']}{('_' + args.tag) if args.tag else ''}.json"
        with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in o.items() if k != "raw"} | {"raw": o["raw"]},
                      f, ensure_ascii=False, indent=2)
    print(f"\n完成 {len(res)} 次调用；账本 {LED}")


if __name__ == "__main__":
    main()


