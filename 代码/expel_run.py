# -*- coding: utf-8 -*-
"""expel_run.py —— 照 ExpeL 的设计跑：经验采集 → 洞察提炼 → 测试（三臂）

Arm 说明：
  E0  直答：给全仓库代码 + 6 题，一次作答（基线）
  E1  +insights：在 E0 基础上加"从训练仓库提炼的调查经验"
  E2  +insights + 相似成功案例：再加一条同规则在训练仓库里的函数源码
  E3  只给函数名清单（下界，不给代码）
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
import time

import local_llm

# BASE 已在文件头由 _find_root() 定义
REPO = os.path.join(BASE, "合成仓库")
OUT = os.path.join(BASE, "输出", "expel")
LEDGER = os.path.join(BASE, "账本")

SYS = "你是一名代码考古员。函数名是无意义的编号，你必须读函数体才能判断它做什么。"

ANSWER_PROMPT = """下面是一个 Python 仓库的全部代码。函数名是无意义的编号，必须读函数体判断用途。

{extra}
=== 仓库代码 ===
@@CODE@@

请回答下面 {n} 个问题。每题问"哪个函数实现了这个业务规则"，答案是函数名（形如 h_07）。

@@QS@@

只输出一个 JSON 对象，键为题号字符串，值为函数名。不要解释，不要 Markdown 代码块。
"""

NAMEONLY_PROMPT = """下面是一个 Python 仓库的函数清单（只有名字，没有代码）。

@@NAMES@@

请回答下面 {n} 个问题，每题选一个函数名。

@@QS@@

只输出一个 JSON 对象，键为题号字符串，值为函数名。不要解释。
"""

INSIGHT_PROMPT = """你在 {k} 个仓库上做过"按业务规则描述定位函数"的练习，过程记录如下。

@@LOG@@

请总结不超过 600 字的「调查经验」，供以后在**全新的仓库**里做同样任务时使用。

硬性要求：
1. 只写可迁移的**代码形态线索**，例如"先进先出类规则通常出现 while 循环配合 list.pop(0)"；
2. 绝对不要写任何具体函数名（新仓库里这些名字不存在，写了没用）；
3. 不要复述题目原文；
4. 分条写，每条一句话。

