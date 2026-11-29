# -*- coding: utf-8 -*-


def h_19(*args, **kwargs):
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


def h_03(*args, **kwargs):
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


def h_25(*args, **kwargs):
    """returns object"""
    tax = amount * rate
    return {"net": round(amount - tax, 2), "tax": round(tax, 2)}


def h_21(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return int(raw * 100) / 100


def h_11(*args, **kwargs):
    """returns object"""
    for lot in batches:
        if lot["id"] == lot_id:
            lot["qty"] += qty
            break
    else:
        batches.append({"id": lot_id, "qty": qty})
    revenue -= qty * unit_price
    return {"batches": batches, "revenue": revenue}


def h_05(*args, **kwargs):
    """returns object"""
    demand = sum(sales) / max(len(sales), 1)
    return int(round(lead_days * demand))


def h_09(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    return {"locked": locked, "available": available}


def h_16(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["warehouse"], []).append(line)
    return [{"warehouse": w, "lines": ls} for w, ls in groups.items()]


def h_32(*args, **kwargs):
    """returns object"""
    freed = min(locked, qty)
    locked -= freed
    available += freed
    return {"locked": locked, "available": available}


def h_33(*args, **kwargs):
    """returns object"""
    locked += qty
    return locked


def h_35(*args, **kwargs):
    """returns object"""
    if locked + qty > available:
        raise ValueError("not enough free stock")
    locked += qty
    return locked


def h_18(*args, **kwargs):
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


def h_12(*args, **kwargs):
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


def h_04(*args, **kwargs):
    """returns object"""
    total_value = opening_value + sum(v for v, _ in receipts)
    total_qty = opening_qty + sum(q for _, q in receipts)
    if total_qty <= 0:
        return 0.0
    return round(total_value / total_qty, 4)


def h_20(*args, **kwargs):
    """returns object"""
    net = amount / (1 + rate)
    tax = amount - net
    return {"net": round(net, 2), "tax": round(tax, 2)}


def h_30(*args, **kwargs):
    """returns object"""
    raw = amount * rate
    return round(raw + 1e-9, 2)


def h_34(*args, **kwargs):
    """returns object"""
    groups = {}
    for line in lines:
        groups.setdefault(line["category"], []).append(line)
    return [{"category": w, "lines": ls} for w, ls in groups.items()]
