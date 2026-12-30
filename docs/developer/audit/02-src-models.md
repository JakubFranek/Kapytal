# Audit 2: src/models

2026-12-19, branch `develop` at `05ec482`. Updated 2026-12-30 after steps 2.1 to 2.11 and phase 3 of the [plan](07-plan.md), `develop` at `45a223f`; line numbers refer to that commit.

Fixed and obsolete findings and finished steps have been removed, so some IDs and step numbers are missing.

**Scope:** all of [src/models/](../../../src/models/): bugs, performance, code smells and elegance. This covers most of backlog items 3, 4 and 5 of the [architecture map](00-architecture-map.md), plus the filter logic from item 8.

**Method:** static reading only. No code or tests were run and nothing was profiled. Callers in `src/presenters` were read where needed, to check whether a bug can be reached from the UI. "Confirmed" means the faulty path follows directly from the code. Performance notes are based on how the work grows with data, not on measurements.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. Summary

The domain model is well structured and well validated. The problems that could make a file unloadable were fixed in phase 1, and most crashes, wrong statistics and half-finished edits in phase 2. Two findings of phase 2 are still open: **B19**, which can quit the app, and **B21**, which needs decisions first.

| ID | Finding | Risk | Effort |
|---|---|---|---|
| B16 | Indirect currency conversion can change between app starts | Medium | S |
| B17 | An account without transactions has no start date | Medium | M |
| B19 | An exchange rate such as 20 or 100 quits the app when the Currencies form is shown | High | S |
| B20 | The realized return of a security type and of the total is wrong if there are dividends | Medium | S |
| B21 | The average buy price never resets, so realized and unrealized gains are split wrongly | Medium | M |

Section 3 lists smaller bugs, section 4 performance and section 5 elegance.

**On splitting `RecordKeeper`:** Do not split it into managers. Extract serialization (about 415 lines) and remove repetition in place. See 5.2.

## 2. Bugs

### B16. Indirect conversion can change between app starts

**Confirmed. Risk:** Medium. **Effort:** S.

