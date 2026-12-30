# Audit 3: src/view_models

2026-12-19, branch `refactor/chronological-key` at `800110d`. Updated 2026-12-30 after steps 2.1 to 2.11 and phase 3 of the [plan](07-plan.md), `develop` at `45a223f`; line numbers refer to that commit. Fixed findings have been removed, so some IDs are missing.

**Scope:** [src/view_models/](../../../src/view_models/), mainly the transaction table, its filter proxy and the account tree. The other models were read more quickly. This covers most of backlog item 8 of the [architecture map](00-architecture-map.md).

**Method:** static reading only, except for B11, which was reproduced. No other code or tests were run and nothing was profiled. Presenters were read where needed, to check whether a bug can be reached from the UI.

**Confidence**
- **Confirmed:** follows directly from the project's code.
- **Confirmed (Qt):** the project side is clear, but the result also depends on Qt behaviour that I know from memory and did not check for 6.12.1.
- **Lead:** plausible; needs a runtime check before fixing.

Effort: S = under half a day, M = 1-2 days, L = longer.

"Quits the app" means that an exception reaches `handle_uncaught_exception` ([handle_exception.py:11](../../../src/views/utilities/handle_exception.py#L11)), which closes the app **without saving**.

## 1. Summary

| ID | Finding | Confidence | Risk | Effort |
|---|---|---|---|---|
| B6 | An account group can show an outdated native balance | Confirmed | Medium | S |
| B7 | "Select all accounts below" also selects accounts in other groups | Confirmed | Medium | S |
| B8 | Dividend columns are never shown in the securities overview | Confirmed | Medium | S |
| B9 | The category report quits the app if subcategories cancel out | Confirmed | Medium | S |
| B10 | Edited values do not move to their new sort position | Confirmed (Qt) | Medium | S-M |
| B11 | The row header of the annual cash flow report cuts off "Average" | Confirmed (reproduced) | Low | S |

Section 4 lists smaller bugs, section 5 performance and section 6 elegance.

The crashes when sorting, selecting and changing accounts were fixed in phase 2. B6 to B9 already have tests, which are marked as expected failures.

## 3. Bugs

### B6. Account group shows an outdated native balance

**Confirmed. Risk:** Medium (wrong number shown). **Effort:** S.

When `sync_nodes` updates an existing node, it sets `balance_native` only if the item has a single currency ([account_tree_model.py:172-177](../../../src/view_models/account_tree_model.py#L172-L177)). There is no `else`, unlike the branch for new nodes (L153-L154).

A group that held only EUR and then receives a USD account keeps showing its last EUR balance until the file is reloaded.

**Fix:** see 6.2, which removes the duplicated branch.

### B7. "Select all accounts below" selects accounts in other groups

**Confirmed. Risk:** Medium. **Effort:** S.

The check is `parent_node.path in node.path`, a substring test. Using it on a group named `Bank` also selects accounts under `Old Bank` or `Savings/Bank 2`.

It occurs four times: [account_tree_model.py:591](../../../src/view_models/account_tree_model.py#L591), [L599](../../../src/view_models/account_tree_model.py#L599), [checkable_account_tree_model.py:284](../../../src/view_models/checkable_account_tree_model.py#L284), [L294](../../../src/view_models/checkable_account_tree_model.py#L294).

**Fix:** walk `parent_node.children` recursively. No path comparison is needed. One method that takes the account type can replace both in each model.

### B8. Dividend columns are never shown in the securities overview

**Confirmed. Risk:** Medium. **Effort:** S.

`show_dividend_amounts` looks for `SecurityStats` in `self._data` ([securities_overview_tree_model.py:554-562](../../../src/view_models/securities_overview_tree_model.py#L554-L562)). That tuple holds only `TotalSecurityStats`, the security types and the total ([security_stats.py:64-67](../../../src/models/statistics/security_stats.py#L64-L67)). The method always returns `False`, so `_update_overview_columns` always hides the four dividend columns ([security_form_presenter.py:682](../../../src/presenters/form/security_form_presenter.py#L682)).

**Fix:** look one level lower, at `total.security_stats`. NaN averages also need to be excluded, as `NaN != 0` is `True`.

### B9. The category report quits the app if subcategories cancel out

**Confirmed. Risk:** Medium (rare). **Effort:** S.

Categories whose balance is zero in every period are skipped ([periodic_category_stats_tree_model.py:98-99](../../../src/view_models/periodic_category_stats_tree_model.py#L98-L99)). A parent's balance includes its children. If `A/X` has +100 and `A/Y` has -100 in the same period, `A` is skipped but its children are not. Looking up the parent row then raises `ValueError` ([L111](../../../src/view_models/periodic_category_stats_tree_model.py#L111)), which is not caught. This mostly concerns dual-purpose categories.

**Fix:** skip a category only if it has no transactions in any period.

### B10. Edited values do not move to their new sort position

**Confirmed (Qt). Risk:** Medium. **Effort:** S-M.

Proxies re-sort a row only if `dataChanged` covers the sorted column. Several places report too little or nothing:

| Where | Problem |
|---|---|
| [transaction_table_model.py:661-665](../../../src/view_models/transaction_table_model.py#L661-L665) | Reports only column 0. After an amount is edited, a table sorted by amount keeps its old order. |
| Same | An edit changes the Balance of all later rows, but only the edited rows are reported. |
| [account_tree_presenter.py:95-112](../../../src/presenters/widget/account_tree_presenter.py#L95-L112) | Balances are replaced without any signal, so a tree sorted by balance becomes outdated. |
| [transaction_table_model.py:89-91](../../../src/view_models/transaction_table_model.py#L89-L91), [101-103](../../../src/view_models/transaction_table_model.py#L101-L103) | Changing the base currency or the checked accounts changes values without a signal. |
| [security_form_presenter.py:357](../../../src/presenters/form/security_form_presenter.py#L357) | Editing an existing price replaces the data without a signal. |

The screen often looks right anyway, because `refresh_view` repaints it. Only the order is wrong.

**Fix:** report the whole row, from column 0 to `columnCount() - 1`. For the Balance column, re-sort the proxy after an edit if it is the sorted column.

### B11. The row header of the annual cash flow report cuts off "Average"

**Confirmed (reproduced). Risk:** Low (display only). **Effort:** S. Found by the author ([known-issues.md](known-issues.md)).

`overline_font = QFont()` is created when the module is imported ([cash_flow_table_model.py:14](../../../src/view_models/cash_flow_table_model.py#L14)). That is before `QApplication` exists, so the font has no family and no size. `headerData` returns it for the "Average" row ([L75-L80](../../../src/view_models/cash_flow_table_model.py#L75-L80)), and Qt measures the word as 4 pixels wide instead of about 53. The header becomes only as wide as the years. The monthly report hides the problem, because "Mar 2026" is wider than "Average".

The same pattern is in [periodic_attribute_stats_table_model.py:18-24](../../../src/view_models/periodic_attribute_stats_table_model.py#L18-L24), [periodic_category_stats_tree_model.py:18-24](../../../src/view_models/periodic_category_stats_tree_model.py#L18-L24), [checkable_category_tree_model.py:11](../../../src/view_models/checkable_category_tree_model.py#L11), [securities_overview_tree_model.py:333](../../../src/view_models/securities_overview_tree_model.py#L333) and [constants.py:5](../../../src/views/constants.py#L5). Whether anything is cut off there was not checked.

**Fix:** create the fonts after `QApplication` exists, for example in the `__init__` of the model. With a font copied from the header, the header was wide enough (58 pixels). Fix all places the same way.

**Test:** in the annual report, the vertical header is at least as wide as the word "Average" in the header's font.

## 4. Smaller issues

| ID | Where | Issue | Risk | Effort |
|---|---|---|---|---|
| L2 | [account_tree_model.py:217-229](../../../src/view_models/account_tree_model.py#L217-L229) | Group check boxes are not recalculated when accounts are added, moved or removed. A new (checked) account in an unchecked group leaves the group unchecked. | Low-Medium | S |
| L3 | [account_tree_model.py:387](../../../src/view_models/account_tree_model.py#L387) | `isExpanded` gets a source index, but the view uses the proxy, so the open folder icon never appears. [checkable_account_tree_model.py:222](../../../src/view_models/checkable_account_tree_model.py#L222) does it correctly with `mapFromSource`. | Low | S |
| L4 | [periodic_category_stats_tree_model.py:320](../../../src/view_models/periodic_category_stats_tree_model.py#L320), [L348](../../../src/view_models/periodic_category_stats_tree_model.py#L348) | Total rows are recognised by row number without checking the level. A subcategory with the same number under its parent gets a "Σ" and bold text. Store `is_total` on `RowObject`. | Low | S |
| L5 | [transactions_presenter.py:259](../../../src/presenters/widget/transactions_presenter.py#L259) | Search covers hidden columns, including UUID and creation time. Searching "12" matches many unrelated rows. | Medium | S-M, see P2 |
| L6 | [transaction_table_form_presenter.py:152-157](../../../src/presenters/form/transaction_table_form_presenter.py#L152-L157) | The native amount column ignores security transactions; the main table includes them. A list with only foreign buys hides it. | Low | S |
| L8 | [category_form_presenter.py:191](../../../src/presenters/form/category_form_presenter.py#L191) | Decides whether to move using the *requested* index; the account dialogs use the actual one. If they differ, `beginMoveRows` can refuse the move, but `endMoveRows` still runs. Its return value is never checked. | Low | S |
| L9 | [checkable_list_model.py:83-99](../../../src/view_models/checkable_list_model.py#L83-L99), [quotes_update_table_model.py:127](../../../src/view_models/quotes_update_table_model.py#L127) | `setData` changes a check box without emitting `dataChanged`, which Qt requires. | Low | S |
| L11 | Most models | `parent: QModelIndex = ...` really passes `Ellipsis`, so `rowCount()` without arguments fails in the tree models. Use `parent: QModelIndex = QModelIndex()`. | Low | S |
| L12 | [type_filter_presenter.py:79](../../../src/presenters/form/transaction_filter/type_filter_presenter.py#L79) | Passes `(name, icon)` pairs as checked items instead of names. Harmless today, because the default filter overwrites it. | Low | S |

## 5. Performance

Costs are estimated from the code for 100,000 transactions. Measure before and after; `snakeviz` is already a development dependency.

| ID | Finding | Gain | Effort |
|---|---|---|---|
| P2 | Each key typed in the search box reads up to 17 columns of every row | High | S, then M |
| P3 | Sorting recalculates sort values on every comparison | High | S-M |
| P4 | Finding a transaction's row is a linear search | Medium | S |
| P5 | Deleting many transactions is quadratic | Medium | M |
| P6 | Every edit or filter change builds the full list of visible transactions | Medium | S |
| P7 | Adding or editing a refund refreshes everything twice | Medium | S |
| P8 | The checkable models do quadratic work on every data change | Low-Medium | S |
| P9 | Transfers raise and catch an exception for every amount cell | Low-Medium | S |

### P2. Search

`setFilterKeyColumn(-1)` makes Qt call the Python `data()` for each column until one matches. A search with few matches costs about 1.7 million calls **per typed character**, because there is no delay ([transaction_table_widget.py:360](../../../src/views/widgets/transaction_table_widget.py#L360)).

1. **S:** wait about 250 ms after the last key with a single-shot `QTimer`. This has the best ratio of gain to effort.
2. **M:** move the search into `TransactionTableProxyModel`, whose `filterAcceptsRow` is already in Python. Check the transaction filter first, then search only the visible columns. This removes one of the two proxies and fixes L5.

### P3. Sorting

Sorting 100,000 rows takes roughly 1.7 million comparisons, each with two `data()` calls. Amounts, balances and normalized text are recalculated every time.

**Fix:** calculate each column's sort values once and let `data()` look them up:

```python
def _get_sort_key(self, row: int, column: int) -> float | str:
    keys = self._sort_keys.get(column)
    if keys is None:
        keys = [self._get_user_role_data(t, column) for t in self._transactions]
        self._sort_keys[column] = keys
    return keys[row]
```

Clear `_sort_keys` in `load_data`, `emit_data_changed_for_uuids` and the `base_currency` and `valid_accounts` setters. Also clear it wherever related data changes, such as payee names, category paths and exchange rates. `MainPresenter._data_changed` is the natural place.

If this is not enough, sort `_transactions` in Python with `sorted(key=...)` and reset the model, as the comment in `_sort_indicator_changed` suggests. Try the cache first; it is a much smaller change.

### P4. Row lookup

`get_index_from_item` uses `tuple.index` ([transaction_table_model.py:240](../../../src/view_models/transaction_table_model.py#L240)), which calls the Python `__eq__` for each row. Editing 1,000 transactions can mean up to 100 million comparisons.

**Fix:** build a `{uuid: row}` dictionary on first use and clear it in `load_data`.

### P5. Deleting many transactions

Each deleted row triggers a linear lookup, new copies of the transaction list and a selection update ([transactions_presenter.py:440-456](../../../src/presenters/widget/transactions_presenter.py#L440-L456)). The selection update processes all rows that are still selected.

**Fix:** for more than a few transactions, delete them all from `RecordKeeper`, then reset the model once. P4 already helps, so do it first.

### P6. Visible transactions

`_update_table_columns` ([transactions_presenter.py:194](../../../src/presenters/widget/transactions_presenter.py#L194)) stops early once it knows which columns to show, but `get_visible_items` has already mapped every row.

**Fix:** add an `iter_visible_items()` generator and let `get_visible_items` return `tuple(self.iter_visible_items())`.

### P7. Double refund refresh

The refund presenter is in `_transaction_dialog_presenters`, so the loop connects it ([transactions_presenter.py:396-401](../../../src/presenters/widget/transactions_presenter.py#L396-L401)). It is then connected again at [L407-L412](../../../src/presenters/widget/transactions_presenter.py#L407-L412). **Fix:** delete the second block.

### P8. Checkable models

These are reloaded after every data change through `update_filter_models` (P2 in the architecture map).

- `sync_nodes` searches a list for each item and its parent ([checkable_account_tree_model.py:72-106](../../../src/view_models/checkable_account_tree_model.py#L72-L106), [checkable_category_tree_model.py:102-127](../../../src/view_models/checkable_category_tree_model.py#L102-L127)). Use a dictionary keyed by UUID, as `AccountTreeModel` does.
- Each check box change looks up its node by path. Pass the node itself (6.3).
- `CheckableListModel` tests `item in self._checked_items` on a list. A set is better.

### P9. Exceptions as normal flow

`_get_transaction_amount_string` calls `get_amount()` and treats any exception as "this is a transfer" ([transaction_table_model.py:565-568](../../../src/view_models/transaction_table_model.py#L565-L568)). This is slow, and it would also hide real errors. **Fix:** check `isinstance(transaction, CashTransfer | SecurityTransfer)` first.

### The filter proxy

[transaction_table_proxy_model.py](../../../src/view_models/proxy_models/transaction_table_proxy_model.py) is small and correct. Its cost is in `TransactionFilter.validate_transaction` ([transaction_filter.py:170-173](../../../src/models/transaction_filters/transaction_filter.py#L170-L173)), which now stops at the first filter that rejects the transaction and skips everything if no filter is active.

**Not worth changing now:** the `if column == ...` chains in `data()`. They add some cost per cell, but P2 and P3 matter far more.

## 6. Elegance and code smells

### 6.1 Shared tree code

`index`, `parent`, `rowCount` and `columnCount` are nearly identical in five models: account, category, both checkable trees and periodic categories. `AssetTypeTreeModel` is very close. A small base class could hold them:

```python
class BaseTreeModel(QAbstractItemModel):
    """Tree of nodes that have `parent` and `children` attributes."""

    COLUMN_COUNT: int
    _root_nodes: Sequence[Any]
```

Add `_create_node_index(node, column=0)`, which replaces the repeated "find the row in the parent or root" blocks. This would remove roughly 200 lines, and L11 would be fixed once. `SecuritiesOverviewTreeModel` has a different structure and should stay separate. Risk: Low-Medium. Effort: M.

### 6.2 `sync_nodes` in the account tree

[account_tree_model.py:130-188](../../../src/view_models/account_tree_model.py#L130-L188) writes the balance logic twice, which caused B6. Calculate first, then create or update:

```python
for item in items:
    balance_base, balance_native = _get_balances(item, base_currency)
    node = nodes.get(item.uuid)
    if node is None:
        node = AccountTreeNode(item.uuid, type(item))
        nodes[item.uuid] = node
    node.name = item.name
    node.path = item.path
    node.balance_base = balance_base
    node.balance_native = balance_native
    node.parent = nodes[item.parent.uuid] if item.parent is not None else None
    node.children = []
    if node.parent is not None:
        node.parent.children.append(node)
```

`get_node` becomes `nodes.get(...)`. Cash accounts always have a currency, so the three-part `isinstance` test becomes `item.currency is not None`. Risk: Low. Effort: S.

### 6.3 Check state notifications

Each account node has its own `Event`. It sends the UUID as text, which the model turns back into a `UUID` to look up the node that sent it ([account_tree_model.py:109](../../../src/view_models/account_tree_model.py#L109), [L602-L614](../../../src/view_models/account_tree_model.py#L602-L614)). Pass the node itself and connect `self._node_check_state_changed` without the lambda.

`set_check_state_all` and `set_selected_check_state` bypass this and rely on the presenter to repaint (L564-L584). `convert_bool_to_checkstate` is copied into three files. Risk: Low. Effort: S.

### 6.4 `pre_...` / `post_...` pairs

If anything fails between the two calls, the model stays in an unfinished state. A context manager makes this safe and shorter:

```python
with model.removing_item(item):
    self._load_model_data()
```

Code that notifies others must stay outside the block, as in [account_tree_presenter.py:151-154](../../../src/presenters/widget/account_tree_presenter.py#L151-L154). Start with the account tree. Risk: Low. Effort: M for all models.

### 6.5 Repeated type checks in the transaction table

The From and To columns repeat the same `isinstance` ladder for text and icons ([transaction_table_model.py:254-279](../../../src/view_models/transaction_table_model.py#L254-L279), [L332-L361](../../../src/view_models/transaction_table_model.py#L332-L361)). One helper can replace all four:

```python
def _get_endpoints(
    transaction: Transaction,
) -> tuple[Account | Attribute, Account | Attribute]:
    """Returns the source and the destination of the Transaction."""
```

Text is then `.name` for a payee and `.path` for an account, and the icon depends on the endpoint's type. Risk: Low. Effort: S.

### 6.6 Dead code and small clean-ups

All Low risk, S effort.

- [transaction_table_model.py](../../../src/view_models/transaction_table_model.py): `SHARES_SIGNIFICANT_DIGITS` (L60), `_get_transaction_account` (L490), `_get_transfer_account` (L496) and `_get_transaction_payee` (L504) are unused.
- `_get_transaction_shares` and `_get_transaction_shares_string` have two identical branches each (L518-L534).
- `load_data` carries a FIXME about sorted input (L105). Sorted input only speeds up the first sort; results do not depend on it. Say so in the docstring and drop the FIXME.
- `except ConversionFactorNotFoundError` around `value_normalized` can never trigger ([account_tree_model.py:444-447](../../../src/view_models/account_tree_model.py#L444-L447)).
- `columnCount` caches its result with `hasattr` in many models. `len()` is already fast, so return it directly. In the periodic category and attribute models the cache would also become wrong if a model were loaded twice.
- `SecuritiesOverviewTreeModel._get_sort_data` formats the display text twice just to test whether it is empty ([L484-L497](../../../src/view_models/securities_overview_tree_model.py#L484-L497)).
- `_get_numerical_attribute` is a `match` of about 80 lines ([L628](../../../src/view_models/securities_overview_tree_model.py#L628)). A `{column: "attribute_name"}` dictionary with `getattr` says the same in half the space.
- `load_single_data` calls `QApplication.processEvents()` inside a model ([quotes_update_table_model.py:63](../../../src/view_models/quotes_update_table_model.py#L63)). This belongs in the presenter.
- `TransactionsPresenter.reapply_sort` is unused ([transactions_presenter.py:167](../../../src/presenters/widget/transactions_presenter.py#L167)).

## 7. Suggested order

1. **B6-B9, B11, L2-L4:** independent small fixes. Do B6 through 6.2.
2. **P2 (delay), P4, P6, P7, P9:** small speed-ups. Measure, then decide on P3 and the single proxy.
3. **B10:** together with P3, as both change `emit_data_changed_for_uuids`.
4. **6.1 and 6.4:** last. The contents and the `index()` of all models are now tested, so the behaviour is protected.
