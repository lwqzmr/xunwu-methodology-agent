# -*- coding: utf-8 -*-
"""gen_repos.py —— 生成合成仓库与定位题（含近似干扰项）

设计：
1. 每条业务规则配一个「只差一个细节」的干扰函数（如 FIFO vs LIFO、向上取整 vs 向下取整）
2. 每个仓库 36 个函数：18 个正确实现 + 18 个近似实现，函数名全部打乱为 h_xx
3. 训练/测试用不同种子 → 检验经验能否迁移
4. 靠名字记不住，必须读函数体；近似干扰项迫使做精细判别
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
OUT = os.path.join(BASE, "合成仓库")

RULES = [
    ("fifo", "按先进先出原则出库：从最早入库的批次开始扣减，当前批次不足时跨批次继续扣减",
     '''    remaining = qty
    picked = []
    while remaining > 0 and batches:
        lot = batches.pop(0)
        take = min(lot["qty"], remaining)
        lot["qty"] -= take
        remaining -= take
        picked.append((lot["id"], take))
        if lot["qty"] > 0:
            batches.insert(0, lot)
    if remaining > 0:
        raise ValueError("insufficient stock")
    return picked''',
     '''    remaining = qty
    picked = []
    while remaining > 0 and batches:
        lot = batches.pop()
        take = min(lot["qty"], remaining)
        lot["qty"] -= take
        remaining -= take
        picked.append((lot["id"], take))
        if lot["qty"] > 0:
            batches.append(lot)
    if remaining > 0:
        raise ValueError("insufficient stock")
    return picked'''),

    ("wac", "计算加权平均成本：用期初金额加本期入库金额，除以期初数量加本期入库数量",
     '''    total_value = opening_value + sum(v for v, _ in receipts)
    total_qty = opening_qty + sum(q for _, q in receipts)
    if total_qty <= 0:
        return 0.0
    return round(total_value / total_qty, 4)''',
     '''    values = [v for v, _ in receipts]
    if not values:
        return 0.0
    return round(sum(values) / (len(values) + 1), 4)'''),

    ("rop", "计算补货点：用日均销量乘以提前期天数，再加上安全库存",
     '''    demand = sum(sales) / max(len(sales), 1)
    lead = lead_days * demand
    return int(round(lead + safety_stock))''',
     '''    demand = sum(sales) / max(len(sales), 1)
    return int(round(lead_days * demand))'''),

    ("tier", "计算阶梯折扣：按订单金额落入区间返回折扣率，最高一档从 50000 起",
     '''    if amount >= 50000:
        return 0.20
    elif amount >= 20000:
        return 0.12
    elif amount >= 5000:
        return 0.05
    elif amount >= 1000:
        return 0.02
    return 0.0''',
     '''    if amount >= 30000:
        return 0.20
    elif amount >= 10000:
        return 0.12
    elif amount >= 3000:
        return 0.05
    elif amount >= 500:
        return 0.02
    return 0.0'''),

    ("refund", "处理退货冲销：把退货数量加回对应批次，并冲减当期收入",
     '''    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    revenue -= qty * unit_price
    return {"batches": batches, "revenue": revenue}''',
     '''    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    return {"batches": batches, "revenue": revenue}'''),

    ("split", "按批次拆分出库单：从最早批次开始依次分配数量，拆成多张子单",
     '''    children = []
    for lot in batches:
        if lot["qty"] <= 0:
            continue
        take = min(lot["qty"], qty)
        children.append({"lot": lot["id"], "qty": take})
        qty -= take
        if qty <= 0:
            break
    return children''',
     '''    children = []
    for lot in reversed(batches):
        if lot["qty"] <= 0:
            continue
        take = min(lot["qty"], qty)
        children.append({"lot": lot["id"], "qty": take})
        qty -= take
        if qty <= 0:
            break
    return children'''),

    ("cycle", "计算循环盘点差异：账面与实盘相减，只要不相等就记一条差异（盘盈盘亏都记）",
     '''    diffs = []
    for sku, book in book_qty.items():
        counted = physical.get(sku)
        if counted is None:
            continue
        delta = counted - book
        if delta != 0:
            diffs.append({"sku": sku, "delta": delta})
    return diffs''',
     '''    diffs = []
    for sku, book in book_qty.items():
        counted = physical.get(sku)
        if counted is None:
            continue
        delta = counted - book
        if delta > 0:
            diffs.append({"sku": sku, "delta": delta})
    return diffs'''),

    ("aging", "库龄分档：按入库天数划分 30 天以内、31-90 天、91-180 天、180 天以上四档",
     '''    buckets = {"0-30": 0, "31-90": 0, "91-180": 0, "180+": 0}
    for days, qty in lots:
        if days <= 30:
            buckets["0-30"] += qty
        elif days <= 90:
            buckets["31-90"] += qty
        elif days <= 180:
            buckets["91-180"] += qty
        else:
            buckets["180+"] += qty
    return buckets''',
     '''    buckets = {"0-30": 0, "31-90": 0, "90+": 0}
    for days, qty in lots:
        if days <= 30:
            buckets["0-30"] += qty
        elif days <= 90:
            buckets["31-90"] += qty
        else:
            buckets["90+"] += qty
    return buckets'''),

    ("freight", "计算运费：首重固定价，超出部分按续重单价向上取整计费",
     '''    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step) + (1 if extra % step else 0)
    return first_price + units * step_price''',
     '''    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step)
    return first_price + units * step_price'''),

    ("promo", "计算满减优惠：每满一个门槛减一次，可叠加，但不超过订单金额",
     '''    times = int(amount // threshold)
    discount = times * off
    return min(discount, amount)''',
     '''    times = int(amount // threshold)
    return times * off'''),

    ("reserve", "预售锁库：锁定量加本次数量超过可售量时拒绝，否则累加锁定量",
     '''    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked''',
     '''    locked += qty
    return locked'''),

    ("release", "释放预占：把锁定数量退还到可售库存，同时减少锁定量",
     '''    freed = min(locked, qty)
    locked -= freed
    available += freed
    return {"locked": locked, "available": available}''',
     '''    freed = min(locked, qty)
    locked -= freed
    return {"locked": locked, "available": available}'''),

    ("unbundle", "拆单：订单含多个仓库的货品时，按仓库拆成若干子订单",
     '''    groups = {}
    for line in lines:
        groups.setdefault(line["warehouse"], []).append(line)
    return [{"warehouse": w, "lines": ls} for w, ls in groups.items()]''',
     '''    groups = {}
    for line in lines:
        groups.setdefault(line["category"], []).append(line)
    return [{"category": w, "lines": ls} for w, ls in groups.items()]'''),

    ("merge", "合单：同一收货人且同一时间段内的多张单合并，合并后重算金额",
     '''    merged = {}
    for order in orders:
        k = (order["buyer"], order["window"])
        if k in merged:
            merged[k]["lines"].extend(order["lines"])
            merged[k]["amount"] += order["amount"]
        else:
            merged[k] = {"lines": list(order["lines"]), "amount": order["amount"]}
    return list(merged.values())''',
     '''    merged = {}
    for order in orders:
        k = order["buyer"]
        if k in merged:
            merged[k]["lines"].extend(order["lines"])
            merged[k]["amount"] += order["amount"]
        else:
            merged[k] = {"lines": list(order["lines"]), "amount": order["amount"]}
    return list(merged.values())'''),

    ("taxsplit", "价税分离：从含税金额反算不含税金额与税额",
     '''    net = amount / (1 + rate)
    tax = amount - net
    return {"net": round(net, 2), "tax": round(tax, 2)}''',
     '''    tax = amount * rate
    return {"net": round(amount - tax, 2), "tax": round(tax, 2)}'''),

    ("round", "银行家舍入：保留两位小数时遇到 .5 向偶数方向取整",
     '''    scaled = value * 100
    floor = int(scaled)
    diff = scaled - floor
    if abs(diff - 0.5) < 1e-9:
        result = floor if floor % 2 == 0 else floor + 1
    else:
        result = round(scaled)
    return result / 100''',
     '''    scaled = value * 100
    return int(scaled + 0.5) / 100'''),

    ("fx", "币种换算：按中间价折算并用四舍五入保留到分",
     '''    raw = amount * rate
    return round(raw + 1e-9, 2)''',
     '''    raw = amount * rate
    return int(raw * 100) / 100'''),

    ("credit", "信用额度校验：已用额度加本次金额超过授信总额时拒绝，等于总额时放行",
     '''    if used + amount > limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}''',
     '''    if used + amount >= limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}'''),
]

FILES = ["core.py", "ops.py", "util.py"]


def gen_repo(seed):
    rnd = random.Random(seed)
    n_func = len(RULES) * 2
    names = [f"h_{i:02d}" for i in range(1, n_func + 1)]
    rnd.shuffle(names)

    # 正确实现与干扰实现交替分配名字
    mapping, bodies = {}, {f: [] for f in FILES}
    pool = []
    for rid, desc, body, mut in RULES:
        pool.append((rid, body, True))
        pool.append((rid, mut, False))
    rnd.shuffle(pool)

    for (rid, code, is_correct), fname in zip(pool, names):
        if is_correct:
            mapping[rid] = fname
        f = FILES[rnd.randrange(len(FILES))]
        sig = f'def {fname}(*args, **kwargs):\n    """returns object"""\n'
        bodies[f].append(sig + code + "\n")

    files = {f: "# -*- coding: utf-8 -*-\n\n\n" + "\n\n".join(bodies[f]).rstrip() + "\n"
             for f in FILES}

    start = seed % len(RULES)
    picks, used = [], set()
    for i in range(6):
        idx = (start + i) % len(RULES)
        if RULES[idx][0] not in used:
            used.add(RULES[idx][0])
            picks.append(RULES[idx])
    questions = [{"rid": rid, "desc": desc, "answer": mapping[rid]} for rid, desc, _, _ in picks]
    return files, mapping, questions


def main(n_repo=12):
    os.makedirs(OUT, exist_ok=True)
    index = {"train": [], "test": []}
    for i in range(n_repo):
        repo = gen_repo(2000 + i * 7)
        files, mapping, questions = repo
        key = f"R{i:02d}"
        d = os.path.join(OUT, key)
        os.makedirs(d, exist_ok=True)
        for fn, src in files.items():
            open(os.path.join(d, fn), "w", encoding="utf-8").write(src)
        json.dump({"questions": questions},
                  open(os.path.join(d, "questions.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        index["train" if i < n_repo // 2 else "test"].append(key)
        print(f"{key}: {sum(len(s) for s in files.values())} 字符, 36 函数, 6 题")

    json.dump(index, open(os.path.join(OUT, "_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("\n划分：", index)


if __name__ == "__main__":
    main()
