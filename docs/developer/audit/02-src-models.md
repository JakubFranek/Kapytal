# Audit 2: src/models

2026-12-19, branch `develop` at `05ec482`. Updated 2026-12-29 after phase 1 of the [plan](07-plan.md), `develop` at `235c97c`; line numbers refer to that commit.

Fixed and obsolete findings and finished steps have been removed, so some IDs and step numbers are missing.

**Scope:** all of [src/models/](../../../src/models/): bugs, performance, code smells and elegance. This covers most of backlog items 3, 4 and 5 of the [architecture map](00-architecture-map.md), plus the filter logic from item 8.

**Method:** static reading only. No code or tests were run and nothing was profiled. Callers in `src/presenters` were read where needed, to check whether a bug can be reached from the UI. "Confirmed" means the faulty path follows directly from the code. Performance notes are based on how the work grows with data, not on measurements.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. Summary

The domain model is well structured and well validated. The problems that could make a file unloadable (B2, B3, B6 and the refund part of B5) were fixed in phase 1. The serious ones left are statistics that involve security transfers, and edits that fail halfway.

| ID | Finding | Risk | Effort |
|---|---|---|---|
| B5 | Opposite security transfers with the same time recurse forever | High | S-M |
| B7 | The Securities form can crash the app | High | S |
| B8 | The cash flow report fails or misreports with transfers, partial accounts and future dates | High | S-M |
| B9 | IRR per security type includes other types | High | S |
| B10 | Edits are not all-or-nothing | High | M |
| B11 | Average buy price is wrong after a security transfer | Medium | M |
| B13 | Securities without a symbol cannot be edited | Medium | S |
| B14 | The asset type report mixes up items with the same name | Medium | S |
| B15 | An exchange rate without data crashes the amount filter | Medium | S |
| B16 | Indirect currency conversion can change between app starts | Medium | S |
| B17 | An account without transactions has no start date | Medium | M |
| B18 | A security without a price makes balances NaN even after it is sold (**recent regression**) | Medium | S |
| B19 | An exchange rate such as 20 or 100 quits the app when the Currencies form is shown | High | S |
| B20 | The realized return of a security type and of the total is wrong if there are dividends | Medium | S |
| B21 | The average buy price never resets, so realized and unrealized gains are split wrongly | Medium | M |

Section 3 lists smaller bugs, section 4 performance and section 5 elegance.

**On splitting `RecordKeeper`:** Do not split it into managers. Extract serialization (about 415 lines) and remove repetition in place. See 5.2.

## 2. Bugs

### B5. Opposite security transfers with the same time

**Confirmed. Risk:** High. **Effort:** S-M.

Transactions with the same time are common, because the dialogs default to midnight.

`get_average_amount_per_share` calls itself on the sender of each incoming transfer, up to and including the transfer's time ([security_objects.py:551-565](../../../src/models/model_objects/security_objects.py#L551-L565)). Transfers A to B and B to A with the same time call each other until `RecursionError`.

**Fix:** see P1.

The first part of this finding, a refund saved before its purchase, was fixed in phase 1: refunds are now loaded last.

### B7. The Securities form can crash the app

**Confirmed. Risk:** High. **Effort:** S.

