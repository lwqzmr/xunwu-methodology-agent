# -*- coding: utf-8 -*-
"""stats_expel.py —— ExpeL 复刻的配对检验"""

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

import json
import os
from math import comb

# BASE 已在文件头由 _find_root() 定义
D = os.path.join(BASE, "输出", "expel")
sc = json.load(open(os.path.join(D, "stageC.json"), encoding="utf-8"))

ORDER = [("E0", "直答（基线）"), ("E1", "+对错记录提炼的洞察"),
         ("E1b", "+差异对照提炼的洞察"), ("E1c", "+人工复核后的洞察"),
         ("E2", "+洞察+相似案例源码"), ("E3", "只给函数名（下界）")]


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / (2 ** n))


print("测试集 6 个仓库 × 6 题 = 36 项")
print(f"{'臂':<6}{'说明':<24}{'得分':<12}{'相对E0':<10}{'p'}")
base = {(x["key"] if "key" in x else "", i): x["ok"] for i, x in enumerate(sc["E0"])}
basev = [x["ok"] for x in sc["E0"]]
for arm, label in ORDER:
    if arm not in sc:
        continue
    v = [x["ok"] for x in sc[arm]]
    p = sum(v)
    if arm == "E0":
        print(f"{arm:<6}{label:<24}{p}/{len(v)} = {p / len(v):.1%}")
        continue
    w = sum(1 for a, b in zip(basev, v) if b and not a)
    l = sum(1 for a, b in zip(basev, v) if a and not b)
    print(f"{arm:<6}{label:<24}{p}/{len(v)} = {p / len(v):.1%}  净 {w - l:+d} (胜{w}/负{l})  p={mcnemar(w, l):.4f}")
