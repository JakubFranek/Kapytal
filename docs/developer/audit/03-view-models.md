# Audit 3: src/view_models

2026-12-19, branch `refactor/chronological-key` at `800110d`. Updated 2026-12-23 for `refactor/transaction_state` at `36bde77`: all findings below are still open, and line numbers refer to that commit.

**Scope:** [src/view_models/](../../../src/view_models/), mainly the transaction table, its filter proxy and the account tree. The other models were read more quickly. This covers most of backlog item 8 of the [architecture map](00-architecture-map.md).

**Method:** static reading only. No code or tests were run and nothing was profiled. Presenters were read where needed, to check whether a bug can be reached from the UI.

**Confidence**
- **Confirmed:** follows directly from the project's code.
- **Confirmed (Qt):** the project side is clear, but the result also depends on Qt behaviour that I know from memory and did not check for 6.12.1.
- **Lead:** plausible; needs a runtime check before fixing.

Effort: S = under half a day, M = 1-2 days, L = longer.

"Quits the app" means that an exception reaches `handle_uncaught_exception` ([handle_exception.py:10](../../../src/views/utilities/handle_exception.py#L10)), which closes the app **without saving**.

## 1. Summary

| ID | Finding | Confidence | Risk | Effort |
|---|---|---|---|---|
| B1 | Hiding the Date column breaks selection; edit or delete then quits the app | Confirmed (Qt) | High | S |
| B2 | Sorting by Balance quits the app unless exactly one cash account is checked | Confirmed | High | S |
| B3 | Sorting by base amount quits the app if an exchange rate is missing | Confirmed | High | S |
| B4 | Account changes process UI events while the tree model is half updated | Lead | High | S-M |
| B5 | Sorting by Shares or Price per Share gives a wrong order | Confirmed | Medium | S |
| B6 | An account group can show an outdated native balance | Confirmed | Medium | S |
| B7 | "Select all accounts below" also selects accounts in other groups | Confirmed | Medium | S |
| B8 | Dividend columns are never shown in the securities overview | Confirmed | Medium | S |
| B9 | The category report quits the app if subcategories cancel out | Confirmed | Medium | S |
| B10 | Edited values do not move to their new sort position | Confirmed (Qt) | Medium | S-M |

Section 4 lists smaller bugs, section 5 performance and section 6 elegance.

**Start with B1-B3.** Each is a fix of a few lines for a crash that can lose unsaved work. The B1 fix also removes the most wasteful code in the table (P1).

## 3. Bugs

### B1. Hiding the Date column breaks selection

**Confirmed (Qt). Risk:** High. **Effort:** S.

`get_selected_items` ([transaction_table_model.py:216-223](../../../src/view_models/transaction_table_model.py#L216-L223)) keeps only indexes with `column() == 0`, the Date column. `QTableView.selectedIndexes()` leaves out hidden columns, and the header menu lets the user hide Date. The selection then always looks empty.

The actions stay enabled, because `set_actions` uses the selection *model*, which includes hidden columns ([transaction_table_widget.py:195](../../../src/views/widgets/transaction_table_widget.py#L195)). As a result:

- Double-click or Edit raises `InvalidOperationError` ([transactions_presenter.py:483](../../../src/presenters/widget/transactions_presenter.py#L483)).
- Delete raises `ValueError` ([L429](../../../src/presenters/widget/transactions_presenter.py#L429)).
- Neither is caught, so both quit the app.

**Fix** (also solves P1):

```python
indexes = self._view.selectionModel().selectedRows()
```

### B2. Sorting by Balance quits the app

**Confirmed. Risk:** High. **Effort:** S.

When there is no balance to show, `_get_account_balance` returns `CashAmount("-inf", ...)` ([transaction_table_model.py:638-651](../../../src/view_models/transaction_table_model.py#L638-L651)). The sort code then reads `value_normalized` ([L399-L401](../../../src/view_models/transaction_table_model.py#L399-L401)), which handles NaN but not infinity: `get_decimal_exponent` raises `TypeError` ([currency_objects.py:489-500](../../../src/models/model_objects/currency_objects.py#L489-L500), [number_utils.py:4-8](../../../src/utilities/number_utils.py#L4-L8)).

**Likely way to hit it:** check a single cash account, sort by Balance, then check a second account. The column is hidden automatically, but the proxy still sorts by it.

**Fix:** let `_get_account_balance` return `CashAmount | None`. Return `float("-inf")` for sorting, `""` for display and no colour when it is `None`. `_get_account_balance_string` can then reuse it instead of repeating the same conditions (L653-L667).

### B3. Sorting by base amount quits the app if a rate is missing

**Confirmed. Risk:** High. **Effort:** S.

The displayed text handles `ConversionFactorNotFoundError` and shows "Error!" ([transaction_table_model.py:566-572](../../../src/view_models/transaction_table_model.py#L566-L572)). The sort value does the same conversion without handling it ([L589-L592](../../../src/view_models/transaction_table_model.py#L589-L592)).

**Fix:** catch the same exception and return `float("-inf")`.

### B4. UI events are processed while the account tree is half updated

**Lead. Risk:** High (possible crash). **Effort:** S-M.

Adding, moving and removing accounts all follow this pattern ([account_tree_presenter.py:151-153](../../../src/presenters/widget/account_tree_presenter.py#L151-L153), [cash_account_dialog_presenter.py:120-122](../../../src/presenters/dialog/cash_account_dialog_presenter.py#L120-L122), [169-177](../../../src/presenters/dialog/cash_account_dialog_presenter.py#L169-L177)):

```text
beginRemoveRows
  update_model_data()                    tree data already changed
    → _check_state_changed
      → transaction filter changes
        → busy dialog + processEvents()  UI may repaint here
endRemoveRows                            proxy finds out only now
```

A repaint at that moment uses the proxy's old row mapping on the new tree. `index()` can then raise `IndexError` ([account_tree_model.py:270](../../../src/view_models/account_tree_model.py#L270)). An old index may also point to a deleted node: PyQt's `createIndex` does not keep the object alive, so this could be a segmentation fault.

It happens only when the account filter really changes, for example when adding or removing a checked account while some others are unchecked. That would make it look random.

**Fix:** never notify other code between `begin...` and `end...`. `update_model_data` already accepts `trigger_check_state_changed=False`, and `load_record_keeper` uses it. Use it here too, and call `_check_state_changed()` after the `post_...` call.

### B5. Sorting by Shares or Price per Share gives a wrong order

**Confirmed. Risk:** Medium. **Effort:** S.

```python
return float(shares) if shares else float("-inf")
```

Rows without shares have `Decimal("NaN")`, and `bool(Decimal("NaN"))` is `True`. The sort value is therefore NaN, not `-inf` ([transaction_table_model.py:377-384](../../../src/view_models/transaction_table_model.py#L377-L384)). Every comparison with NaN is false, so the order of *all* rows becomes unreliable, not just those without shares.

**Fix:** test `shares.is_finite()` in both places. The shares tooltip shows "NaN" for the same reason ([L411-L413](../../../src/view_models/transaction_table_model.py#L411-L413)).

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
| [transaction_table_model.py:669-673](../../../src/view_models/transaction_table_model.py#L669-L673) | Reports only column 0. After an amount is edited, a table sorted by amount keeps its old order. |
| Same | An edit changes the Balance of all later rows, but only the edited rows are reported. |
| [account_tree_presenter.py:95-112](../../../src/presenters/widget/account_tree_presenter.py#L95-L112) | Balances are replaced without any signal, so a tree sorted by balance becomes outdated. |
| [transaction_table_model.py:89-91](../../../src/view_models/transaction_table_model.py#L89-L91), [101-103](../../../src/view_models/transaction_table_model.py#L101-L103) | Changing the base currency or the checked accounts changes values without a signal. |
| [security_form_presenter.py:357](../../../src/presenters/form/security_form_presenter.py#L357) | Editing an existing price replaces the data without a signal. |

The screen often looks right anyway, because `refresh_view` repaints it. Only the order is wrong.

**Fix:** report the whole row, from column 0 to `columnCount() - 1`. For the Balance column, re-sort the proxy after an edit if it is the sorted column.

## 4. Smaller issues

| ID | Where | Issue | Risk | Effort |
|---|---|---|---|---|
| L1 | [transactions_presenter.py:662-667](../../../src/presenters/widget/transactions_presenter.py#L662-L667) | If a conversion fails, "N/A" is set and then overwritten by the incomplete total. A `return` is missing, so a **wrong total is shown**. | Medium | S |
| L2 | [account_tree_model.py:217-229](../../../src/view_models/account_tree_model.py#L217-L229) | Group check boxes are not recalculated when accounts are added, moved or removed. A new (checked) account in an unchecked group leaves the group unchecked. | Low-Medium | S |
| L3 | [account_tree_model.py:387](../../../src/view_models/account_tree_model.py#L387) | `isExpanded` gets a source index, but the view uses the proxy, so the open folder icon never appears. [checkable_account_tree_model.py:222](../../../src/view_models/checkable_account_tree_model.py#L222) does it correctly with `mapFromSource`. | Low | S |
| L4 | [periodic_category_stats_tree_model.py:320](../../../src/view_models/periodic_category_stats_tree_model.py#L320), [L348](../../../src/view_models/periodic_category_stats_tree_model.py#L348) | Total rows are recognised by row number without checking the level. A subcategory with the same number under its parent gets a "Σ" and bold text. Store `is_total` on `RowObject`. | Low | S |
| L5 | [transactions_presenter.py:259](../../../src/presenters/widget/transactions_presenter.py#L259) | Search covers hidden columns, including UUID and creation time. Searching "12" matches many unrelated rows. | Medium | S-M, see P2 |
| L6 | [transaction_table_form_presenter.py:162-167](../../../src/presenters/form/transaction_table_form_presenter.py#L162-L167) | The native amount column ignores security transactions; the main table includes them. A list with only foreign buys hides it. | Low | S |
| L7 | [import_transactions_presenter.py:132](../../../src/presenters/dialog/import_transactions_presenter.py#L132) | If the first imported row fails, `pre_add(0)` reports an invalid insert range. Skip the model update when nothing was added. | Low | S |
| L8 | [category_form_presenter.py:191](../../../src/presenters/form/category_form_presenter.py#L191) | Decides whether to move using the *requested* index; the account dialogs use the actual one. If they differ, `beginMoveRows` can refuse the move, but `endMoveRows` still runs. Its return value is never checked. | Low | S |
| L9 | [checkable_list_model.py:83-99](../../../src/view_models/checkable_list_model.py#L83-L99), [quotes_update_table_model.py:127](../../../src/view_models/quotes_update_table_model.py#L127) | `setData` changes a check box without emitting `dataChanged`, which Qt requires. | Low | S |
| L10 | [account_tree_model.py:270](../../../src/view_models/account_tree_model.py#L270) and the same line in all tree models | `index()` raises `IndexError` for an invalid row; Qt expects an empty index. Starting with `if not self.hasIndex(row, column, parent): return QModelIndex()` also makes B4 less dangerous. | Low | S |
| L11 | Most models | `parent: QModelIndex = ...` really passes `Ellipsis`, so `rowCount()` without arguments fails in the tree models. Use `parent: QModelIndex = QModelIndex()`. | Low | S |
| L12 | [type_filter_presenter.py:79](../../../src/presenters/form/transaction_filter/type_filter_presenter.py#L79) | Passes `(name, icon)` pairs as checked items instead of names. Harmless today, because the default filter overwrites it. | Low | S |

## 5. Performance

Costs are estimated from the code for 100,000 transactions. Measure before and after; `snakeviz` is already a development dependency.

| ID | Finding | Gain | Effort |
|---|---|---|---|
| P1 | Selection handles every cell, not every row | High | S |
| P2 | Each key typed in the search box reads up to 17 columns of every row | High | S, then M |
| P3 | Sorting recalculates sort values on every comparison | High | S-M |
| P4 | Finding a transaction's row is a linear search | Medium | S |
| P5 | Deleting many transactions is quadratic | Medium | M |
| P6 | Every edit or filter change builds the full list of visible transactions | Medium | S |
| P7 | Adding or editing a refund refreshes everything twice | Medium | S |
| P8 | The checkable models do quadratic work on every data change | Low-Medium | S |
| P9 | Transfers raise and catch an exception for every amount cell | Low-Medium | S |

### P1. Selection

With up to 17 columns, Ctrl+A yields up to 1.7 million indexes. [get_selected_items](../../../src/view_models/transaction_table_model.py#L216-L223) maps each through two proxies in Python and only then drops all but column 0. `set_actions` builds the same list again ([transaction_table_widget.py:195-196](../../../src/views/widgets/transaction_table_widget.py#L195-L196)). All this runs on every selection change.

**Fix:** use `selectedRows()` as in B1, and pass the number of selected rows to `set_actions`.

### P2. Search

`setFilterKeyColumn(-1)` makes Qt call the Python `data()` for each column until one matches. A search with few matches costs about 1.7 million calls **per typed character**, because there is no delay ([transaction_table_widget.py:359](../../../src/views/widgets/transaction_table_widget.py#L359)).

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

`get_index_from_item` uses `tuple.index` ([transaction_table_model.py:238](../../../src/view_models/transaction_table_model.py#L238)), which calls the Python `__eq__` for each row. Editing 1,000 transactions can mean up to 100 million comparisons.

**Fix:** build a `{uuid: row}` dictionary on first use and clear it in `load_data`.

### P5. Deleting many transactions

Each deleted row triggers a linear lookup, new copies of the transaction list and a selection update ([transactions_presenter.py:440-456](../../../src/presenters/widget/transactions_presenter.py#L440-L456)). The selection update processes all rows that are still selected.

**Fix:** for more than a few transactions, delete them all from `RecordKeeper`, then reset the model once. P1 and P4 already help a lot, so do those first.

### P6. Visible transactions

`_update_table_columns` ([transactions_presenter.py:194](../../../src/presenters/widget/transactions_presenter.py#L194)) stops early once it knows which columns to show, but `get_visible_items` has already mapped every row.

**Fix:** add an `iter_visible_items()` generator and let `get_visible_items` return `tuple(self.iter_visible_items())`.

### P7. Double refund refresh

The refund presenter is in `_transaction_dialog_presenters`, so the loop connects it ([transactions_presenter.py:396-401](../../../src/presenters/widget/transactions_presenter.py#L396-L401)). It is then connected again at [L407-L412](../../../src/presenters/widget/transactions_presenter.py#L407-L412). **Fix:** delete the second block.

### P8. Checkable models

These are reloaded after every data change through `update_filter_models` (P2 in the architecture map).

- `sync_nodes` searches a list for each item and its parent ([checkable_account_tree_model.py:72-106](../../../src/view_models/checkable_account_tree_model.py#L72-L106), [checkable_category_tree_model.py:102-127](../../../src/view_models/checkable_category_tree_model.py#L102-L127)). Use a dictionary keyed by UUID, as `AccountTreeModel` does.
- Each check box change looks up its node by path. Pass the node itself (6.3).
- `CheckableListModel` tests `item in self._checked_items` on a list. A set is better, but only **after** fixing B2 in [audit 2](02-src-models.md): attribute hashes change on rename today.

### P9. Exceptions as normal flow

`_get_transaction_amount_string` calls `get_amount()` and treats any exception as "this is a transfer" ([transaction_table_model.py:561-564](../../../src/view_models/transaction_table_model.py#L561-L564)). This is slow, and it would also hide real errors. **Fix:** check `isinstance(transaction, CashTransfer | SecurityTransfer)` first.

### The filter proxy

[transaction_table_proxy_model.py](../../../src/view_models/proxy_models/transaction_table_proxy_model.py) is small and correct. Its cost is in `TransactionFilter.validate_transaction` ([transaction_filter.py:170-173](../../../src/models/transaction_filters/transaction_filter.py#L170-L173)), which now stops at the first filter that rejects the transaction and skips everything if no filter is active. The proxy should use the public `transactions` property instead of `_transactions` (L22).

**Not worth changing now:** the `if column == ...` chains in `data()`. They add some cost per cell, but P1-P3 matter far more.

## 6. Elegance and code smells

### 6.1 Shared tree code

`index`, `parent`, `rowCount` and `columnCount` are nearly identical in five models: account, category, both checkable trees and periodic categories. `AssetTypeTreeModel` is very close. A small base class could hold them:

```python
class BaseTreeModel(QAbstractItemModel):
    """Tree of nodes that have `parent` and `children` attributes."""

    COLUMN_COUNT: int
    _root_nodes: Sequence[Any]
```

Add `_create_node_index(node, column=0)`, which replaces the repeated "find the row in the parent or root" blocks. This would remove roughly 200 lines, and L10 and L11 would be fixed once. `SecuritiesOverviewTreeModel` has a different structure and should stay separate. Risk: Low-Medium. Effort: M.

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
    self.update_model_data(trigger_check_state_changed=False)
```

Introduce it together with B4, starting with the account tree. Risk: Low. Effort: M for all models.

### 6.5 Repeated type checks in the transaction table

The From and To columns repeat the same `isinstance` ladder for text and icons ([transaction_table_model.py:252-277](../../../src/view_models/transaction_table_model.py#L252-L277), [L330-L359](../../../src/view_models/transaction_table_model.py#L330-L359)). One helper can replace all four:

```python
def _get_endpoints(
    transaction: Transaction,
) -> tuple[Account | Attribute, Account | Attribute]:
    """Returns the source and the destination of the Transaction."""
```

Text is then `.name` for a payee and `.path` for an account, and the icon depends on the endpoint's type. Risk: Low. Effort: S.

### 6.6 Dead code and small clean-ups

All Low risk, S effort.

- [transaction_table_model.py](../../../src/view_models/transaction_table_model.py): `SHARES_SIGNIFICANT_DIGITS` (L60), `_get_transaction_account` (L486), `_get_transfer_account` (L492) and `_get_transaction_payee` (L500) are unused.
- `_get_transaction_shares` and `_get_transaction_shares_string` have two identical branches each (L514-L530).
- `load_data` carries a FIXME about sorted input (L105). Sorted input only speeds up the first sort; results do not depend on it. Say so in the docstring and drop the FIXME.
- `except ConversionFactorNotFoundError` around `value_normalized` can never trigger ([account_tree_model.py:444-447](../../../src/view_models/account_tree_model.py#L444-L447)).
- `columnCount` caches its result with `hasattr` in many models. `len()` is already fast, so return it directly. In the periodic category and attribute models the cache would also become wrong if a model were loaded twice.
- `SecuritiesOverviewTreeModel._get_sort_data` formats the display text twice just to test whether it is empty ([L484-L497](../../../src/view_models/securities_overview_tree_model.py#L484-L497)).
- `_get_numerical_attribute` is a `match` of about 80 lines ([L628](../../../src/view_models/securities_overview_tree_model.py#L628)). A `{column: "attribute_name"}` dictionary with `getattr` says the same in half the space.
- `load_single_data` calls `QApplication.processEvents()` inside a model ([quotes_update_table_model.py:63](../../../src/view_models/quotes_update_table_model.py#L63)). This belongs in the presenter.
- `TransactionsPresenter.reapply_sort` is unused ([transactions_presenter.py:167](../../../src/presenters/widget/transactions_presenter.py#L167)).

## 7. Suggested order

1. **B1, B2, B3, B5, L1:** small fixes for crashes and wrong results. B1 includes most of P1.
2. **P7:** a few lines.
3. **B4 with L10:** reproduce it first if possible, then fix it.
4. **B6-B9, L2-L4:** independent small fixes. Do B6 through 6.2.
5. **P2 (delay), P4, P6, P9:** small speed-ups. Measure, then decide on P3 and the single proxy.
6. **B10:** together with P3, as both change `emit_data_changed_for_uuids`.
7. **6.1 and 6.4:** last, once tests cover the behaviour.

### Regression tests to add

The existing tests mostly run Qt's generic model checks. Useful additions:

- Selection still works with column 0 hidden (B1).
- Sorting by every column works with mixed transaction types, several checked accounts and a missing exchange rate (B2, B3, B5). One parametrized test covers all three.
- The native balance is cleared when a group gets a second currency (B6).
- `Bank` and `Old Bank` are kept apart (B7).
- `show_dividend_amounts` returns `True` after a dividend (B8).
- Subcategories that cancel out (B9).
