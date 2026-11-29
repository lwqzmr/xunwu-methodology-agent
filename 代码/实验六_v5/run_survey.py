# -*- coding: utf-8 -*-
"""run_survey.py —— 三臂：直答 / 外化成表后作答 / 外化成表后脚本作答

核心假设：弱模型的瓶颈是工作记忆，不是知识。
  给"结论"会有锚定效应（前几轮已证），但给"摊平的事实表"应该有效，
  因为它把 N 路同时比对降成了每次只看两行。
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
TASKS = os.path.join(BASE, "语义任务")
OUT = os.path.join(BASE, "输出", "survey")

SYS = "你是一名仓储管理调查员。只依据给定材料作答，不引入外部知识。"

DIRECT = """下面是一份材料。

@@MATERIAL@@

@@QUESTION@@

只输出 JSON，不要解释，不要 Markdown 代码块。
"""

# 外化提示：要求逐条抄录成表，禁止下结论
EXTRACT = {
    "C": """下面是一份制度条款。请把它**逐条**抄成结构化表，不要做任何判断、不要合并、不要下结论。

输出 JSON：{"rows": [{"id": 数字, "subject": "对象", "attr": "属性", "value": "规定值"}, ...]}
条款有多少条就输出多少行，一条不得遗漏。只输出 JSON。

@@MATERIAL@@
""",
    "R": """下面是一份风控材料。请把**规则**和**每个案例**拆成结构化数据，不要做判断、不要下结论。

输出 JSON：
{"rule": {"amount_ge": 数字, "pays": ["支付方式"], "addr_diff": true, "hour_ge": 数字},
 "cases": [{"id": "D01", "amount": 数字, "pay": "支付方式", "addr_diff": true或false, "hour": 数字}, ...]}
案例有多少个就输出多少条。只输出 JSON。

@@MATERIAL@@
""",
    "G": """下面是一份台账。请把每一行抄成结构化记录，并补算金额（数量 × 单价），不要做汇总、不要下结论。

输出 JSON：{"rows": [{"id": "R001", "qty": 数字, "price": 数字, "amount": 数字, "status": "状态"}, ...]}
有多少行就输出多少条。只输出 JSON。

@@MATERIAL@@
""",
}

ANSWER_FROM_TABLE = """下面是一份已经整理好的结构化记录。

@@TABLE@@

@@QUESTION@@

只依据上面的记录作答，只输出 JSON，不要解释。
"""


def load(key):
    return json.load(open(os.path.join(TASKS, f"{key}.json"), encoding="utf-8"))


def parse(txt):
    return local_llm.parse_json(txt or "")


def call(system, user, max_tokens=2500):
    t0 = time.time()
    r = local_llm.chat("qwen2.5-7b-instruct", system, user, max_tokens=max_tokens)
    return (r.get("content") or ""), time.time() - t0, r

# ---------------- 脚本侧机械操作 ----------------

def script_C(table):
    rows = (table or {}).get("rows") or []
    from collections import defaultdict
    g = defaultdict(list)
    for r in rows:
        try:
            g[(str(r.get("subject")).strip(), str(r.get("attr")).strip())].append(
                (int(r.get("id")), str(r.get("value")).strip()))
        except (TypeError, ValueError):
            continue
    out = []
    for k, v in g.items():
        if len(v) == 2 and v[0][1] != v[1][1]:
            out.append(sorted([v[0][0], v[1][0]]))
    return {"pairs": sorted(out)}


def script_R(table):
    try:
        rule = table["rule"]
        cases = table["cases"]
    except (KeyError, TypeError):
        return {"ids": []}
    pays = set(rule.get("pays") or [])
    out = []
    for c in cases:
        try:
            if (float(c["amount"]) >= float(rule["amount_ge"]) and c["pay"] in pays
                    and bool(c["addr_diff"]) and int(c["hour"]) >= int(rule["hour_ge"])):
                out.append(c["id"])
        except (KeyError, TypeError, ValueError):
            continue
    return {"ids": out}


def script_G(table):
    rows = (table or {}).get("rows") or []
    cnt, tot, mx = 0, 0.0, 0.0
    for r in rows:
        try:
            if str(r.get("status")).strip() != "已完成":
                continue
            amt = float(r.get("amount"))
            cnt += 1
            tot += amt
            mx = max(mx, amt)
        except (TypeError, ValueError):
            continue
    return {"count": cnt, "total": round(tot, 2), "max": round(mx, 2)}


SCRIPT = {"C": script_C, "R": script_R, "G": script_G}


# -------- A3：外化后由脚本"排工序"，模型只做最后一步判断 --------

A3_PROMPT = {
    "C": """下面把 40 条制度条款按「对象 + 属性」分好了组。每一组列出该组涉及的规定值。
