1. **先进先出原则**：处理库存出库时，先进先出应从最早批次取，代码里是 `batches.pop(0)`（或 `for lot in batches` 正序）；后进先出则是 `reversed(batches)` 或 `batches.pop()`。

2. **拆单与合单**：拆单是按 `line["warehouse"]`（仓库）分组；若按 `line["category"]`（品类）分组，是错的。合单的键是 `(buyer, window)` 二元组；只按 `buyer` 分组会丢掉时间窗口条件。

3. **补货点计算**：必须含 `+ safety_stock`。只有 `lead_days * demand` 而不加安全库存的实现是错的。

4. **预售锁库**：锁定前必须有 `if locked + qty > available: raise` 这样的上限校验；没有校验、直接 `locked += qty` 的实现是错的。与之相对的"释放预占"则是 `locked -= freed; available += freed` 两行都要有，只减不加回去是错的。

5. **银行家舍入**：遇到 `.5` 要向偶数取整，代码里有 `floor % 2 == 0` 判断；直接 `int(scaled + 0.5)` 是四舍五入，不是银行家舍入。

6. **币种换算**：用 `round(raw + 1e-9, 2)`；用 `int(raw * 100) / 100` 是截断，不是四舍五入。
