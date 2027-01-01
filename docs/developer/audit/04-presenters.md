# Audit 4: src/presenters

2026-12-20, branch `refactor/chronological-key` at `800110d`. Updated 2026-12-30 after steps 2.1 to 2.11 and phase 3 of the [plan](07-plan.md), `develop` at `45a223f`; line numbers refer to that commit. Fixed findings and finished steps have been removed, so some IDs and step numbers are missing.

**Scope:** [src/presenters/](../../../src/presenters/). This covers backlog item 7 of the [architecture map](00-architecture-map.md) and parts of items 6 and 9.

| Read | Files |
|---|---|
| In full | `main_presenter`, `file_presenter`, `account_tree_presenter`, `transactions_presenter`, the filter form, the transaction table form, the currency, payee, quotes, settings and security account forms, the cash transaction, refund, cash account, tags and import dialogs, the net worth and cash flow reports, `utilities/` |
| In part | Security and category forms, tag and category reports, update check, tag form (compared with the payee form), security account dialog |
| Read in step 3.3 | Transfer, security transaction and account group dialogs (L15 to L17; also 05-B15) |
| Not read | Most of the small filter presenters |

**Method:** static reading only. No code or tests were run and nothing was profiled.

**Confidence**
- **Confirmed:** follows directly from the project's code.
- **Confirmed (Qt):** the project side is clear, but the result also depends on Qt behaviour that I know from memory.
- **Lead:** plausible; needs a runtime check before fixing.

Effort: S = under half a day, M = 1-2 days, L = longer.

