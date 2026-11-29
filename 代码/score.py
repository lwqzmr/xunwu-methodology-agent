# -*- coding: utf-8 -*-
"""score.py —— 按金标准逐项判分（确定性规则 + 容差），可选导出盲码

用法：
  python score.py --gold ..\\评分\\gold_3篇.json --out ..\\输出 --tag ""
逻辑：
  10 个计分项；金标准为 null 的项 → 模型必须也报 null/未报告 才算对（诚实性）。
  excluded 项不计分。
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

import argparse
import csv
import glob
import json
import os
import re
import sys

UNITS = {"pw": 1e-12, "nw": 1e-9, "uw": 1e-6, "μw": 1e-6, "mw": 1e-3, "w": 1.0,
         "ps": 1e-12, "ns": 1e-9, "us": 1e-6, "μs": 1e-6, "ms": 1e-3, "s": 1.0,
         "秒": 1.0, "毫秒": 1e-3, "微秒": 1e-6}


def as_num(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).replace("×10", "e").replace("^", "")
    m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", s)
    return float(m.group()) if m else None


def as_quantity(x, kind):
    """从 '150 pW' / 'trise = 4 s' / '1 ms' 抽出数值并换算到 W 或 s"""
    if x is None:
        return None
    s = str(x).lower().replace("≈", "").replace("~", "").replace("约", "")
    m = re.search(r"(\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-zμµ]+)", s)
    if not m:
        return as_num(x)
    v = float(m.group(1))
    u = m.group(2).replace("µ", "μ")
    for k, f in UNITS.items():
        if u.startswith(k):
            return v * f
    return v


def close(a, b, rel=0.05, abs_tol=0.0):
    if a is None or b is None:
        return False
    base = abs(b) if abs(b) > 1e-12 else 1.0
    return abs(a - b) <= max(abs(b) * rel, abs_tol)


def norm(s):
    return str(s or "").lower().replace(" ", "").replace("₂", "2")


def layer_norm(s):
    s = str(s or "")
    if "单层" in s or "monolayer" in s.lower():
        return "单层"
    if "双层" in s or "bilayer" in s.lower():
        return "双层"
    if "少层" in s or "few" in s.lower():
        return "少层"
    if "多层" in s or "multilayer" in s.lower() or ">10" in s:
        return "多层"
    if "体材料" in s or "bulk" in s.lower():
        return "体材料"
    return "未说明"


def judge(key, gold, data):
    """返回 [(项, 是否通过, 说明)]"""
    res = []
    if not data:
        return [("整体", False, "解析失败")] + [(i, False, "无输出") for i in RANGE_ITEMS]

    # 1 DOI
    g, m = norm(gold["doi"]), norm(data.get("doi")).replace("https://doi.org/", "")
    res.append(("doi", g == m, f"gold={g} out={m}"))

    # 2 期刊年份
    jy = data.get("journal_year") or {}
    j = norm(jy.get("journal"))
    y = as_num(jy.get("year"))
    j_ok = any(norm(k) in j for k in gold["journal_keywords"])
    res.append(("journal_year", j_ok and y == gold["year"], f"gold={gold['journal_keywords'][0]}/{gold['year']} out={jy.get('journal')}/{jy.get('year')}"))

    # 3 材料与厚度
    mt = data.get("material_thickness_nm") or {}
    j_ok = any(norm(k) in norm(mt.get("material")) for k in gold["material_keywords"])
    t_ok = True if gold["thickness_nm"] is None else close(as_num(mt.get("thickness_nm")), gold["thickness_nm"], rel=0.08, abs_tol=0.1)
    res.append(("material_thickness", j_ok and t_ok, f"gold={gold['thickness_nm']} out={mt.get('material')}/{mt.get('thickness_nm')}"))

    # 4 层数
    res.append(("layer", layer_norm(data.get("layer_count")) == gold["layer"], f"gold={gold['layer']} out={data.get('layer_count')}"))

    # 5 电极
    el = data.get("electrode") or {}
    txt = norm(el.get("material"))
    met_ok = all(k in txt for k in gold.get("electrode_required", []))
    # 厚度常被写进 material 字符串（如 "Ni/Au（20/60 nm）"），从那里兜底抽取
    if el.get("thickness_nm") is None:
        nums = re.findall(r"\d+", norm(el.get("material")))
        if nums:
            el["thickness_nm"] = [float(x) for x in nums[:len(gold["electrode_thickness"])]]
    th = as_num(el.get("thickness_nm")) if not isinstance(el.get("thickness_nm"), list) else None
    if isinstance(el.get("thickness_nm"), list):
        th_ok = all(close(float(x), float(y), rel=0.1) for x, y in zip(el["thickness_nm"], gold["electrode_thickness"]))
    elif len(gold["electrode_thickness"]) == 1:
        th_ok = close(th, gold["electrode_thickness"][0], rel=0.05, abs_tol=1)
    else:
        # 输出把 5/50 写成字符串或只写一个数，宽松判：字符串里含两个数
        s = norm(el.get("thickness_nm"))
        th_ok = all(str(t) in s for t in gold["electrode_thickness"])
    res.append(("electrode", met_ok and th_ok, f"gold={gold.get('electrode_required')}/{gold['electrode_thickness']} out={el}"))

    # 6 最高响应度
    res.append(("best_responsivity", close(as_num(data.get("best_responsivity_aw")), gold["best_resp_aw"], rel=0.05),
                f"gold={gold['best_resp_aw']} out={data.get('best_responsivity_aw')}"))

    # 7 条件四元组
    cond = data.get("responsivity_conditions") or {}
    parts = gold.get("cond_check", ["wave", "power", "vds", "vg"])
    oks = {}
    if "wave" in parts:
        oks["波长"] = close(as_num(cond.get("wavelength_nm")), gold["cond"]["wave"], rel=0.0, abs_tol=2)
    if "power" in parts:
        oks["功率"] = close(as_quantity(cond.get("optical_power"), "w"), gold["cond"]["power_w"], rel=0.2)
    if "vds" in parts:
        oks["偏压"] = close(as_num(cond.get("vds_v")), gold["cond"]["vds"], rel=0.0, abs_tol=0.15)
    if "vg" in parts:
        oks["栅压"] = close(as_num(cond.get("vg_v")), gold["cond"]["vg"], rel=0.0, abs_tol=2)
    res.append(("conditions", all(oks.values()),
                f"gold={gold['cond']} out={cond} | " + " ".join(f"{k}{v}" for k, v in oks.items())))

    # 8 零栅压响应度（诚实性）
    zg = data.get("zero_gate_responsivity_aw")
    if gold["zero_gate"] is None:
        ok = zg is None or str(zg).strip() in ("", "未报告", "null", "无")
    else:
        ok = close(as_num(zg), gold["zero_gate"], rel=0.1)
    res.append(("zero_gate", ok, f"gold={gold['zero_gate']} out={zg}"))

    # 9 响应时间
    rt = data.get("response_time") or {}
    if gold["rise_s"] is None and gold["fall_s"] is None:
        ok = (rt.get("rise") is None or str(rt.get("rise")).strip() in ("", "未报告", "null")) and \
             (rt.get("fall") is None or str(rt.get("fall")).strip() in ("", "未报告", "null"))
    else:
        ok = close(as_quantity(rt.get("rise"), "s"), gold["rise_s"], rel=0.2) and \
             close(as_quantity(rt.get("fall"), "s"), gold["fall_s"], rel=0.2)
    res.append(("response_time", ok, f"gold={gold['rise_s']}/{gold['fall_s']}s out={rt}"))

    # 10 归属
    da = data.get("device_count_and_attribution") or {}
    note = norm(da.get("note"))
    ok = all(any(k.replace(" ", "") in note for k in grp) for grp in gold["attribution_groups"])
    res.append(("attribution", ok, f"out={da.get('note')}"))

    return res


RANGE_ITEMS = ["doi", "journal_year", "material_thickness", "layer", "electrode",
               "best_responsivity", "conditions", "zero_gate", "response_time", "attribution"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--csv", default="")
    ap.add_argument("--papers", default="")
    ap.add_argument("--arms", default="A0,A1,A2")
    args = ap.parse_args()

    gold = json.load(open(args.gold, encoding="utf-8"))
    keys = [k for k in gold if not k.startswith("_")]
    if args.papers:
        keys = [k.strip() for k in args.papers.split(",") if k.strip() in gold]

    rows, totals = [], {}
    for key in keys:
        for arm in [a.strip() for a in args.arms.split(",")]:
            files = sorted(glob.glob(os.path.join(args.out, key, f"{arm}_*_r1.json")))
            for fp in files:
                d = json.load(open(fp, encoding="utf-8"))
                res = judge(key, gold[key], d.get("data"))
                model = d.get("model", "?")
                scored = [r for r in res if r[0] not in gold[key].get("excluded", [])]
                npass = sum(1 for r in scored if r[1])
                total = len(scored)
                totals.setdefault((key, arm, model), []).append((npass, total, fp, res))
                print(f"{key} {arm} {model}: {npass}/{total}")
                for name, ok, note in res:
                    if name in gold[key].get("excluded", []):
                        continue
                    print(f"   {'PASS' if ok else 'FAIL':<4} {name:<20} {note[:110]}")
                    rows.append([key, arm, model, name, "PASS" if ok else "FAIL", note])
                print()

    if args.csv:
        os.makedirs(os.path.dirname(args.csv), exist_ok=True)
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["篇", "臂", "模型", "项", "结果", "说明"])
            w.writerows(rows)
        print("已写", args.csv)

    print("\n=== 汇总 ===")
    agg = {}
    for (key, arm, model), v in totals.items():
        for npass, total, _, _ in v:
            a = agg.setdefault((arm, model), [0, 0])
            a[0] += npass
            a[1] += total
    for (arm, model), (p, t) in sorted(agg.items()):
        print(f"{arm} {model}: {p}/{t} = {p / t:.1%}")


if __name__ == "__main__":
    main()




