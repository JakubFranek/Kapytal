# Audit 2: src/models

2026-12-19, branch `develop` at `05ec482`. Updated 2026-12-23 for `refactor/transaction_state` at `36bde77`: all findings below were checked against that commit and are still open, and line numbers refer to it.

Fixed and obsolete findings and finished steps have been removed, so some IDs and step numbers are missing.

**Scope:** all of [src/models/](../../../src/models/): bugs, performance, code smells and elegance. This covers most of backlog items 3, 4 and 5 of the [architecture map](00-architecture-map.md), plus the filter logic from item 8.

**Method:** static reading only. No code or tests were run and nothing was profiled. Callers in `src/presenters` were read where needed, to check whether a bug can be reached from the UI. "Confirmed" means the faulty path follows directly from the code. Performance notes are based on how the work grows with data, not on measurements.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. Summary

The domain model is well structured and well validated. The serious problems are in three places: saving and loading, renaming, and statistics that involve security transfers.

| ID | Finding | Risk | Effort |
|---|---|---|---|
| B2 | Renaming a tag breaks lookups; deleting or merging it afterwards can make the file unloadable | Critical | S-M |
| B3 | Renaming a tag, payee or category to "Total" makes the file unloadable | Critical | S |
| B5 | Transactions with the same time: a refund can make the file unloadable, and opposite security transfers recurse forever | Critical | S-M |
| B6 | Merging a tag used in a refunded transaction fails and quits the app | High | S-M |
| B7 | The Securities form can crash the app | High | S |
| B8 | The cash flow report fails or misreports with transfers, partial accounts and future dates | High | S-M |
| B9 | IRR per security type includes other types | High | S |
| B10 | Edits are not all-or-nothing | High | M |
| B11 | Average buy price is wrong after a security transfer | Medium | M |
| B12 | Tag, payee and category forms crash without a base currency (**recent regression**) | Medium | S |
| B13 | Securities without a symbol cannot be edited | Medium | S |
| B14 | The asset type report mixes up items with the same name | Medium | S |
| B15 | An exchange rate without data crashes the amount filter | Medium | S |
| B16 | Indirect currency conversion can change between app starts | Medium | S |
| B17 | An account without transactions has no start date | Medium | M |
| B18 | A security without a price makes balances NaN even after it is sold (**recent regression**) | Medium | S |

Section 3 lists smaller bugs, section 4 performance and section 5 elegance.

**On splitting `RecordKeeper`:** Do not split it into managers. Extract serialization (about 415 lines) and remove repetition in place. See 5.2.

**Fix B2, B3 and B5 before saving any more important data.** All three can make the file unloadable.

## 2. Bugs

### B2. Renaming a tag breaks lookups

**Confirmed. Risk:** Critical. **Effort:** S-M.

