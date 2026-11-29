# -*- coding: utf-8 -*-
"""gen_query.py —— 对照任务：同一份材料，只做单点检索

关键：材料和族 C 完全一样（同样 40 条制度），只换问题。
族 C 需要 780 次两两比对（跨条负载高），族 Q 只需看 1 条（跨条负载 = 0）。
如果族 Q 四臂都满分，说明"外化的收益"来自卸掉跨条负载，而不是"上下文更干净"。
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
import random

# BASE 已在文件头由 _find_root() 定义
TASKS = os.path.join(BASE, "语义任务")


def norm(s):
    return str(s).replace(" ", "").replace("　", "").strip()


def main():
    idx = json.load(open(os.path.join(TASKS, "_index.json"), encoding="utf-8"))
    qidx = []
    for key in idx["C"]:
        t = json.load(open(os.path.join(TASKS, f"{key}.json"), encoding="utf-8"))
        lines = [l for l in t["material"].splitlines() if l.strip()]
        rnd = random.Random(hash(key) % 10007)
        picks = rnd.sample(range(len(lines)), 8)
        qs, truth = [], []
        for i, p in enumerate(sorted(picks), 1):
            line = lines[p]
            n = int(line.split("第")[1].split("条")[0])
            val = line.split("为")[1].rstrip("。")
            qs.append(f"（{i}）第{n}条规定的值是多少？")
            truth.append(val)
        q = ("下面是一份制度条款。请逐条回答下列问题，每题只答「规定值」本身，"
             "照抄原文，不要换算、不要解释。\n\n" + "\n".join(qs) +
             '\n\n输出 JSON：{"answers": ["值1", "值2", ...]}，顺序与题号一致。只输出 JSON。')
        t2 = {"family": "Q", "material": t["material"], "question": q, "truth": truth}
        json.dump(t2, open(os.path.join(TASKS, f"Q{key[1:]}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        qidx.append(f"Q{key[1:]}")
        print(f"Q{key[1:]}: {len(qs)} 问  {truth}")
    idx["Q"] = qidx
    json.dump(idx, open(os.path.join(TASKS, "_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
