从这些对照中，可以总结出以下判别经验：

1. **折扣计算**：阶梯折扣的判断条件必须按金额递减顺序排列。例如，在计算满减优惠时，应先检查最高门槛，再依次向下检查较低门槛。
   - 选错实现：`if amount >= 50000: return 0.20; elif amount >= 10000: return 0.12; ...`
   - 正确实现：`if amount >= 50000: return 0.20; elif amount >= 20000: return 0.12; ...`

2. **先进先出原则**：在处理库存时，应从最早批次开始分配。使用 `batches.pop(0)` 而不是 `reversed(batches)`。
   - 选错实现：`for lot in reversed(batches):`
   - 正确实现：`while remaining > 0 and batches: lot = batches.pop(0)`

3. **拆单与合单**：在拆单时，应按仓库而不是类别进行拆分。而在合并订单时，需考虑买家和时间窗口。
   - 选错实现：`for line in lines: groups.setdefault(line["category"], []).append(line)`
   - 正确实现：`for line in lines: groups.setdefault(line["warehouse"], []).append(line)`

4. **币种换算**：直接计算并四舍五入保留到分，避免复杂的中间步骤。
   - 选错实现：`scaled = value * 100; floor = int(scaled); diff = scaled - floor; result = round(scaled)`
   - 正确实现：`raw = amount * rate; return round(raw + 1e-9, 2)`

5. **补货点计算**：需考虑安全库存，而不仅仅是日均销量乘以提前期。
   - 选错实现：`return int(round(lead_days * demand))`
   - 正确实现：`lead = lead_days * demand; return int(round(lead + safety_stock))`

6. **预售锁库**：在锁定库存时，需确保当前锁定量加上本次数量不超过可售量。
   - 选错实现：`freed = min(locked, qty); locked -= freed; available += freed`
   - 正确实现：`if locked + qty > available: raise ValueError("not enough free stock")`

7. **处理退货冲销**：需正确更新批次库存和收入。
   - 选错实现：`for line in lines: groups.setdefault(line["warehouse"], []).append(line)`
   - 正确实现：`for lot in batches: if lot["id"] == lot_id: lot["qty"] += qty; break else: batches.append({"id": lot_id, "qty": qty})`

通过这些经验，可以更准确地识别代码中的错误，并在新仓库中避免类似的错误。