"Quits the app" means that an exception reaches `handle_uncaught_exception` ([handle_exception.py:11](../../../src/views/utilities/handle_exception.py#L11)), which closes the app **without saving**.

## 1. Summary

| ID | Finding | Confidence | Risk | Effort |
|---|---|---|---|---|
| B6 | Closing the filter form with X or Escape can disconnect the account tree from the filter | Confirmed | Medium | S |
| B7 | Net worth reports use account ticks that were never applied | Confirmed | Medium | S |
| B8 | The net worth chart leaves out accounts in partly checked groups | Confirmed | Medium | S |
| B9 | The transaction filter of the previous file stays active for the next one | Confirmed | Medium | S |
| B14 | Deleting an expense together with its refund can fail | Confirmed | Low | S |
| B15 | Changing an open payee, tag or category form after an exchange rate went missing quits the app | Confirmed | Medium | S-M |
| B16 | An exchange rate or security without data stops the payee, category and asset type reports | Confirmed | Medium | S |
| B17 | Quitting leaves the main window open, so the app often crashes while it exits | Confirmed (reproduced) | Medium | S |
| B18 | The net worth tree shows the full balance of partly checked groups | Confirmed (reproduced) | Low-Medium | S |
| B19 | An older report uses the data of the one which was opened last, and often quits the app | Confirmed (reproduced) | High | M |

Section 3 lists smaller bugs, section 4 performance and section 5 elegance.

**Start with B17**, the only open finding of phase 2 in this audit.

**Already reported, not repeated here**

| Topic | Where |
|---|---|
| Backup pruning; damaged settings file at startup | [Audit 1](01-file-lifecycle.md), H9, N4, N5 |
| Refund events connected twice; double work in table columns | [Audit 3](03-view-models.md), P7, P6 |
| Quotes: currency, date and failed downloads | [Audit 8](08-quotes.md), B1-B3 |
| Quotes downloaded on the UI thread | [Map](00-architecture-map.md), P3 |

## 2. Bugs

### B6. Closing the filter form with X or Escape can disconnect the account tree

**Confirmed. Risk:** Medium. **Effort:** S.

`_form_closed` restores the account filter mode ([transaction_filter_form_presenter.py:316-318](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L316-L318)), but it runs only for the form's Close button ([transaction_filter_form.py:801-802](../../../src/views/forms/transaction_filter_form.py#L801-L802)). X and Escape go through `CustomWidget.closeEvent`, which emits `signal_widget_closed`. This form does not listen to it.

1. Open the filter form and switch Account Filter from the account tree to a selection.
2. Press Escape.
3. The form still reports `SELECTION`, so `update_account_tree_checked_items` ignores the tree ([L204](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L204)).

From then on, check boxes in the main account tree **no longer filter transactions**, and nothing shows why.

**Fix:** connect `signal_widget_closed` to a method that restores the mode, and let the Close button only close the form.

### B7. Net worth reports use ticks that were never applied

**Confirmed. Risk:** Medium (wrong report). **Effort:** S.

In selection mode, `checked_accounts` and `checked_account_items` read the form's check boxes, not the active filter ([L184](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L184), [L194](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L194)). If the user changes the ticks and closes the form without OK, the table keeps the old accounts but net worth uses the new ones.

**Fix:** take the accounts from `self._transaction_filter.account_filter.accounts`, as the cash flow report does. B6 and B7 have the same cause: the form is used as the place where the state is stored. Reading only from `_transaction_filter`, plus the applied `_account_filter_mode`, solves both.

### B8. The net worth chart leaves out accounts in partly checked groups

**Confirmed. Risk:** Medium (wrong total). **Effort:** S.

The two account models define "checked items" differently:

| Model | Includes partly checked groups |
|---|---|
| Main tree ([account_tree_model.py:240-246](../../../src/view_models/account_tree_model.py#L240-L246)) | Yes |
| Filter form ([checkable_account_tree_model.py:144-149](../../../src/view_models/checkable_account_tree_model.py#L144-L149)) | No |

The chart starts from items without a parent and walks down ([net_worth_report_presenter.py:337-339](../../../src/presenters/reports/net_worth_report_presenter.py#L337-L339)). With the filter form's selection, checking one of two accounts in `Bank` gives a list without `Bank`. The checked account is then skipped, and the chart total is too low. The tree next to it still shows the account, as a top-level item.

**Fix:** include `PartiallyChecked` in the filter form's model. If B7 is fixed by using the filter's accounts, derive the groups by walking up `account.parent` for each account. That gives one definition for both modes.

### B9. The previous file's filter stays active

**Confirmed. Risk:** Medium. **Effort:** S.

`load_record_keeper` passes the new data to the filter presenters but keeps the old filter, except when the base currency changes ([transaction_filter_form_presenter.py:212-255](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L212-L255)).

Accounts are compared by UUID. If the old filter kept selected accounts, **no transaction of another file matches** and the table is empty. Since phase 1, the same applies to payees and tags: they are compared by identity, so a kept filter no longer matches items with the same name in another file. Date filters and a UUID filter from "Find Related" also carry over.

`reset_filter_to_default` ([L257](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L257)) does what is needed but is never called.

**Fix:** call it when a file is loaded or created. It must run after `_record_keeper` is replaced, and it must also set the account filter mode back to the account tree. `load_record_keeper` is also called after every edit (P1), so the reset needs its own call from `TransactionsPresenter.load_record_keeper`.

### B14. Deleting an expense together with its refund can fail

**Confirmed. Risk:** Low. **Effort:** S.

Transactions are deleted one by one in selection order ([transactions_presenter.py:443-455](../../../src/presenters/widget/transactions_presenter.py#L443-L455)). If the expense comes first, it is rejected because it is still refunded ([cash_objects.py:714-717](../../../src/models/model_objects/cash_objects.py#L714-L717)). The refund is then deleted and the expense stays. With many refunded expenses selected, each one opens its own error dialog.

**Fix:** pass refunds first, then collect the failures and show them in one message. Since step 2.9, `RecordKeeper.remove_transactions` removes refunds first and changes nothing if a refund would be left behind, but the presenter calls it once per transaction, so this does not help yet.

### B15. An open form can still quit the app if an exchange rate goes missing

**Confirmed for adding a payee or tag, the rest by reading. Risk:** Medium (lost work, but rare). **Effort:** S-M. Found during step 2.1.

Opening the payee, tag and category forms is safe since step 2.1, but changing something in an open form is not. The data is changed first, then the model starts inserting, removing or moving a row, and only then are the statistics calculated. If that fails:

- **Add** in all three forms, and **edit** and **delete** in the category form, quit the app: [payee_form_presenter.py:131-133](../../../src/presenters/form/payee_form_presenter.py#L131-L133), [tag_form_presenter.py:129-131](../../../src/presenters/form/tag_form_presenter.py#L129-L131), [category_form_presenter.py:160-162](../../../src/presenters/form/category_form_presenter.py#L160-L162), [L196-L205](../../../src/presenters/form/category_form_presenter.py#L196-L205), [L224-L226](../../../src/presenters/form/category_form_presenter.py#L224-L226).
- **Merge** in the payee form also quits the app, because it runs inside an `except` block ([payee_form_presenter.py:167-172](../../../src/presenters/form/payee_form_presenter.py#L167-L172)).
- **Merge** in the tag form and **remove** in both show a message, but leave the model in an unfinished row removal ([tag_form_presenter.py:167-169](../../../src/presenters/form/tag_form_presenter.py#L167-L169), [payee_form_presenter.py:192-194](../../../src/presenters/form/payee_form_presenter.py#L192-L194)).

**To reach it:** open the payee form, show the transactions of a payee and move one to an account whose currency has no exchange rate. After closing the transactions, the form shows the error and stays open. Then add a payee.

**Fix:** calculate the statistics before the model starts the row change, as `reset_model` does. If that fails, show the message and close the form, because the data has already changed.

### B16. An unknown amount stops the payee, category and asset type reports

**Confirmed. Risk:** Medium (the payee report quits the app). **Effort:** S. Found during step 3.4.

A new exchange rate without data and a security without a price give NaN amounts. Comparing NaN with `<` or `>` raises `InvalidOperation`:

| Report | Where | Effect |
|---|---|---|
| Payee, monthly and annual | Text color, [periodic_attribute_stats_table_model.py:172](../../../src/view_models/periodic_attribute_stats_table_model.py#L172) | Quits the app, because Qt asks for the color while painting |
| Category, monthly and annual | Sorting the rows, [periodic_category_stats_tree_model.py:187](../../../src/view_models/periodic_category_stats_tree_model.py#L187); the text color ([L339](../../../src/view_models/periodic_category_stats_tree_model.py#L339)) would be next | Error message instead of the report |
| Net worth by asset type | [net_worth_report_presenter.py:432](../../../src/presenters/reports/net_worth_report_presenter.py#L432) | Error message instead of the report |

**To reach it:** add an exchange rate without any data, record an expense in that currency and open the payee report. For the last row, buying a security before adding its first price is enough.

The other reports open, but pass NaN to their charts. Qt then ignores these points and prints a warning for each.

**Fix:** handle NaN in these places as [account_tree_model.py:425](../../../src/view_models/account_tree_model.py#L425) does: a neutral color, last when sorting, and left out of the charts. Then remove `UNKNOWN_AMOUNT_BUGS` from [test_forms_and_reports.py](../../../tests/presenters/test_forms_and_reports.py).

### B17. The app often crashes while it exits

**Confirmed, reproduced. Risk:** Medium (a crash on almost every second exit, but nothing is lost: saving is finished or was declined by then). **Effort:** S. Found from a crash report on 2026-12-30.

The main window never closes when the user quits. The X button and File > Quit ([main_view.py:329](../../../src/views/main_view.py#L329)) both call `close()`, and then:

1. `closeEvent` emits `signal_exit` and waits for `_quit` to finish ([main_view.py:232-237](../../../src/views/main_view.py#L232-L237)).
2. `_quit` allows closing and calls `QApplication.quit()` ([main_presenter.py:113-117](../../../src/presenters/main_presenter.py#L113-L117)), which asks all windows to close.
3. The main window is already handling a close event, so Qt skips it and reports success. The event loop ends.
4. Back in `closeEvent`, `event.ignore()` keeps the window open.

`main()` then returns with a visible window. When Python exits, PyQt deletes the remaining objects in no fixed order. `AccountTreeModel` has no parent ([account_tree_presenter.py:164](../../../src/presenters/widget/account_tree_presenter.py#L164)), so it can be deleted before the window. Deleting a visible window hides it first, which makes the account tree measure its columns through a proxy whose source model is gone: segmentation fault in `QSortFilterProxyModel::mapToSource`.

Measured by running the real `main()` with the basic demo file (offscreen, PyQt 6.12.1), with the dialogs answered automatically:

| Case | Window visible after `exec()` | Crashes |
|---|---|---:|
| Closed with X, unsaved changes, answer No | Yes | 12 of 25 |
| File > Quit, unsaved changes, answer No | Yes | 8 of 15 |
| Closed with X, no changes | Yes | 4 of 10 |
| `signal_exit` emitted outside `closeEvent` | No | 0 of 25 |
| Closed with X, with the fix below | No | 0 of 25 |
| Model deleted before the window, on purpose | Yes | 5 of 5 |
| Window deleted before the model, on purpose | Yes | 0 of 5 |

- **Not a regression of phase 1 or 2.** The commit before `73f15e1`, which last changed quitting, crashed in 6 of 15 runs. Editing or moving accounts beforehand is not needed.
- **Not affected:** Quit in the welcome dialog and "save, then quit" call `_quit` outside `closeEvent` (by reading).
- **Why no test found it:** [test_main_window_closes_only_when_confirmed](../../../tests/presenters/test_main_presenter.py#L122) emits `signal_exit` directly instead of closing the window.

**Fix:** let `closeEvent` finish before quitting starts:

```python
event.ignore()
QTimer.singleShot(0, self.signal_exit.emit)
```

`_quit` can then close the window normally. `test_quit_refused_by_another_window` expects the question immediately after `close()`, so it has to wait for the event loop. Giving the model a parent would not be enough, because the window would still be open at exit.

### B18. The net worth tree shows the full balance of partly checked groups

**Confirmed (reproduced). Risk:** Low-Medium (wrong number in a report). **Effort:** S. Found during step 4.1.

The tree of the net worth report by accounts uses the balance of the whole group ([account_tree_model.py:144](../../../src/view_models/account_tree_model.py#L144), [L169](../../../src/view_models/account_tree_model.py#L169)), but the chart next to it adds up only the checked accounts. If only account B (10 CZK) of the group `Bank` is checked and A has 1 CZK, the tree shows 11 CZK for `Bank` and the chart 10 CZK. In the main window, the full balance is right.

**Fix:** let the report pass the balance of the checked accounts to its model.

### B19. An older report uses the data of the newest one

**Confirmed (reproduced).** Found on 2026-12-31 while correcting types (step 5.6), fixed in `fix/several-open-reports`. The line numbers refer to `fix/small-tests` (`8cda953`).

Reports are ordinary windows, so several can be open at once. But each of the four report presenters remembers only the last one in `self._report`, `self._model`, `self._proxy` and the statistics, for example in [attribute_report_presenter.py:150](../../../src/presenters/reports/attribute_report_presenter.py#L150). The signals of the older windows then work with the newest one:

- Open Net Worth - Accounts, then Net Worth - Time, and expand a group in the first one: `AttributeError`, which quits the app without saving. Annual Cash Flow followed by Total Cash Flow does the same as soon as a cell is selected.
- Open the monthly and then the annual tag or category report, and click a bar in the first one: `KeyError`, which also quits the app.
- The search box of the older report filters the newer one, and Show Transactions uses its selection.

**Risk:** high, because unsaved changes are lost. **Effort:** M.

**Fix:** the data belong to the report, not to the presenter. They are passed to the methods which handle its signals.

## 3. Smaller issues

| ID | Where | Issue | Risk | Effort |
|---|---|---|---|---|
| L1 | [transaction_tags_dialog_presenter.py:79](../../../src/presenters/dialog/transaction_tags_dialog_presenter.py#L79) | Removing an unknown tag asks whether to **create** it, and then does, because `get_attribute` adds missing tags. Show "tag does not exist" instead. | Low | S |
| L2 | [transactions_presenter.py:667-669](../../../src/presenters/widget/transactions_presenter.py#L667-L669) | Reset Columns updates the columns *before* it turns automatic mode on. If automatic mode was off, the update returns early and unneeded columns stay visible. Swap the lines. | Low | S |
| L3 | [transactions_presenter.py:618-626](../../../src/presenters/widget/transactions_presenter.py#L618-L626) | "Selected Total" is not refreshed after an edit, because the selection itself did not change. | Low-Medium | S |
| L5 | [file_presenter.py:412](../../../src/presenters/file_presenter.py#L412) | The log prints the number of tags as "Payees". | Low | S |
| L6 | [quotes_update_form_presenter.py:127-129](../../../src/presenters/form/quotes_update_form_presenter.py#L127-L129), [L161-L163](../../../src/presenters/form/quotes_update_form_presenter.py#L161-L163) | After an unexpected error the row stays at "Fetching...". Handle it like `QuoteUpdateError`. | Low | S |
| L7 | [quotes_update_form_presenter.py:187-216](../../../src/presenters/form/quotes_update_form_presenter.py#L187-L216) | Save stores only checked rows, then closes the form. Quotes that were downloaded and unchecked are dropped without the usual question. | Low | S |
| L8 | [currency_form_presenter.py:323-325](../../../src/presenters/form/currency_form_presenter.py#L323-L325) | Moving a data point to a date that already has one overwrites that value without asking. | Low | S |
| L9 | [attribute_report_presenter.py:270](../../../src/presenters/reports/attribute_report_presenter.py#L270) | `transactions is None` can never be true. `_bar_clicked` has the correct test, `len(transactions) == 0`. | Low | S |
| L10 | [cash_transaction_dialog_presenter.py:278-280](../../../src/presenters/dialog/cash_transaction_dialog_presenter.py#L278-L280) | `change_type` compares the transactions with each other. They always have the same type here, so a type change is never logged. Compare with the dialog's type. | Low | S |
| L11 | [account_tree_presenter.py:319-323](../../../src/presenters/widget/account_tree_presenter.py#L319-L323) | Clearing the search leaves the whole tree expanded. Remember the expanded items when a search starts. | Low | S |
| L12 | [transaction_table_form_presenter.py:41](../../../src/presenters/form/transaction_table_form_presenter.py#L41) | `presenters.dialog...` lacks `src.`. It works only because the lazy import is never used at runtime. | Low | S |
| L13 | [net_worth_report_presenter.py:213-219](../../../src/presenters/reports/net_worth_report_presenter.py#L213-L219) | With a "discard" date filter, the end of the *discarded* range becomes the end of the chart. The cash flow report refuses this mode with a message. | Low | S |
| L14 | [import_transactions_presenter.py:81](../../../src/presenters/dialog/import_transactions_presenter.py#L81) | The user guide calls the payee mapping optional, but the import fails if it is empty: `Path("")` is the current folder, which cannot be read as a file. Use `{}` if no file is selected. Found during step 2.2. | Low | S |
| L15 | [security_transaction_dialog_presenter.py:347](../../../src/presenters/dialog/security_transaction_dialog_presenter.py#L347), [security_transfer_dialog_presenter.py:286](../../../src/presenters/dialog/security_transfer_dialog_presenter.py#L286) | The available shares ("/ 10") are too high after the date is moved *before* the original date. The edited shares are added although they were not yet gone on that day. Add them only if the new date is not earlier. Only the hint is wrong. | Low | S |
| L16 | [security_transaction_dialog_presenter.py:84](../../../src/presenters/dialog/security_transaction_dialog_presenter.py#L84) | Duplicating a sale does not show the available shares until a field changes. Call `_update_shares_suffix(())` before the dialog opens, as the transfer presenter does. | Low | S |
| L17 | [security_transfer_dialog_presenter.py:161](../../../src/presenters/dialog/security_transfer_dialog_presenter.py#L161) | If no security is chosen, the message is "Parameter 'name' must be a string." Ask for a security instead. The security transaction dialog does the same once an account is filled in. | Low | S |
| L18 | [category_report_presenter.py:368-379](../../../src/presenters/reports/category_report_presenter.py#L368-L379) | `add_missing_parent_category_stats` always adds `stats.category.parent`, even when it has moved on to a grandparent. If two levels are missing, the parent is added twice and the grandparent not at all. Use `parent` instead. Found during audit 5. | Low-Medium | S |
| L19 | [import_transactions_presenter.py:184-192](../../../src/presenters/dialog/import_transactions_presenter.py#L184-L192) | If the model refuses a row after all checks, the transactions added before it are removed again, but not the payees, categories and tags created for them. Left out on purpose in step 2.2; a comment in the code says so. | Low | S |

## 4. Performance

| ID | Finding | Gain | Effort |
|---|---|---|---|
| P1 | Every edit refreshes forms that are not visible | Medium-High | S-M |
| P2 | Closed reports are never freed | Medium | M |
| P3 | Loading a file can filter all transactions twice | Medium | S |
| P4 | Some actions run the full refresh twice | Medium | S |
| P5 | Encryption keys are cached but never reused | Low | S |

### P1. Every edit refreshes hidden forms

`MainPresenter._data_changed` ([main_presenter.py:301-312](../../../src/presenters/main_presenter.py#L301-L312)) runs after every change, even of a description. Payee, tag and category forms handle it well: they only set `_recalculate_data` and do the work when opened. Two do not:

| Work done each time | Where | Fix |
|---|---|---|
| Reset of six models in the filter form | [transaction_filter_form_presenter.py:216-221](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L216-L221) | Set a flag and reload in `show_form` |
| Returns for 13 periods for every exchange rate, plus a table reset | [currency_form_presenter.py:88-89](../../../src/presenters/form/currency_form_presenter.py#L88-L89) | Set a flag if the form is hidden |

The base currency check in the filter form must still run every time, because it can change the active filter. Fix B7 first, so that nothing reads the filter form's models while it is closed.

This also removes much of the quadratic work from P8 in [audit 3](03-view-models.md).

### P2. Closed reports are never freed

**Confirmed (Qt). Risk:** Medium. **Effort:** M.

Each report is a new window with the main window as its parent. No window in the project sets `WA_DeleteOnClose`, so closing only hides it. Every report opened in a session, with its charts and models, stays in memory. Each "Recalculate" adds another one.

Event handlers pile up in the same way:

| Where | Problem |
|---|---|
| [attribute_report_presenter.py:301-303](../../../src/presenters/reports/attribute_report_presenter.py#L301-L303), [category_report_presenter.py:244-246](../../../src/presenters/reports/category_report_presenter.py#L244-L246) | A lambda is added each time transactions are shown and is never removed |
| [cash_flow_report_presenter.py:312-323](../../../src/presenters/reports/cash_flow_report_presenter.py#L312-L323) | The close handler removes the data handler but not itself |

**Fix, in this order.** Setting `WA_DeleteOnClose` alone would cause crashes:

1. Remove both handlers when the table form closes. `TransactionTableFormPresenter` is the natural place: `show_data(..., on_data_changed=..., on_closed=...)` can store the callbacks and clear them itself. This also replaces the manual `append` and `remove` code in three forms.
2. The shared transaction table form becomes a **child of the report** ([transaction_table_form_presenter.py:130](../../../src/presenters/form/transaction_table_form_presenter.py#L130)) and would be deleted with it. Set its parent back to `None` when it closes.
3. Then set `WA_DeleteOnClose` on the report windows.

### P3. Loading a file can filter twice

`_load_record_keeper` loads the transactions first and the account tree second ([main_presenter.py:119-123](../../../src/presenters/main_presenter.py#L119-L123)). If some accounts were unchecked before, the new transactions are first filtered by the *old* accounts. The tree then checks everything, which filters, updates the columns and resizes the table again. Resetting the filter before the transactions are loaded (B9) removes the first pass.

### P4. Double refresh

- **Base currency:** `_base_currency_changed` already ends with `_data_changed()` ([main_presenter.py:314-318](../../../src/presenters/main_presenter.py#L314-L318)), but the currency form fires both events ([currency_form_presenter.py:147-149](../../../src/presenters/form/currency_form_presenter.py#L147-L149), [L166-L167](../../../src/presenters/form/currency_form_presenter.py#L166-L167), [L188-L190](../../../src/presenters/form/currency_form_presenter.py#L188-L190)). Fire one or the other.
- **Accounts:** adding, editing or removing an account loads the tree with `_load_model_data`, and `event_data_changed` then loads it again.

### P5. Key cache

`_derive_key` caches keys by salt and password ([file_presenter.py:61-69](../../../src/presenters/file_presenter.py#L61-L69)). Every save creates a new salt, and since phase 1 every load gets a new `EncryptionSession`, so the cache is never hit. Each save adds an entry, which also holds an extra copy of the password.

**Fix:** remove the cache and derive the key directly.

## 5. Elegance and code smells

### 5.1 Busy dialogs of the security and currency forms

Since step 2.1, `busy_indicator` ([busy_dialog.py:70](../../../src/views/dialogs/busy_dialog.py#L70)) and `preparing_report` replace the repeated code around busy dialogs. Four places still open and close one by hand, without `finally`: [security_form_presenter.py:118](../../../src/presenters/form/security_form_presenter.py#L118), [L592](../../../src/presenters/form/security_form_presenter.py#L592), [currency_form_presenter.py:109](../../../src/presenters/form/currency_form_presenter.py#L109) and [L497](../../../src/presenters/form/currency_form_presenter.py#L497).

They were left out because the chart methods check whether the dialog of the form is visible, to avoid showing a second one. Risk: Low. Effort: S.

### 5.2 Two transaction tables with the same logic

[transactions_presenter.py](../../../src/presenters/widget/transactions_presenter.py) and [transaction_table_form_presenter.py](../../../src/presenters/form/transaction_table_form_presenter.py) each contain their own copy of:

- the column sets and `_update_table_columns`
- `_edit_transactions`, `_add_tags`, `_remove_tags`
- the selected total

The copies have already drifted apart: the form ignores security transactions when it chooses the columns (L6 in audit 3).

Move the calculations into plain functions in `presenters/utilities/`, such as `get_relevant_columns(transactions, base_currency)` and `get_selected_total(transactions, base_currency)`. They need no Qt and are easy to test. The editing dispatch can use a dictionary:

```python
types = {type(transaction) for transaction in transactions}
if len(types) != 1:
    display_error_message(...)
    return
self._edit_presenters[types.pop()].run_edit_dialog(transactions)
```

Risk: Low. Effort: M. This has the best ratio of gain to effort in this section.

### 5.3 Payee and tag forms

The two presenters (247 lines each) differ mostly in names. Since phase 1, the tag form asks about a merge *before* it changes anything, while the payee form still merges inside an `except` block ([payee_form_presenter.py:155-173](../../../src/presenters/form/payee_form_presenter.py#L155-L173)). Keep the version of the tag form. One `AttributeFormPresenter` with the attribute type, a display name and the function that returns the relevant transactions would replace both. The views need common signal names first. Saves about 200 lines. Risk: Low. Effort: M.

### 5.4 Account dialogs

The cash and security account presenters share about 70 nearly identical lines for position limits, parent lookup and item index ([cash_account_dialog_presenter.py:181-245](../../../src/presenters/dialog/cash_account_dialog_presenter.py#L181-L245)). A base class like `TransactionDialogPresenter` can hold them, with the account type as a class attribute. The account group presenter probably fits too. Risk: Low. Effort: S-M.

### 5.5 Search pattern check

The line `if ("[" in pattern and "]" not in pattern) or "[]" in pattern` occurs 19 times. Add `set_wildcard_filter(proxy, pattern) -> bool` to `presenters/utilities/`. Risk: Low. Effort: S.

### 5.6 Cash flow report setup

The total and periodic reports repeat about 50 lines that collect and check transactions, dates and accounts ([cash_flow_report_presenter.py:72-129](../../../src/presenters/reports/cash_flow_report_presenter.py#L72-L129), [L149-L208](../../../src/presenters/reports/cash_flow_report_presenter.py#L149-L208)). One method can return a small dataclass, or `None` if the report cannot run. Both copies also print the *date* filter's mode in the *account* filter's error message (L112, L191). Risk: Low. Effort: S.

### 5.7 Asking for a value through events

The net worth report needs the end of the date filter. It fires an event that passes through `ReportPresenter` to `MainPresenter`, which reads the filter and sends the date back down through two methods ([main_presenter.py:330-337](../../../src/presenters/main_presenter.py#L330-L337)).

The report already holds `_transactions_presenter`, and the cash flow report reads the filter from it directly. Doing the same removes two events, three methods and one attribute. Risk: Low. Effort: S.

### 5.8 `Event`

- **Events on the class:** 21 events are class attributes, so all instances share them. It works because each presenter exists once, but a test that creates a second `MainPresenter` would trigger the callbacks of both. Create them in `__init__`, as the dialog presenters do.
- **Changes during a call:** `__call__` loops over the live list ([event.py:30-31](../../../src/presenters/utilities/event.py#L30-L31)), while the payee, tag and category forms remove their handler *during* that call. The next handler is then skipped. Today at most one such handler is registered, so nothing breaks. `for func in tuple(self)` makes it safe.
- **Never used:** `event_filter_changed` in the tag, payee, type and security filter presenters.

Risk: Low. Effort: S.

### 5.9 `FilePresenter`

- `EncryptionSession.password` is declared as `str | None` but returns `bytes` ([file_presenter.py:50-51](../../../src/presenters/file_presenter.py#L50-L51)).
- The presenter handles encryption, workers, recent files and demo files. Moving `EncryptionSession` and both workers to their own module, and recent files to a small `RecentFiles` class, leaves only the workflow. [test_file_presenter.py](../../../tests/presenters/test_file_presenter.py) now protects this change. Risk: Low-Medium. Effort: M.
- The progress slots call `processEvents()` ([file_presenter.py:373-375](../../../src/presenters/file_presenter.py#L373-L375), [L466-L476](../../../src/presenters/file_presenter.py#L466-L476)). They run in the UI thread and the work runs in another one, so the dialog should repaint without these calls. Check a large file after removing them.

### 5.10 `MainPresenter`

`_load_record_keeper` and `_data_changed` are lists kept by hand (A3 in the map). A tuple of presenters and a loop would handle the simple cases, so that a new presenter is registered once. Keep the transactions, tree and file presenters explicit, because their order matters. Risk: Low. Effort: S.

## 6. Suggested order

| Step | Change | Covers | Effort |
|---:|---|---|---|
| 3 | Close the main window before the app exits | B17 | S |
| 4 | Read account state from the filter, not the form; reset the filter on load | B6-B9, P3 | M |
| 6 | Independent small fixes | B11, B14, B15, B16, L1-L3, L5-L19 | M |
| 7 | Refresh hidden forms only when opened; remove double refreshes | P1, P4 | S-M |
| 8 | Share the transaction table logic; add callbacks to `show_data`; free closed reports | 5.2, P2 | M |
| 9 | Remaining clean-ups | 5.1, 5.3-5.10, P5 | M |

### Regression tests to add

The fixtures in [tests/presenters/conftest.py](../../../tests/presenters/conftest.py) set up icons and isolate the events. [test_forms_and_reports.py](../../../tests/presenters/test_forms_and_reports.py) opens every form and report with seven kinds of files.

1. The main window is hidden after `close()` is confirmed, with `quit` replaced by a function that calls `view.close()` (B17).
2. The filter after loading a second file equals the default filter.
3. Closing the filter form by each route (OK, Close, X, Escape) leaves the mode and checked accounts matching the active filter.
4. The net worth chart total equals the sum of the checked accounts when a group is partly checked.
5. Deleting an expense and its refund works in either order.

B16 already has a test, which is marked as an expected failure.
