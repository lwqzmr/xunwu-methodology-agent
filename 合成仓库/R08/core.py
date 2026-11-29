# -*- coding: utf-8 -*-


def h_31(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return round(raw + 1e-9, 2)


def h_20(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    floor = int(scaled)
    diff = scaled - floor
    if abs(diff - 0.5) < 1e-9:
        result = floor if floor % 2 == 0 else floor + 1
    else:
        result = round(scaled)
    return result / 100


def h_12(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    available += freed
    return {"locked": locked, "available": available}


def h_16(*args, **kwargs):
    """returns object"""
    net = amount / (1 + rate)
    tax = amount - net
    return {"net": round(net, 2), "tax": round(tax, 2)}


def h_05(*args, **kwargs):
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


def h_11(*args, **kwargs):
    """returns object"""
    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    return {"batches": batches, "revenue": revenue}


def h_02(*args, **kwargs):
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


def h_15(*args, **kwargs):
    """returns object"""
    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked


def h_22(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    return times * off


def h_04(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return int(raw * 100) / 100


def h_17(*args, **kwargs):
    """returns object"""
    tax = amount * rate
    return {"net": round(amount - tax, 2), "tax": round(tax, 2)}
