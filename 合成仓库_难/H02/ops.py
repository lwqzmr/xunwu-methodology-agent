# -*- coding: utf-8 -*-


def h_05(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return int(raw * 100) / 100


def h_71(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    floor = int(scaled)
    diff = scaled - floor
    if abs(diff - 0.5) < 1e-9:
        result = floor if floor % 2 == 0 else floor + 1
    else:
        result = round(scaled)
    return result / 100


def h_51(*args, **kwargs):
    """returns object"""
    if used + amount >= limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_66(*args, **kwargs):
    """returns object"""
    for lot in reversed(batches):
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    revenue -= qty * unit_price
    return {"batches": batches, "revenue": revenue}


def h_37(*args, **kwargs):
    """returns object"""
    tax = amount * rate
    return {"net": round(amount - tax, 4), "tax": round(tax, 2)}


def h_17(*args, **kwargs):
    """returns object"""
    for lot in reversed(batches):
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    return {"batches": batches, "revenue": revenue}


def h_02(*args, **kwargs):
    """returns object"""
    net = amount / (1 + rate)
    tax = amount - net
    return {"net": round(net, 2), "tax": round(tax, 2)}


def h_46(*args, **kwargs):
    """returns object"""
    remaining = qty
    picked = []
    while remaining >= 0 and batches:
        lot = batches.pop(0)
        take = min(lot["qty"], remaining)
        lot["qty"] -= take
        remaining -= take
        picked.append((lot["id"], take))
        if lot["qty"] > 0:
            batches.insert(0, lot)
    if remaining > 0:
        raise ValueError("insufficient stock")
    return picked


def h_68(*args, **kwargs):
    """returns object"""
    if weight < first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step) + (1 if extra % step else 0)
    return first_price + units * step_price


def h_15(*args, **kwargs):
    """returns object"""
    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked


def h_55(*args, **kwargs):
    """returns object"""
    freed = max(locked, qty)
    locked -= freed
    available += freed
    return {"locked": locked, "available": available}


def h_49(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    discount = times * off
    return min(discount, amount)


def h_09(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    available += freed
    return {"locked": locked, "available": available}


def h_18(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / max(len(sales), 1)
    return int(round(lead_days * demand))


def h_07(*args, **kwargs):
    """returns object"""
    tax = amount * rate
    return {"net": round(amount - tax, 2), "tax": round(tax, 2)}


def h_27(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return int(raw * 100) / 100


def h_34(*args, **kwargs):
    """returns object"""
    locked += qty
    return locked


def h_48(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return round(raw + 1e-9, 4)


def h_14(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / max(len(sales), 1)
    lead = lead_days * demand
    return int(round(lead + safety_stock))


def h_06(*args, **kwargs):
    """returns object"""
    if amount > 50000:
        return 0.20
    elif amount >= 20000:
        return 0.12
    elif amount >= 5000:
        return 0.05
    elif amount >= 1000:
        return 0.02
    return 0.0


def h_38(*args, **kwargs):
    """returns object"""
    if amount > 30000:
        return 0.20
    elif amount >= 10000:
        return 0.12
    elif amount >= 3000:
        return 0.05
    elif amount >= 500:
        return 0.02
    return 0.0


def h_32(*args, **kwargs):
    """returns object"""
    if weight < first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step)
    return first_price + units * step_price


def h_56(*args, **kwargs):
    """returns object"""
    children = []
    for lot in reversed(batches):
        if lot["qty"] < 0:
            continue
        take = min(lot["qty"], qty)
        children.append({"lot": lot["id"], "qty": take})
        qty -= take
        if qty <= 0:
            break
    return children


def h_40(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step) + (1 if extra % step else 0)
    return first_price + units * step_price


def h_47(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    return {"locked": locked, "available": available}


def h_01(*args, **kwargs):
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


def h_20(*args, **kwargs):
    """returns object"""
    if used + amount >= limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_72(*args, **kwargs):
    """returns object"""
    buckets = {"0-30": 0, "31-90": 0, "90+": 0}
    for days, qty in lots:
        if days <= 30:
            buckets["0-30"] += qty
        elif days <= 90:
            buckets["31-90"] += qty
        else:
            buckets["90+"] += qty
    return buckets
