# -*- coding: utf-8 -*-
"""remerge.py —— 从已保存的 _parts 重新合并（不重新调用模型）"""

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
import os
import sys

from perfield import merge

# BASE 已在文件头由 _find_root() 定义
OUT = os.path.join(BASE, "输出")

for fp in glob.glob(os.path.join(OUT, "*", "B*_qwen2.5-7b-instruct_r1.json")):
    d = json.load(open(fp, encoding="utf-8"))
    if "_parts" not in d:
        continue
    d["data"] = merge(d["_parts"])
    json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("重合并", os.path.basename(os.path.dirname(fp)), d.get("arm"))
