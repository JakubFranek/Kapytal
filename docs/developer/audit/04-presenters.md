# Audit 4: src/presenters

2026-12-20, branch `refactor/chronological-key` at `800110d`. Updated 2026-12-29 after phase 1 of the [plan](07-plan.md), `develop` at `235c97c`: B4, B5, B12 and B13 are fixed and have been removed together with their steps, and line numbers refer to that commit.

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
| B1 | A missing exchange rate quits the app from most reports and three forms | Confirmed | High | S |
| B2 | A bad CSV file quits the app, possibly halfway through an import | Confirmed | High | S |
| B3 | Importing a transfer between two currencies records a wrong amount | Confirmed | High | S |
| B6 | Closing the filter form with X or Escape can disconnect the account tree from the filter | Confirmed | Medium | S |
| B7 | Net worth reports use account ticks that were never applied | Confirmed | Medium | S |
| B8 | The net worth chart leaves out accounts in partly checked groups | Confirmed | Medium | S |
| B9 | The transaction filter of the previous file stays active for the next one | Confirmed | Medium | S |
| B10 | A failed import stops halfway without saying what was imported | Confirmed | Medium | S-M |
| B11 | An account with a negative initial balance is deleted without a warning | Confirmed | Medium | S |
| B14 | Deleting an expense together with its refund can fail | Confirmed | Low | S |
| B15 | Changing an open payee, tag or category form after an exchange rate went missing quits the app | Confirmed | Medium | S-M |
| B16 | An exchange rate or security without data stops the payee, category and asset type reports | Confirmed | Medium | S |
| B17 | Quitting leaves the main window open, so the app often crashes while it exits | Confirmed (reproduced) | Medium | S |

Section 3 lists smaller bugs, section 4 performance and section 5 elegance.

**Start with B1-B3.** Each is a small fix for lost work or wrong data.

**Already reported, not repeated here**

| Topic | Where |
|---|---|
| Backup pruning; damaged settings file at startup | [Audit 1](01-file-lifecycle.md), H9, N4, N5 |
| Events processed while the account tree is half updated | [Audit 3](03-view-models.md), B4 |
| Wrong "Selected Total" if a rate is missing; refund events connected twice; double work in table columns | [Audit 3](03-view-models.md), L1, P7, P6 |
| Quote rounding; quotes downloaded on the UI thread | [Map](00-architecture-map.md), H5, P3 |

## 2. Bugs

### B1. A missing exchange rate quits the app

**Confirmed. Risk:** High. **Effort:** S.

