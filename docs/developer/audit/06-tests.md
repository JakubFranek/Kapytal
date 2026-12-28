# Audit 6: tests

2026-12-20, branch `refactor/chronological-key` at `800110d`. Updated 2026-12-23 for `refactor/transaction_state` at `36bde77`: all findings below are still open, and line numbers refer to that commit. Fixed findings have been removed, so some IDs are missing.

**Scope:** [tests/](../../../tests/): bugs in the tests, gaps that hide bugs in `src`, performance, code smells and elegance.

| Read | Files |
|---|---|
| In full or nearly | `conftest`, all of `test_assets/`, the three `test_record_keeper*` files, `json/`, `statistics/`, `utilities/`, `test_user_settings`, `test_cash_account`, `test_security_account`, `test_security`, `test_exchange_rate`, `test_account_group`, `test_category`, `test_cash_amount`; the payee, security, currency, account, type, UUID, datetime and cash amount filters; most view model tests |
| In part | `test_user_settings_class`, `test_cash_transaction`, `test_refund_transaction`, `test_security_transaction`, `test_cash_transfer`, `test_currency`, `test_attribute`; the specific tag, specific category, description and split tag filters |
| Not read | `test_security_transfer`; the multiple categories and tagless filters; three view model tests (`test_account_tree_model`, `test_checkable_category_tree_model`, `test_security_account_table_model`) |

**Method:** static reading only. No code or tests were run, and nothing was profiled or measured, including coverage. Source files and the installed Hypothesis package were read where needed to confirm a finding.

**Confidence**
- **Confirmed:** follows directly from the code.
- **Lead:** plausible; needs a run to confirm.

Effort: S = under half a day, M = 1-2 days, L = longer. "Audit 2" means [02-src-models.md](02-src-models.md).

## 1. Summary

The suite is broad: about 780 test functions, roughly 480 of them property-based. Validation of wrong types and values is covered very well. The weak point is the **assertions**: many tests execute the right lines but would still pass if the result were wrong. That is why several serious bugs from Audit 2 exist next to near-complete line coverage.

| ID | Finding | Confidence | Risk | Effort |
|---|---|---|---|---|
| B3 | Save/load tests mostly compare counts, so most lost or changed data passes | Confirmed | High | S-M |
| B4 | Six filter test files almost never test a match | Confirmed | High | S-M |
| B5 | Cash flow, net worth and quote code has no tests | Confirmed | High | M |
| B6 | Running balances are barely checked | Confirmed | Medium | S |
| B7 | Two view model tests check an empty model | Confirmed | Medium | S |
| B8 | Tests with a wrong, self-fulfilling or missing assertion | Confirmed | Medium | S |
| B9 | Tests share global state, depend on order and can point at the real settings file | Confirmed | Medium | S-M |
| B10 | Randomly failing tests | Confirmed | Low-Medium | S |
| B11 | `transaction_balances()` generates tuples instead of transactions | Confirmed | Low-Medium | S |
| B12 | Generated data leaves out important cases | Confirmed | Medium | S-M |

Section 3 lists smaller issues, section 4 performance and section 5 elegance. Section 6 suggests an order.

**On "almost 100% coverage of `src/models/`":** this cannot be right for the whole folder. `cashflow_stats.py`, `net_worth_stats.py` and `online_quotes/functions.py` are not referenced by any test. Together they are 622 of about 10,400 lines, or 6%.

## 2. Bugs

### B3. Save/load tests compare counts, not content

**Confirmed. Risk:** High. **Effort:** S-M.

