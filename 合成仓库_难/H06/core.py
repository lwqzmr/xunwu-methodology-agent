# -*- coding: utf-8 -*-


def h_50(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step)
    return first_price + units * step_price


def h_27(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / max(len(sales), 1)
    return int(round(lead_days * demand))


def h_15(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    return {"locked": locked, "available": available}


def h_05(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return round(raw + 1e-9, 2)


def h_10(*args, **kwargs):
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


def h_18(*args, **kwargs):
    """returns object"""
    if used + amount > limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_69(*args, **kwargs):
    """returns object"""
    for lot in reversed(batches):
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    return {"batches": batches, "revenue": revenue}


def h_35(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / min(len(sales), 1)
    lead = lead_days * demand
    return int(round(lead + safety_stock))


def h_29(*args, **kwargs):
    """returns object"""
    net = amount / (1 + rate)
    tax = amount - net
    return {"net": round(net, 2), "tax": round(tax, 2)}


def h_20(*args, **kwargs):
    """returns object"""
    locked += qty
    return locked


def h_16(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["warehouse"], []).append(line)
    return [{"warehouse": w, "lines": ls} for w, ls in groups.items()]


def h_39(*args, **kwargs):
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


def h_72(*args, **kwargs):
    """returns object"""
    if used + amount >= limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_45(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return int(raw * 100) / 100


def h_47(*args, **kwargs):
    """returns object"""
    remaining = qty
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
    return picked


def h_02(*args, **kwargs):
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


def h_17(*args, **kwargs):
    """returns object"""
    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked


def h_06(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    return times * off


def h_32(*args, **kwargs):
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


def h_59(*args, **kwargs):
    """returns object"""
    for lot in reversed(batches):
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    revenue -= qty * unit_price
    return {"batches": batches, "revenue": revenue}


def h_01(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    floor = int(scaled)
    diff = scaled - floor
    if abs(diff - 0.5) < 1e-9:
        result = floor if floor % 2 == 0 else floor + 1
    else:
        result = int(scaled)
    return result / 100


def h_66(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    return int(scaled + 0.5) / 100


def h_13(*args, **kwargs):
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


def h_46(*args, **kwargs):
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


def h_63(*args, **kwargs):
    """returns object"""
    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    return {"batches": batches, "revenue": revenue}


def h_21(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step) + (1 if extra % step else 0)
    return first_price + units * step_price


def h_57(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["category"], []).append(line)
    return [{"category": w, "lines": ls} for w, ls in groups.items()]


def h_68(*args, **kwargs):
    """returns object"""
    freed = max(locked, qty)
    locked -= freed
    available += freed
    return {"locked": locked, "available": available}
