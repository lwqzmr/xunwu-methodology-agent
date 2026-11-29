# -*- coding: utf-8 -*-
"""analyze.py —— 成对比较 + McNemar 精确检验 + 逐项对照 + 成本统计"""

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
LEDGER = os.path.join(BASE, "账本", "token_ledger.csv")


def mcnemar(b, c):
    """双侧精确二项检验"""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(comb(n, i) for i in range(k + 1)) / (2 ** n) * 2
    return min(1.0, p)


def main():
    rows = list(csv.DictReader(open(SCORE, encoding="utf-8-sig")))
    item = defaultdict(dict)
    for r in rows:
        item[(r["篇"], r["项"])][r["臂"]] = r["结果"] == "PASS"

    print("=" * 62)
    print("一、逐臂准确率（5 篇 held-out，deepseek-flash）")
    print("=" * 62)
    agg = defaultdict(lambda: [0, 0])
    for k, d in item.items():
        for arm in ("A0", "A1", "A2"):
            if arm in d:
                agg[arm][1] += 1
                agg[arm][0] += d[arm]
    for arm in ("A0", "A1", "A2"):
        p, t = agg[arm]
        print(f"  {arm}: {p}/{t} = {p / t:.1%}")

    print("\n" + "=" * 62)
    print("二、成对比较（McNemar 精确检验，双侧）")
    print("=" * 62)
    for a, b in (("A0", "A1"), ("A0", "A2"), ("A1", "A2")):
        w = l = 0
        wins, losses = [], []
        for (key, it), d in item.items():
            if a in d and b in d:
                if d[b] and not d[a]:
                    w += 1
                    wins.append(f"{key}/{it}")
                elif d[a] and not d[b]:
                    l += 1
                    losses.append(f"{key}/{it}")
        p = mcnemar(w, l)
        sig = "显著" if p < 0.05 else "不显著"
        print(f"  {b} 优于 {a}: 胜 {w} / 负 {l}   p={p:.4f}  → {sig}")
        if wins:
            print(f"     {b} 独赢: {', '.join(wins)}")
        if losses:
            print(f"     {a} 独赢: {', '.join(losses)}")

    print("\n" + "=" * 62)
    print("三、逐项对照（✓=对 ✗=错 · =排除）")
    print("=" * 62)
    allitems = sorted({it for (_, it) in item})
    print(f"  {'项':<20}{'A0':<6}{'A1':<6}{'A2':<6}")
    for it in allitems:
        cells = []
        for arm in ("A0", "A1", "A2"):
            vals = [d.get(arm) for (k, i), d in item.items() if i == it and arm in d]
            if not vals:
                cells.append("·")
            else:
                cells.append("✓" if all(vals) else f"{sum(vals)}/{len(vals)}")
        print(f"  {it:<20}{cells[0]:<6}{cells[1]:<6}{cells[2]:<6}")

    print("\n" + "=" * 62)
    print("四、成本（本实验账本）")
    print("=" * 62)
    if os.path.exists(LEDGER):
        led = list(csv.DictReader(open(LEDGER, encoding="utf-8-sig")))
        tin = sum(int(r["输入tokens"]) for r in led if r["输入tokens"].isdigit())
        tout = sum(int(r["输出tokens"]) for r in led if r["输出tokens"].isdigit())
        tre = sum(int(r["推理tokens"]) for r in led if r["推理tokens"].isdigit())
        cost = (tin + tout) / 1e6 * 2.48
        print(f"  调用 {len(led)} 次 | 输入 {tin:,} + 输出 {tout:,} = {tin + tout:,} tokens")
        print(f"  其中推理 {tre:,}（占输出 {tre / max(tout,1):.1%}）")
        print(f"  按 2.48 元/百万 tokens 估算：{cost:.2f} 元")
        byarm = defaultdict(lambda: [0, 0, 0])
        for r in led:
            a = byarm[r["臂"]]
            a[0] += 1
            a[1] += int(r["输入tokens"] or 0) + int(r["输出tokens"] or 0)
            if r["解析"] == "是":
                a[2] += 1
        print(f"\n  {'臂':<6}{'调用':<8}{'tokens':<12}{'解析成功'}")
        for k in ("A0", "A1", "A2"):
            c, t, ok = byarm[k]
            print(f"  {k:<6}{c:<8}{t:<12}{ok}/{c}")


if __name__ == "__main__":
    main()