When there is no direct rate, the search takes the first route it finds ([currency_objects.py:158-189](../../../src/models/model_objects/currency_objects.py#L158-L189)). It loops over a `set` of currencies ([L70-L71](../../../src/models/model_objects/currency_objects.py#L70-L71)) whose order depends on string hashes, which Python randomizes at each start. With several routes, the same file can show different balances from one start to the next. The route may also be needlessly long, or go through a rate without data.

**Fix:** loop over the `_exchange_rates` dictionary, which has a stable order, and use a breadth-first search for the shortest route. Skip rates without data.

### B17. An account without transactions has no start date

**Confirmed. Risk:** Medium. **Effort:** M (file format).

The history of an empty account starts at the current time ([cash_objects.py:117-120](../../../src/models/model_objects/cash_objects.py#L117-L120)), and this date is not saved. After each load, a savings account with only an initial balance seems to have been opened today. The net worth chart shows zero before today, and the cash flow report counts the balance as an inflow in the current month, every month.

**Fix:** save an opening date as an optional field. If it is missing, use the date of the oldest transaction in the file.

### B19. An exchange rate of 20 or 100 quits the app

**Confirmed. Risk:** High. **Effort:** S. Found during step 2.11.

`ExchangeRate` counts the decimals of all its rates ([currency_objects.py:421-427](../../../src/models/model_objects/currency_objects.py#L421-L427)). A multiple of ten has a negative number of decimals: -1 for 20, -2 for 100. If every rate of a currency pair is a multiple of ten, `rate_decimals` is negative, and `format_real` raises a `ValueError` when the table shows the rate ([exchange_rate_table_model.py:124](../../../src/view_models/exchange_rate_table_model.py#L124)). The form also passes this number to the rate history table and the chart ([currency_form_presenter.py:505](../../../src/presenters/form/currency_form_presenter.py#L505), [L519](../../../src/presenters/form/currency_form_presenter.py#L519)).

**To reach it:** add a second currency and set its only exchange rate to 20 in the Currencies form. One rate with other digits, such as 25, hides the problem.

**Fix:** never go below zero: `max(0, ...)` around the calculated value. Security prices are not affected, because they keep the decimals of their currency.

### B20. The realized return of totals is wrong if there are dividends

**Confirmed. Risk:** Medium (wrong number shown). **Effort:** S. Found during step 3.2.

The realized return is the gain of sold shares divided by *their* cost, plus dividends divided by the cost of *all bought* shares. The glossary, the tooltips and the rows of securities and accounts use this formula ([security_stats.py:379-393](../../../src/models/statistics/security_stats.py#L379-L393)). `TotalSecurityStats` divides both parts by the cost of sold shares ([L520-L527](../../../src/models/statistics/security_stats.py#L520-L527)).

**Example:** buy 10 shares for 10 EUR, sell 2 for 11 EUR, receive 4 EUR of dividends. The security shows 2/20 + 4/100 = 14 %. Its type and the total show 6/20 = 30 %, although they contain only this security. If nothing was sold, they show 0 %, whatever the dividends are.

[test_realized_return_of_total](../../../tests/view_models/test_owned_securities_tree_model.py) is marked as an expected failure because of this finding.

**Fix:** also sum `cost_basis_dividend_*` in the totals and calculate the two parts separately, as `SecurityStats` does.

### B21. The average buy price never resets (proposal)

**Confirmed. Risk:** Medium. **Effort:** M.

The average buy price is the average of *all* purchases ever made, including shares that were sold long ago ([security_objects.py:517-610](../../../src/models/model_objects/security_objects.py#L517-L610), [security_stats.py:780-794](../../../src/models/statistics/security_stats.py#L780-L794)). It is used as the cost basis of both the shares still held and the shares sold.

Example: buy 1 at 100, sell it at 150, buy 1 at 200. The market price is 200.

| | Now | Expected |
|---|---|---|
| Average buy price | 150 | 200 |
| Realized gain | 0 | 50 |
| Unrealized gain | +50 (+33 %) | 0 (0 %) |
| Total gain | 50 | 50 |

Total gain is right, but its split into realized and unrealized is not, and neither are their returns. A later purchase changes the realized gain of an earlier sale.

**Fix: moving average cost.** For each security and account, keep the number of shares held and their total cost:

| Transaction | Shares | Cost |
|---|---|---|
| Buy | added | price × shares added, converted at the trade date |
| Sell | removed | shares × current average removed; this is the realized cost |
| Transfer | moved | shares × sender's average moved to the recipient; nothing is realized |
| Dividend | unchanged | unchanged |

- The average buy price is cost / shares held. It starts again from the next buy after the holding reaches zero.
- Selling 5 of 10 shares bought at 100 and then buying 10 at 200 gives 166.67 (now 150).
- With several accounts, add up shares and costs. `_calculate_average_buy_price` is then not needed.
- Across all accounts, total bought = realized cost + remaining cost, so total gain does not change.

**What else has to change in [security_stats.py](../../../src/models/statistics/security_stats.py):**

- Cost basis: unrealized is the remaining cost, realized is the sum of removed costs. Neither is shares × average any more ([L176](../../../src/models/statistics/security_stats.py#L176), [L345](../../../src/models/statistics/security_stats.py#L345)).
- Realized gain is sale proceeds − realized cost + dividends ([L204](../../../src/models/statistics/security_stats.py#L204), [L371](../../../src/models/statistics/security_stats.py#L371)).
- Total bought must be the sum of all purchases, not shares bought × average. Total return and dividend return keep using it, so their values stay. This includes `cost_basis_dividend_*`, which the fix of B20 sums in the totals.
- IRR values a transfer at the sender's average ([L609](../../../src/models/statistics/security_stats.py#L609)). It must use the cost moved by that transfer: after moving everything, the sender has no average left.

The average sell price and the average dividend per share describe past events and stay as they are.

**Decisions to make before coding** (with a recommendation):

1. **Same time.** The order now changes the result, and dialogs default to midnight. Recommended: buys, then transfers, then sells. The catch: selling everything and buying again at the same time does not reset the average, unless the times are edited. (Agree with recommended; buy/sell at the same time is very unrealistic anyway)
2. **Nothing held.** Recommended: show no average buy price, as there is nothing it would describe. The alternative is to show the last one. (Jakub: agree with recommended)
3. **Selling or transferring more than is held.** This is possible today. Recommended: the cost never goes below zero, and the part of a later buy which covers the shortfall counts as realized cost. Total gain then stays correct. (Jakub: I don't know, really, but lets go with your recommendation)
4. **FIFO instead.** Only needed if the figures are used for taxes. It has to track each purchase separately and is more work. (Jakub: not used for taxes, we don't need to do this. Keep it simple).

A missing exchange rate keeps the base currency figures NaN only until the holding reaches zero, but the realized cost stays NaN.

**Also update:** the Securities Form formulas in [glossary.md:405-445](../../user/glossary.md) and the expected values in [test_security_stats.py](../../../tests/models/statistics/test_security_stats.py) and [test_security_account.py](../../../tests/models/model_objects/test_security_account.py).

## 3. Smaller issues

All are Low risk and S effort unless noted.

| # | Where | Issue |
|---|---|---|
| L4 | [cash_objects.py:993-1001](../../../src/models/model_objects/cash_objects.py#L993-L1001) | If a tag amount is `None`, the *old* total is used and not checked against the new one. Raising the amount in a bulk edit while leaving tags blank also turns full tags into split tags. |
| L5 | [type_filter.py:102-103](../../../src/models/transaction_filters/type_filter.py#L102-L103) | `DISCARD` with all types counts as "let everything through". The UI uses only `KEEP`. |
| L6 | [currency_objects.py:512-521](../../../src/models/model_objects/currency_objects.py#L512-L521) | Zero amounts in different currencies are equal but have different hashes. Filters that are `OFF` have the same flaw ([base_transaction_filter.py:45-56](../../../src/models/transaction_filters/base_transaction_filter.py#L45-L56)). |
| L8 | [security_objects.py:313-324](../../../src/models/model_objects/security_objects.py#L313-L324), [currency_objects.py:429-430](../../../src/models/model_objects/currency_objects.py#L429-L430) | The event fires before the history is marked as outdated. Harmless with the current listeners; swap the order. |
| L9 | [security_objects.py:208-213](../../../src/models/model_objects/security_objects.py#L208-L213) | Before the first price, a security returns NaN, while an exchange rate returns its earliest value. NaN then makes the whole net worth NaN for those days. |
| L10 | [security_objects.py:330-334](../../../src/models/model_objects/security_objects.py#L330-L334), [L1062](../../../src/models/model_objects/security_objects.py#L1062) | NaN and infinite prices and amounts are accepted. A zero start price makes `calculate_return` fail ([L254](../../../src/models/model_objects/security_objects.py#L254)). |
| L11 | [record_keeper.py:1103-1127](../../../src/models/record_keeper.py#L1103-L1127), [L1650](../../../src/models/record_keeper.py#L1650) | `_cash_accounts` and `_security_accounts` are not re-sorted after a group rename. After loading, the order is case-sensitive. |
| L12 | [cash_objects.py:228](../../../src/models/model_objects/cash_objects.py#L228) | The initial balance is saved rounded; every other amount is saved exactly. |
| L13 | [cash_objects.py:594-595](../../../src/models/model_objects/cash_objects.py#L594-L595) and 4 copies | Old times without a zone are read in the *system* zone, not the zone in Settings. Use `.replace(tzinfo=...)` if the latter was intended. |
| L14 | [user_settings_class.py:188-191](../../../src/models/user_settings/user_settings_class.py#L188-L191) | The log message names the wrong setting. |
| L15 | [user_settings_class.py:351-361](../../../src/models/user_settings/user_settings_class.py#L351-L361) | Fallback decimals are 9, the defaults are 4. A removed or renamed table column makes the settings fail to load. |
| L16 | [user_settings.py:17](../../../src/models/user_settings/user_settings.py#L17), [L26](../../../src/models/user_settings/user_settings.py#L26) | The encoder and decoder checks accept any class. Use `issubclass`. |
| L18 | [name_mixin.py:63](../../../src/models/mixins/name_mixin.py#L63) | Renaming to "Total" is refused since phase 1, but a file that was saved with such a name earlier still cannot be opened. Let the loader accept or rename it, or show which name to correct in the file. |

## 4. Performance

Measure both with a large file before and after. [generate.py](../../../tests/stress_data/generate.py) creates realistic files with up to a million transactions (read the warning about backups at its top), and `snakeviz` is a development dependency.

| ID | Finding | Gain | Effort |
|---|---|---|---|
| P2 | **Net worth over time recalculates everything for each day** ([net_worth_stats.py:186-193](../../../src/models/statistics/net_worth_stats.py#L186-L193)), and each dated conversion repeats the route search (P5 in the map). Cache the *route* per currency pair, and the factor per `(currency, date)`. Clear both in `reset_cache`. | High | S-M |
| P3 | **Bulk changes rebuild the account history once per transaction** (P1 in the map). CSV import and multi-edit are affected: 1,000 rows into an account with 10,000 transactions means about 10 million steps. Add a `with record_keeper.batch_update():` context manager that uses the existing `allow_update_balance` flag, then updates each affected account once. | High for import | M |

**Not worth changing:** linear searches for currencies, accounts and categories. The lists are short, and dictionaries keyed by path would have to be kept in step with every rename.

## 5. Elegance and code smells

### 5.2 `RecordKeeper`: should it be split?

**No, not into several managers.** The class is long but not tangled. It is the single entry point for changes, and most methods need several collections at once: deleting a currency checks rates, accounts and securities. Splitting it would mean passing managers to each other and changing many presenter calls, with little benefit.

Worth doing:

| Change | Effort | Effect |
|---|---|---|
| Move `serialize`, `deserialize` and their helpers ([L1515-L1934](../../../src/models/record_keeper.py#L1515-L1934)) to a separate module. This is also the natural home for a schema version and migrations (A4 in the map). | M | -415 lines |
| Add one progress helper. The same counting code appears six times. For example: `for x in _with_progress(items, start=0, span=33, report=progress_callable)`. | S | -50 lines |
| Add `_register(transaction, type_list)` for the four lines repeated in five `add_*` methods. | S | -15 lines |
| Add `_get_tags(names)` for the lookup repeated seven times, and a method to replace a transaction's tags, for the block repeated three times. | S | -25 lines |
| Use `x = self.get_...(name) if name is not None else None` in the `edit_*` methods. | S | -40 lines |
| Build the five type-specific lists in `remove_transactions` with a loop over `(type, list)` ([L1234-L1263](../../../src/models/record_keeper.py#L1234-L1263)). | S | -20 lines |
| Simplify `_make_category_leaf` ([L1455-L1491](../../../src/models/record_keeper.py#L1455-L1491)): walk the path from the root and create what is missing. The current `while ... else` is hard to follow. | S | -20 lines |

This would leave about 1,550 lines of simple code, which is fine for a facade.

A smaller smell:

- `_perform_tag_operation` takes a method *name* and uses `getattr` ([L1147-L1170](../../../src/models/record_keeper.py#L1147-L1170)). Two short loops are clearer and can be type-checked.

### 5.3 Statistics

- **`SecurityStats` and `SecurityAccountStats`** repeat about 100 lines of the same formulas, each written twice for native and base currency ([security_stats.py:153-246](../../../src/models/statistics/security_stats.py#L153-L246), [L322-L413](../../../src/models/statistics/security_stats.py#L322-L413)). A small frozen `PerformanceFigures` dataclass, computed from shares, prices and dividends, could be created once per currency. The view model reads the flat names, so keep those as properties or update it too. Do this with B21. Effort: M.
- **Attributes addressed by string** in `_sum_attribute` and `_average_of_sum_of_attribute_products` cannot be type-checked. `PerformanceFigures` could support addition instead. Effort: S, after the above.
- **`calculate_periodic_totals_and_averages`** returns tuples of 5 and 7 similar dictionaries, which are easy to mix up. Return a `NamedTuple` or dataclass, as your TODO at [category_stats.py:43](../../../src/models/statistics/category_stats.py#L43) already suggests. Effort: S.
- **`CashFlowStats`** average and total are two hand-written lists of 13 fields ([cashflow_stats.py:265-332](../../../src/models/statistics/cashflow_stats.py#L265-L332)). Compute the total first, then divide it. Effort: S.
- **`get_periods`** builds the first period separately and repeats the code for months and years ([L335-L385](../../../src/models/statistics/cashflow_stats.py#L335-L385)). One loop with an `_end_of_period(date, type)` helper covers all four cases. Effort: S.
- **`Period`** defines `__eq__` and `__hash__` by hand. `@dataclass(frozen=True)` provides both. Effort: S.

### 5.4 Dead code and small clean-ups

All S effort and Low risk.

- Lines without effect: the bare annotations in `SecurityRelatedTransaction.__init__` ([security_objects.py:687-692](../../../src/models/model_objects/security_objects.py#L687-L692)) and `del variable` at the end of the `remove_*` methods.
- `get_amount` in the base class checks `isinstance(self, CashTransfer)` ([cash_objects.py:66](../../../src/models/model_objects/cash_objects.py#L66)). Move this check into `CashTransfer`.
- `clear_tags` on a `CashTransaction` would clear `_tags` but keep the tag amounts. It is not called that way today, but it should be overridden or raise an error.
- `CashAmount` repeats `object.__new__` with two assignments in eight places. A private `_make(value, currency)` class method is clearer. It adds one call per operation, so check the timing first.
- `Event` belongs in a neutral module, such as `src/utilities/` (A1 in the map).
- `RecordKeeper.deserialize` sorts the transactions a second time, because account updates used to change their times ([record_keeper.py:1736-1740](../../../src/models/record_keeper.py#L1736-L1740)). They no longer do, so this sort and its comment can go.

## 6. Suggested order

| Step | Change | Covers | Effort |
|---:|---|---|---|
| 1 | No negative number of decimals | B19 | S |
| 2 | Moving average cost | B21 | M |
| 3 | Realized return of totals | B20 | S |
| 5 | Small `RecordKeeper` helpers | 5.2 | S |
| 7 | Batch updates | P3 | M |
| 8 | Currency routes and caching | B16, P2 | S-M |
| 9 | Extract serialization; add a schema version and an account opening date | 5.2, B17 | M |

### Regression tests to add

1. An exchange rate of 20 and one of 100 have no negative number of decimals, and the Currencies form opens with them (B19).
2. Buy, sell all, buy again: the average and both gains match B21. Also a partial sale, a transfer of a whole holding and an oversale.

B20 and L6 already have tests, which are marked as expected failures.
