# -*- coding: utf-8 -*-
"""gen_more.py —— 把族 C 扩到 16 例（C00–C15），不覆盖已有文件"""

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

import gen_tasks

TASKS = os.path.join(BASE, "语义任务")


def main():
    idx = json.load(open(os.path.join(TASKS, "_index.json"), encoding="utf-8"))
    keys = list(idx["C"])
    for s in range(6, 16):
        t = gen_tasks.gen_contradiction(5000 + s * 13)
        key = f"C{s:02d}"
        json.dump(t, open(os.path.join(TASKS, f"{key}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        if key not in keys:
            keys.append(key)
        print(key, len(t["material"]), "真值", t["truth"])
    idx["C"] = keys
    json.dump(idx, open(os.path.join(TASKS, "_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("C 族共", len(keys), "例")


if __name__ == "__main__":
    main()
