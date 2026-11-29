# -*- coding: utf-8 -*-
"""stats_cross.py —— C 组逐项配对检验（McNemar 精确检验）"""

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
import re
from math import comb

# BASE 已在文件头由 _find_root() 定义
from score_cross import GOLD, TRUTH_SET, close, lay, num

D = os.path.join(BASE, "输出", "crossdoc")
ARMS = ["C0", "C1", "C2"]


def vectors():
    V = {}
    for arm in ARMS:
        fp = os.path.join(D, f"{arm}_qwen2.5-7b-instruct.json")
        if not os.path.exists(fp):
            continue
        res = json.load(open(fp, encoding="utf-8"))["result"]
        v = {}
        for k, g in GOLD.items():
            r = res.get(k) or {}
            if not isinstance(r, dict):
                r = {}
            for f in g["judge"]:
                if f == "resp":
                    ok = close(num(r.get("best_responsivity_aw")), g["resp"])
                elif f == "wave":
                    w = num(r.get("wavelength_nm"))
                    ok = w is not None and abs(w - g["wave"]) <= 2
                else:
                    ok = lay(r.get("layer_count")) == g["layer"]
                v[f"{k}.{f}"] = bool(ok)
        V[arm] = v
    return V


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / (2 ** n))


def main():
    V = vectors()
    print("各臂字段准确率：")
    for a in ARMS:
        if a not in V:
            continue
        p = sum(V[a].values())
        print(f"  {a}: {p}/{len(V[a])} = {p / len(V[a]):.1%}")

    print("\n逐项配对（McNemar 精确检验，双侧）：")
    for i in range(len(ARMS)):
        for j in range(i + 1, len(ARMS)):
            a, b = ARMS[i], ARMS[j]
            if a not in V or b not in V:
                continue
            keys = set(V[a]) & set(V[b])
            w = sum(1 for k in keys if V[b][k] and not V[a][k])
            l = sum(1 for k in keys if V[a][k] and not V[b][k])
            print(f"  {b} vs {a}: 胜 {w} 负 {l}  净 {w - l:+d}  p = {mcnemar(w, l):.4f}")

    print("\n逐篇明细：")
    for k in GOLD:
        line = f"  {k:<5}"
        for a in ARMS:
            if a not in V:
                continue
            cells = [("P" if V[a][f"{k}.{f}"] else "F") for f in GOLD[k]["judge"]]
            line += f"  {a}:{''.join(cells):<3}"
        print(line)


if __name__ == "__main__":
    main()
