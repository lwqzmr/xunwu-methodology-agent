# -*- coding: utf-8 -*-
"""score_cross.py —— C 组判分：8 篇 × 3 字段 + 汇总判断"""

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
import sys

# BASE 已在文件头由 _find_root() 定义
GOLD = {
    "Z13": {"resp": 2200, "wave": 532, "layer": "单层", "judge": ["resp", "wave", "layer"]},
    "C12": {"resp": 0.1, "wave": 633, "layer": "多层", "judge": ["wave", "layer"]},
    "W15": {"resp": 0.3, "wave": 808, "layer": "多层", "judge": ["resp", "wave"]},
    "C22": {"resp": 703, "wave": 440, "layer": "单层", "judge": ["resp", "wave", "layer"]},
    "K15": {"resp": 50000, "wave": 635, "layer": "单层", "judge": ["resp", "wave", "layer"]},
    "L13": {"resp": 880, "wave": 561, "layer": "单层", "judge": ["resp", "wave", "layer"]},
    "B14": {"resp": 0.0048, "wave": 640, "layer": "多层", "judge": ["resp", "wave", "layer"]},
    "D14": {"resp": 3.54, "wave": 633, "layer": "多层", "judge": ["resp", "wave", "layer"]},
}
# 可见光 400-700 nm 且 >1 A/W
TRUTH_SET = {"Z13", "C22", "K15", "L13", "D14"}


def num(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(x).replace("×10", "e"))
    return float(m.group()) if m else None


def close(a, b, rel=0.06):
    if a is None or b is None:
        return False
    return abs(a - b) <= max(abs(b) * rel, 0.02 if abs(b) < 1 else 0)


def lay(s):
    s = str(s or "")
    if "未读" in s:
        return "未读"
    if "单层" in s or "mono" in s.lower():
        return "单层"
    if "双层" in s or "bi" == s.lower()[:2]:
        return "双层"
    if "多层" in s or "multi" in s.lower() or ">10" in s:
        return "多层"
    if "少层" in s or "few" in s.lower():
        return "少层"
    return "未说明"


def score(tag, res):
    tot = got = 0
    print(f"\n===== {tag} =====")
    for k, g in GOLD.items():
        r = res.get(k) or {}
        if not isinstance(r, dict):
            r = {}
        cells = []
        for f in ("resp", "wave", "layer"):
            if f not in g["judge"]:
                continue
            tot += 1
            if f == "resp":
                ok = close(num(r.get("best_responsivity_aw")), g["resp"])
                cells.append(f"resp {'P' if ok else 'F'}({r.get('best_responsivity_aw')})")
            elif f == "wave":
                ok = close(num(r.get("wavelength_nm")), g["wave"], rel=0.0) or \
                     (num(r.get("wavelength_nm")) is not None and abs(num(r.get("wavelength_nm")) - g["wave"]) <= 2)
                cells.append(f"wave {'P' if ok else 'F'}({r.get('wavelength_nm')})")
            else:
                ok = lay(r.get("layer_count")) == g["layer"]
                cells.append(f"layer {'P' if ok else 'F'}({r.get('layer_count')})")
            got += 1 if ok else 0
        print(f"  {k}: " + "  ".join(cells))

    pred = res.get("visible_over_1aw")
    pred_set = set(pred) if isinstance(pred, list) else set()
    inter = TRUTH_SET & pred_set
    prec = len(inter) / len(pred_set) if pred_set else 0.0
    rec = len(inter) / len(TRUTH_SET)
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    print(f"  汇总判断：预测 {sorted(pred_set)}")
    print(f"           真值 {sorted(TRUTH_SET)}  P={prec:.2f} R={rec:.2f} F1={f1:.2f}")
    print(f"  >>> 字段 {got}/{tot} = {got / tot:.1%}   F1={f1:.2f}")
    return got, tot, f1


if __name__ == "__main__":
    d = os.path.join(BASE, "输出", "crossdoc")
    for fp in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not fp.endswith(".json"):
            continue
        o = json.load(open(os.path.join(d, fp), encoding="utf-8"))
        score(o["arm"], o["result"])
