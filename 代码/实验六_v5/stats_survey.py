# -*- coding: utf-8 -*-
"""stats_survey.py —— 配对检验：A2（整篇摘录）vs A4（分批摘录）

两个指标分开检验：
  1) coverage == 1.0（表是否完整）——直接对应"漏记"机制
  2) 任务得分是否相等（F1 / 3 项）——以 0.999 为"满分"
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

import json
import math
import os
import sys

# BASE 已在文件头由 _find_root() 定义
OUT = os.path.join(BASE, "输出", "survey")


def binom_two_sided(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / (2 ** n)
    return min(1.0, 2 * p)


def mcnemar(a, b):
    """a,b 为逐例 0/1 列表"""
    nb = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)
    nc = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)
    return nb, nc, binom_two_sided(nb, nc)


def load(fam):
    p = os.path.join(OUT, f"result_{fam}.json")
    return json.load(open(p, encoding="utf-8"))


def main():
    fam = sys.argv[1] if len(sys.argv) > 1 else "C"
    d = load(fam)
    detail = d["detail"]
    arms = list(detail.keys())
    print(f"族 {fam}  臂 {arms}")
    for a in arms:
        rs = detail[a]
        print(f"  {a}: n={len(rs)} 均分={sum(r['score'] for r in rs)/len(rs):.3f}")
        cov = [r["coverage"] for r in rs]
        if cov[0] is not None:
            full = sum(1 for c in cov if c is not None and c >= 0.999)
            print(f"      覆盖完整 {full}/{len(cov)}  均覆盖 {sum(c for c in cov if c)/len([c for c in cov if c]):.3f}")

    if "A2" in detail and "A4" in detail:
        r2, r4 = detail["A2"], detail["A4"]
        keys = [r["key"] for r in r2]
        m4 = {r["key"]: r for r in r4}
        print("\n--- A2 vs A4 配对 ---")
        cov2 = [1 if (r["coverage"] or 0) >= 0.999 else 0 for r in r2]
        cov4 = [1 if (m4[k]["coverage"] or 0) >= 0.999 else 0 for k in keys]
        b, c, p = mcnemar(cov2, cov4)
        print(f"覆盖完整率: A2 {sum(cov2)}/{len(cov2)}  A4 {sum(cov4)}/{len(cov4)}  "
              f"A2对A4错 {b}  A2错A4对 {c}  p={p:.4f}")
        perf2 = [1 if r["score"] >= 0.999 else 0 for r in r2]
        perf4 = [1 if m4[k]["score"] >= 0.999 else 0 for k in keys]
        b2, c2, p2 = mcnemar(perf2, perf4)
        print(f"满分率:     A2 {sum(perf2)}/{len(perf2)}  A4 {sum(perf4)}/{len(perf4)}  "
              f"A2对A4错 {b2}  A2错A4对 {c2}  p={p2:.4f}")
        # 逐例差值
        print("\n逐例（A2 → A4）：")
        for k, r in zip(keys, r2):
            q = m4[k]
            flag = "" if abs(q["score"] - r["score"]) < 1e-9 else "  <<"
            print(f"  {k}: {r['score']:.3f}({r['coverage']}) → {q['score']:.3f}({q['coverage']}){flag}")


if __name__ == "__main__":
    main()
