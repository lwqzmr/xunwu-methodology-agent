# -*- coding: utf-8 -*-


def h_14(*args, **kwargs):
    """returns object"""
    values = [v for v, _ in receipts]
    if not values:
        return 0.0
    return round(sum(values) / (len(values) + 1), 4)


def h_30(*args, **kwargs):
    """returns object"""
    locked += qty
    return locked


def h_21(*args, **kwargs):
    """returns object"""
    scaled = value * 100
    return int(scaled + 0.5) / 100


def h_02(*args, **kwargs):
    """returns object"""
    times = int(amount // threshold)
    discount = times * off
    return min(discount, amount)


def h_13(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / max(len(sales), 1)
    return int(round(lead_days * demand))


def h_35(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["warehouse"], []).append(line)
    return [{"warehouse": w, "lines": ls} for w, ls in groups.items()]


def h_33(*args, **kwargs):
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


def h_29(*args, **kwargs):
    """returns object"""
    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    revenue -= qty * unit_price
    return {"batches": batches, "revenue": revenue}


def h_23(*args, **kwargs):
    """returns object"""
    if weight <= first_weight:
        return first_price
    extra = weight - first_weight
    units = int(extra / step)
    return first_price + units * step_price


def h_32(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return round(raw + 1e-9, 2)


def h_03(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    return {"locked": locked, "available": available}


def h_20(*args, **kwargs):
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
