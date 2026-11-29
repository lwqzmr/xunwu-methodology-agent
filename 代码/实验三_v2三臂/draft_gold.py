# -*- coding: utf-8 -*-
"""draft_gold.py —— 生成金标准草稿（含原文证据），并自动回查数值是否真的出现在原文

用法：python draft_gold.py --papers Z13,C12,W15,C22,K15 --model deepseek-v4-pro
输出：评分/draft_<key>.json + 控制台标红报告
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
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm

# BASE 已在文件头由 _find_root() 定义
MAT = os.path.join(BASE, "材料")
GDIR = os.path.join(BASE, "评分")

SCHEMA = """输出一个 JSON 对象，键固定为：
{
 "doi": "...",
 "journal_year": {"journal": "...", "year": 0},
 "material_thickness_nm": {"material": "...", "thickness_nm": 0},
 "layer_count": "单层/双层/少层(3-10层)/多层(>10层)/体材料薄片/未说明",
 "channel_lw_um": {"L": 0, "W": 0},
 "electrode": {"material": "...", "thickness_nm": "..."},
 "best_responsivity_aw": 0,
 "responsivity_conditions": {"wavelength_nm": 0, "optical_power": "原文表述", "vds_v": 0, "vg_v": 0},
 "zero_gate_responsivity_aw": 0,
 "response_time": {"rise": "原文表述", "fall": "原文表述"},
 "device_count_and_attribution": {"count": 0, "note": "各条性能分别属于哪个器件"},
 "evidence": {"doi": "原文片段", "material_thickness_nm": "原文片段", "electrode": "原文片段",
              "best_responsivity_aw": "原文片段", "responsivity_conditions": "原文片段",
              "channel_lw_um": "原文片段", "response_time": "原文片段", "layer_count": "原文片段"},
 "confidence": {"整体": "高/中/低"}
}
规则：只依据原文；原文没有的填 null 或"未报告"，禁止推算。evidence 必须是原文中逐字出现的片段（≤80 字），不要改写。只输出 JSON。
"""


def norm_text(s):
    s = s.lower()
    s = s.replace("−", "-").replace("–", "-").replace("—", "-")
    s = s.replace("μ", "u").replace("µ", "u").replace("×10", "x10")
    s = s.replace("₂", "2")
    s = re.sub(r"[^0-9a-z./-]+", "", s)
    return s


def numbers_in(obj):
    out = []
    if isinstance(obj, dict):
        for v in obj.values():
            out += numbers_in(v)
    elif isinstance(obj, list):
        for v in obj:
            out += numbers_in(v)
    elif isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, str):
        for m in re.findall(r"[-+]?\d*\.?\d+(?:e[-+]?\d+)?", obj):
            out.append(float(m))
    return out


def run(key, model):
    paper = open(os.path.join(MAT, key, "paper.txt"), encoding="utf-8").read()
    user = SCHEMA + "\n\n【论文原文】\n\n" + paper
    r = llm.chat(model, "你是二维材料光电器件领域的金标准标注员。", user, max_tokens=20000)
    data = llm.parse_json(r.get("content", ""))
    return key, r, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", required=True)
    ap.add_argument("--model", default="deepseek-v4-pro")
    args = ap.parse_args()
    keys = [k.strip() for k in args.papers.split(",") if k.strip()]

    with ThreadPoolExecutor(max_workers=3) as ex:
        for key, r, data in ex.map(lambda k: run(k, args.model), keys):
            if not data:
                print(f"[FAIL] {key} 解析失败 finish={r.get('finish_reason')} err={r.get('error')}")
                continue
            ntxt = norm_text(open(os.path.join(MAT, key, "paper.txt"), encoding="utf-8").read())
            flags = []
            for field, val in data.items():
                if field in ("evidence", "confidence", "device_count_and_attribution"):
                    continue
                for n in numbers_in(val):
                    if n in (0.0, 1.0, 2.0) and field != "channel_lw_um":
                        continue
                    s = ("%g" % n)
                    if norm_text(s) not in ntxt:
                        flags.append(f"{field}={n}")
            data["_flags"] = flags
            json.dump(data, open(os.path.join(GDIR, f"draft_{key}.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            print(f"\n== {key} ==  flags={len(flags)}  finish={r.get('finish_reason')}  "
                  f"tok={r.get('prompt_tokens')}/{r.get('completion_tokens')}")
            for f in flags:
                print("   [回查不到]", f)
            print("   doi:", data.get("doi"))
            print("   resp:", data.get("best_responsivity_aw"), " cond:", data.get("responsivity_conditions"))
            print("   thick:", data.get("material_thickness_nm"), " layer:", data.get("layer_count"))
            print("   elec:", data.get("electrode"), " LW:", data.get("channel_lw_um"))
            print("   zg:", data.get("zero_gate_responsivity_aw"), " rt:", data.get("response_time"))


if __name__ == "__main__":
    main()

