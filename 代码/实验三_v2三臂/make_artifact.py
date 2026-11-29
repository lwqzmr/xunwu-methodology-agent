# -*- coding: utf-8 -*-
"""make_artifact.py —— 生成调查产物（A1 证据地图 / A2 事实清单），并冻结哈希

用法：python make_artifact.py --papers L13,B14,D14 --model deepseek-flash
产物写到 产物/<key>/A1_证据地图.md 与 A2_事实清单.md，哈希写入 manifest.json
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
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm
import prompts

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
OUT = os.path.join(BASE, "产物")


def run_one(key, model, which):
    paper = open(os.path.join(MAT, key, "paper.txt"), encoding="utf-8").read()
    prompt = prompts.A1_PROMPT if which == "A1" else prompts.A2_PROMPT
    r = llm.chat(model, prompts.INVESTIGATOR_SYSTEM, prompt.replace("@@PAPER@@", paper), max_tokens=8000)
    return key, which, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", required=True)
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--which", default="A1,A2")
    args = ap.parse_args()
    keys = [k.strip() for k in args.papers.split(",") if k.strip()]
    kinds = [k.strip() for k in args.which.split(",") if k.strip()]

    jobs = [(k, args.model, w) for k in keys for w in kinds]
    results = []
    with ThreadPoolExecutor(max_workers=3) as ex:
        for key, which, r in ex.map(lambda a: run_one(*a), jobs):
            results.append((key, which, r))
            tag = "OK" if r.get("content") and not r.get("error") else "FAIL"
            print(f"[{tag}] {key} {which}  {r.get('completion_tokens', 0)} tok  "
                  f"(reasoning {r.get('reasoning_tokens', 0)})  finish={r.get('finish_reason')}"
                  + (f"  err={r.get('error')}" if r.get("error") else ""))

    man_path = os.path.join(OUT, "manifest.json")
    man = {}
    if os.path.exists(man_path):
        man = json.load(open(man_path, encoding="utf-8"))
    for key, which, r in results:
        if r.get("error") or not r.get("content"):
            continue
        d = os.path.join(OUT, key)
        os.makedirs(d, exist_ok=True)
        name = "A1_证据地图.md" if which == "A1" else "A2_事实清单.md"
        p = os.path.join(d, name)
        open(p, "w", encoding="utf-8").write(r["content"])
        h = hashlib.sha256(r["content"].encode("utf-8")).hexdigest()[:16]
        man.setdefault(key, {})[which] = {
            "file": name, "sha256_16": h, "chars": len(r["content"]),
            "model": args.model, "completion_tokens": r.get("completion_tokens", 0),
        }
        print(f"    -> {key}/{name}  {len(r['content'])} 字符  sha={h}")
    os.makedirs(OUT, exist_ok=True)
    json.dump(man, open(man_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("manifest 已更新：", man_path)


if __name__ == "__main__":
    main()