只输出经验本身。
"""


def load_repo(key):
    d = os.path.join(REPO, key)
    files = {}
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".py"):
            files[fn] = open(os.path.join(d, fn), encoding="utf-8").read()
    qs = json.load(open(os.path.join(d, "questions.json"), encoding="utf-8"))["questions"]
    return files, qs


def code_block(files):
    return "\n\n".join(f"=== {fn} ===\n{src}" for fn, src in files.items())


def q_block(qs):
    return "\n".join(f"{i + 1}. {q['desc']}" for i, q in enumerate(qs))


def parse_answers(txt, n):
    obj = local_llm.parse_json(txt or "")
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            m = re.search(r"\d+", str(k))
            if not m:
                continue
            idx = int(m.group()) - 1
            if 0 <= idx < n:
                out[idx] = str(v).strip()
    return out


def run_arm(key, arm, insights="", exemplar_map=None):
    files, qs = load_repo(key)
    n = len(qs)
    if arm == "E3":
        names = sorted(f for src in files.values()
                       for f in re.findall(r"^def (\w+)\(", src, re.M))
        user = NAMEONLY_PROMPT.replace("@@NAMES@@", "\n".join(names)) \
                               .replace("@@QS@@", q_block(qs)).replace("{n}", str(n))
    else:
        extra = ""
        if insights and arm in ("E1", "E2"):
            extra += "【调查经验（来自此前的仓库，函数名不通用，只看形态）】\n" + insights + "\n\n"
        if arm == "E2" and exemplar_map:
            blocks = []
            for i, q in enumerate(qs):
                ex = exemplar_map.get(i)
                if ex:
                    blocks.append(f"关于第 {i + 1} 题，此前仓库里同类规则的写法：\n```python\n{ex}\n```")
            if blocks:
                extra += "【同类规则在此前仓库中的写法】\n" + "\n\n".join(blocks) + "\n\n"
        user = ANSWER_PROMPT.replace("@@CODE@@", code_block(files)) \
                            .replace("@@QS@@", q_block(qs)) \
                            .replace("{n}", str(n)).replace("{extra}", extra)

    t0 = time.time()
    r = local_llm.chat("qwen2.5-7b-instruct", SYS, user, max_tokens=500)
    dt = time.time() - t0
    ans = parse_answers(r.get("content", ""), n) if "error" not in r else {}
    detail = []
    for i, q in enumerate(qs):
        got = ans.get(i, "")
        detail.append({"i": i, "rid": q["rid"], "desc": q["desc"],
                       "gold": q["answer"], "pred": got,
                       "ok": got.strip().lower() == q["answer"].lower()})
    return {"arm": arm, "key": key, "detail": detail,
            "n_ok": sum(d["ok"] for d in detail), "n": n,
            "pt": r.get("prompt_tokens", 0), "ct": r.get("completion_tokens", 0), "dt": dt}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all", choices=["all", "A", "B", "C"])
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(LEDGER, exist_ok=True)
    idx = json.load(open(os.path.join(REPO, "_index.json"), encoding="utf-8"))
    train, test = idx["train"], idx["test"]

    # ---------- Stage A：在训练仓库上采集经验 ----------
    A = []
    if args.stage in ("all", "A"):
        for k in train:
            r = run_arm(k, "E0")
            A.append(r)
            print(f"[A] {k}: {r['n_ok']}/{r['n']}  {r['dt']:.1f}s", flush=True)
            for d in r["detail"]:
                print(f"     {'O' if d['ok'] else 'X'} {d['rid']:<9} gold={d['gold']} pred={d['pred']}", flush=True)
        json.dump(A, open(os.path.join(OUT, "stageA.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    # ---------- Stage B：提炼洞察 ----------
    insights = ""
    if args.stage in ("all", "B"):
        lines = []
        for r in A:
            lines.append(f"\n=== 仓库 {r['key']} ===")
            for d in r["detail"]:
                mark = "对" if d["ok"] else "错"
                lines.append(f"- 规则：{d['desc']}\n  我的答案：{d['pred']}（{mark}）  正确答案：{d['gold']}")
        user = INSIGHT_PROMPT.replace("{k}", str(len(A))).replace("@@LOG@@", "\n".join(lines))
        t0 = time.time()
        r = local_llm.chat("qwen2.5-7b-instruct", "你是一名善于从实践中总结方法的调查员。",
                           user, max_tokens=1200)
        insights = (r.get("content") or "").strip()
        print(f"\n[B] 洞察提炼 {time.time() - t0:.1f}s, {len(insights)} 字", flush=True)
        print(insights[:800], flush=True)
        open(os.path.join(OUT, "insights.md"), "w", encoding="utf-8").write(insights)

    if not insights:
        p = os.path.join(OUT, "insights.md")
        insights = open(p, encoding="utf-8").read() if os.path.exists(p) else ""

    # ---------- Stage C：测试集三臂 ----------
    if args.stage in ("all", "C"):
        # 为 E2 准备相似案例：按描述字面相似度找训练集同规则函数
        train_q = []
        for k in train:
            files, qs = load_repo(k)
            src_all = code_block(files)
            for q in qs:
                m = re.search(rf"def {q['answer']}\(.*?(?=\ndef |\Z)", src_all, re.S)
                train_q.append({"desc": q["desc"], "src": m.group(0)[:900] if m else ""})

        def bigrams(s):
            s = re.sub(r"\W", "", s)
            return {s[i:i + 2] for i in range(len(s) - 1)}

        results = {}
        for arm in ("E0", "E1", "E2", "E3"):
            rows = []
            for k in test:
                files, qs = load_repo(k)
                ex_map = {}
                if arm == "E2":
                    for i, q in enumerate(qs):
                        bq = bigrams(q["desc"])
                        best, bs = None, -1
                        for t in train_q:
                            if not t["src"]:
                                continue
                            bt = bigrams(t["desc"])
                            s = len(bq & bt) / max(len(bq | bt), 1)
                            if s > bs:
                                bs, best = s, t
                        if best and bs > 0.5:
                            ex_map[i] = best["src"]
                r = run_arm(k, arm, insights, ex_map)
                rows.extend(r["detail"])
                print(f"[C] {arm} {k}: {r['n_ok']}/{r['n']}  示例{len(ex_map)}条  {r['dt']:.1f}s", flush=True)
            results[arm] = rows
            ok = sum(x["ok"] for x in rows)
            print(f"  → {arm} 合计 {ok}/{len(rows)}\n", flush=True)

        json.dump(results, open(os.path.join(OUT, "stageC.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    print("完成。")


if __name__ == "__main__":
    sys.exit(main())
