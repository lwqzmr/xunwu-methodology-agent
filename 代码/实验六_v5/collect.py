# -*- coding: utf-8 -*-
"""collect.py —— 从 账本\\run_survey_*.log 重建完整矩阵

之所以从日志重建：每跑一次 --family C 都会覆写 result_C.json，
分两批跑 A0/A2/A4 与 A1/A3 就会互相覆盖。日志是只增不改的，更可靠。
规则：同一 (族, 臂, 用例) 以最后出现的记录为准。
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

import glob
import json
import math
import os
import re

# BASE 已在文件头由 _find_root() 定义
LEDGER = os.path.join(BASE, "账本")
OUT = os.path.join(BASE, "输出", "survey")

LINE = re.compile(r"^\[(A\d)\]\s+([CRGQH]\d\d):\s+([0-9.]+)\s")
COV = re.compile(r"覆盖=(\S+)")
ARMS_ORDER = ["A0", "A1", "A2", "A3", "A4"]
FAM_ORDER = ["Q", "R", "C", "G", "H"]


def collect():
    rec = {}
    files = sorted(glob.glob(os.path.join(LEDGER, "run_survey_*.log")),
                   key=lambda p: os.path.getmtime(p))
    for f in files:
        for ln in open(f, encoding="utf-8", errors="ignore"):
            m = LINE.match(ln.strip())
            if not m:
                continue
            arm, key, sc = m.group(1), m.group(2), float(m.group(3))
            mc = COV.search(ln)
            cov = mc.group(1) if mc else None
            fam = key[0]
            try:
                c = None if cov in (None, "None", "null") else float(cov)
            except ValueError:
                c = None
            rec[(fam, arm, key)] = {"score": sc, "cov": c, "src": os.path.basename(f)}
    return rec


def binom_two(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2 * p)


def main():
    rec = collect()
    summary = {}
    for fam in FAM_ORDER:
        keys = sorted({k for (f, a, k) in rec if f == fam})
        if not keys:
            continue
        summary[fam] = {"n": len(keys), "arms": {}}
        for arm in ARMS_ORDER:
            rows = [rec[(fam, arm, k)] for k in keys if (fam, arm, k) in rec]
            if not rows:
                continue
            avg = sum(r["score"] for r in rows) / len(rows)
            covs = [r["cov"] for r in rows if r["cov"] is not None]
            full = sum(1 for c in covs if c >= 0.999)
            summary[fam]["arms"][arm] = {
                "n": len(rows),
                "mean": round(avg, 4),
                "cov_mean": round(sum(covs) / len(covs), 4) if covs else None,
                "cov_full": f"{full}/{len(covs)}" if covs else None,
            }

    # 关键配对检验
    pairs = [("C", "A0", "A2"), ("C", "A1", "A2"), ("C", "A2", "A4"),
             ("C", "A3", "A2"), ("Q", "A0", "A2"), ("R", "A0", "A2"), ("G", "A0", "A2")]
    tests = []
    for fam, a, b in pairs:
        keys = sorted({k for (f, x, k) in rec if f == fam})
        pa = [1 if rec.get((fam, a, k), {}).get("score", 0) >= 0.999 else 0 for k in keys]
        pb = [1 if rec.get((fam, b, k), {}).get("score", 0) >= 0.999 else 0 for k in keys]
        if not any(pa) and not any(pb):
            continue
        nb = sum(1 for x, y in zip(pa, pb) if x == 1 and y == 0)
        nc = sum(1 for x, y in zip(pa, pb) if x == 0 and y == 1)
        tests.append({"fam": fam, "a": a, "b": b, "n": len(keys),
                      "a_full": sum(pa), "b_full": sum(pb),
                      "b_only": nb, "a_only": nc, "p": round(binom_two(nb, nc), 4)})

    json.dump({"summary": summary, "tests": tests},
              open(os.path.join(OUT, "summary_all.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("族 | n | " + " | ".join(ARMS_ORDER))
    print("---|---|---|---|---|---|---")
    for fam in FAM_ORDER:
        if fam not in summary:
            continue
        cells = []
        for arm in ARMS_ORDER:
            a = summary[fam]["arms"].get(arm)
            cells.append("—" if not a else f"{a['mean']:.3f} (覆盖{a['cov_full']})" if a["cov_full"] else f"{a['mean']:.3f}")
        print(f"{fam} | {summary[fam]['n']} | " + " | ".join(cells))
    print("\n配对检验（满分与否）")
    for t in tests:
        print(f"  {t['fam']} {t['a']}→{t['b']}: n={t['n']} 满分 {t['a_full']}→{t['b_full']} "
              f"仅前{ t['a_only']} / 仅后{ t['b_only']}  p={t['p']}")


if __name__ == "__main__":
    main()
