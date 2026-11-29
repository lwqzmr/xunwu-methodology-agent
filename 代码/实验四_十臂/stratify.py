# -*- coding: utf-8 -*-
"""stratify.py —— 按信息可得难度分层重算（不花钱，用现有结果）

L1 明示：原文一句话直接给出（DOI、期刊年份、材料厚度、层数、电极）
L2 跨段：需合并两处以上信息，或需判断"该不该留空"（响应度、条件、零栅压、响应时间、归属）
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
import os
from collections import defaultdict
from math import comb

# BASE 已在文件头由 _find_root() 定义
SCORE = os.path.join(BASE, "评分", "heldout_scores_flash.csv")

L1 = {"doi", "journal_year", "material_thickness", "layer", "electrode"}
L2 = {"best_responsivity", "conditions", "zero_gate", "response_time", "attribution"}


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, sum(comb(n, i) for i in range(k + 1)) / (2 ** n) * 2)


def main():
    rows = list(csv.DictReader(open(SCORE, encoding="utf-8-sig")))
    item = defaultdict(dict)
    for r in rows:
        item[(r["篇"], r["项"])][r["臂"]] = r["结果"] == "PASS"

    for name, group in (("L1 明示信息", L1), ("L2 需跨段整合", L2)):
        print("=" * 60)
        print(name)
        print("=" * 60)
        acc = defaultdict(lambda: [0, 0])
        for (key, it), d in item.items():
            if it not in group:
                continue
            for arm in ("A0", "A1", "A2"):
                if arm in d:
                    acc[arm][1] += 1
                    if d[arm]:
                        acc[arm][0] += 1
        for arm in ("A0", "A1", "A2"):
            p, t = acc[arm]
            print(f"  {arm}: {p}/{t} = {p / t:.1%}" if t else f"  {arm}: 无")
        for a, b in (("A0", "A1"), ("A0", "A2")):
            w = l = 0
            for (key, it), d in item.items():
                if it not in group or a not in d or b not in d:
                    continue
                if d[b] and not d[a]:
                    w += 1
                elif d[a] and not d[b]:
                    l += 1
            print(f"  {b} vs {a}: 胜{w}负{l}  p={mcnemar(w, l):.4f}")
        print()

    print("=" * 60)
    print("逐项跨臂对照（全部 10 个项，5 篇汇总）")
    print("=" * 60)
    print(f"  {'项':<20}{'层':<5}{'A0':<8}{'A1':<8}{'A2':<8}")
    for it in ["doi", "journal_year", "material_thickness", "layer", "electrode",
               "best_responsivity", "conditions", "zero_gate", "response_time", "attribution"]:
        cells = []
        for arm in ("A0", "A1", "A2"):
            v = [d.get(arm) for (k, i), d in item.items() if i == it and arm in d]
            cells.append(f"{sum(v)}/{len(v)}" if v else "-")
        lv = "L1" if it in L1 else "L2"
        print(f"  {it:<20}{lv:<5}{cells[0]:<8}{cells[1]:<8}{cells[2]:<8}")


if __name__ == "__main__":
    main()
