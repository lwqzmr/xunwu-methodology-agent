# -*- coding: utf-8 -*-
"""analyze_faithful.py —— 把摘录表的错误拆成「编造」与「漏记」

★ 编造（加法型）：输出了材料里不存在的内容
    - 编造编号：出现了源材料里没有的条款号 / 记录号
    - 编造值    ：值在该编号的原文里对不上，且全文任何一处都找不到
    - 错位      ：值确实存在，但被挂到了错误的编号下
★ 漏记（减法型）：材料里有，但没抄进表
两者对下游的影响完全不同：编造会污染判断，漏记只会让判断不完整。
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
import os
import re

# BASE 已在文件头由 _find_root() 定义
TAB = os.path.join(BASE, "输出", "survey", "tables")
TASK = os.path.join(BASE, "语义任务")


def parse_C(material):
    src = {}
    for line in material.splitlines():
        line = line.strip()
        m = re.match(r"^第(\d+)条　(.+?)的(.+?)为(.+?)。?$", line)
        if m:
            src[int(m.group(1))] = (m.group(2), m.group(3), m.group(4))
    return src


def parse_G(material):
    src = {}
    for line in material.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 5:
            src[parts[0]] = (parts[1], parts[2], parts[3], parts[4])
    return src


def norm(s):
    return str(s).replace(" ", "").replace("　", "").strip()


def check_C(key):
    t = json.load(open(os.path.join(TASK, f"{key}.json"), encoding="utf-8"))
    src = parse_C(t["material"])
    p = os.path.join(TAB, f"{key}.json")
    if not os.path.exists(p):
        return None
    rows = (json.load(open(p, encoding="utf-8")) or {}).get("rows") or []
    allvals = {norm(v) for (_, _, v) in src.values()}

    fab_id = valloc = mis = ok = 0
    seen = set()
    for r in rows:
        try:
            i = int(r.get("id"))
        except (TypeError, ValueError):
            fab_id += 1
            continue
        if i not in src:
            fab_id += 1
            continue
        seen.add(i)
        val = norm(r.get("value"))
        if val == norm(src[i][2]):
            ok += 1
        elif val in allvals:
            mis += 1          # 值存在但挂错编号
        else:
            valloc += 1       # 全文找不到这个值 → 编造
    miss = len(src) - len(seen)
    return {"key": key, "总条数": len(src), "正确": ok, "编造编号": fab_id,
            "编造值": valloc, "错位": mis, "漏记": miss, "表行数": len(rows)}


def check_G(key):
    t = json.load(open(os.path.join(TASK, f"{key}.json"), encoding="utf-8"))
    src = parse_G(t["material"])
    p = os.path.join(TAB, f"{key}.json")
    if not os.path.exists(p):
        return None
    rows = (json.load(open(p, encoding="utf-8")) or {}).get("rows") or []
    fab_id = valloc = mis = ok = 0
    seen = set()
    calc_bad = 0    # amount 与自己抄的 qty×price 不符 → 计算性编造
    for r in rows:
        i = str(r.get("id")).strip()
        if i not in src:
            fab_id += 1
            continue
        seen.add(i)
        try:
            q, pr = float(r.get("qty")), float(r.get("price"))
        except (TypeError, ValueError):
            valloc += 1
            continue
        sq, sp = float(src[i][1]), float(src[i][2])
        if q == sq and abs(pr - sp) < 0.005:
            ok += 1
        elif q == sq or abs(pr - sp) < 0.005:
            mis += 1
        else:
            valloc += 1
        try:
            amt = float(r.get("amount"))
            if abs(amt - q * pr) > 0.02:
                calc_bad += 1
        except (TypeError, ValueError):
            calc_bad += 1
    miss = len(src) - len(seen)
    return {"key": key, "总条数": len(src), "正确": ok, "编造编号": fab_id,
            "编造值": valloc, "错位": mis, "漏记": miss, "表行数": len(rows),
            "计算错": calc_bad}


def main():
    print("=== C 族（40 条制度条款）摘录保真度 ===")
    hdr = f"{'例':<5}{'总条':>5}{'正确':>6}{'编造编号':>9}{'编造值':>8}{'错位':>6}{'漏记':>6}{'行数':>6}"
    print(hdr)
    tot = {"总条数": 0, "正确": 0, "编造编号": 0, "编造值": 0, "错位": 0, "漏记": 0}
    for i in range(16):
        r = check_C(f"C{i:02d}")
        if not r:
            continue
        print(f"{r['key']:<5}{r['总条数']:>5}{r['正确']:>6}{r['编造编号']:>9}"
              f"{r['编造值']:>8}{r['错位']:>6}{r['漏记']:>6}{r['表行数']:>6}")
        for k in tot:
            tot[k] += r[k]
    n = tot["总条数"]
    print(f"\n合计 {n} 条：正确 {tot['正确']} ({tot['正确']/n:.1%})　"
          f"编造编号 {tot['编造编号']}　编造值 {tot['编造值']}　错位 {tot['错位']}　漏记 {tot['漏记']}")
    fab = tot["编造编号"] + tot["编造值"]
    print(f"加法型错误（编造）合计 {fab} 条　减法型错误（漏记）{tot['漏记']} 条　"
          f"编造:漏记 = 1:{tot['漏记']/fab:.1f}" if fab else "")

    print("\n=== G 族（50 行台账）摘录保真度 ===")
    print(f"{'例':<5}{'总条':>5}{'正确':>6}{'编造编号':>9}{'编造值':>8}{'错位':>6}{'漏记':>6}{'计算错':>7}")
    tot2 = {"总条数": 0, "正确": 0, "编造编号": 0, "编造值": 0, "错位": 0, "漏记": 0, "计算错": 0}
    for i in range(6):
        r = check_G(f"G{i:02d}")
        if not r:
            continue
        print(f"{r['key']:<5}{r['总条数']:>5}{r['正确']:>6}{r['编造编号']:>9}"
              f"{r['编造值']:>8}{r['错位']:>6}{r['漏记']:>6}{r['计算错']:>7}")
        for k in tot2:
            tot2[k] += r[k]
    n2 = tot2["总条数"]
    print(f"\n合计 {n2} 行：抄录正确 {tot2['正确']} ({tot2['正确']/n2:.1%})　"
          f"编造编号 {tot2['编造编号']}　编造值 {tot2['编造值']}　错位 {tot2['错位']}　漏记 {tot2['漏记']}")
    print(f"自己算的金额算错 {tot2['计算错']} 行 ({tot2['计算错']/n2:.1%}) —— 这个数材料里没有，是模型自己产生的")


if __name__ == "__main__":
    main()