| Test | What it checks |
|---|---|
| [Currencies and rates, L65](../../../tests/models/json/test_json_serdes.py#L65) | `decoded.currencies == decoded.currencies`, which is always true. Rates are compared by name only, not by history. |
| [Account groups, L88](../../../tests/models/json/test_json_serdes.py#L88); [accounts, L112](../../../tests/models/json/test_json_serdes.py#L112); [securities, L145](../../../tests/models/json/test_json_serdes.py#L145); [tags and payees, L166-L167](../../../tests/models/json/test_json_serdes.py#L166-L167); [categories, L190-L199](../../../tests/models/json/test_json_serdes.py#L190-L199) | Number of items |
| [Transactions, L279-L286](../../../tests/models/json/test_json_serdes.py#L279-L286) | Currencies and securities by equality, everything else by number |
| [User settings, L305-L319](../../../tests/models/json/test_json_serdes.py#L305-L319) | Default settings against defaults. Optional keys fall back to the same defaults, so it passes even if they are never saved. `transaction_table_column_order` is not checked. |

Two newer tests do compare content: tags on transfers and security transactions, and the order of children ([L369-L421](../../../tests/models/json/test_json_serdes.py#L369-L421)). They were added with the fixes for two serious bugs that the count-based tests had missed.

**Fix:** use their round-trip helper, `_save_and_load` ([L362-L366](../../../tests/models/json/test_json_serdes.py#L362-L366)), in all these tests, with two kinds of checks:

1. `decoded.serialize(...) == original.serialize(...)`. This is cheap and catches wrong order, rates, balances and descriptions.
2. Explicit checks on the loaded objects. Check 1 alone **cannot** catch a field that is never saved, because it is missing on both sides. Compare at least times, amounts, refund links, account balances and the tags of cash transactions.

Use data that differs from the defaults: a dividend, an exchange rate with several dates, prices, and settings where every value is changed.

### B4. Filter tests almost never test a match

**Confirmed. Risk:** High. **Effort:** S-M.

The filter and the transactions are generated independently. They therefore practically never have a payee, security, account, currency, tag or category in common:

- Securities, accounts and categories are compared by UUID. A newly generated one can **never** match.
- Payees and tags are random names, and currencies are random three-letter codes. A match is possible but very unlikely.

| File | Tests |
|---|---|
| [test_payee_filter.py](../../../tests/models/transaction_filters/test_payee_filter.py#L84-L139) | L84-L139 |
| [test_security_filter.py](../../../tests/models/transaction_filters/test_security_filter.py#L67-L124) | L67-L124 |
| [test_currency_filter.py](../../../tests/models/transaction_filters/test_currency_filter.py#L69-L126) | L69-L126 |
| [test_account_filter.py](../../../tests/models/transaction_filters/test_account_filter.py#L64-L121) | L64-L121 |
| [test_specific_tags_filter.py](../../../tests/models/transaction_filters/test_specific_tags_filter.py) | keep and discard tests |
| [test_specific_categories_filter.py](../../../tests/models/transaction_filters/test_specific_categories_filter.py) | keep and discard tests |

The tests with the fixed `transaction_list` have the same problem, because they still use a random filter. If `PayeeFilter` in KEEP mode rejected every cash transaction, these tests would almost certainly still pass.

The type filter has a smaller gap: [composites.py:577-592](../../../tests/models/test_assets/composites.py#L577-L592) leaves out `DIVIDEND`, so keeping or discarding dividends is never tested.

A second weakness is that `check_transaction` in each file is nearly a copy of the filter code. A wrong rule would be copied along with it.

**Fix:**
- For each filter, add two or three fixed examples with **written-out results**, for example: `PayeeFilter([payee_tesco], KEEP)` on `transaction_list` keeps exactly these items. This is the most valuable change.
- For the random tests, pick filter members from the generated transactions. [test_uuid_filter.py:75-80](../../../tests/models/transaction_filters/test_uuid_filter.py#L75-L80) already does this well.

### B5. Untested code in `src/models`

**Confirmed. Risk:** High. **Effort:** M.

| File | Lines | Known bugs |
|---|---:|---|
| [cashflow_stats.py](../../../src/models/statistics/cashflow_stats.py) | 400 | Audit 2, B8 |
| [net_worth_stats.py](../../../src/models/statistics/net_worth_stats.py) | 190 | Audit 2, B14 |
| [online_quotes/functions.py](../../../src/models/online_quotes/functions.py) | 32 | [Architecture map](00-architecture-map.md), H5 |


**Fix:** start with `calculate_cash_flow`: one account set with income, expense, refund, transfer in and out, a trade and a dividend, with written-out results. Also assert that start balance plus all flows equals the end balance. For quotes, replace the network call with a fake response.

### B6. Running balances are barely checked

**Confirmed. Risk:** Medium. **Effort:** S.

[test_get_balance](../../../tests/models/model_objects/test_cash_account.py#L159-L181) calculates every intermediate balance, but compares only the last one, which does not depend on order. Only [test_get_balance_after_transaction](../../../tests/models/model_objects/test_cash_account.py#L184-L201) checks intermediate balances, with two transactions that are added in time order.

`CashAccount.update` also has a special case for several transactions on one day ([cash_objects.py:270-274](../../../src/models/model_objects/cash_objects.py#L270-L274)). Random dates are spread over about 8,000 years, so this test practically never reaches it. Other tests do run it, but none of those read asks for a balance **by date** on such a day.

**Fix:** use the public methods:

```python
expected = account.initial_balance
for transaction in sorted(transactions, key=lambda t: t.chronological_key):
    expected += transaction.get_amount(account)
    assert account.get_balance_after_transaction(currency, transaction) == expected
```

Then add a fixed test with three transactions on one day and one on the next. Check the balance on the day before, on both days and after.

### B7. Two view model tests check an empty model

**Confirmed. Risk:** Medium. **Effort:** S.

- [test_transaction_table_model.py:30-36](../../../tests/view_models/test_transaction_table_model.py#L30-L36) creates a new `TransactionTableModel` but never calls `load_data`. The prepared `record_keeper` goes only to the presenter, not to the model being checked. The model has zero rows, so no cell is ever read.
- [test_transaction_table_proxy_model.py:27-29](../../../tests/view_models/test_transaction_table_proxy_model.py#L27-L29) checks a proxy without a source model.

This is the most important table in the app, and Audit 3 found bugs in it.

**Fix:** load data before checking, and connect the proxy to the loaded model. Add `assert model.rowCount() > 0` to every view model test to prevent this from happening again.

`qtmodeltester` checks only that a model follows Qt's rules, not that the cells are right. A few assertions on displayed text and sort values would add much more. Five view models have no test: `asset_type_tree_model`, `cash_flow_table_model`, `periodic_attribute_stats_table_model`, `periodic_category_stats_tree_model` and `quotes_update_table_model`. [test_category_tree_model.py:37](../../../tests/view_models/test_category_tree_model.py#L37) checks only the expense tree.

### B8. Wrong, self-fulfilling or missing assertions

**Confirmed. Risk:** Medium. **Effort:** S.

| Where | Problem |
|---|---|
| [test_record_keeper_remove_objects.py:261](../../../tests/models/test_record_keeper_remove_objects.py#L261) | `test_remove_payee` checks `tags`, not `payees`. It passes even if the payee is not removed. |
| [test_record_keeper_edit_objects.py:144-159](../../../tests/models/test_record_keeper_edit_objects.py#L144-L159) | The merge tests check only that the old tag or payee is gone, not that its transactions now use the new one. Merging a refunded tag fails in the app (Audit 2, B6). |
| [test_record_keeper_edit_objects.py:114-127](../../../tests/models/test_record_keeper_edit_objects.py#L114-L127) | Renaming is tested without any transaction. Renaming a used tag breaks lookups (Audit 2, B2). |
| [test_record_keeper_edit_objects.py:775-783](../../../tests/models/test_record_keeper_edit_objects.py#L775-L783) | The expected tag is read from the result itself, and the changed category amounts are not checked. |
| [test_record_keeper_edit_objects.py:697-706](../../../tests/models/test_record_keeper_edit_objects.py#L697-L706), [L786-L795](../../../tests/models/test_record_keeper_edit_objects.py#L786-L795), [L959-L967](../../../tests/models/test_record_keeper_edit_objects.py#L959-L967), [L1038-L1044](../../../tests/models/test_record_keeper_edit_objects.py#L1038-L1044) | No assertion. Check that nothing changed. |
| [test_record_keeper_edit_objects.py:328-331](../../../tests/models/test_record_keeper_edit_objects.py#L328-L331), [L458-L462](../../../tests/models/test_record_keeper_edit_objects.py#L458-L462), [L562-L563](../../../tests/models/test_record_keeper_edit_objects.py#L562-L563) | Seconds are ignored because cash accounts used to shift times. They no longer do. Compare exactly; this also protects the refactoring. |
| [test_account.py:20-28](../../../tests/models/base_classes/test_account.py#L20-L28) | Compares `__eq__` with a copy of its own rule. Use `assert account1 != account2`, then `==` after copying the UUID. |
| [test_security_stats.py:250](../../../tests/models/statistics/test_security_stats.py#L250), [L313](../../../tests/models/statistics/test_security_stats.py#L313) | `irr > 0` is too weak. The exact value is 0.2 (-1 a year ago, +1.2 today). |
| [test_datetime_filter.py:31-32](../../../tests/models/transaction_filters/test_datetime_filter.py#L31-L32) | The results of `start.replace(...)` and `end.replace(...)` are thrown away, so the test runs without a time zone. |
| [test_user_settings.py:53-70](../../../tests/models/user_settings/test_user_settings.py#L53-L70) | Checks only that the file exists, not that loading restores the values. |
| `test_eq_hash` in most filter files, for example [test_payee_filter.py:72-76](../../../tests/models/transaction_filters/test_payee_filter.py#L72-L76) | Two random filters are almost never equal unless both are off. Build two filters from the same members and assert equality. |

**General gap:** most edit tests that expect an error stop there and do not check that the data is unchanged afterwards. [test_edit_with_invalid_tag_changes_nothing](../../../tests/models/test_record_keeper_edit_objects.py#L1047-L1084) shows how to do it. Edits are known not to be all-or-nothing (Audit 2, B10).

**Tests that fix wrong behaviour in place:** [test_security_stats.py:190-213](../../../tests/models/statistics/test_security_stats.py#L190-L213) expects an error for future dates, which can quit the app (Audit 2, B7). Change it together with the fix.

### B9. Shared global state and order dependence

**Confirmed. Risk:** Medium. **Effort:** S-M.

| What leaks | Where | Effect |
|---|---|---|
| Path to the **real** user settings | Most view model tests call `constants.set_app_root_path`, which on Linux sets `settings_path` to `~/.config` ([constants.py:167](../../../src/utilities/constants.py#L167)) | No current test was seen to save. However, `TransactionsPresenter._save_column_order` calls `user_settings.save()` ([transactions_presenter.py:683-687](../../../src/presenters/widget/transactions_presenter.py#L683-L687)), so a future presenter test could overwrite the developer's own settings. |
| `app_root_path` | [test_attribute_table_model.py:46-47](../../../tests/view_models/test_attribute_table_model.py#L46-L47) | `test_tag_table_model` never sets it. Run alone, it fails with `AttributeError`. |
| Locale | [test_formatting.py:99](../../../tests/utilities/test_formatting.py#L99), [L108](../../../tests/utilities/test_formatting.py#L108), [L121](../../../tests/utilities/test_formatting.py#L121); [test_cash_amount.py:487](../../../tests/models/model_objects/test_cash_amount.py#L487), [L514](../../../tests/models/model_objects/test_cash_amount.py#L514); [test_user_settings_class.py:378](../../../tests/models/user_settings/test_user_settings_class.py#L378) | Never restored. [`test_..._no_locale_set`](../../../tests/models/user_settings/test_user_settings_class.py#L388-L389) sets nothing, and passes in a full run only because "C" is the last locale tried before it. If `en_US.UTF-8` is missing, the first two files fail instead of skipping. |
| JSON encoder, decoder and `settings` | [test_user_settings.py](../../../tests/models/user_settings/test_user_settings.py) | L17-L18 expect `None`, so the order matters. `settings_path` is left pointing to a deleted folder. |
| A folder inside the source tree | [test_user_settings.py:57-70](../../../tests/models/user_settings/test_user_settings.py#L57-L70), [test_user_settings_class.py:110-133](../../../tests/models/user_settings/test_user_settings_class.py#L110-L133), [L144-L155](../../../tests/models/user_settings/test_user_settings_class.py#L144-L155) | All three use the same `Test Directory` and delete it only on success. After one failure, the next test fails with `FileExistsError`. They cannot run in parallel. |

**Fix:** use pytest's own tools: `tmp_path` for folders and `monkeypatch.setattr` for globals. Add a small fixture in `conftest.py` that restores the locale, and an automatic one that always points `settings_path`, `backups_directory` and `logs_directory` to a temporary folder.

### B10. Randomly failing tests

**Confirmed. Risk:** Low-Medium. **Effort:** S.

**Creation time.** Three tests compare `datetime_created` with a start time, both cut to whole seconds, and expect less than one second between them: [test_transaction.py:37](../../../tests/models/base_classes/test_transaction.py#L37), [test_cash_transaction.py:124](../../../tests/models/model_objects/test_cash_transaction.py#L124) and [test_cash_transfer.py:80](../../../tests/models/model_objects/test_cash_transfer.py#L80). If the clock reaches a new second between the two readings, the difference is exactly one second and the test fails. Each test repeats this 100 times. `.seconds` is also the wrong attribute, because it ignores days.
**Fix:** `assert dt_start <= transaction.datetime_created <= datetime.now(tz)`.

**The reserved name "Total".** Hypothesis collects string constants from project code and uses a constant in about 5% of draws. `"total"` and `"Total"` are both in `src`, so they will be generated now and then. The constructors reject them, but these tests do not exclude them:

- [test_record_keeper.py:852-855](../../../tests/models/test_record_keeper.py#L852-L855): no guard
- [test_record_keeper.py:862-863](../../../tests/models/test_record_keeper.py#L862-L863): the guard comes after the call
- [test_record_keeper.py:430-431](../../../tests/models/test_record_keeper.py#L430-L431): excludes only "Total", not "total"
- [test_record_keeper.py:291](../../../tests/models/test_record_keeper.py#L291), [L336](../../../tests/models/test_record_keeper.py#L336), [L471-L474](../../../tests/models/test_record_keeper.py#L471-L474): no guard
- [test_category.py:12-14](../../../tests/models/model_objects/test_category.py#L12-L14), [L76-L82](../../../tests/models/model_objects/test_category.py#L76-L82), [L100](../../../tests/models/model_objects/test_category.py#L100): no guard

**Fix:** add an `attribute_names()` strategy that filters out the reserved word, use it everywhere and delete the scattered `assume` calls. Also test rejection with `"total"` and `"TOTAL"`, and by renaming (Audit 2, B3).

**Limits of the calendar (very rare).** Some tests add or subtract a day from an unlimited random date, which raises `OverflowError` at the extremes: [composites.py:353-358](../../../tests/models/test_assets/composites.py#L353-L358), [test_transaction_filter.py:116-122](../../../tests/models/transaction_filters/test_transaction_filter.py#L116-L122), [test_security.py:258](../../../tests/models/model_objects/test_security.py#L258). [composites.py:467](../../../tests/models/test_assets/composites.py#L467) and [test_record_keeper.py:744](../../../tests/models/test_record_keeper.py#L744) allow the year 1, where the new conversion to UTC in `chronological_key` can overflow.
**Fix:** one shared `datetimes()` strategy limited to, say, 1971-2100.

**Midnight (very rare).** The statistics tests read the date, and the tested code reads it again. A run across midnight can fail. Passing `today` as a parameter to the IRR functions would fix this and make the results repeatable.

### B11. `transaction_balances()` generates the wrong type

**Confirmed. Risk:** Low-Medium. **Effort:** S.

`transactions()` already returns a tuple of transactions, but it is wrapped in `st.lists(...)` again ([composites.py:569](../../../tests/models/test_assets/composites.py#L569), [test_transaction_balance.py:80](../../../tests/models/statistics/test_transaction_balance.py#L80)). `TransactionBalance` therefore receives a set of *tuples*. The tests pass because the class never looks inside. It is also needlessly slow: up to ten full transactions for every list item, twice per example in `test_add` and `test_sub`.

**Fix:** use `draw(transactions())` directly.

### B12. Important cases are never generated

**Confirmed. Risk:** Medium. **Effort:** S-M.

| Gap | Where |
|---|---|
| Cash and security transactions are always **in the future**. `MIN_DATETIME` is the import time plus one second and is the lower limit for every strategy. The two constants are also swapped: `MIN` is later than `MAX`, and `MAX_DATETIME` is never used outside its own file. | [constants.py:3-4](../../../tests/models/test_assets/constants.py#L3-L4) |
| Generated transactions practically never share a time or a day, which is where the known bugs are | [composites.py:154-161](../../../tests/models/test_assets/composites.py#L154-L161) |
| Currencies with **0 or 1 decimals**, such as JPY | [composites.py:274](../../../tests/models/test_assets/composites.py#L274) |
| Cash accounts never have a parent group | [composites.py:128-136](../../../tests/models/test_assets/composites.py#L128-L136) |
| The fixed `transaction_list` has no dividend and no income | [transaction_list.py:57-159](../../../tests/models/test_assets/transaction_list.py#L57-L159) |
| IRR and statistics with two security types, or with shares received only by transfer (Audit 2, B9 and B7) | [test_security_stats.py](../../../tests/models/statistics/test_security_stats.py) |

**Fix:** use fixed limits such as 2000-01-01 to 2100-01-01. Fixed limits also make saved failing examples easier to repeat. For ties, sometimes draw the time from a short list. The smallest amount must depend on the currency (`Decimal(10) ** -decimals`) before zero decimals can be allowed.

## 3. Smaller issues

| ID | Where | Issue | Risk | Effort |
|---|---|---|---|---|
| L1 | [conftest.py](../../../tests/conftest.py) | Three Hypothesis profiles are registered, but nothing loads or documents them. "default" equals the built-in value. They work only with `--hypothesis-profile=dev`. | Low | S |
| L2 | [pyproject.toml:19](../../../pyproject.toml#L19) | Coverage measures lines only. `branch = true` would have shown some of the gaps above. | Low | S |
| L3 | [test_refund_transaction.py:131-139](../../../tests/models/model_objects/test_refund_transaction.py#L131-L139), [L148-L156](../../../tests/models/model_objects/test_refund_transaction.py#L148-L156), [L164-L172](../../../tests/models/model_objects/test_refund_transaction.py#L164-L172), [L185-L193](../../../tests/models/model_objects/test_refund_transaction.py#L185-L193), [L205-L213](../../../tests/models/model_objects/test_refund_transaction.py#L205-L213) | `payee` is passed last instead of fifth. The tests pass only because another check fails first. Use keyword arguments. | Low | S |
| L4 | [test_exchange_rate.py:191-213](../../../tests/models/model_objects/test_exchange_rate.py#L191-L213) | Uses `datetime` objects where the app uses `date`. | Low | S |
| L5 | [test_security_transaction.py:705](../../../tests/models/model_objects/test_security_transaction.py#L705) | Transactions are created when the file is imported and then changed by the test. Pass the functions and call them inside. | Low | S |
| L6 | [test_calculations.py:22-32](../../../tests/models/utilities/test_calculations.py#L22-L32) | Both tests add transactions to the same module-level account. | Low | S |
| L7 | [test_category_stats.py:26](../../../tests/models/statistics/test_category_stats.py#L26), [L332](../../../tests/models/statistics/test_category_stats.py#L332) | Named `test_calculate_attribute_stats...` but test category statistics. | Low | S |
| L8 | [test_record_keeper_edit_objects.py:940](../../../tests/models/test_record_keeper_edit_objects.py#L940), [test_record_keeper_remove_objects.py:55](../../../tests/models/test_record_keeper_remove_objects.py#L55) | Misleading names: the first tests *transfers*; the second tests an account with *transactions*, not children. | Low | S |
| L9 | [test_security.py:368-371](../../../tests/models/model_objects/test_security.py#L368-L371), [test_type_filter.py:199-204](../../../tests/models/transaction_filters/test_type_filter.py#L199-L204) | Code that cannot run (`min_size=1`), and a list that is built but not used. | Low | S |
| L10 | [test_type_filter.py:186-193](../../../tests/models/transaction_filters/test_type_filter.py#L186-L193) | Discarding all types should simply be `== ()`. | Low | S |
| L11 | [test_security_account.py:242-255](../../../tests/models/model_objects/test_security_account.py#L242-L255) | Both halves check the same thing, as there is only one currency. | Low | S |
| L12 | [test_record_keeper.py:614](../../../tests/models/test_record_keeper.py#L614), [L631](../../../tests/models/test_record_keeper.py#L631), [L648](../../../tests/models/test_record_keeper.py#L648); [composites.py:534](../../../tests/models/test_assets/composites.py#L534), [L619](../../../tests/models/test_assets/composites.py#L619) | Wrong return types: tests marked `-> RecordKeeper`, `tuple[Transaction]` without `...`, and `AccountFilter` instead of `UUIDFilter`. | Low | S |
| L13 | [test_user_settings_class.py:392-396](../../../tests/models/user_settings/test_user_settings_class.py#L392-L396) | The "unsupported" test uses "C", which is supported. The fallback is therefore not tested here. | Low | S |
| L14 | `tests/models/` | No test asserts that `chronological_key` changes when the time changes, or that keys sort by time across time zones and consistently for equal times. | Low | S |

## 4. Performance

Nothing was measured. First run `pytest --durations=30` to see where the time goes.

### P1. Building whole transactions where one would do

**Risk:** none. **Effort:** M.

`transactions()` builds up to ten transactions. Each has its own accounts, currency, payee and up to five categories and tags. Forty-five filter tests use it with 100 examples each. For B4, a smaller strategy is both faster and better: create a few accounts, payees and securities once, then build transactions from those. They then also share members.

### P2. Full test data rebuilt for every example

**Risk:** none. **Effort:** S.

`get_preloaded_record_keeper()` runs once per example. Several tests only check an error that does not need the data, for example [test_get_currency_invalid_code_type](../../../tests/models/test_record_keeper.py#L533-L537). Use an empty `RecordKeeper()` there.

### P3. 100 examples for simple type checks

**Risk:** Low. **Effort:** S.

`everything_except(...)` is used in more than 100 places, usually for a single `isinstance` check. Ten examples are plenty. Reuse one settings object for these tests:

```python
type_check = settings(max_examples=10)


@type_check
@given(name=everything_except(str))
def test_name_invalid_type(name: Any) -> None: ...
```

For daily work, the existing "dev" profile already does this for the whole suite. It only needs to be documented (L1).

### P4. Coverage uses the slowest tracer

**Lead. Risk:** Low. **Effort:** S.

[pyproject.toml:21](../../../pyproject.toml#L21) sets `core = "pytrace"`, the tracer written in pure Python. If that was a workaround for an early Python 3.15 release, check whether `ctrace` or `sysmon` works now. This could speed up coverage runs a lot and does not affect normal runs.

### P5. Parallel runs

**Risk:** Low. **Effort:** S, after B9.

`pytest-xdist` would suit this suite, but only after B9, because of the shared folder and global state.

## 5. Code smells and elegance

### 5.1 Use fixtures for shared setup

**Effort:** M.

The suite defines no pytest fixtures of its own. Thirteen files import helpers from a *test* file, [test_record_keeper.py:915-1252](../../../tests/models/test_record_keeper.py#L915-L1252). Pytest loads that file once under its own name and once as `tests.models.test_record_keeper`, so it is executed twice.

- Move the helpers to `tests/models/test_assets/record_keepers.py`.
- In `tests/view_models/conftest.py`, add an automatic fixture for `set_app_root_path` and `icons.setup()`, and one for the parent widget. This removes several lines from most view model tests and fixes `test_tag_table_model`.

**Do not add `__init__.py` files to solve import problems.** `tests/models/json/` and `tests/models/statistics/` would then hide Python's own `json` and `statistics` modules, because pytest puts `tests/models` first in the import path. If needed, set `--import-mode=importlib` instead.

### 5.2 Shorter edit tests

**Effort:** S.

[test_record_keeper_edit_objects.py](../../../tests/models/test_record_keeper_edit_objects.py) repeats the same multi-line list about forty times to select transactions by type. `RecordKeeper` already offers `cash_transactions`, `cash_transfers`, `refund_transactions`, `security_transactions` and `security_transfers`:

```python
transfers = record_keeper.cash_transfers
record_keeper.edit_cash_transfers([t.uuid for t in transfers], description="TEST EDIT")
assert all(t.description == "TEST EDIT" for t in transfers)
```

Add `assert transfers` first, because the check passes on an empty list. This should remove 200-300 lines.

### 5.3 One shared test for all filters

**Effort:** M.

Fourteen filter files repeat largely the same tests: equality, other type, off, keep and discard, each with random and with fixed data. Put the common rules in one parametrized file:

- OFF keeps everything.
- The result keeps its order and contains only input items.
- `filter_transactions` agrees with `validate_transaction`.
- Filters with equal members are equal and have equal hashes.

Each filter file then keeps only its constructor checks and the fixed examples from B4. Note that "DISCARD is the opposite of KEEP" is **not** a general rule here: several filters pass unrelated transaction types in both modes.

### 5.4 Small builders for statistics tests

**Effort:** S-M.

[test_security_stats.py](../../../tests/models/statistics/test_security_stats.py) has 1,099 lines, mostly eight-argument `SecurityTransaction(...)` calls. Small `buy(...)`, `sell(...)` and `dividend(...)` helpers would put the numbers that matter on one line each.

[test_calculations.py](../../../tests/models/utilities/test_calculations.py) tests a `utilities` module that does not exist in `src/models`. Its functions are in `attribute_stats.py` and `category_stats.py`. Merge the tests into those files.

### 5.5 Keep the private access low

**Effort:** S per place.

Many tests set private fields, for example `filter_._mode`, `record_keeper._tags`, `account._securities_history` and `transaction._datetime`. This creates states the app cannot reach and hides bugs.

- Filters: create them with the right mode instead of changing `_mode`.
- Tags and payees: use `add_tag` and `add_payee`.
- Times: use `set_attributes(datetime_=...)`. The manual resets of `_chronological_key` then disappear.

### 5.6 What to keep

Property-based tests for `CashAmount` and `Currency`, exact numbers in the statistics tests, the hand-checked values in `test_cash_amount.py`, `match=` on most error checks, and the small concrete classes in `concrete_abcs.py`.

## 6. Suggested order

| Step | Work | Covers | Effort |
|---:|---|---|---|
| 1 | Check running balances | B6 | S |
| 2 | Correct the wrong and missing assertions | B8 | S |
| 3 | Real round-trip tests | B3 | S-M |
| 4 | Fixed examples for every filter | B4 | S-M |
| 5 | Fixtures for paths, locale and Qt; load data in the empty view model tests | B7, B9, 5.1 | S-M |
| 6 | Cash flow and net worth tests | B5 | M |
| 7 | Clean up the strategies | B10-B12, P1 | M |
| 8 | Remove repetition | 5.2-5.5 | M |

The tests from step 6 will probably fail at first, because they cover known bugs. Write each test together with its fix, or mark it with `@pytest.mark.xfail(strict=True)`, which reports when the bug is gone.