`SecurityStatsData` is built without error handling when the form opens ([security_form_presenter.py:85](../../../src/presenters/form/security_form_presenter.py#L85)), so any exception quits the app. Two ordinary situations raise one:

- **Shares received only by transfer.** `shares_bought` is zero, so gain per share divides by zero ([security_stats.py:404-409](../../../src/models/statistics/security_stats.py#L404-L409)). `_safe_division` catches `InvalidOperation` ([L796-L802](../../../src/models/statistics/security_stats.py#L796-L802)), which covers 0/0. A non-zero gain raises `DivisionByZero`, which is a different exception. The test fixture has such an account but apparently no price, so its gain is zero.
- **A future-dated transaction.** `_calculate_irr` raises `ValueError` ([L708-L709](../../../src/models/statistics/security_stats.py#L708-L709)), although the dialogs allow future dates after a confirmation. A test currently expects this error.

**Fix:** check `denominator == 0` explicitly and return zero or NaN. Returning the numerator, as now, is misleading. Return NaN for IRR with future dates.

### B8. Cash flow report problems

**Confirmed. Risk:** High. **Effort:** S-M.

| Problem | Where | Effect |
|---|---|---|
| A security transfer in or out of the selected accounts is not converted to the base currency | [cashflow_stats.py:196-207](../../../src/models/statistics/cashflow_stats.py#L196-L207) | `CurrencyError`: no report at all for foreign securities |
| The securities gain ignores trades where only the security account is selected, and all security transfers | [L183-L207](../../../src/models/statistics/cashflow_stats.py#L183-L207) | A purchase of 100 shows as +100 securities gain and -100 currency gain. The total is correct, the split is not |
| With the date filter off, the end date is today, and any later transaction raises an error | [L134-L135](../../../src/models/statistics/cashflow_stats.py#L134-L135) | One future-dated transaction blocks the default report |
| Average savings rate counts periods without income as 0 % | [L298-L314](../../../src/models/statistics/cashflow_stats.py#L298-L314) | Average too low |

**Fix:** convert with `.convert(base_currency, date_)`. Adjust `delta_security` for every flow into or out of a security account. Skip transactions after the end date, or let the presenter extend the range. Divide the savings rate by the number of valid periods. There are no tests for this module (T3 in the map).

### B9. IRR per security type includes other types

**Confirmed. Risk:** High (plausible but wrong numbers). **Effort:** S.

`TotalSecurityStats` is created once per type, but passes only the *accounts* to `calculate_total_irr` ([security_stats.py:561-564](../../../src/models/statistics/security_stats.py#L561-L564)). That function uses every transaction and holding in those accounts ([L652-L691](../../../src/models/statistics/security_stats.py#L652-L691)). If ETFs and bonds share an account, both rows show a mixed IRR. The "Total" row is correct.

**Fix:** pass the securities as well and filter both transactions and holdings. Then decide how to treat transfers: they can be ignored only if all accounts holding the security are included, as they are today.

### B10. Edits are not all-or-nothing

**Confirmed. Risk:** High. **Effort:** M.

The edit methods for cash transactions, transfers and security transactions validate everything before they change a transaction, which is a good pattern. These paths do not follow it:

| Operation | Partial result | Reachable from UI |
|---|---|---|
| Edit a cash account with an invalid IBAN ([record_keeper.py:1077-1081](../../../src/models/record_keeper.py#L1077-L1081)) | Renamed despite the error | Yes |
| Edit a security with a duplicate symbol ([L1043-L1060](../../../src/models/record_keeper.py#L1043-L1060)) | Renamed despite the error | Yes |
| Remove tags from a selection that includes a refunded transaction ([L1157-L1159](../../../src/models/record_keeper.py#L1157-L1159)) | Only some transactions changed | Yes |
| Move a category under another type ([L985-L988](../../../src/models/record_keeper.py#L985-L988)) | Renamed, not moved | Only if the dialog allows the path |
| A failed add or edit of a cash transaction or refund that names a new payee, tag or category ([L357-L380](../../../src/models/record_keeper.py#L357-L380), [L573-L642](../../../src/models/record_keeper.py#L573-L642)) | The new item stays | Yes |
| Edit several refunds of the same transaction ([L789-L799](../../../src/models/record_keeper.py#L789-L799)) | Refunds limit each other, so a later one can fail after earlier ones were changed | No, the dialog edits one refund at a time |
| Remove several transactions, one of them refunded ([L1200-L1203](../../../src/models/record_keeper.py#L1200-L1203)) | Removed items stay in the main list | No, the presenter removes one at a time |

When the presenter reports an error it does not mark the file as changed, so the user may not know that anything happened.

**Fix:** look up and validate everything first, then change state. Create `Attribute` and `Category` objects first, but add them to the lists only after success.

### B11. Average buy price is wrong after a security transfer

**Confirmed. Risk:** Medium. **Effort:** M.

An account's average price includes shares received by transfer, but the combined average weights it only by shares *bought* ([security_stats.py:117-130](../../../src/models/statistics/security_stats.py#L117-L130)).

Example: A buys 10 at 50 and transfers them to B. B also buys 10 at 100.

- A: average 50, bought 10. B: average 75, bought 10.
- Reported: (50 × 10 + 75 × 10) / 20 = **62.50**. Correct: **75.00**.

This affects cost basis, gain and return for the security and its type. An account that has only dividends for a security makes the combined average NaN, which then appears as zero gain.

Related: IRR values an outgoing transfer at the *recipient's* average ([L618-L622](../../../src/models/statistics/security_stats.py#L618-L622)) but an incoming one at the sender's. The sender can show a gain or loss that never happened.

**Fix:** compute the combined averages directly from all buy transactions and ignore internal transfers. Use the sender's average for both directions.

### B13. Securities without a symbol cannot be edited

**Confirmed. Risk:** Medium. **Effort:** S.

Adding allows several empty symbols, but editing does not ([record_keeper.py:1052-1060](../../../src/models/record_keeper.py#L1052-L1060)), and the dialog always sends the symbol. With two symbol-less securities, every edit of either fails, although the new name is kept (B10). The check also compares before converting to upper case, so `abc` is accepted when `ABC` exists.

**Fix:** share one uniqueness check between `add_security` and `edit_security`.

### B14. The asset type report mixes up items with the same name

**Confirmed. Risk:** Medium. **Effort:** S.

`calculate_asset_stats` stores currencies, security types, securities and the two root rows in one dictionary keyed by name ([net_worth_stats.py:52-169](../../../src/models/statistics/net_worth_stats.py#L52-L169)). A security "Bitcoin" of type "Bitcoin" is added to its own type row twice. If it is in a foreign currency, the report fails with `TypeError` ([L167-L168](../../../src/models/statistics/net_worth_stats.py#L167-L168)).

**Fix:** use separate dictionaries, or keys such as `(level, name)`.

### B15. An exchange rate without data crashes the amount filter

**Confirmed. Risk:** Medium. **Effort:** S.

A new exchange rate has no data and returns NaN. Converted amounts become NaN, and comparing NaN with `<=` raises `InvalidOperation` ([cash_amount_filter.py:87](../../../src/models/transaction_filters/cash_amount_filter.py#L87), [L97-L99](../../../src/models/transaction_filters/cash_amount_filter.py#L97-L99)). The filter handles only a *missing* rate.

**Fix:** treat NaN like a missing rate and keep the transaction.

### B16. Indirect conversion can change between app starts

**Confirmed. Risk:** Medium. **Effort:** S.

When there is no direct rate, the search takes the first route it finds ([currency_objects.py:158-189](../../../src/models/model_objects/currency_objects.py#L158-L189)). It loops over a `set` of currencies ([L70-L71](../../../src/models/model_objects/currency_objects.py#L70-L71)) whose order depends on string hashes, which Python randomizes at each start. With several routes, the same file can show different balances from one start to the next. The route may also be needlessly long, or go through a rate without data.

**Fix:** loop over the `_exchange_rates` dictionary, which has a stable order, and use a breadth-first search for the shortest route. Skip rates without data.

### B17. An account without transactions has no start date

**Confirmed. Risk:** Medium. **Effort:** M (file format).

The history of an empty account starts at the current time ([cash_objects.py:116-119](../../../src/models/model_objects/cash_objects.py#L116-L119)), and this date is not saved. After each load, a savings account with only an initial balance seems to have been opened today. The net worth chart shows zero before today, and the cash flow report counts the balance as an inflow in the current month, every month.

**Fix:** save an opening date as an optional field. If it is missing, use the date of the oldest transaction in the file.

### B18. A security without a price makes balances NaN even after it is sold (regression)

**Confirmed. Risk:** Medium. **Effort:** S.

Since commit `8c7afff`, `SecurityAccount.update` keeps securities with zero shares in the holdings ([security_objects.py:467-474](../../../src/models/model_objects/security_objects.py#L467-L474)). The code that reads the holdings does not expect them:

| Where | Effect |
|---|---|
| `_calculate_balances` ([security_objects.py:431-442](../../../src/models/model_objects/security_objects.py#L431-L442)) | Without a price, `NaN * 0` is NaN. The account and all groups above it show NaN, even if every share was sold. The same happens for dates before the first price (L9). |
| `calculate_total_irr` ([security_stats.py:686-692](../../../src/models/statistics/security_stats.py#L686-L692)) | For the same reason, the total IRR becomes NaN. |
| `calculate_asset_stats` ([net_worth_stats.py:119-124](../../../src/models/statistics/net_worth_stats.py#L119-L124)) | Sold securities appear in the asset type report with a zero amount. If such a security has no exchange rate to the base currency, the report fails. |

An account that only received dividends for a security is affected too, as dividends count as zero shares. The security account form also lists sold securities now ([security_account_table_model.py:59-62](../../../src/view_models/security_account_table_model.py#L59-L62)), which may be intended.

[test_sell_change_security_account](../../../tests/models/model_objects/test_security_transaction.py) is marked as an expected failure because of this finding. It expects sold securities to leave the holdings, so change it if the fix keeps them.

**Fix:** skip zero shares in the three places above. If nothing needs them in the holdings, removing them in `update` again is simpler: `related_securities` already contains every security that was ever used.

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

**Confirmed. Risk:** Medium. **Effort:** M. Line numbers in this finding refer to `bbb794b`.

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

1. **Same time.** The order now changes the result, and dialogs default to midnight. Recommended: buys, then transfers, then sells. The catch: selling everything and buying again at the same time does not reset the average, unless the times are edited.
2. **Nothing held.** Recommended: show no average buy price, as there is nothing it would describe. The alternative is to show the last one.
3. **Selling or transferring more than is held.** This is possible today. Recommended: the cost never goes below zero, and the part of a later buy which covers the shortfall counts as realized cost. Total gain then stays correct.
4. **FIFO instead.** Only needed if the figures are used for taxes. It has to track each purchase separately and is more work.

A missing exchange rate keeps the base currency figures NaN only until the holding reaches zero, but the realized cost stays NaN.

**Also update:** the Securities Form formulas in [glossary.md:405-445](../../user/glossary.md) and the expected values in [test_security_stats.py](../../../tests/models/statistics/test_security_stats.py) and [test_security_account.py](../../../tests/models/model_objects/test_security_account.py).

## 3. Smaller issues

All are Low risk and S effort unless noted.

| # | Where | Issue |
|---|---|---|
| L3 | [cash_objects.py:1699](../../../src/models/model_objects/cash_objects.py#L1699) | An unknown IBAN country raises `KeyError` instead of "must be a valid IBAN". Use `.get()`. |
| L4 | [cash_objects.py:988-996](../../../src/models/model_objects/cash_objects.py#L988-L996) | If a tag amount is `None`, the *old* total is used and not checked against the new one. Raising the amount in a bulk edit while leaving tags blank also turns full tags into split tags. |
| L5 | [type_filter.py:102-103](../../../src/models/transaction_filters/type_filter.py#L102-L103) | `DISCARD` with all types counts as "let everything through". The UI uses only `KEEP`. |
| L6 | [currency_objects.py:512-521](../../../src/models/model_objects/currency_objects.py#L512-L521) | Zero amounts in different currencies are equal but have different hashes. Filters that are `OFF` have the same flaw ([base_transaction_filter.py:45-56](../../../src/models/transaction_filters/base_transaction_filter.py#L45-L56)). |
| L8 | [security_objects.py:312-323](../../../src/models/model_objects/security_objects.py#L312-L323), [currency_objects.py:429-430](../../../src/models/model_objects/currency_objects.py#L429-L430) | The event fires before the history is marked as outdated. Harmless with the current listeners; swap the order. |
| L9 | [security_objects.py:207-212](../../../src/models/model_objects/security_objects.py#L207-L212) | Before the first price, a security returns NaN, while an exchange rate returns its earliest value. NaN then makes the whole net worth NaN for those days. |
| L10 | [security_objects.py:329-333](../../../src/models/model_objects/security_objects.py#L329-L333), [L1007](../../../src/models/model_objects/security_objects.py#L1007) | NaN and infinite prices and amounts are accepted. A zero start price makes `calculate_return` fail ([L253](../../../src/models/model_objects/security_objects.py#L253)). |
| L11 | [record_keeper.py:1101-1125](../../../src/models/record_keeper.py#L1101-L1125), [L1627](../../../src/models/record_keeper.py#L1627) | `_cash_accounts` and `_security_accounts` are not re-sorted after a group rename. After loading, the order is case-sensitive. |
| L12 | [cash_objects.py:223](../../../src/models/model_objects/cash_objects.py#L223) | The initial balance is saved rounded; every other amount is saved exactly. |
| L13 | [cash_objects.py:589-590](../../../src/models/model_objects/cash_objects.py#L589-L590) and 4 copies | Old times without a zone are read in the *system* zone, not the zone in Settings. Use `.replace(tzinfo=...)` if the latter was intended. |
| L14 | [user_settings_class.py:188-191](../../../src/models/user_settings/user_settings_class.py#L188-L191) | The log message names the wrong setting. |
| L15 | [user_settings_class.py:351-361](../../../src/models/user_settings/user_settings_class.py#L351-L361) | Fallback decimals are 9, the defaults are 4. A removed or renamed table column makes the settings fail to load. |
| L16 | [user_settings.py:17](../../../src/models/user_settings/user_settings.py#L17), [L26](../../../src/models/user_settings/user_settings.py#L26) | The encoder and decoder checks accept any class. Use `issubclass`. |
| L17 | [functions.py:27](../../../src/models/online_quotes/functions.py#L27) | Besides the rounding in H5, a `null` closing price raises an unclear `TypeError`. Left for backlog item 2. |
| L18 | [name_mixin.py:63](../../../src/models/mixins/name_mixin.py#L63) | Renaming to "Total" is refused since phase 1, but a file that was saved with such a name earlier still cannot be opened. Let the loader accept or rename it, or show which name to correct in the file. |

## 4. Performance

Measure P1-P4 with a large file before and after. `snakeviz` is already a development dependency.

| ID | Finding | Gain | Effort |
|---|---|---|---|
| P1 | **Average price after transfers grows exponentially.** Each incoming transfer recalculates the sender's average, which does the same for its own incoming transfers ([security_objects.py:546-572](../../../src/models/model_objects/security_objects.py#L546-L572)). About 40 alternating transfers between two accounts would already freeze the Securities form. Process the transactions once in time order, or cache results per call. | High if transfers are common | M |
| P2 | **Net worth over time recalculates everything for each day** ([net_worth_stats.py:182-189](../../../src/models/statistics/net_worth_stats.py#L182-L189)), and each dated conversion repeats the route search (P5 in the map). Cache the *route* per currency pair, and the factor per `(currency, date)`. Clear both in `reset_cache`. | High | S-M |
| P3 | **Bulk changes rebuild the account history once per transaction** (P1 in the map). CSV import and multi-edit are affected: 1,000 rows into an account with 10,000 transactions means about 10 million steps. Add a `with record_keeper.batch_update():` context manager that uses the existing `allow_update_balance` flag, then updates each affected account once. | High for import | M |

**Not worth changing:** linear searches for currencies, accounts and categories. The lists are short, and dictionaries keyed by path would have to be kept in step with every rename.

## 5. Elegance and code smells

### 5.2 `RecordKeeper`: should it be split?

**No, not into several managers.** The class is long but not tangled. It is the single entry point for changes, and most methods need several collections at once: deleting a currency checks rates, accounts and securities. Splitting it would mean passing managers to each other and changing many presenter calls, with little benefit.

Worth doing:

| Change | Effort | Effect |
|---|---|---|
| Move `serialize`, `deserialize` and their helpers ([L1492-L1911](../../../src/models/record_keeper.py#L1492-L1911)) to a separate module. This is also the natural home for a schema version and migrations (A4 in the map). | M | -415 lines |
| Add one progress helper. The same counting code appears six times. For example: `for x in _with_progress(items, start=0, span=33, report=progress_callable)`. | S | -50 lines |
| Add `_register(transaction, type_list)` for the four lines repeated in five `add_*` methods. | S | -15 lines |
| Add `_get_tags(names)` for the lookup repeated seven times, and a method to replace a transaction's tags, for the block repeated three times. | S | -25 lines |
| Use `x = self.get_...(name) if name is not None else None` in the `edit_*` methods. | S | -40 lines |
| Build the five type-specific lists in `remove_transactions` with a loop over `(type, list)` ([L1211-L1240](../../../src/models/record_keeper.py#L1211-L1240)). | S | -20 lines |
| Simplify `_make_category_leaf` ([L1432-L1468](../../../src/models/record_keeper.py#L1432-L1468)): walk the path from the root and create what is missing. The current `while ... else` is hard to follow. | S | -20 lines |

This would leave about 1,550 lines of simple code, which is fine for a facade.

Two smaller smells:

- `_perform_tag_operation` takes a method *name* and uses `getattr` ([L1145-L1159](../../../src/models/record_keeper.py#L1145-L1159)). Two short loops are clearer and can be type-checked.

### 5.3 Statistics

- **`SecurityStats` and `SecurityAccountStats`** repeat about 100 lines of the same formulas, each written twice for native and base currency ([security_stats.py:160-253](../../../src/models/statistics/security_stats.py#L160-L253), [L329-L420](../../../src/models/statistics/security_stats.py#L329-L420)). A small frozen `PerformanceFigures` dataclass, computed from shares, prices and dividends, could be created once per currency. The view model reads the flat names, so keep those as properties or update it too. Do this with B11. Effort: M.
- **Attributes addressed by string** in `_sum_attribute` and `_average_of_sum_of_attribute_products` cannot be type-checked. `PerformanceFigures` could support addition instead. Effort: S, after the above.
- **`calculate_periodic_totals_and_averages`** returns tuples of 5 and 7 similar dictionaries, which are easy to mix up. Return a `NamedTuple` or dataclass, as your TODO at [category_stats.py:43](../../../src/models/statistics/category_stats.py#L43) already suggests. Effort: S.
- **`CashFlowStats`** average and total are two hand-written lists of 13 fields ([cashflow_stats.py:278-340](../../../src/models/statistics/cashflow_stats.py#L278-L340)). Compute the total first, then divide it. Effort: S.
- **`get_periods`** builds the first period separately and repeats the code for months and years ([L343-L393](../../../src/models/statistics/cashflow_stats.py#L343-L393)). One loop with an `_end_of_period(date, type)` helper covers all four cases. Effort: S.
- **`Period`** defines `__eq__` and `__hash__` by hand. `@dataclass(frozen=True)` provides both. Effort: S.

### 5.4 Dead code and small clean-ups

All S effort and Low risk.

- Lines without effect: the bare annotations in `SecurityRelatedTransaction.__init__` ([security_objects.py:632-637](../../../src/models/model_objects/security_objects.py#L632-L637)) and `del variable` at the end of the `remove_*` methods.
- `get_amount` in the base class checks `isinstance(self, CashTransfer)` ([cash_objects.py:66](../../../src/models/model_objects/cash_objects.py#L66)). Move this check into `CashTransfer`.
- `clear_tags` on a `CashTransaction` would clear `_tags` but keep the tag amounts. It is not called that way today, but it should be overridden or raise an error.
- `CashAmount` repeats `object.__new__` with two assignments in eight places. A private `_make(value, currency)` class method is clearer. It adds one call per operation, so check the timing first.
- `Event` belongs in a neutral module, such as `src/utilities/` (A1 in the map).
- `RecordKeeper.deserialize` sorts the transactions a second time, because account updates used to change their times ([record_keeper.py:1713-1717](../../../src/models/record_keeper.py#L1713-L1717)). They no longer do, so this sort and its comment can go.

## 6. Suggested order

| Step | Change | Covers | Effort |
|---:|---|---|---|
| 3 | Stop report and form crashes; ignore sold securities | B7, B8, B14, B15, B18 | M |
| 4 | Correct the statistics | B5, B9, B11, P1 | M |
| 4b | Moving average cost, after step 4 | B21 | M |
| 5 | All-or-nothing edits; small `RecordKeeper` helpers | B10, B13, L3 | M |
| 7 | Batch updates | P3 | M |
| 8 | Currency routes and caching | B16, P2 | S-M |
| 9 | Extract serialization; add a schema version and an account opening date | 5.2, B17 | M |

### Regression tests to add

1. Opposite security transfers with the same time do not recurse.
2. Security statistics for an account that only received shares by transfer, with a known price, and for a future-dated transaction.
3. The A/B example in B11, and IRR for two security types in one account.
4. Cash flow with only the security account selected, and with a transfer of a foreign security.
5. Each failed edit in B10 leaves the serialized `RecordKeeper` unchanged.
6. Selling all shares of a security without a price leaves a zero balance, not NaN (B18).
7. Buy, sell all, buy again: the average and both gains match B21. Also a partial sale, a transfer of a whole holding and an oversale.
