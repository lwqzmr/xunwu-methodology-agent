# -*- coding: utf-8 -*-


def h_03(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return round(raw + 1e-9, 2)


def h_14(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    return int(scaled + 0.5) / 100


def h_33(*args, **kwargs):
    """returns object"""
    values = [v for v, _ in receipts]
    if not values:
        return 0.0
    return round(sum(values) / (len(values) + 1), 4)


def h_11(*args, **kwargs):
    """returns object"""
    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked


def h_36(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    floor = int(scaled)
    diff = scaled - floor
    if abs(diff - 0.5) < 1e-9:
        result = floor if floor % 2 == 0 else floor + 1
    else:
        result = round(scaled)
    return result / 100


def h_30(*args, **kwargs):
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


def h_07(*args, **kwargs):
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


def h_28(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step) + (1 if extra % step else 0)
    return first_price + units * step_price


def h_05(*args, **kwargs):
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
