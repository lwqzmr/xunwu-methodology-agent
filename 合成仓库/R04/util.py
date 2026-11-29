# -*- coding: utf-8 -*-


def h_11(*args, **kwargs):
    """returns object"""
    net = amount / (1 + rate)
    tax = amount - net
    return {"net": round(net, 2), "tax": round(tax, 2)}


def h_30(*args, **kwargs):
    """returns object"""
    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked


def h_16(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    available += freed
    return {"locked": locked, "available": available}


def h_13(*args, **kwargs):
    """returns object"""
    values = [v for v, _ in receipts]
    if not values:
        return 0.0
    return round(sum(values) / (len(values) + 1), 4)


def h_15(*args, **kwargs):
    """returns object"""
    tax = amount * rate
    return {"net": round(amount - tax, 2), "tax": round(tax, 2)}


def h_21(*args, **kwargs):
    """returns object"""
    total_value = opening_value + sum(v for v, _ in receipts)
    total_qty = opening_qty + sum(q for _, q in receipts)
    if total_qty <= 0:
        return 0.0
    return round(total_value / total_qty, 4)


def h_27(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    return times * off


def h_34(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["category"], []).append(line)
    return [{"category": w, "lines": ls} for w, ls in groups.items()]


def h_29(*args, **kwargs):
    """returns object"""
    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    return {"batches": batches, "revenue": revenue}


def h_28(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step) + (1 if extra % step else 0)
    return first_price + units * step_price


def h_35(*args, **kwargs):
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


def h_01(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step)
    return first_price + units * step_price


def h_22(*args, **kwargs):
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


def h_06(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    discount = times * off
    return min(discount, amount)


def h_09(*args, **kwargs):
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


def h_23(*args, **kwargs):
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
