# -*- coding: utf-8 -*-
"""diffarms.py —— 两臂逐项对照，只看翻转的项"""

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
import sys
from collections import defaultdict

# BASE 已在文件头由 _find_root() 定义
path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "评分", "local_b01.csv")
a, b = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("B0", "B1")

rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
m = defaultdict(dict)
for r in rows:
    m[(r["篇"], r["项"])][r["臂"]] = (r["结果"] == "PASS", r["说明"])

gain = lose = 0
print(f"{'篇':<5}{'项':<20}{a:<4}{b:<4}说明")
for (k, it), d in m.items():
    if a not in d or b not in d:
        continue
    pa, pb = d[a][0], d[b][0]
    if pa == pb:
        continue
    tag = "↑" if pb else "↓"
    if pb:
        gain += 1
    else:
        lose += 1
    print(f"{k:<5}{it:<20}{'P' if pa else 'F':<4}{'P' if pb else 'F':<4}{tag} {d[b][1][:100]}")

print(f"\n{b} 相对 {a}：翻正 {gain} 项，翻负 {lose} 项，净 {gain - lose:+d}")