`CashAmount.convert` raises `ConversionFactorNotFoundError` if no rate connects two currencies ([currency_objects.py:136](../../../src/models/model_objects/currency_objects.py#L136)). The account tree and transaction table handle this and show "Error!", so the app looks usable. These places do not handle it:

| Opened from | Unhandled conversion | Passes the error on |
|---|---|---|
| Net worth reports: accounts, asset types, over time | `get_balance` ([net_worth_report_presenter.py:412](../../../src/presenters/reports/net_worth_report_presenter.py#L412)) and [net_worth_stats.py](../../../src/models/statistics/net_worth_stats.py#L186) | [L74, L87, L100](../../../src/presenters/reports/net_worth_report_presenter.py#L74) |
| Tag and payee reports | [attribute_stats.py:290](../../../src/models/statistics/attribute_stats.py#L290) | [attribute_report_presenter.py:88](../../../src/presenters/reports/attribute_report_presenter.py#L88) |
| Category report | [category_stats.py:186](../../../src/models/statistics/category_stats.py#L186) | [category_report_presenter.py:72](../../../src/presenters/reports/category_report_presenter.py#L72) |
| Payee, tag and category **forms** | [attribute_stats.py:103-107](../../../src/models/statistics/attribute_stats.py#L103-L107), [category_stats.py:88](../../../src/models/statistics/category_stats.py#L88) | [payee_form_presenter.py:98](../../../src/presenters/form/payee_form_presenter.py#L98), [category_form_presenter.py:75](../../../src/presenters/form/category_form_presenter.py#L75) |

**To reach it:** add a second currency and an account with a balance in it, but no exchange rate. Then open Net Worth. For the forms, one expense in that currency is enough.

**Fix:** the cash flow report already does this correctly with `except Exception as exception: handle_exception(exception)` ([cash_flow_report_presenter.py:69](../../../src/presenters/reports/cash_flow_report_presenter.py#L69)). Do the same in the other reports, ideally once, in the helper from 5.1. In the forms, calculate the statistics **before** `pre_reset_model()`; otherwise a handled error leaves the model in an unfinished reset. A message that names the missing currency pair would help the user most.

### B2. A bad CSV file quits the app, possibly halfway through an import

**Confirmed. Risk:** High. **Effort:** S.

Only the body of the row loop is protected ([import_transactions_presenter.py:82-130](../../../src/presenters/dialog/import_transactions_presenter.py#L82-L130)). The code around it is not:

| Cause | Where | Error |
|---|---|---|
| Wrong encoding in the profile | `for row in reader` (L82) | `UnicodeDecodeError` |
| Malformed CSV | same | `csv.Error` |
| Empty file with `has_header` | `next(reader)` (L81) | `StopIteration` |
| Missing key or unknown encoding in the profile | L73-L80 | `KeyError`, `LookupError` |

The first two can occur after some rows were already imported. Those rows and all other unsaved work are lost. A wrong encoding is a likely mistake, because users write the profile by hand.

**Fix:** read and parse the whole file into a list inside one `try` block, and only then start adding transactions. This is also the first step for B10.

### B3. Importing a transfer between two currencies records a wrong amount

**Confirmed. Risk:** High (wrong balance, no message). **Effort:** S.

If the IBAN in a row belongs to one of the user's accounts, the row becomes a transfer. The same number is used for both sides ([import_transactions_presenter.py:215-216](../../../src/presenters/dialog/import_transactions_presenter.py#L215-L216)), but `add_cash_transfer` reads each amount in the currency of its own account ([record_keeper.py:406-407](../../../src/models/record_keeper.py#L406-L407)). Sending 1,000 CZK to a EUR account is recorded as 1,000 EUR received.

The log entry hides the problem, as it prints the importing account's currency for both amounts (L206-L207).

**Fix:** if the currencies differ, stop with a clear message for that row. Do not convert silently, because the bank's real rate is not in the file.

### B6. Closing the filter form with X or Escape can disconnect the account tree

**Confirmed. Risk:** Medium. **Effort:** S.

`_form_closed` restores the account filter mode ([transaction_filter_form_presenter.py:316-318](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L316-L318)), but it runs only for the form's Close button ([transaction_filter_form.py:799-800](../../../src/views/forms/transaction_filter_form.py#L799-L800)). X and Escape go through `CustomWidget.closeEvent`, which emits `signal_widget_closed`. This form does not listen to it.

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

The chart starts from items without a parent and walks down ([net_worth_report_presenter.py:365-367](../../../src/presenters/reports/net_worth_report_presenter.py#L365-L367)). With the filter form's selection, checking one of two accounts in `Bank` gives a list without `Bank`. The checked account is then skipped, and the chart total is too low. The tree next to it still shows the account, as a top-level item.

**Fix:** include `PartiallyChecked` in the filter form's model. If B7 is fixed by using the filter's accounts, derive the groups by walking up `account.parent` for each account. That gives one definition for both modes.

### B9. The previous file's filter stays active

**Confirmed. Risk:** Medium. **Effort:** S.

`load_record_keeper` passes the new data to the filter presenters but keeps the old filter, except when the base currency changes ([transaction_filter_form_presenter.py:212-255](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L212-L255)).

Accounts are compared by UUID. If the old filter kept selected accounts, **no transaction of another file matches** and the table is empty. Since phase 1, the same applies to payees and tags: they are compared by identity, so a kept filter no longer matches items with the same name in another file. Date filters and a UUID filter from "Find Related" also carry over.

`reset_filter_to_default` ([L257](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L257)) does what is needed but is never called.

**Fix:** call it when a file is loaded or created. It must run after `_record_keeper` is replaced, and it must also set the account filter mode back to the account tree. `load_record_keeper` is also called after every edit (P1), so the reset needs its own call from `TransactionsPresenter.load_record_keeper`.

### B10. A failed import stops halfway

**Confirmed. Risk:** Medium. **Effort:** S-M.

The import stops at the first error but keeps the rows added so far ([import_transactions_presenter.py:128-136](../../../src/presenters/dialog/import_transactions_presenter.py#L128-L136)). The dialog then closes. The message does not contain the row number or the number of imported rows, so a second attempt creates duplicates.

Harmless rows also trigger it:

- **A blank line**, even at the end of the file. `csv.reader` returns an empty list, and `_parse_field` raises "Index out of range" if a needed column uses a single `index`.
- **A zero amount**, such as an information-only row in a bank statement. The model accepts only positive amounts ([cash_objects.py:925-929](../../../src/models/model_objects/cash_objects.py#L925-L929)).

**Fix**

1. Parse all rows first (B2) and skip empty ones.
2. Show all problems with their row numbers before anything is added.
3. If adding still fails, remove the transactions added in this run, or at least report "Imported 41 of 120 rows, stopped at row 42".

### B11. A negative initial balance is deleted without a warning

**Confirmed. Risk:** Medium. **Effort:** S.

The log and the question both say "non-zero", but the test is `> 0` ([account_tree_presenter.py:127](../../../src/presenters/widget/account_tree_presenter.py#L127)). Loans and credit cards with a negative initial balance are deleted at once, and there is no undo.

**Fix:** use `!= 0`. Consider asking before every account deletion, as is done for transactions, securities and exchange rates. Payees, tags, categories and currencies are also removed without a question.

### B14. Deleting an expense together with its refund can fail

**Confirmed. Risk:** Low. **Effort:** S.

Transactions are deleted one by one in selection order ([transactions_presenter.py:443-455](../../../src/presenters/widget/transactions_presenter.py#L443-L455)). If the expense comes first, it is rejected because it is still refunded ([cash_objects.py:709-712](../../../src/models/model_objects/cash_objects.py#L709-L712)). The refund is then deleted and the expense stays. With many refunded expenses selected, each one opens its own error dialog.

**Fix:** delete refunds first, then collect the failures and show them in one message:

```python
transactions = sorted(
    transactions, key=lambda t: not isinstance(t, RefundTransaction)
)
```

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

The other reports open, but pass NaN to their charts. Qt then ignores these points and prints a warning for each. 02-B15 has the same cause in the amount filter.

**Fix:** handle NaN in these places as [account_tree_model.py:425](../../../src/view_models/account_tree_model.py#L425) does: a neutral color, last when sorting, and left out of the charts. Then remove `UNKNOWN_AMOUNT_BUGS` from [test_forms_and_reports.py](../../../tests/presenters/test_forms_and_reports.py).

### B17. The app often crashes while it exits

**Confirmed, reproduced. Risk:** Medium (a crash on almost every second exit, but nothing is lost: saving is finished or was declined by then). **Effort:** S. Found from a crash report on 2026-12-30. Line numbers in this finding refer to `baa5eb1`.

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

## 3. Smaller issues

| ID | Where | Issue | Risk | Effort |
|---|---|---|---|---|
| L1 | [transaction_tags_dialog_presenter.py:79](../../../src/presenters/dialog/transaction_tags_dialog_presenter.py#L79) | Removing an unknown tag asks whether to **create** it, and then does, because `get_attribute` adds missing tags. Show "tag does not exist" instead. | Low | S |
| L2 | [transactions_presenter.py:674-676](../../../src/presenters/widget/transactions_presenter.py#L674-L676) | Reset Columns updates the columns *before* it turns automatic mode on. If automatic mode was off, the update returns early and unneeded columns stay visible. Swap the lines. | Low | S |
| L3 | [transactions_presenter.py:626-634](../../../src/presenters/widget/transactions_presenter.py#L626-L634) | "Selected Total" is not refreshed after an edit, because the selection itself did not change. | Low-Medium | S |
| L4 | [import_transactions_presenter.py:12](../../../src/presenters/dialog/import_transactions_presenter.py#L12) | Imports the `settings` object directly, before `load()` replaces it, so the import always uses default settings. All other files import the module. Also, `astimezone` (L86) reads the date in the *system* zone and can shift it by a day. Change both together: module import and `.replace(tzinfo=...)`. | Low-Medium | S |
| L5 | [file_presenter.py:412](../../../src/presenters/file_presenter.py#L412) | The log prints the number of tags as "Payees". | Low | S |
| L6 | [quotes_update_form_presenter.py:129-131](../../../src/presenters/form/quotes_update_form_presenter.py#L129-L131), [L163-L165](../../../src/presenters/form/quotes_update_form_presenter.py#L163-L165) | After an unexpected error the row stays at "Fetching...". Handle it like `QuoteUpdateError`. | Low | S |
| L7 | [quotes_update_form_presenter.py:189-218](../../../src/presenters/form/quotes_update_form_presenter.py#L189-L218) | Save stores only checked rows, then closes the form. Quotes that were downloaded and unchecked are dropped without the usual question. | Low | S |
| L8 | [currency_form_presenter.py:323-325](../../../src/presenters/form/currency_form_presenter.py#L323-L325) | Moving a data point to a date that already has one overwrites that value without asking. | Low | S |
| L9 | [attribute_report_presenter.py:280](../../../src/presenters/reports/attribute_report_presenter.py#L280) | `transactions is None` can never be true. `_bar_clicked` has the correct test, `len(transactions) == 0`. | Low | S |
| L10 | [cash_transaction_dialog_presenter.py:278-280](../../../src/presenters/dialog/cash_transaction_dialog_presenter.py#L278-L280) | `change_type` compares the transactions with each other. They always have the same type here, so a type change is never logged. Compare with the dialog's type. | Low | S |
| L11 | [account_tree_presenter.py:309-313](../../../src/presenters/widget/account_tree_presenter.py#L309-L313) | Clearing the search leaves the whole tree expanded. Remember the expanded items when a search starts. | Low | S |
| L12 | [transaction_table_form_presenter.py:42](../../../src/presenters/form/transaction_table_form_presenter.py#L42) | `presenters.dialog...` lacks `src.`. It works only because the lazy import is never used at runtime. | Low | S |
| L13 | [net_worth_report_presenter.py:241-247](../../../src/presenters/reports/net_worth_report_presenter.py#L241-L247) | With a "discard" date filter, the end of the *discarded* range becomes the end of the chart. The cash flow report refuses this mode with a message. | Low | S |
| L14 | [import_transactions_presenter.py:81](../../../src/presenters/dialog/import_transactions_presenter.py#L81) | The user guide calls the payee mapping optional, but the import fails if it is empty: `Path("")` is the current folder, which cannot be read as a file. Use `{}` if no file is selected. Found during step 2.2. | Low | S |
| L15 | [security_transaction_dialog_presenter.py:347](../../../src/presenters/dialog/security_transaction_dialog_presenter.py#L347), [security_transfer_dialog_presenter.py:286](../../../src/presenters/dialog/security_transfer_dialog_presenter.py#L286) | The available shares ("/ 10") are too high after the date is moved *before* the original date. The edited shares are added although they were not yet gone on that day. Add them only if the new date is not earlier. Only the hint is wrong. | Low | S |
| L16 | [security_transaction_dialog_presenter.py:84](../../../src/presenters/dialog/security_transaction_dialog_presenter.py#L84) | Duplicating a sale does not show the available shares until a field changes. Call `_update_shares_suffix(())` before the dialog opens, as the transfer presenter does. | Low | S |
| L17 | [security_transfer_dialog_presenter.py:161](../../../src/presenters/dialog/security_transfer_dialog_presenter.py#L161) | If no security is chosen, the message is "Parameter 'name' must be a string." Ask for a security instead. The security transaction dialog does the same once an account is filled in. | Low | S |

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
| [attribute_report_presenter.py:311-313](../../../src/presenters/reports/attribute_report_presenter.py#L311-L313), [category_report_presenter.py:254-256](../../../src/presenters/reports/category_report_presenter.py#L254-L256) | A lambda is added each time transactions are shown and is never removed |
| [cash_flow_report_presenter.py:332-343](../../../src/presenters/reports/cash_flow_report_presenter.py#L332-L343) | The close handler removes the data handler but not itself |

**Fix, in this order.** Setting `WA_DeleteOnClose` alone would cause crashes:

1. Remove both handlers when the table form closes. `TransactionTableFormPresenter` is the natural place: `show_data(..., on_data_changed=..., on_closed=...)` can store the callbacks and clear them itself. This also replaces the manual `append` and `remove` code in three forms.
2. The shared transaction table form becomes a **child of the report** ([transaction_table_form_presenter.py:136](../../../src/presenters/form/transaction_table_form_presenter.py#L136)) and would be deleted with it. Set its parent back to `None` when it closes.
3. Then set `WA_DeleteOnClose` on the report windows.

### P3. Loading a file can filter twice

`_load_record_keeper` loads the transactions first and the account tree second ([main_presenter.py:119-123](../../../src/presenters/main_presenter.py#L119-L123)). If some accounts were unchecked before, the new transactions are first filtered by the *old* accounts. The tree then checks everything, which filters, updates the columns and resizes the table again. Resetting the filter before the transactions are loaded (B9) removes the first pass.

### P4. Double refresh

- **Base currency:** `_base_currency_changed` already ends with `_data_changed()` ([main_presenter.py:314-318](../../../src/presenters/main_presenter.py#L314-L318)), but the currency form fires both events ([currency_form_presenter.py:147-149](../../../src/presenters/form/currency_form_presenter.py#L147-L149), [L166-L167](../../../src/presenters/form/currency_form_presenter.py#L166-L167), [L188-L190](../../../src/presenters/form/currency_form_presenter.py#L188-L190)). Fire one or the other.
- **Accounts:** adding, editing or removing an account updates the tree through `event_update_model` and again through `event_data_changed`.
- **Native balance column:** `update_model_data` calculates the visibility with a simple rule and, after edits, again with a more exact one ([account_tree_presenter.py:102-110](../../../src/presenters/widget/account_tree_presenter.py#L102-L110)). Keep only `_set_native_balance_column_visibility`.

### P5. Key cache

`_derive_key` caches keys by salt and password ([file_presenter.py:61-69](../../../src/presenters/file_presenter.py#L61-L69)). Every save creates a new salt, and since phase 1 every load gets a new `EncryptionSession`, so the cache is never hit. Each save adds an entry, which also holds an extra copy of the password.

**Fix:** remove the cache and derive the key directly.

## 5. Elegance and code smells

### 5.1 Busy dialog helper

Opening a busy dialog, processing events and closing it in `finally` is written out in 17 places. The folder also has 12 `except: raise` blocks, mostly around this code, that do nothing. A context manager next to `create_simple_busy_indicator` replaces this:

```python
@contextmanager
def busy_indicator(parent: QWidget, text: str) -> Iterator[BusyDialog]:
    dialog = create_simple_busy_indicator(parent, text)
    dialog.open()
    QApplication.processEvents()
    try:
        yield dialog
    finally:
        dialog.close()
```

The seven `..._with_busy_dialog` wrappers in the reports then become one shared method that also handles errors, which fixes B1 for reports. Risk: Low. Effort: S.

### 5.2 Two transaction tables with the same logic

[transactions_presenter.py](../../../src/presenters/widget/transactions_presenter.py) and [transaction_table_form_presenter.py](../../../src/presenters/form/transaction_table_form_presenter.py) each contain their own copy of:

- the column sets and `_update_table_columns`
- `_edit_transactions`, `_add_tags`, `_remove_tags`
- the selected total

The copies have already drifted apart: one has the missing `return` (L1 in audit 3), the other ignores security transactions and dividends (L6 in audit 3).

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

The two presenters (247 lines each) differ mostly in names. Since phase 1, the tag form asks about a merge *before* it changes anything, while the payee form still merges inside an `except` block ([payee_form_presenter.py:154-172](../../../src/presenters/form/payee_form_presenter.py#L154-L172)). Keep the version of the tag form. One `AttributeFormPresenter` with the attribute type, a display name and the function that returns the relevant transactions would replace both. The views need common signal names first. Saves about 200 lines. Risk: Low. Effort: M.

### 5.4 Account dialogs

The cash and security account presenters share about 70 nearly identical lines for position limits, parent lookup and item index ([cash_account_dialog_presenter.py:181-245](../../../src/presenters/dialog/cash_account_dialog_presenter.py#L181-L245)). A base class like `TransactionDialogPresenter` can hold them, with the account type as a class attribute. The account group presenter probably fits too, but I did not read it. Risk: Low. Effort: S-M.

### 5.5 Search pattern check

The line `if ("[" in pattern and "]" not in pattern) or "[]" in pattern` occurs 19 times. Add `set_wildcard_filter(proxy, pattern) -> bool` to `presenters/utilities/`. Risk: Low. Effort: S.

### 5.6 Cash flow report setup

The total and periodic reports repeat about 50 lines that collect and check transactions, dates and accounts ([cash_flow_report_presenter.py:92-149](../../../src/presenters/reports/cash_flow_report_presenter.py#L92-L149), [L169-L228](../../../src/presenters/reports/cash_flow_report_presenter.py#L169-L228)). One method can return a small dataclass, or `None` if the report cannot run. Both copies also print the *date* filter's mode in the *account* filter's error message (L132, L211). Risk: Low. Effort: S.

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
| 1 | Busy dialog helper with error handling in all reports; calculate before the reset in forms | B1, 5.1 | S |
| 2 | Parse the CSV first; reject transfers between currencies; report row numbers | B2, B3, B10, L4 | S-M |
| 4 | Read account state from the filter, not the form; reset the filter on load | B6-B9, P3 | M |
| 6 | Independent small fixes | B11, B14, B16, B17, L1-L3, L5-L13 | S |
| 7 | Refresh hidden forms only when opened; remove double refreshes | P1, P4 | S-M |
| 8 | Share the transaction table logic; add callbacks to `show_data`; free closed reports | 5.2, P2 | M |
| 9 | Remaining clean-ups | 5.3-5.10, P5 | M |

### Regression tests to add

The fixtures in [tests/presenters/conftest.py](../../../tests/presenters/conftest.py) set up icons and isolate the events. These tests need little or no Qt:

1. CSV import: wrong encoding, empty file, blank lines, an invalid row in the middle, and a transfer between two currencies.
2. The filter after loading a second file equals the default filter.
3. Closing the filter form by each route (OK, Close, X, Escape) leaves the mode and checked accounts matching the active filter.
4. The net worth chart total equals the sum of the checked accounts when a group is partly checked.
5. Each report and form opens, or shows a message, when an exchange rate is missing.
6. Deleting an expense and its refund works in either order.
7. The main window is hidden after `close()` is confirmed, with `quit` replaced by a function that calls `view.close()` (B17).
