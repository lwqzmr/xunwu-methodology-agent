# -*- coding: utf-8 -*-
"""stats_flash_hard.py —— flash 复验（标准版 + 难版）三臂统计，并与 7B 并置

输出：
  1) 每版每臂正确率
  2) 版内 McNemar 配对检验
  3) 跨模型对照表（7B vs flash，同为标准版；另附难版）
  4) 逐规则明细分表
  5) 评分\flash_detail_all.csv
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

import csv
import json
import os
from math import comb

# BASE 已在文件头由 _find_root() 定义
OUT = os.path.join(BASE, "输出", "expel_cloud")
SC = os.path.join(BASE, "评分")

VERSIONS = [("std", "stageC_cloud.json"), ("hard", "stageC_cloud_hard.json")]
# 7B 的既有结果（来自 输出\expel\stageC.json）
SEVEN_B = {"E0": (20, 36), "E1": (22, 36), "E1b": (18, 36),
           "E1c": (16, 36), "E2": (14, 36), "E3": (1, 36)}


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / (2 ** n))


def main():
    allrows = []
    data = {}
    for tag, fn in VERSIONS:
        p = os.path.join(OUT, fn)
        data[tag] = json.load(open(p, encoding="utf-8"))

    for tag, _ in VERSIONS:
        d = data[tag]
        print(f"\n{'='*54}\n版本：{tag}   （{'36 函数/仓，每条规则 1 正 1 误' if tag=='std' else '72 函数/仓，每条规则 1 正 3 误'}）\n{'='*54}")
        for a, rs in d.items():
            ok = sum(x["ok"] for x in rs)
            print(f"  {a:4s}: {ok:2d}/{len(rs)} = {ok/len(rs):6.1%}")
        print("  --- McNemar ---")
        arms = list(d.keys())
        for i in range(len(arms)):
            for j in range(i + 1, len(arms)):
                A, B = arms[i], arms[j]
                b = sum(1 for x, y in zip(d[A], d[B]) if x["ok"] and not y["ok"])
                c = sum(1 for x, y in zip(d[A], d[B]) if not x["ok"] and y["ok"])
                print(f"  {A} vs {B}: 胜 {b:2d} 负 {c:2d}  p={mcnemar(b, c):.4f}")

        for a, rs in d.items():
            for r in rs:
                allrows.append({"版本": tag, "臂": a, "规则": r["rid"], "题号": r["i"],
                                "金标准": r["gold"], "模型答案": r["pred"],
                                "结果": "PASS" if r["ok"] else "FAIL"})

    # 跨模型对照（同为标准版）
    print(f"\n{'='*54}\n跨模型对照（标准版，同一批 36 题、同一份经验）\n{'='*54}")
    print(f"{'臂':5s}{'7B':>14s}{'flash':>14s}{'差':>12s}")
    std = data["std"]
    for a in ["E0", "E1c", "E3"]:
        n7, d7 = SEVEN_B[a]
        rs = std.get(a, [])
        nf, df = sum(x["ok"] for x in rs), len(rs)
        if not df:
            continue
        print(f"{a:5s}{n7:>7d}/{d7} {n7/d7:5.1%}{nf:>7d}/{df} {nf/df:5.1%}"
              f"{(nf/df - n7/d7)*100:>+10.1f}pp")

    # 逐规则
    print(f"\n{'='*54}\n逐规则（难版，18 条规则在 6 个测试仓里共 36 题）\n{'='*54}")
    hard = data["hard"]
    keys = sorted({r["rid"] for r in hard["E0"]})
    print(f"{'规则':10s}" + "".join(f"{a:>8s}" for a in hard))
    for k in keys:
        cells = []
        for a in hard:
            rs = [x for x in hard[a] if x["rid"] == k]
            cells.append(f"{sum(x['ok'] for x in rs)}/{len(rs)}")
        print(f"{k:10s}" + "".join(f"{c:>8s}" for c in cells))

    with open(os.path.join(SC, "flash_detail_all.csv"), "w",
              encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(allrows[0].keys()))
        w.writeheader()
        w.writerows(allrows)
    print(f"\n明细 -> 评分\\flash_detail_all.csv  ({len(allrows)} 行)")


if __name__ == "__main__":
    main()
