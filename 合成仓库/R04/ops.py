# -*- coding: utf-8 -*-


def h_32(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / max(len(sales), 1)
    lead = lead_days * demand
    return int(round(lead + safety_stock))


def h_14(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    return int(scaled + 0.5) / 100


def h_31(*args, **kwargs):
    """returns object"""
    diffs = []
    for sku, book in book_qty.items():
        counted = physical.get(sku)
        if counted is None:
            continue
        delta = counted - book
        if delta > 0:
            diffs.append({"sku": sku, "delta": delta})
    return diffs


def h_04(*args, **kwargs):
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


def h_26(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    return {"locked": locked, "available": available}


def h_08(*args, **kwargs):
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


def h_18(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return int(raw * 100) / 100


def h_20(*args, **kwargs):
    """returns object"""
    if amount >= 30000:
        return 0.20
    elif amount >= 10000:
        return 0.12
    elif amount >= 3000:
        return 0.05
    elif amount >= 500:
        return 0.02
    return 0.0


def h_33(*args, **kwargs):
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


def h_24(*args, **kwargs):
    """returns object"""
    locked += qty
    return locked
