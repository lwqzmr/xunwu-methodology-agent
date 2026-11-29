# -*- coding: utf-8 -*-
"""expel2.py —— 修正提炼环节：用「错选实现 vs 正确实现」的代码差异来生成洞察

对照关系：
  E0   直答（基线）
  E1   从对错记录提炼（正确的废话）
  E2   再加相似案例（发生锚定，反而变差）
  E1b  从"错选 vs 正确"的代码差异提炼（本次新增）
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
import sys
import time

import local_llm
from expel_run import load_repo, code_block, q_block, run_arm

# BASE 已在文件头由 _find_root() 定义
REPO = os.path.join(BASE, "合成仓库")
OUT = os.path.join(BASE, "输出", "expel")

DIFF_INSIGHT = """你在 {k} 个仓库上做过"按业务规则描述定位函数"的练习。下面列出**每一道做错的题**，并且给出了你选错的函数和真正正确的函数各自的源码。

请从这些对照中总结出「判别经验」，供以后在**全新仓库**里做同样任务时使用。

硬性要求：
1. 每条经验必须是**可以直接照着判别的差异点**，例如"先进先出用 batches.pop(0)，后进先出用 batches.pop()"；
2. 必须点名两者的具体代码差别（用了哪个方法、哪个比较符、哪一行多/少），不要写"注意检查""要小心"这类空话；
3. 绝对不要写具体函数名（h_xx 在新仓库里不存在）；
4. 不超过 800 字，分条写。

@@LOG@@
"""


def func_src(files, name):
    for src in files.values():
        m = re.search(rf"def {name}\(.*?(?=\ndef |\Z)", src, re.S)
        if m:
            return m.group(0).strip()[:800]
    return ""


def main():
    idx = json.load(open(os.path.join(REPO, "_index.json"), encoding="utf-8"))
    A = json.load(open(os.path.join(OUT, "stageA.json"), encoding="utf-8"))

    lines, nerr = [], 0
    for r in A:
        files, _ = load_repo(r["key"])
        for d in r["detail"]:
            if d["ok"]:
                continue
            nerr += 1
            lines.append(
                f"\n--- 任务：{d['desc']}\n"
                f"【选错的实现】\n```python\n{func_src(files, d['pred'])}\n```\n"
                f"【正确的实现】\n```python\n{func_src(files, d['gold'])}\n```")
    print(f"共 {nerr} 例错选对照", flush=True)

    user = DIFF_INSIGHT.replace("{k}", str(len(A))).replace("@@LOG@@", "\n".join(lines))
    t0 = time.time()
    r = local_llm.chat("qwen2.5-7b-instruct", "你是一名善于从错误中总结判别线索的调查员。",
                       user, max_tokens=1600)
    ins2 = (r.get("content") or "").strip()
    print(f"[B2] {time.time() - t0:.1f}s, {len(ins2)} 字\n{ins2[:1100]}", flush=True)
    open(os.path.join(OUT, "insights_diff.md"), "w", encoding="utf-8").write(ins2)

    print("\n=== E1b 测试 ===", flush=True)
    rows = []
    for k in idx["test"]:
        rr = run_arm(k, "E1", ins2, None)
        rows.extend(rr["detail"])
        print(f"  {k}: {rr['n_ok']}/{rr['n']}  {rr['dt']:.1f}s", flush=True)
    ok = sum(x["ok"] for x in rows)
    print(f"E1b 合计 {ok}/{len(rows)} = {ok / len(rows):.1%}", flush=True)

    sc = json.load(open(os.path.join(OUT, "stageC.json"), encoding="utf-8"))
    sc["E1b"] = rows
    json.dump(sc, open(os.path.join(OUT, "stageC.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


if __name__ == "__main__":
    sys.exit(main())
