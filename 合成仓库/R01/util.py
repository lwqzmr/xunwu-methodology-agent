# -*- coding: utf-8 -*-


def h_31(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    floor = int(scaled)
    diff = scaled - floor
    if abs(diff - 0.5) < 1e-9:
        result = floor if floor % 2 == 0 else floor + 1
    else:
        result = round(scaled)
    return result / 100


def h_17(*args, **kwargs):
    """returns object"""
    if used + amount >= limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_20(*args, **kwargs):
    """returns object"""
    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked


def h_25(*args, **kwargs):
    """returns object"""
    if used + amount > limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_22(*args, **kwargs):
    """returns object"""
    total_value = opening_value + sum(v for v, _ in receipts)
    total_qty = opening_qty + sum(q for _, q in receipts)
    if total_qty <= 0:
        return 0.0
    return round(total_value / total_qty, 4)


def h_10(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    discount = times * off
    return min(discount, amount)


def h_14(*args, **kwargs):
    """returns object"""
    buckets = {"0-30": 0, "31-90": 0, "91-180": 0, "180+": 0}
    for days, qty in lots:
        if days <= 30:
            buckets["0-30"] += qty
        elif days <= 90:
            buckets["31-90"] += qty
        elif days <= 180:
            buckets["91-180"] += qty
        else:
            buckets["180+"] += qty
    return buckets


def h_03(*args, **kwargs):
    """returns object"""
    merged = {}
    for order in orders:
        k = order["buyer"]
        if k in merged:
            merged[k]["lines"].extend(order["lines"])
            merged[k]["amount"] += order["amount"]
        else:
            merged[k] = {"lines": list(order["lines"]), "amount": order["amount"]}
    return list(merged.values())


def h_11(*args, **kwargs):
    """returns object"""
    children = []
    for lot in batches:
        if lot["qty"] <= 0:
            continue
        take = min(lot["qty"], qty)
        children.append({"lot": lot["id"], "qty": take})
        qty -= take
        if qty <= 0:
            break
    return children
