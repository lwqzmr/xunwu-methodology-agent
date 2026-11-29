# -*- coding: utf-8 -*-
"""stats_single.py —— 单文档组（5 篇 × 38 项）各臂配对检验"""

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

import csv
import os
from collections import defaultdict
from math import comb

# BASE 已在文件头由 _find_root() 定义
FP = os.path.join(BASE, "评分", "local_all.csv")
ARMS = ["B0", "B1", "B4", "B5", "B6", "B7", "B8"]


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / (2 ** n))


rows = list(csv.DictReader(open(FP, encoding="utf-8-sig")))
V = defaultdict(dict)
for r in rows:
    if r["臂"] in ARMS:
        V[r["臂"]][(r["篇"], r["项"])] = r["结果"] == "PASS"

print("单文档组（5 篇 × 38 项，满分 38）")
base = None
for a in ARMS:
    if a not in V:
        continue
    p, t = sum(V[a].values()), len(V[a])
    print(f"  {a}: {p}/{t} = {p / t:.1%}")

print("\n相对 B0 的配对检验：")
keys = set(V["B0"])
for a in ARMS[1:]:
    if a not in V:
        continue
    w = sum(1 for k in keys if V[a].get(k) and not V["B0"][k])
    l = sum(1 for k in keys if V["B0"][k] and not V[a].get(k))
    print(f"  {a} vs B0: 胜 {w} 负 {l}  净 {w - l:+d}  p = {mcnemar(w, l):.4f}")
