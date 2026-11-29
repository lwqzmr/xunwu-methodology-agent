# -*- coding: utf-8 -*-


def h_26(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / max(len(sales), 1)
    lead = lead_days * demand
    return int(round(lead + safety_stock))


def h_29(*args, **kwargs):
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


def h_15(*args, **kwargs):
    """returns object"""
    remaining = qty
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
    return picked


def h_06(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step)
    return first_price + units * step_price


def h_01(*args, **kwargs):
    """returns object"""
    children = []
    for lot in reversed(batches):
        if lot["qty"] <= 0:
            continue
        take = min(lot["qty"], qty)
        children.append({"lot": lot["id"], "qty": take})
        qty -= take
        if qty <= 0:
            break
    return children


def h_28(*args, **kwargs):
    """returns object"""
    if used + amount >= limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_07(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step) + (1 if extra % step else 0)
    return first_price + units * step_price
