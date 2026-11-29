# -*- coding: utf-8 -*-
"""gen_tasks.py —— 生成三类"需要跨多条信息做机械操作"的任务

族 C 矛盾检测：40 条制度条款，植入 6 对矛盾 + 4 对同值陷阱。语义理解 + 两两比对
族 R 规则判定：1 条四条件规则 + 24 个案例。规则拆解 + 逐案 96 次比对
族 G 台账聚合：80 行台账 + 3 个聚合问题。遍历 + 计数求和

共同点：最终操作是机械的（比对/计数/求和），难点全在"能不能同时盯住足够多的信息"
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
OUT = os.path.join(BASE, "语义任务")

SUBJECTS = ["入库单", "出库单", "调拨单", "盘点单", "退货单", "报损单", "预售单",
            "补货单", "移库单", "组装单", "拆解单", "质检单"]
ATTRS = {"时限": ["小时", 2, 48], "审批层级": ["级", 1, 5], "抽查比例": ["%", 5, 50],
         "保存年限": ["年", 1, 10], "预警阈值": ["件", 10, 500], "复核次数": ["次", 1, 4]}


def gen_contradiction(seed):
    rnd = random.Random(seed)
    clauses, truth = [], []
    n = 0

    def add(text):
        nonlocal n
        n += 1
        clauses.append(f"第{n}条　{text}")
        return n

    planned = []
    # 6 组矛盾
    for i in range(6):
        subj = rnd.choice(SUBJECTS)
        attr = rnd.choice(list(ATTRS))
        unit, lo, hi = ATTRS[attr]
        v1 = rnd.randint(lo, hi)
        v2 = v1
        while v2 == v1:
            v2 = rnd.randint(lo, hi)
        planned.append((subj, attr, unit, v1, v2, True))
    # 4 组同值陷阱
    for i in range(4):
        subj = rnd.choice(SUBJECTS)
        attr = rnd.choice(list(ATTRS))
        unit, lo, hi = ATTRS[attr]
        v = rnd.randint(lo, hi)
        planned.append((subj, attr, unit, v, v, False))

    entries = []
    for subj, attr, unit, v1, v2, contra in planned:
        entries.append(f"{subj}的{attr}为{v1}{unit}。")
        entries.append(f"{subj}的{attr}为{v2}{unit}。")
    # 填充无关条款
    for i in range(40 - len(entries)):
        subj = rnd.choice(SUBJECTS)
        attr = rnd.choice(list(ATTRS))
        unit, lo, hi = ATTRS[attr]
        entries.append(f"{subj}的{attr}为{rnd.randint(lo, hi)}{unit}。")
    rnd.shuffle(entries)

    pair_ids = []
    for e in entries:
        pair_ids.append(add(e))

    # 回推真值：同一 (subj, attr) 出现两次且值不同
    from collections import defaultdict
    groups = defaultdict(list)
    for (line_id, e) in zip(pair_ids, entries):
        subj = e.split("的")[0]
        attr = e.split("的")[1].split("为")[0]
        val = e.split("为")[1].rstrip("。")
        groups[(subj, attr)].append((line_id, val))

    for k, v in groups.items():
        if len(v) == 2 and v[0][1] != v[1][1]:
            truth.append(sorted([v[0][0], v[1][0]]))

    return {"family": "C", "material": "\n".join(clauses),
            "question": "上面是仓储管理制度条款。请找出所有**互相矛盾**的条款对（即同一条款涉及的对象与属性相同、但规定值不同）。"
                        '输出 JSON：{"pairs": [[条款号1, 条款号2], ...]}',
            "truth": sorted(truth), "_groups": {f"{k[0]}|{k[1]}": v for k, v in groups.items()}}


def gen_rule(seed):
    rnd = random.Random(seed)
    for _ in range(200):
        pays_n = rnd.choice([3, 3, 4])
        pays = rnd.sample(["微信", "支付宝", "货到付款", "银行转账", "余额"], pays_n)
        A = rnd.choice([2000, 3000, 4000])
        hour_min = rnd.choice([20, 21, 22])
        cases, truth = [], []
        for i in range(24):
            oid = f"D{i + 1:02d}"
            if rnd.random() < 0.5:
                amt = rnd.randint(A, A * 3)
            else:
                amt = rnd.randint(500, A - 1)
            pay = rnd.choice(["微信", "支付宝", "货到付款", "银行转账", "余额"])
            addr = rnd.choice(["一致", "不一致"])
            hour = rnd.randint(8, 23)
            cases.append(f"{oid}：金额 {amt} 元，支付方式 {pay}，收货地址与注册地{addr}，下单时间 {hour}:30")
            if amt >= A and pay in pays and addr == "不一致" and hour >= hour_min:
                truth.append(oid)
        if 3 <= len(truth) <= 6:
            break
    rule = (f"同时满足以下四项的订单判为高风险：\n"
            f"（1）订单金额 ≥ {A} 元；\n"
            f"（2）支付方式属于「{'、'.join(pays)}」；\n"
            f"（3）收货地址与注册地不一致；\n"
            f"（4）下单时间在 {hour_min}:00 之后（含 {hour_min}:00）。")
    return {"family": "R",
            "material": "【风控规则】\n" + rule + "\n\n【待判定订单】\n" + "\n".join(cases),
            "question": '按上述规则，哪些订单属于高风险？输出 JSON：{"ids": ["D01", ...]}',
            "truth": truth,
            "_rule": {"amount_ge": A, "pays": pays, "hour_ge": hour_min}}


def gen_agg(seed):
    rnd = random.Random(seed)
    cats = ["A类", "B类", "C类", "D类"]
    rows, sum_ok, cnt_ok, mx = [], 0.0, 0, 0.0
    for i in range(50):
        qty = rnd.randint(1, 50)
        price = round(rnd.uniform(12, 480), 2)
        status = rnd.choice(["已完成", "已完成", "已完成", "待发货", "已取消"])
        rows.append(f"R{i + 1:03d} | {rnd.choice(cats)} | {qty} | {price:.2f} | {status}")
        if status == "已完成":
            amt = qty * price
            cnt_ok += 1
            sum_ok += amt
            mx = max(mx, amt)
    return {"family": "G", "material": "\n".join(rows),
            "question": '上面是台账。请回答：\n'
                        '（1）状态为"已完成"的记录有几条？\n'
                        '（2）这些记录的金额合计是多少（金额 = 数量 × 单价，保留两位小数）？\n'
                        '（3）其中单笔金额最大是多少？\n'
                        '输出 JSON：{"count": 整数, "total": 数字, "max": 数字}',
            "truth": {"count": cnt_ok, "total": round(sum_ok, 2), "max": round(mx, 2)}}


def main():
    os.makedirs(OUT, exist_ok=True)
    index = {}
    for fam, fn, seeds in (("C", gen_contradiction, range(6)),
                           ("R", gen_rule, range(6)),
                           ("G", gen_agg, range(6))):
        keys = []
        for s in seeds:
            t = fn(5000 + s * 13)
            key = f"{fam}{s:02d}"
            json.dump(t, open(os.path.join(OUT, f"{key}.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            keys.append(key)
            print(f"{key}: 材料 {len(t['material'])} 字符  "
                  f"真值 {str(t['truth'])[:70]}")
        index[fam] = keys
    json.dump(index, open(os.path.join(OUT, "_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
