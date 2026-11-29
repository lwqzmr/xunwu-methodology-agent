# -*- coding: utf-8 -*-
"""expel3.py —— E1c：经调查员复核的洞察"""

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
import sys

from expel_run import run_arm

# BASE 已在文件头由 _find_root() 定义
REPO = os.path.join(BASE, "合成仓库")
OUT = os.path.join(BASE, "输出", "expel")

idx = json.load(open(os.path.join(REPO, "_index.json"), encoding="utf-8"))
ins = open(os.path.join(OUT, "insights_curated.md"), encoding="utf-8").read()

rows = []
for k in idx["test"]:
    r = run_arm(k, "E1", ins, None)
    rows.extend(r["detail"])
    print(f"  {k}: {r['n_ok']}/{r['n']}  {r['dt']:.1f}s", flush=True)

ok = sum(x["ok"] for x in rows)
print(f"E1c 合计 {ok}/{len(rows)} = {ok / len(rows):.1%}", flush=True)

sc = json.load(open(os.path.join(OUT, "stageC.json"), encoding="utf-8"))
sc["E1c"] = rows
json.dump(sc, open(os.path.join(OUT, "stageC.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
