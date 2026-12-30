# Audit 6: tests

2026-12-20, branch `refactor/chronological-key` at `800110d`. Updated 2026-12-30 after steps 2.1 to 2.11 and phase 3 of the [plan](07-plan.md), `develop` at `45a223f`; line numbers refer to that commit. Fixed findings have been removed, so some IDs and step numbers are missing.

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

**All findings with a risk above Low were fixed in phases 2 and 3** (B4 to B12): the filters are tested with transactions that match, running balances and the contents of all view models are checked, cash flow, net worth and quotes have tests, and the causes of random failures are gone.

What is left are small issues (section 3), speed (section 4) and repetition (section 5). None of it hides bugs, so all of it is optional.

The suite now has about 940 test functions. Tests of bugs that are not fixed yet are marked with `xfail(strict=True)` and the ID of the finding; the [plan](07-plan.md) lists them.

## 3. Smaller issues

| ID | Where | Issue | Risk | Effort |
|---|---|---|---|---|
| L1 | [conftest.py](../../../tests/conftest.py) | Three Hypothesis profiles are registered, but nothing loads or documents them. "default" equals the built-in value. They work only with `--hypothesis-profile=dev`. | Low | S |
| L3 | [test_refund_transaction.py:131-139](../../../tests/models/model_objects/test_refund_transaction.py#L131-L139), [L148-L156](../../../tests/models/model_objects/test_refund_transaction.py#L148-L156), [L164-L172](../../../tests/models/model_objects/test_refund_transaction.py#L164-L172), [L185-L193](../../../tests/models/model_objects/test_refund_transaction.py#L185-L193), [L205-L213](../../../tests/models/model_objects/test_refund_transaction.py#L205-L213) | `payee` is passed last instead of fifth. The tests pass only because another check fails first. Use keyword arguments. | Low | S |
| L4 | [test_exchange_rate.py:191-213](../../../tests/models/model_objects/test_exchange_rate.py#L191-L213) | Uses `datetime` objects where the app uses `date`. | Low | S |
| L5 | [test_security_transaction.py:706](../../../tests/models/model_objects/test_security_transaction.py#L706) | Transactions are created when the file is imported and then changed by the test. Pass the functions and call them inside. | Low | S |
| L6 | [test_calculations.py:22-32](../../../tests/models/utilities/test_calculations.py#L22-L32) | Both tests add transactions to the same module-level account. | Low | S |
| L7 | [test_category_stats.py:26](../../../tests/models/statistics/test_category_stats.py#L26), [L332](../../../tests/models/statistics/test_category_stats.py#L332) | Named `test_calculate_attribute_stats...` but test category statistics. | Low | S |
| L8 | [test_record_keeper_edit_objects.py:1159](../../../tests/models/test_record_keeper_edit_objects.py#L1159), [test_record_keeper_remove_objects.py:55](../../../tests/models/test_record_keeper_remove_objects.py#L55) | Misleading names: the first tests *transfers*; the second tests an account with *transactions*, not children. | Low | S |
| L9 | [test_security.py:368-371](../../../tests/models/model_objects/test_security.py#L368-L371), [test_type_filter.py:199-204](../../../tests/models/transaction_filters/test_type_filter.py#L199-L204) | Code that cannot run (`min_size=1`), and a list that is built but not used. | Low | S |
| L11 | [test_security_account.py:242-255](../../../tests/models/model_objects/test_security_account.py#L242-L255) | Both halves check the same thing, as there is only one currency. | Low | S |
| L12 | [test_record_keeper.py:608](../../../tests/models/test_record_keeper.py#L608), [L625](../../../tests/models/test_record_keeper.py#L625), [L642](../../../tests/models/test_record_keeper.py#L642); [composites.py:630](../../../tests/models/test_assets/composites.py#L630) | Wrong return types: tests marked `-> RecordKeeper`, and `AccountFilter` instead of `UUIDFilter`. | Low | S |
| L14 | `tests/models/` | No test asserts that `chronological_key` changes when the time changes, or that keys sort by time across time zones and consistently for equal times. | Low | S |

## 4. Performance

Only P5 was measured. First run `pytest --durations=30` to see where the time goes.

### P1. Building whole transactions where one would do

**Risk:** none. **Effort:** M.

`transactions()` builds up to ten transactions. Each has its own accounts, currency, payee and up to five categories and tags. Most filter tests use it with 100 examples each. A smaller strategy is faster: create a few accounts, payees and securities once, then build transactions from those.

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

### P5. Parallel runs

**Risk:** Low. **Effort:** S.

[pytest_parallel.sh](../../../.claude/pytest_parallel.sh) runs one pytest process per test file and needs about 20 s instead of 2 minutes. It does not work with `--cov`. `pytest-xdist` would do the same without a script. Shared folders and global state, which stood in its way, were removed in step 3.5. It has not been tried yet.

## 5. Code smells and elegance

### 5.1 Move helpers out of a test file

**Effort:** S.

Fourteen files import helpers from a *test* file, [test_record_keeper.py:906-1243](../../../tests/models/test_record_keeper.py#L906-L1243). Pytest loads that file once under its own name and once as `tests.models.test_record_keeper`, so it is executed twice. Move the helpers to `tests/models/test_assets/record_keepers.py`.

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

The filter files repeat largely the same tests: other type, off, keep and discard. The random keep and discard tests also compare with `check_transaction`, which in each file is nearly a copy of the filter code, so a wrong rule would be copied along with it. Equality was already moved to [test_filter_equality.py](../../../tests/models/transaction_filters/test_filter_equality.py). Put the other common rules there too:

- OFF keeps everything.
- The result keeps its order and contains only input items.
- `filter_transactions` agrees with `validate_transaction`.

Each filter file then keeps only its constructor checks and the fixed examples with written-out results. Note that "DISCARD is the opposite of KEEP" is **not** a general rule here: several filters pass unrelated transaction types in both modes.

### 5.4 Small builders for statistics tests

**Effort:** S-M.

[test_security_stats.py](../../../tests/models/statistics/test_security_stats.py) has 1,285 lines, mostly eight-argument `SecurityTransaction(...)` calls. Small `buy(...)`, `sell(...)` and `dividend(...)` helpers would put the numbers that matter on one line each.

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

Nothing here is urgent. Do 5.1 first, because it is mechanical and other clean-ups build on it. Do 5.2 to 5.5 when you are already working in the file.