`Attribute.__hash__` uses the name ([attributes.py:50-56](../../../src/models/model_objects/attributes.py#L50-L56)), and the name can change ([record_keeper.py:1014-1016](../../../src/models/record_keeper.py#L1014-L1016)). Transactions keep tags in a `frozenset`, which remembers the old hash. After a rename, `tag in transaction.tags` is `False` for every transaction that uses the tag, until the file is reloaded.

| Action after a rename | Result |
|---|---|
| Delete the tag | The "still in use" check ([L1304](../../../src/models/record_keeper.py#L1304)) passes. The transactions still save its name, but the tag list does not contain it. **The next load fails with `KeyError`.** |
| Merge the tag into another | Transactions are skipped ([L1026](../../../src/models/record_keeper.py#L1026)), but the tag is removed. **Same result.** |
| Remove the tag from transactions | Nothing happens. |
| Add the tag again | Raises a misleading "must be unique" error. |

Payees are mostly unaffected because they are compared with `==`, but an active payee or tag filter stops matching after a rename.

**Fix:** make the hash independent of the name. The simplest option is identity: remove `__eq__` and `__hash__`, as `RecordKeeper` already guarantees unique names. Some tests may compare equal copies and need adjusting. `UUIDMixin`, as used by `Category`, also works.

### B3. Renaming to "Total" makes the file unloadable

**Confirmed. Risk:** Critical. **Effort:** S.

The reserved-name check exists only in the constructors ([attributes.py:39](../../../src/models/model_objects/attributes.py#L39), [L81](../../../src/models/model_objects/attributes.py#L81)). Renaming uses the `NameMixin` setter, which does not check it, and neither do the presenters. The file saves normally, but loading calls the constructor, which raises `ValueError`.

**Fix:** override the `name` setter in both classes, or add a `RESERVED_NAMES` class variable checked in [name_mixin.py:38-61](../../../src/models/mixins/name_mixin.py#L38-L61). It is also worth letting the loader accept such names, so that affected files can be opened and repaired.

### B5. Transactions with the same time

**Confirmed. Risk:** Critical. **Effort:** S-M.

Transactions with the same time are ordered by `chronological_key`, which is the time followed by the random UUID. Such ties are common, because the dialogs default to midnight, and cause two problems:

1. **The file can become unloadable.** A refund may have the same time as its purchase ([cash_objects.py:1487](../../../src/models/model_objects/cash_objects.py#L1487)). Saving sorts by `chronological_key` ([record_keeper.py:1554-1556](../../../src/models/record_keeper.py#L1554-L1556)), so in about half of such cases the refund is saved first. Loading then fails with `KeyError` ([cash_objects.py:1369](../../../src/models/model_objects/cash_objects.py#L1369)).
2. **Opposite security transfers recurse forever.** `get_average_amount_per_share` calls itself on the sender of each incoming transfer, up to and including the transfer's time ([security_objects.py:551-565](../../../src/models/model_objects/security_objects.py#L551-L565)). Transfers A to B and B to A with the same time call each other until `RecursionError`.

**Fix:** load refunds after all other transactions. This also opens files that are already affected. For the recursion, fix P1.

### B6. Merging a tag used in a refunded transaction fails

**Confirmed. Risk:** High. **Effort:** S-M.

`edit_attribute` replaces the tag one transaction at a time ([record_keeper.py:1025-1028](../../../src/models/record_keeper.py#L1025-L1028)). `replace_tag` on a refund checks each step against the refunded transaction ([cash_objects.py:1550-1555](../../../src/models/model_objects/cash_objects.py#L1550-L1555)), but the two are temporarily out of step:

- After a load, transactions are ordered newest first. The refund comes first and its new tag does not match yet: "Delivered tags do not match expected tags."
- With two or more refunds, the limit check can fail in any order, because the other refunds still have the old tag.

The merge stops half-finished. The presenter calls it inside an `except` block ([tag_form_presenter.py:152-167](../../../src/presenters/form/tag_form_presenter.py#L152-L167)), so the error reaches the global handler and **the app quits without saving**.

**Fix:** process each refunded transaction with all its refunds as one group and validate at the end. Validation can be skipped for a pure replacement where the target tag is not already present, as no amounts change. Also move the merge call out of the `except` block.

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
| Edit a cash account with an invalid IBAN ([record_keeper.py:1072-1076](../../../src/models/record_keeper.py#L1072-L1076)) | Renamed despite the error | Yes |
| Edit a security with a duplicate symbol ([L1038-L1055](../../../src/models/record_keeper.py#L1038-L1055)) | Renamed despite the error | Yes |
| Remove tags from a selection that includes a refunded transaction ([L1151-L1153](../../../src/models/record_keeper.py#L1151-L1153)) | Only some transactions changed | Yes |
| Move a category under another type ([L982-L985](../../../src/models/record_keeper.py#L982-L985)) | Renamed, not moved | Only if the dialog allows the path |
| A failed add or edit of a cash transaction or refund that names a new payee, tag or category ([L357-L380](../../../src/models/record_keeper.py#L357-L380), [L570-L639](../../../src/models/record_keeper.py#L570-L639)) | The new item stays | Yes |
| Edit several refunds of the same transaction ([L786-L796](../../../src/models/record_keeper.py#L786-L796)) | Refunds limit each other, so a later one can fail after earlier ones were changed | No, the dialog edits one refund at a time |
| Remove several transactions, one of them refunded ([L1194-L1197](../../../src/models/record_keeper.py#L1194-L1197)) | Removed items stay in the main list | No, the presenter removes one at a time |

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

### B12. Forms crash without a base currency (regression)

**Confirmed. Risk:** Medium. **Effort:** S.

Commit `748e7ab` removed the handling of `base_currency=None`. `base_currency.zero_amount` now runs before the `None` check ([attribute_stats.py:213-219](../../../src/models/statistics/attribute_stats.py#L213-L219), [category_stats.py:157-162](../../../src/models/statistics/category_stats.py#L157-L162)). In a new file with a tag, payee or category but no currency, opening that form raises `AttributeError`.

Two existing tests, `test_calculate_attribute_stats_no_base_currency` and `test_calculate_category_stats_no_base_currency`, fail because of this ([test_attribute_stats.py:294](../../../tests/models/statistics/test_attribute_stats.py#L294), [test_category_stats.py:307](../../../tests/models/statistics/test_category_stats.py#L307)).

**Fix:** restore `Currency | None` and `balance: CashAmount | None`.

### B13. Securities without a symbol cannot be edited

**Confirmed. Risk:** Medium. **Effort:** S.

Adding allows several empty symbols, but editing does not ([record_keeper.py:1047-1055](../../../src/models/record_keeper.py#L1047-L1055)), and the dialog always sends the symbol. With two symbol-less securities, every edit of either fails, although the new name is kept (B10). The check also compares before converting to upper case, so `abc` is accepted when `ABC` exists.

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

**Fix:** skip zero shares in the three places above. If nothing needs them in the holdings, removing them in `update` again is simpler: `related_securities` already contains every security that was ever used.

## 3. Smaller issues

All are Low risk and S effort unless noted.

| # | Where | Issue |
|---|---|---|
| L3 | [cash_objects.py:1680](../../../src/models/model_objects/cash_objects.py#L1680) | An unknown IBAN country raises `KeyError` instead of "must be a valid IBAN". Use `.get()`. |
| L4 | [cash_objects.py:986-994](../../../src/models/model_objects/cash_objects.py#L986-L994) | If a tag amount is `None`, the *old* total is used and not checked against the new one. Raising the amount in a bulk edit while leaving tags blank also turns full tags into split tags. |
| L5 | [type_filter.py:102-103](../../../src/models/transaction_filters/type_filter.py#L102-L103) | `DISCARD` with all types counts as "let everything through". The UI uses only `KEEP`. |
| L6 | [currency_objects.py:512-521](../../../src/models/model_objects/currency_objects.py#L512-L521) | Zero amounts in different currencies are equal but have different hashes. Filters that are `OFF` have the same flaw ([base_transaction_filter.py:45-56](../../../src/models/transaction_filters/base_transaction_filter.py#L45-L56)). |
| L8 | [security_objects.py:312-323](../../../src/models/model_objects/security_objects.py#L312-L323), [currency_objects.py:429-430](../../../src/models/model_objects/currency_objects.py#L429-L430) | The event fires before the history is marked as outdated. Harmless with the current listeners; swap the order. |
| L9 | [security_objects.py:207-212](../../../src/models/model_objects/security_objects.py#L207-L212) | Before the first price, a security returns NaN, while an exchange rate returns its earliest value. NaN then makes the whole net worth NaN for those days. |
| L10 | [security_objects.py:329-333](../../../src/models/model_objects/security_objects.py#L329-L333), [L1007](../../../src/models/model_objects/security_objects.py#L1007) | NaN and infinite prices and amounts are accepted. A zero start price makes `calculate_return` fail ([L253](../../../src/models/model_objects/security_objects.py#L253)). |
| L11 | [record_keeper.py:1096-1120](../../../src/models/record_keeper.py#L1096-L1120), [L1621](../../../src/models/record_keeper.py#L1621) | `_cash_accounts` and `_security_accounts` are not re-sorted after a group rename. After loading, the order is case-sensitive. |
| L12 | [cash_objects.py:223](../../../src/models/model_objects/cash_objects.py#L223) | The initial balance is saved rounded; every other amount is saved exactly. |
| L13 | [cash_objects.py:598-599](../../../src/models/model_objects/cash_objects.py#L598-L599) and 4 copies | Old times without a zone are read in the *system* zone, not the zone in Settings. Use `.replace(tzinfo=...)` if the latter was intended. |
| L14 | [user_settings_class.py:188-191](../../../src/models/user_settings/user_settings_class.py#L188-L191) | The log message names the wrong setting. |
| L15 | [user_settings_class.py:351-361](../../../src/models/user_settings/user_settings_class.py#L351-L361) | Fallback decimals are 9, the defaults are 4. A removed or renamed table column makes the settings fail to load. |
| L16 | [user_settings.py:16](../../../src/models/user_settings/user_settings.py#L16), [L25](../../../src/models/user_settings/user_settings.py#L25) | The encoder and decoder checks accept any class. Use `issubclass`. |
| L17 | [functions.py:27](../../../src/models/online_quotes/functions.py#L27) | Besides the rounding in H5, a `null` closing price raises an unclear `TypeError`. Left for backlog item 2. |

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
| Move `serialize`, `deserialize` and their helpers ([L1486-L1900](../../../src/models/record_keeper.py#L1486-L1900)) to a separate module. This is also the natural home for a schema version and migrations (A4 in the map). | M | -415 lines |
| Add one progress helper. The same counting code appears six times. For example: `for x in _with_progress(items, start=0, span=33, report=progress_callable)`. | S | -50 lines |
| Add `_register(transaction, type_list)` for the four lines repeated in five `add_*` methods. | S | -15 lines |
| Add `_get_tags(names)` for the lookup repeated seven times, and a method to replace a transaction's tags, for the block repeated three times. | S | -25 lines |
| Use `x = self.get_...(name) if name is not None else None` in the `edit_*` methods. | S | -40 lines |
| Build the five type-specific lists in `remove_transactions` with a loop over `(type, list)` ([L1205-L1234](../../../src/models/record_keeper.py#L1205-L1234)). | S | -20 lines |
| Simplify `_make_category_leaf` ([L1426-L1462](../../../src/models/record_keeper.py#L1426-L1462)): walk the path from the root and create what is missing. The current `while ... else` is hard to follow. | S | -20 lines |

This would leave about 1,550 lines of simple code, which is fine for a facade.

Two smaller smells:

- `get_attribute` silently creates missing items. Rename it to `get_or_make_attribute`, to match `get_or_make_category`.
- `_perform_tag_operation` takes a method *name* and uses `getattr` ([L1140-L1153](../../../src/models/record_keeper.py#L1140-L1153)). Two short loops are clearer and can be type-checked.

### 5.3 Statistics

- **`SecurityStats` and `SecurityAccountStats`** repeat about 100 lines of the same formulas, each written twice for native and base currency ([security_stats.py:160-253](../../../src/models/statistics/security_stats.py#L160-L253), [L329-L420](../../../src/models/statistics/security_stats.py#L329-L420)). A small frozen `PerformanceFigures` dataclass, computed from shares, prices and dividends, could be created once per currency. The view model reads the flat names, so keep those as properties or update it too. Do this with B11. Effort: M.
- **Attributes addressed by string** in `_sum_attribute` and `_average_of_sum_of_attribute_products` cannot be type-checked. `PerformanceFigures` could support addition instead. Effort: S, after the above.
- **`calculate_periodic_totals_and_averages`** returns tuples of 5 and 7 similar dictionaries, which are easy to mix up. Return a `NamedTuple` or dataclass, as your TODO at [category_stats.py:34](../../../src/models/statistics/category_stats.py#L34) already suggests. Effort: S.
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
- `RecordKeeper.deserialize` sorts the transactions a second time, because account updates used to change their times ([record_keeper.py:1707-1711](../../../src/models/record_keeper.py#L1707-L1711)). They no longer do, so this sort and its comment can go.

## 6. Suggested order

| Step | Change | Covers | Effort |
|---:|---|---|---|
| 1 | Save and load fixes: reserved names, refund load order | B3, B5 | S |
| 2 | Tag identity and merge with refunds | B2, B6 | M |
| 3 | Restore handling of a missing base currency; stop report and form crashes; ignore sold securities | B7, B8, B12, B14, B15, B18 | M |
| 4 | Correct the statistics | B9, B11, P1 | M |
| 5 | All-or-nothing edits; small `RecordKeeper` helpers | B10, B13, L3 | M |
| 7 | Batch updates | P3 | M |
| 8 | Currency routes and caching | B16, P2 | S-M |
| 9 | Extract serialization; add a schema version and an account opening date | 5.2, B17 | M |

Steps 1-3 are small, low-risk fixes. They are a sensible stopping point before any refactoring.

### Regression tests to add

1. **Full round trip.** Save and load a file with every transaction type, then compare the serialized output before and after. Only tags and the order of children are covered so far.
2. After a tag rename: deleting it is refused, merging works, and the file can be reloaded. Renaming to "Total" is refused.
3. Merging a tag on a transaction with two refunds works, both before and after a reload.
4. A refund with the same time as its purchase, and a smaller UUID, can be saved and loaded. Opposite security transfers with the same time do not recurse.
5. Security statistics for an account that only received shares by transfer, with a known price, and for a future-dated transaction.
6. The A/B example in B11, and IRR for two security types in one account.
7. Cash flow with only the security account selected, and with a transfer of a foreign security.
8. Each failed edit in B10 leaves the serialized `RecordKeeper` unchanged.
9. Selling all shares of a security without a price leaves a zero balance, not NaN (B18).
