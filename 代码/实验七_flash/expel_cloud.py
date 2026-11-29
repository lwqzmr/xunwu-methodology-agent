# -*- coding: utf-8 -*-
"""expel_cloud.py —— 同一任务、同一份经验，换 deepseek-flash 跑

目的：验证「经验注入的收益随执行模型能力单调变化」这个假说。
      7B 上是 E0 55.6% → E1c 44.4%（负）；
      若 flash 上是 E0 → E1c 上升，则假说成立。

臂与 expel_run 保持一致，只是把调用层从 local_llm 换成 llm：
  E0   直答
  E1   +7B 提炼的洞察（insights.md）
  E1c  +人工复核后的洞察（insights_curated.md）
  E2   +洞察 + 相似案例源码
  E3   只给函数名（下界）
  E4   +flash 自己提炼的洞察（自采经验）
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

import llm
from expel_run import ANSWER_PROMPT, INSIGHT_PROMPT, NAMEONLY_PROMPT, SYS, code_block, q_block

# BASE 已在文件头由 _find_root() 定义
REPO = os.path.join(BASE, "合成仓库")
OUT = os.path.join(BASE, "输出", "expel_cloud")
LEDGER = os.path.join(BASE, "账本")
MODEL = "deepseek-flash"
MAXTOK = 12000

_REPO_DIR = [REPO]          # 可变：--hard 时指向 合成仓库_难


def load_repo(key):
    d = os.path.join(_REPO_DIR[0], key)
    files = {}
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".py"):
            files[fn] = open(os.path.join(d, fn), encoding="utf-8").read()
    qs = json.load(open(os.path.join(d, "questions.json"), encoding="utf-8"))["questions"]
    return files, qs


def parse_answers(txt, n):
    obj = llm.parse_json(txt or "")
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            m = re.search(r"\d+", str(k))
            if not m:
                continue
            idx = int(m.group()) - 1
            if 0 <= idx < n:
                val = str(v).strip()
                mm = re.search(r"h_\d+", val)
                out[idx] = mm.group(0) if mm else val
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
        if insights and arm in ("E1", "E1c", "E2", "E4"):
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
    r = llm.chat(MODEL, SYS, user, max_tokens=MAXTOK)
    dt = time.time() - t0
    if "error" in r:
        print(f"    !! {r['error'][:160]}", flush=True)
        return {"arm": arm, "key": key, "detail": [], "n_ok": 0, "n": n,
                "error": r["error"], "pt": 0, "ct": 0, "dt": dt}
    ans = parse_answers(r.get("content", ""), n)
    detail = []
    for i, q in enumerate(qs):
        got = ans.get(i, "")
        detail.append({"i": i, "rid": q["rid"], "desc": q["desc"],
                       "gold": q["answer"], "pred": got,
                       "ok": got.strip().lower() == q["answer"].lower()})
    return {"arm": arm, "key": key, "detail": detail,
            "n_ok": sum(d["ok"] for d in detail), "n": n,
            "pt": r.get("prompt_tokens", 0), "ct": r.get("completion_tokens", 0),
            "rt": r.get("reasoning_tokens", 0), "fr": r.get("finish_reason"), "dt": dt}


def build_exemplars(train):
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

    return train_q, bigrams


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="E0,E1,E1c,E2,E3")
    ap.add_argument("--stageA", action="store_true", help="先用 flash 在训练仓上跑一遍并自采经验")
    ap.add_argument("--probe", action="store_true", help="只跑一题测速")
    ap.add_argument("--hard", action="store_true", help="使用难度升级版仓库（72 函数/仓）")
    ap.add_argument("--maxtok", type=int, default=0, help="覆盖 max_tokens")
    ap.add_argument("--tag", default="std", help="输出文件名标记")
    args = ap.parse_args()

    global MAXTOK
    if args.maxtok:
        MAXTOK = args.maxtok

    if args.hard:
        _REPO_DIR[0] = os.path.join(BASE, "合成仓库_难")
    os.makedirs(OUT, exist_ok=True)
    idx = json.load(open(os.path.join(_REPO_DIR[0], "_index.json"), encoding="utf-8"))
    train, test = idx["train"], idx["test"]

    ins7 = open(os.path.join(BASE, "输出", "expel", "insights.md"), encoding="utf-8").read()
    insc = open(os.path.join(BASE, "输出", "expel", "insights_curated.md"), encoding="utf-8").read()

    if args.probe:
        r = run_arm(test[0], "E0")
        print(f"探针：{r['n_ok']}/{r['n']}  {r['dt']:.1f}s  "
              f"prompt={r['pt']} completion={r['ct']} reasoning={r.get('rt')} "
              f"finish={r.get('fr')}")
        json.dump(r, open(os.path.join(OUT, "probe.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        return

    # ---------- flash 自采经验 ----------
    ins4 = ""
    if args.stageA:
        A = []
        for k in train:
            r = run_arm(k, "E0")
            A.append(r)
            print(f"[A] {k}: {r['n_ok']}/{r['n']}  {r['dt']:.1f}s", flush=True)
        lines = []
        for r in A:
            lines.append(f"\n=== 仓库 {r['key']} ===")
            for d in r["detail"]:
                mark = "对" if d["ok"] else "错"
                lines.append(f"- 规则：{d['desc']}\n  我的答案：{d['pred']}（{mark}）  正确答案：{d['gold']}")
        user = INSIGHT_PROMPT.replace("{k}", str(len(A))).replace("@@LOG@@", "\n".join(lines))
        t0 = time.time()
        r = llm.chat(MODEL, "你是一名善于从实践中总结方法的调查员。", user, max_tokens=MAXTOK)
        ins4 = (r.get("content") or "").strip()
        print(f"\n[B] flash 自提炼 {time.time() - t0:.1f}s, {len(ins4)} 字", flush=True)
        print(ins4[:1200], flush=True)
        open(os.path.join(OUT, "insights_flash.md"), "w", encoding="utf-8").write(ins4)

    train_q, bigrams = build_exemplars(train)
    results, log = {}, []
    for arm in [a.strip() for a in args.arms.split(",")]:
        ins = {"E1": ins7, "E1c": insc, "E2": insc, "E4": ins4}.get(arm, "")
        rows = []
        t_arm = time.time()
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
                        s = len(bq & bigrams(t["desc"])) / max(len(bq | bigrams(t["desc"])), 1)
                        if s > bs:
                            bs, best = s, t
                    if best and bs > 0.5:
                        ex_map[i] = best["src"]
            r = run_arm(k, arm, ins, ex_map)
            rows.extend(r["detail"])
            log.append({"arm": arm, "key": k, "n_ok": r["n_ok"], "n": r["n"],
                        "pt": r["pt"], "ct": r["ct"], "rt": r.get("rt", 0), "dt": r["dt"]})
            print(f"  {arm} {k}: {r['n_ok']}/{r['n']}  示例{len(ex_map)}  {r['dt']:.1f}s  "
                  f"pt={r['pt']} ct={r['ct']} rt={r.get('rt',0)}", flush=True)
        ok = sum(x["ok"] for x in rows)
        results[arm] = rows
        print(f"→ {arm} 合计 {ok}/{len(rows)} = {ok/max(len(rows),1):.1%}  "
              f"用时 {time.time()-t_arm:.0f}s\n", flush=True)

    suffix = "" if args.tag == "std" else f"_{args.tag}"
    json.dump(results, open(os.path.join(OUT, f"stageC_cloud{suffix}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    json.dump(log, open(os.path.join(LEDGER, f"expel_cloud_ledger{suffix}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("=== 汇总 ===")
    for a, rows in results.items():
        ok = sum(x["ok"] for x in rows)
        print(f"{a}: {ok}/{len(rows)} = {ok/max(len(rows),1):.1%}")
    tp = sum(x["pt"] for x in log)
    tc = sum(x["ct"] for x in log)
    print(f"tokens: prompt {tp:,}  completion {tc:,}  合计 {tp+tc:,}")


if __name__ == "__main__":
    sys.exit(main())
