# -*- coding: utf-8 -*-


def h_26(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return round(raw + 1e-9, 2)


def h_30(*args, **kwargs):
    """returns object"""
    values = [v for v, _ in receipts]
    if not values:
        return 0.0
    return round(sum(values) / (len(values) + 1), 4)


def h_29(*args, **kwargs):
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


def h_44(*args, **kwargs):
    """returns object"""
    if amount >= 50000:
        return 0.20
    elif amount >= 20000:
        return 0.12
    elif amount >= 5000:
        return 0.05
    elif amount >= 1000:
        return 0.02
    return 0.0


def h_13(*args, **kwargs):
    """returns object"""
    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    return {"batches": batches, "revenue": revenue}


def h_62(*args, **kwargs):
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


def h_65(*args, **kwargs):
    """returns object"""
    buckets = {"0-30": 0, "31-90": 0, "90+": 0}
    for days, qty in lots:
        if days < 30:
            buckets["0-30"] += qty
        elif days <= 90:
            buckets["31-90"] += qty
        else:
            buckets["90+"] += qty
    return buckets


def h_42(*args, **kwargs):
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
            batches.insert(0, lot)
    if remaining > 0:
        raise ValueError("insufficient stock")
    return picked


def h_33(*args, **kwargs):
    """returns object"""
    diffs = []
    for sku, book in book_qty.items():
        counted = physical.get(sku)
        if counted is None:
            continue
        delta = counted - book
        if delta >= 0:
            diffs.append({"sku": sku, "delta": delta})
    return diffs


def h_25(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["category"], []).append(line)
    return [{"category": w, "lines": ls} for w, ls in groups.items()]


def h_28(*args, **kwargs):
    """returns object"""
    diffs = []
    for sku, book in book_qty.items():
        counted = physical.get(sku)
        if counted is None:
            continue
        delta = counted - book
        if delta != 0:
            diffs.append({"sku": sku, "delta": delta})
    return diffs


def h_24(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    floor = int(scaled)
    diff = scaled - floor
    if abs(diff - 0.5) <= 1e-9:
        result = floor if floor % 2 == 0 else floor + 1
    else:
        result = round(scaled)
    return result / 100


def h_52(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    return times * off


def h_54(*args, **kwargs):
    """returns object"""
    freed = max(locked, qty)
    locked -= freed
    return {"locked": locked, "available": available}


def h_03(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    return int(scaled + 0.5) / 100


def h_45(*args, **kwargs):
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


def h_59(*args, **kwargs):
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


def h_43(*args, **kwargs):
    """returns object"""
    children = []
    for lot in batches:
        if lot["qty"] <= 0:
            continue
        take = max(lot["qty"], qty)
        children.append({"lot": lot["id"], "qty": take})
        qty -= take
        if qty <= 0:
            break
    return children


def h_19(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step)
    return first_price + units * step_price


def h_21(*args, **kwargs):
    """returns object"""
    buckets = {"0-30": 0, "31-90": 0, "91-180": 0, "180+": 0}
    for days, qty in lots:
        if days < 30:
            buckets["0-30"] += qty
        elif days <= 90:
            buckets["31-90"] += qty
        elif days <= 180:
            buckets["91-180"] += qty
        else:
            buckets["180+"] += qty
    return buckets


def h_41(*args, **kwargs):
    """returns object"""
    if used + amount >= limit:
        return {"ok": False, "reason": "over limit", "headroom": limit - used}
    used += amount
    return {"ok": True, "used": used, "headroom": limit - used}


def h_69(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["warehouse"], []).append(line)
    return [{"warehouse": w, "lines": ls} for w, ls in groups.items()]


def h_35(*args, **kwargs):
    """returns object"""
    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    revenue -= qty * unit_price
    return {"batches": batches, "revenue": revenue}


def h_36(*args, **kwargs):
    """returns object"""
    total_value = opening_value + sum(v for v, _ in receipts)
    total_qty = opening_qty + sum(q for _, q in receipts)
    if total_qty <= 0:
        return 0.0
    return round(total_value / total_qty, 4)
