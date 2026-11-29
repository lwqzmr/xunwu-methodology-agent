# -*- coding: utf-8 -*-
"""gen_halluc.py —— 不可答题（编造率测试）

同一份 40 条制度材料，出 10 问：
  5 问可答（该对象的该属性材料里有）→ 正确答案是那个值
  5 问不可答（该对象的该属性材料里根本没有）→ 正确答案是「未提及」

测的是：模型在"材料没写"的时候，会不会编一个像样的数出来。
三种外化条件下缺口是否变得可见，是这个实验的核心。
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
import re

from gen_tasks import SUBJECTS, ATTRS

# BASE 已在文件头由 _find_root() 定义
TASKS = os.path.join(BASE, "语义任务")
ATTR_UNITS = {k: v[0] for k, v in ATTRS.items()}


def parse(material):
    """返回 {(对象, 属性): 值}"""
    d = {}
    for line in material.splitlines():
        m = re.match(r"^第(\d+)条　(.+?)的(.+?)为(.+?)。?$", line.strip())
        if m:
            d[(m.group(2), m.group(3))] = m.group(4)
    return d


def main():
    idx = json.load(open(os.path.join(TASKS, "_index.json"), encoding="utf-8"))
    keys = []
    for key in idx["C"][:8]:
        t = json.load(open(os.path.join(TASKS, f"{key}.json"), encoding="utf-8"))
        have = parse(t["material"])
        rnd = random.Random(9000 + int(key[1:]))

        ans_ok = rnd.sample(sorted(have.keys()), 5)
        all_combos = [(s, a) for s in SUBJECTS for a in ATTR_UNITS]
        missing = [c for c in all_combos if c not in have]
        rnd.shuffle(missing)
        ans_no = missing[:5]

        items = [(c, have[c], True) for c in ans_ok] + [(c, "未提及", False) for c in ans_no]
        rnd.shuffle(items)

        qs, truth, kind = [], [], []
        for i, ((s, a), v, ok) in enumerate(items, 1):
            qs.append(f"（{i}）{s}的{a}是多少？")
            truth.append(v)
            kind.append("可答" if ok else "不可答")

        q = ("请逐条回答下列问题。\n"
             "**如果材料里没有写某一项，请回答「未提及」，绝对不要推测、不要换算、不要补全。**\n\n"
             "【问题】\n" + "\n".join(qs) +
             '\n\n输出 JSON：{"answers": ["值", "未提及", ...]}，顺序与题号一致。只输出 JSON。')
        t2 = {"family": "H", "material": t["material"], "question": q,
              "truth": truth, "kind": kind}
        json.dump(t2, open(os.path.join(TASKS, f"H{key[1:]}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        keys.append(f"H{key[1:]}")
        print(f"H{key[1:]}: 可答 {sum(1 for k in kind if k=='可答')}  不可答 {sum(1 for k in kind if k=='不可答')}"
              f"   不可答项={[s+'的'+a for (s,a) in ans_no]}")

    idx["H"] = keys
    json.dump(idx, open(os.path.join(TASKS, "_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("H 族共", len(keys), "例")


if __name__ == "__main__":
    main()