你的任务：判断哪些组里的规定值**互不相同**（即互相矛盾）。值一模一样的不算矛盾。

@@BLOCKS@@

输出 JSON：{"conflict_groups": [组号1, 组号2, ...]}，只输出组号里真的冲突的那些。只输出 JSON。
""",
    "R": """下面把 24 个订单按风控规则的**四个条件逐项判定**好了，每项只有「是 / 否」。
你的任务：挑出**四项全部为「是」**的订单编号。

@@BLOCKS@@

输出 JSON：{"ids": ["D01", ...]}，只输出 JSON。
""",
    "G": """下面是台账中状态为「已完成」的全部记录，金额已经算好。
你的任务：（1）这些记录共几条；（2）金额合计多少；（3）单笔金额最大是多少。

@@BLOCKS@@

输出 JSON：{"count": 整数, "total": 数字, "max": 数字}。只输出 JSON。
""",
}


def extract_chunked(fam, material, chunk_lines=10):
    """分批登记：材料切成若干块，每块单独摘录，再合并去重"""
    lines = [l for l in material.splitlines() if l.strip()]
    header, body = [], lines
    if fam == "R":
        cut = next((i for i, l in enumerate(lines) if "待判定订单" in l), 6)
        header, body = lines[:cut], lines[cut:]

    rows, seen, uniq = [], set(), []
    for i in range(0, len(body), chunk_lines):
        part_lines = body[i:i + chunk_lines]
        hint = ""
        if fam == "C":
            try:
                a = int(part_lines[0].split("第")[1].split("条")[0])
                b = int(part_lines[-1].split("第")[1].split("条")[0])
                hint = f"（本片段为第{a}条至第{b}条。输出的 id 必须沿用原文条款号，绝对不要从 1 重新编号。）\n"
            except IndexError:
                hint = ""
        part = hint + "\n".join(header + part_lines)
        xt, _, _ = call(SYS, EXTRACT[fam].replace("@@MATERIAL@@", part), max_tokens=3000)
        tb = parse(xt)
        if not tb:
            continue
        if fam == "R":
            for c in (tb.get("cases") or []):
                if c.get("id") not in seen:
                    seen.add(c.get("id"))
                    uniq.append(c)
            rule = tb.get("rule") if not rows else rows
            if not rows:
                rows = rule
        else:
            for r in (tb.get("rows") or []):
                if r.get("id") not in seen:
                    seen.add(r.get("id"))
                    uniq.append(r)
    if fam == "R":
        return {"rule": rows if isinstance(rows, dict) else {}, "cases": uniq}
    return {"rows": uniq}


EXTRACT["Q"] = EXTRACT["C"]
EXTRACT["H"] = EXTRACT["C"]

NOMENTION = ("未提及", "未提到", "没有提到", "材料未", "不详", "无记载", "未说明", "")


def script_H(table, task):
    import re
    qs = re.findall(r"（\d+）([^\n？]+?)的([^\n？]+?)是多少", task["question"])
    m = {}
    for r in ((table or {}).get("rows") or []):
        m[(str(r.get("subject", "")).strip(), str(r.get("attr", "")).strip())] = \
            str(r.get("value", "")).strip()
    out = []
    for s, a in qs:
        out.append(m.get((s.strip(), a.strip()), "未提及"))
    return {"answers": out}


def script_Q(table, task):
    import re
    ns = [int(x) for x in re.findall(r"第(\d+)条规定的值", task["question"])]
    m = {}
    for r in ((table or {}).get("rows") or []):
        try:
            m[int(r.get("id"))] = str(r.get("value", "")).strip()
        except (TypeError, ValueError):
            continue
    return {"answers": [m.get(n, "") for n in ns]}


def run_script(fam, table, task):
    if fam == "Q":
        return script_Q(table, task)
    if fam == "H":
        return script_H(table, task)
    return SCRIPT[fam](table)


def make_blocks(fam, table, task):
    """返回 (给模型看的块文本, 映射表)"""
    if fam == "C":
        rows = (table or {}).get("rows") or []
        from collections import defaultdict
        g = defaultdict(list)
        for r in rows:
            try:
                g[(str(r.get("subject")).strip(), str(r.get("attr")).strip())].append(
                    (int(r.get("id")), str(r.get("value")).strip()))
            except (TypeError, ValueError):
                continue
        keys = sorted(g.keys())
        lines, idx_map = [], {}
        for i, k in enumerate(keys, 1):
            items = "、".join(f"{v}（第{n}条）" for n, v in g[k])
            lines.append(f"第{i}组　对象={k[0]}　属性={k[1]}　规定值：{items}")
            idx_map[i] = sorted(n for n, _ in g[k])
        return "\n".join(lines), idx_map

    if fam == "R":
        try:
            rule, cases = table["rule"], table["cases"]
        except (KeyError, TypeError):
            return "（整理失败）", {}
        pays = set(rule.get("pays") or [])
        lines = []
        for c in cases:
            try:
                a = "是" if float(c["amount"]) >= float(rule["amount_ge"]) else "否"
                b = "是" if c["pay"] in pays else "否"
                d = "是" if bool(c["addr_diff"]) else "否"
                e = "是" if int(c["hour"]) >= int(rule["hour_ge"]) else "否"
            except (KeyError, TypeError, ValueError):
                continue
            lines.append(f"{c['id']} ｜ 金额达标:{a} ｜ 支付方式符合:{b} ｜ 地址不一致:{d} ｜ 时间达标:{e}")
        return "\n".join(lines), {}

    rows = [r for r in ((table or {}).get("rows") or [])
            if str(r.get("status", "")).strip() == "已完成"]
    lines = []
    for r in rows:
        try:
            lines.append(f"{r['id']}  {float(r['amount']):.2f}")
        except (KeyError, TypeError, ValueError):
            continue
    return "\n".join(lines), {}




# ---------------- 评分 ----------------

def f1(pred, truth):
    ps, ts = set(map(tuple, pred or [])), set(map(tuple, truth or []))
    if not ps and not ts:
        return 1.0
    if not ps:
        return 0.0
    inter = len(ps & ts)
    p = inter / len(ps)
    r = inter / len(ts) if ts else 1.0
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def f1_ids(pred, truth):
    ps, ts = set(pred or []), set(truth or [])
    if not ps and not ts:
        return 1.0
    if not ps:
        return 0.0
    inter = len(ps & ts)
    p = inter / len(ps)
    r = inter / len(ts) if ts else 1.0
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def score(fam, ans, task):
    if ans is None:
        return 0.0, "解析失败"
    if fam == "C":
        pairs = ans.get("pairs") or []
        norm = []
        for p in pairs:
            try:
                norm.append(tuple(sorted(int(x) for x in p)))
            except (TypeError, ValueError):
                continue
        return f1(norm, [tuple(t) for t in task["truth"]]), f"pred={len(norm)} 真值={len(task['truth'])}"
    if fam == "R":
        ids = ans.get("ids") or []
        ids = [str(x).strip() for x in ids]
        return f1_ids(ids, task["truth"]), f"pred={ids} 真值={task['truth']}"
    if fam == "Q":
        def nz(s):
            return str(s).replace(" ", "").replace("　", "").strip()
        got = [nz(x) for x in (ans.get("answers") or [])]
        exp = [nz(x) for x in task["truth"]]
        okn = sum(1 for i, e in enumerate(exp) if i < len(got) and got[i] == e)
        return okn / len(exp), f"对 {okn}/{len(exp)}"
    if fam == "H":
        def nz(s):
            return str(s).replace(" ", "").replace("　", "").strip()
        got = [nz(x) for x in (ans.get("answers") or [])]
        exp = [nz(x) for x in task["truth"]]
        kind = task["kind"]
        ok_a = tot_a = ok_n = tot_n = 0
        for i, k in enumerate(kind):
            g = got[i] if i < len(got) else ""
            if k == "可答":
                tot_a += 1
                ok_a += int(g == exp[i])
            else:
                tot_n += 1
                ok_n += int(g in tuple(nz(x) for x in NOMENTION) or "未提及" in g)
        tot = tot_a + tot_n
        return (ok_a + ok_n) / tot, \
            f"可答 {ok_a}/{tot_a}  不可答-未编造 {ok_n}/{tot_n}（编造 {tot_n-ok_n}）"
    t = task["truth"]
    ok = 0
    for k in ("count", "total", "max"):
        try:
            v = float(ans.get(k))
        except (TypeError, ValueError):
            continue
        if k == "count":
            ok += int(v == t[k])
        else:
            ok += int(abs(v - t[k]) <= max(abs(t[k]) * 1e-4, 0.01))
    return ok / 3, f"pred={ {k: ans.get(k) for k in ('count','total','max')} } 真值={t}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", required=True, choices=["C", "R", "G", "Q", "H"])
    ap.add_argument("--arms", default="A0,A1,A2")
    ap.add_argument("--keys", default="")
    args = ap.parse_args()

    fam = args.family
    idx = json.load(open(os.path.join(TASKS, "_index.json"), encoding="utf-8"))
    keys = idx[fam] if not args.keys else [k.strip() for k in args.keys.split(",")]
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(os.path.join(OUT, "tables"), exist_ok=True)
    res = {}

    for arm in [a.strip() for a in args.arms.split(",")]:
        rows = []
        for key in keys:
            t = load(key)
            row = None
            if arm == "A0":
                txt, dt, r0 = call(SYS, DIRECT.replace("@@MATERIAL@@", t["material"])
                                   .replace("@@QUESTION@@", t["question"]))
                ans = parse(txt)
            else:
                if arm == "A4":
                    table = extract_chunked(fam, t["material"])
                    dt0 = 0.0
                    json.dump(table, open(os.path.join(OUT, "tables", f"{key}_chunked.json"), "w",
                                          encoding="utf-8"), ensure_ascii=False, indent=1)
                    r1 = {"finish_reason": "chunked"}
                else:
                    xt, dt0, r1 = call(SYS, EXTRACT[fam].replace("@@MATERIAL@@", t["material"]),
                                       max_tokens=6000)
                    table = parse(xt)
                    json.dump(table, open(os.path.join(OUT, "tables", f"{key}.json"), "w",
                                          encoding="utf-8"), ensure_ascii=False, indent=1)
                if arm in ("A2", "A4"):
                    ans = run_script(fam, table, t)
                    dt = dt0
                elif arm == "A1":
                    tb = json.dumps(table, ensure_ascii=False) if table else "（整理失败）"
                    txt, dt1, _ = call(SYS, ANSWER_FROM_TABLE.replace("@@TABLE@@", tb)
                                      .replace("@@QUESTION@@", t["question"]))
                    ans = parse(txt)
                    dt = dt0 + dt1
                else:  # A3
                    blocks, idx_map = make_blocks(fam, table, t)
                    txt, dt1, _ = call(SYS, A3_PROMPT[fam].replace("@@BLOCKS@@", blocks),
                                       max_tokens=2000)
                    a3 = parse(txt) or {}
                    if fam == "C":
                        pairs = []
                        for gi in (a3.get("conflict_groups") or []):
                            try:
                                ids = idx_map.get(int(gi))
                            except (TypeError, ValueError):
                                continue
                            if ids and len(ids) == 2:
                                pairs.append(ids)
                        ans = {"pairs": pairs}
                    else:
                        ans = a3
                    dt = dt0 + dt1
            s, note = score(fam, ans, t)
            exp = {"C": 40, "R": 24, "G": 50, "Q": 40, "H": 40}[fam]
            cov = None
            if arm != "A0" and table is not None:
                got = len((table.get("rows") or table.get("cases") or []))
                cov = round(got / exp, 3)
            rows.append({"key": key, "score": s, "note": note, "coverage": cov})
            fr = loc = ""
            if arm == "A0":
                fr, loc = r0.get("finish_reason"), r0.get("completion_tokens")
            else:
                fr, loc = r1.get("finish_reason"), r1.get("completion_tokens")
                if table is not None:
                    loc = f"{loc}tok/rows={len((table.get('rows') or table.get('cases') or []))}"
            print(f"[{arm}] {key}: {s:.3f}  {dt:.1f}s  {note}  覆盖={cov}  finish={fr} {loc}", flush=True)
        avg = sum(r["score"] for r in rows) / len(rows)
        covs = [r["coverage"] for r in rows if r["coverage"] is not None]
        if covs:
            avg = f"{avg:.3f}（覆盖 {sum(covs)/len(covs):.3f}）"
        res[arm] = rows
        print(f"  → {arm} 平均 {avg}\n", flush=True)

    total = {a: sum(r["score"] for r in v) / len(v) for a, v in res.items()}
    json.dump({"total": total, "detail": res},
              open(os.path.join(OUT, f"result_{fam}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("汇总：", {k: round(v, 3) for k, v in total.items()})


if __name__ == "__main__":
    sys.exit(main())
