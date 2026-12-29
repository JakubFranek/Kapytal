# Audit 5: src/views

2026-12-20, branch `refactor/chronological-key` at `800110d`. Updated 2026-12-29 after phase 1 of the [plan](07-plan.md), `develop` at `235c97c`: L8 is fixed and has been removed, and line numbers refer to that commit.

**Scope:** [src/views/](../../../src/views/), without `ui_files/`. This also covers the chart part of backlog item 9 in the [architecture map](00-architecture-map.md).

| Read | Files |
|---|---|
| In full | `main_view`, `transaction_table_widget`, `account_tree_widget`, `transaction_filter_form`; all five transaction dialogs; `utilities/`, `base_classes/`, `constants`; all other widgets in `widgets/`; all chart views; the attribute, category, periodic cash flow and net worth reports; the security, currency, settings and quotes forms; the quote, tags, import, select item and cash account dialogs |
| In part | `icons`, `colors`, the date chart callout (compared with the general one), payee and tag forms and dialogs (compared with each other), total cash flow report, transaction table form, welcome and load data dialogs |
| Not read | Category form; security account form; password, about, currency, category, security, account group, security account and add exchange rate dialogs |

Presenters and models were read where needed to confirm a finding. From `ui_files/`, only spin box limits and decimals were looked up.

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
| B1 | Editing the total of a transaction with split tags silently shrinks the tag amounts | Confirmed (Qt) | High | S |
| B2 | Editing several transfers between the same two accounts quits the app | Confirmed (Qt) | High | S |
| B3 | "Leave empty to keep current values" does not work for accounts | Confirmed | Medium-High | S |
| B4 | Stepping an amount down to zero in an edit dialog can quit the app | Confirmed (Qt) | Medium-High | S |
| B5 | Retyping the maximum in the amount filter destroys the minimum | Confirmed (Qt) | Medium | S |
| B6 | The refund dialog always uses two decimals | Confirmed (Qt) | Medium | S |
| B7 | Swapping accounts rounds amounts, and quits the app in bulk edit | Confirmed | Medium | S |
| B8 | Tag completion garbles names that contain a space | Confirmed | Medium | S |
| B9 | Securities with "[" in their name cannot be used in transactions | Confirmed | Medium | S |
| B10 | The category bar chart can show the wrong category, or nothing | Confirmed | Medium | S |
| B11 | Expand All in net worth reports does not show the native balance column | Confirmed (Qt) | Low-Medium | S |
| B12 | Quote dialogs round to nine decimals | Confirmed (Qt) | Low-Medium | S |
| B13 | A chart with one data point can have an unusable value axis | Confirmed | Low | S |
| B14 | Editing several transactions rounds shared share counts, and fails for equal numbers | Confirmed (Qt) | High | S |
| B15 | Saving a security transaction rounds its price to the decimals in the settings | Confirmed (Qt) | Medium | S |

Section 3 lists smaller bugs, section 4 performance and section 5 elegance.

**Start with B1-B4.** B1 saves wrong data without a message. B2 and B3 together mean that bulk editing of cash transfers hardly works. All of them are small fixes.

**Common cause:** B1 and B5 both come from spin boxes that report every typed digit as a finished value. B2, B4 and part of B7 come from amounts that are `None` in "Keep current values" mode. Sections 5.2 and 5.3 address both at the root.

**Already reported, not repeated here**

| Topic | Where |
|---|---|
| Hidden Date column breaks selection; slow selection and search | [Audit 3](03-view-models.md), B1, P1, P2 |
| Sunburst chart divides by zero if subcategories cancel out | [Audit 3](03-view-models.md), B9 |
| Closed report windows are never freed | [Audit 4](04-presenters.md), P2 |
| Escape or X in the filter form skips the presenter | [Audit 4](04-presenters.md), B6 |

## 2. Bugs

### B1. Editing the total silently shrinks split tag amounts

**Confirmed (Qt). Risk:** High (wrong data, no message). **Effort:** S.

`QDoubleSpinBox` emits `valueChanged` after **every typed digit**, because keyboard tracking is on by default and the project never turns it off. `_amount_changed` uses each of these values as the new maximum of all split rows ([cash_transaction_dialog.py:666-667](../../../src/views/dialogs/cash_transaction_dialog.py#L666-L667), [L620-L633](../../../src/views/dialogs/cash_transaction_dialog.py#L620-L633)). A spin box lowers its value when its maximum drops, but does not raise it again.

**Example:** a transaction of 100 has the split tag "Food: 60". The user selects the total and types `200`.

| Typed | New maximum | Tag amount |
|---|---:|---:|
| `2` | 2 | 2 |
| `20` | 20 | 2 |
| `200` | 200 | **2** |

The result is valid, so it is saved. The tag rows may be out of sight below the category rows.

Split **categories** are also affected, but visibly: every digit calls `_equalize_split_category_amounts` (L668-L669), which replaces the user's split with equal parts.

**Fix:** `self.amountDoubleSpinBox.setKeyboardTracking(False)`. The signal then fires once, on Enter or when focus leaves. Also decide what a changed total should do to an existing split. Scaling all rows by `new / old` would keep the user's proportions.

### B2. Editing several transfers between the same two accounts quits the app

**Confirmed (Qt). Risk:** High. **Effort:** S.

If both accounts use the same currency, `_set_exchange_rate` copies the sent amount to the received amount ([cash_transfer_dialog.py:218-220](../../../src/views/dialogs/cash_transfer_dialog.py#L218-L220)):

```python
self.receivedDoubleSpinBox.setValue(float(self.amount_sent))
```

In bulk edit, `amount_sent` is `None` while the box shows "Keep current values". `float(None)` raises `TypeError`, outside the `try` block that follows.

**To reach it:** select two transfers from account A to account B, same currency, and click Edit. The presenter fills in both accounts *before* the amounts ([cash_transfer_dialog_presenter.py:98-101](../../../src/presenters/dialog/cash_transfer_dialog_presenter.py#L98-L101)), so the error occurs while the dialog opens, even if the amounts are equal. Choosing such a pair by hand in bulk edit has the same effect.

**Fix:** use `0` if `amount_sent` is `None`. The received box then also shows "Keep current values", which is correct.

### B3. "Leave empty to keep current values" does not work for accounts

**Confirmed. Risk:** Medium-High (feature does not work; nothing is lost). **Effort:** S.

If the selected transactions have different accounts, the presenters set the account field to `""`, and its placeholder says "Leave empty to keep current values". The getters below only recognise the literal text "Keep current values" and return `""` instead of `None`:

| Dialog | Getters |
|---|---|
| Cash transfer | [cash_transfer_dialog.py:117-121](../../../src/views/dialogs/cash_transfer_dialog.py#L117-L121), [L128-L132](../../../src/views/dialogs/cash_transfer_dialog.py#L128-L132) |
| Security transfer | [security_transfer_dialog.py:103-107](../../../src/views/dialogs/security_transfer_dialog.py#L103-L107), [L114-L118](../../../src/views/dialogs/security_transfer_dialog.py#L114-L118) |
| Security transaction | [security_transaction_dialog.py:152-156](../../../src/views/dialogs/security_transaction_dialog.py#L152-L156), [L163-L167](../../../src/views/dialogs/security_transaction_dialog.py#L163-L167) |

`RecordKeeper` then looks up an account with an empty path ([record_keeper.py:665-671](../../../src/models/record_keeper.py#L665-L671)) and the user sees "An Account with path='' does not exist". Even a change of description or tags cannot be saved. For transfers this dates from `182556b`, which replaced the "Keep current values" list entry with a placeholder.

**Fix:** as in `CashTransactionDialog.account_path` ([cash_transaction_dialog.py:147-151](../../../src/views/dialogs/cash_transaction_dialog.py#L147-L151)), return `None` for empty text in the bulk edit modes.

### B4. Stepping an amount down to zero can quit the app

**Confirmed (Qt). Risk:** Medium-High. **Effort:** S.

At its minimum, a spin box with a special value text shows "Keep current values" instead of `0`. Arrow keys, Page Down and the mouse wheel reach this state at once. After typing `0`, the text changes when focus leaves.

| Case | What fails |
|---|---|
| Security transactions, bulk edit: step **Total** to 0 while shares and price are set | `get_spinbox_value_as_decimal` is called without a check for the special text and raises `InvalidOperation` ([security_transaction_dialog.py:447](../../../src/views/dialogs/security_transaction_dialog.py#L447); also [L423](../../../src/views/dialogs/security_transaction_dialog.py#L423), [L457](../../../src/views/dialogs/security_transaction_dialog.py#L457), [L468](../../../src/views/dialogs/security_transaction_dialog.py#L468)) |
| One cash transaction with split categories: step **Amount** to 0 | `_equalize_split_category_amounts` raises `ValueError("Expected Decimal, received None.")` ([cash_transaction_dialog.py:637-638](../../../src/views/dialogs/cash_transaction_dialog.py#L637-L638)). The reset to a single row at L650-L658 only covers `EDIT_MULTIPLE`. |
| The same dialog with amount 0: add a split row, or scale a split tag | `setMaximum(None)` ([L488](../../../src/views/dialogs/cash_transaction_dialog.py#L488), [L587](../../../src/views/dialogs/cash_transaction_dialog.py#L587)) or `None * Decimal` ([split_tag_row_widget.py:145](../../../src/views/widgets/split_tag_row_widget.py#L145)) raises `TypeError` |

**Fix:**
1. In the cash dialog, set the special text only for bulk edit. L97 uses `edit_mode != EditMode.ADD`; the other dialogs use the bulk modes. "Keep current values" has no meaning for a single transaction.
2. In the security dialog, add a `_total` property that returns `None` for the special text, like `shares` and `amount_per_share`, and handle `None` at the four lines above.

### B5. Retyping the maximum in the amount filter destroys the minimum

**Confirmed (Qt). Risk:** Medium (wrong filter, easy to miss). **Effort:** S.

The current maximum is used as the limit of the minimum box ([transaction_filter_form.py:504-506](../../../src/views/forms/transaction_filter_form.py#L504-L506), [L924-L927](../../../src/views/forms/transaction_filter_form.py#L924-L927)). As in B1, this happens for each digit. With a minimum of 100 and a maximum of 500, retyping the maximum as `600` first gives `6`, and the minimum becomes 6.

Two related problems:
- The presenter sets the minimum first and the maximum second ([transaction_filter_form_presenter.py:428-435](../../../src/presenters/form/transaction_filter/transaction_filter_form_presenter.py#L428-L435)). If the form still shows a smaller, discarded maximum, the restored minimum is cut to it. Pressing OK then applies the wrong filter.
- In a new form the limit is 0, so no minimum can be typed until a maximum is set.

**Fix:** remove the link between the boxes. `CashAmountFilter` already rejects `minimum > maximum`, and the presenter shows that error as a message.

### B6. The refund dialog always uses two decimals

**Confirmed (Qt). Risk:** Medium. **Effort:** S.

Neither `RefundRowWidget` ([refund_row_widget.py:28-33](../../../src/views/widgets/refund_row_widget.py#L28-L33)) nor the total in `RefundTransactionDialog` ([refund_transaction_dialog.py:60](../../../src/views/dialogs/refund_transaction_dialog.py#L60)) sets decimals, so Qt's default of two applies. The split rows in the cash dialog do set them.

- **More than two decimals:** an expense of 0.00123456 BTC appears as 0.00, and its maximum is also rounded to 0.00. It cannot be refunded. For a currency with three decimals, a full refund can be off by a fraction.
- **No decimals (JPY):** the dialog accepts amounts that do not exist in that currency.

**Fix:** pass `currency.decimals` to the row widget and set it on both boxes **before** limits and values. `amount_decimals` (L149-L151) lacks a `return`; nothing uses it, so delete it.

### B7. Swapping accounts rounds amounts, and quits the app in bulk edit

**Confirmed. Risk:** Medium. **Effort:** S.

`_swap_accounts` ([cash_transfer_dialog.py:346-360](../../../src/views/dialogs/cash_transfer_dialog.py#L346-L360)) moves the amounts first and updates the decimals of each box afterwards.

- **Rounding:** swapping 1,000.55 CZK → 6,500 JPY puts 1,000.55 into a box that still has no decimals. It becomes 1,001.00 CZK.
- **Bulk edit:** an amount of "Keep current values" is read as `None`, and `setValue(None)` raises `TypeError`, which quits the app.

**Fix:** set the accounts, call `_set_spinboxes_currencies` with the spin box signals blocked, and then set the amounts with `None` replaced by 0.

### B8. Tag completion garbles names that contain a space

**Confirmed. Risk:** Medium. **Effort:** S.

The search text is stripped, but its length is then cut from the **unstripped** text ([multiple_tags_selector_widget.py:77-79](../../../src/views/widgets/multiple_tags_selector_widget.py#L77-L79), [L86-L88](../../../src/views/widgets/multiple_tags_selector_widget.py#L86-L88)):

| Step | Value |
|---|---|
| User types | `Car ` (with a space, on the way to "Car insurance") |
| Stored prefix | `Car`, 3 characters |
| Text after removing 3 characters | `C` |
| After choosing "Car insurance" | `CCar insurance` |

The app then asks whether to create that new tag. A quick "Yes" leaves a wrong tag in the file. All transaction dialogs use this widget.

**Fix:** replace everything after the last semicolon. `_prefix` is then no longer needed:

```python
head, separator, _ = self.line_edit.text().rpartition(";")
self.line_edit.setText(f"{head}{separator} {text}".lstrip())
```

### B9. Securities with "[" in their name cannot be used

**Confirmed. Risk:** Medium. **Effort:** S.

The dialogs show a security as `Name [SYMBOL]` and recover the name by cutting the text at the **first** `[` ([security_transaction_dialog.py:332-334](../../../src/views/dialogs/security_transaction_dialog.py#L332-L334), [security_transfer_dialog.py:262-264](../../../src/views/dialogs/security_transfer_dialog.py#L262-L264)). `NameMixin` allows brackets, so "World ETF [Acc]" is read as "World ETF" and not found. The amount fields stay disabled, and existing transactions of that security cannot be edited.

**Fix:** build a `dict[str, Security]` from display text to security once, and use it in both directions. This also replaces the loops in `_get_security`.

### B10. The category bar chart can show the wrong category, or nothing

**Confirmed. Risk:** Medium (wrong numbers in a report). **Effort:** S.

Both problems are in `_convert_category_stats_to_bar_data` ([category_report.py:259-320](../../../src/views/reports/category_report.py#L259-L320)):

- **Wrong category:** the chart shows top-level categories, but L308-L312 searches *all* statistics by `category.name`, which is only the last part of the path. With both "Insurance" and "Car/Insurance", the bar takes whichever comes first. If "Insurance" has no transactions in a period, it always shows the amount of "Car/Insurance".
- **Empty chart:** the currency is read from the first period (L265-L268). If that period has no income (or expenses), the function returns nothing and the whole chart is blank. This is likely when the first month is incomplete.

**Fix:** look only at statistics with `category.parent is None`, and read the currency from `stats["Total"]`, as the attribute report does ([attribute_report.py:250-253](../../../src/views/reports/attribute_report.py#L250-L253)). P3 replaces this code anyway.

### B11. Expand All in net worth reports does not show the native balance column

**Confirmed (Qt). Risk:** Low-Medium. **Effort:** S.

`TreeAndSunburstReport` has `expand_all` and `collapse_all` methods that emit `signal_tree_expanded_state_changed`, and the presenter uses this signal to show or hide the native balance column. But the buttons are connected directly to the tree view ([tree_and_sunburst_report.py:43-44](../../../src/views/reports/tree_and_sunburst_report.py#L43-L44)), so these methods never run. `expandAll()` does not emit `expanded` for each item, so the column stays hidden while foreign currency accounts are visible.

**Fix:** connect the actions to `self.expand_all` and `self.collapse_all`, as `AccountTreeWidget` does.

### B12. Quote dialogs round to nine decimals

**Confirmed (Qt). Risk:** Low-Medium. **Effort:** S.

`SetExchangeRateDialog` sets the value **before** the decimals ([set_exchange_rate_dialog.py:48-51](../../../src/views/dialogs/set_exchange_rate_dialog.py#L48-L51)), so the value is first rounded to the nine decimals from the `.ui` file. The setting allows up to 18. `SetSecurityPriceDialog` always uses nine ([set_security_price_dialog.py:45-46](../../../src/views/dialogs/set_security_price_dialog.py#L45-L46)) and ignores `amount_per_share_decimals`.

Opening an existing very small rate and pressing OK overwrites it with the rounded number. Below 5e-10 it becomes 0.

Fewer decimals are lossy too: with the default setting of four, editing a downloaded rate of 0.0412345 shows 0.0412 and saves that.

**Fix:** set the decimals first, and use `max(setting, decimals of the value)` when editing.

### B13. A chart with one data point can have an unusable value axis

**Confirmed. Risk:** Low. **Effort:** S.

For a single point, the axis range is ±10%, rounded to **whole numbers** ([date_line_chart_view.py:128-132](../../../src/views/widgets/charts/date_line_chart_view.py#L128-L132)). A rate of 0.04 gives a range of 0 to 0. For a negative net worth, minimum and maximum are swapped.

**Fix:** `margin = abs(value) * 0.1 or 1`, then `setRange(value - margin, value + margin)` without rounding.

### B14. Editing several transactions rounds shared share counts, and fails for equal numbers

**Confirmed (Qt). Risk:** High (wrong data, no message). **Effort:** S. Found during step 2.5 of the [plan](07-plan.md).

A bulk edit fills a field if all transactions have the same value in it. Three cases go wrong:

- **Shares are rounded:** if the securities differ, the shares box keeps its default of zero decimals. Two purchases of 1.25 shares are both saved as 1 share, even if only the description was changed. `_security_changed` returns before it sets the decimals ([security_transaction_dialog.py:511-527](../../../src/views/dialogs/security_transaction_dialog.py#L511-L527)). `SecurityTransferDialog` does the same.
- **Equal number, different currencies:** `run_edit_dialog` compares amounts without their currency ([cash_transaction_dialog_presenter.py:137-140](../../../src/presenters/dialog/cash_transaction_dialog_presenter.py#L137-L140)). For 100 CZK and 100 EUR it fills in 100, and pressing OK always ends with an error message.
- **Equal tag amounts, different totals:** two transactions of 100 and 200, each with the split tag "Food: 50". The dialog splits the tags while the total is "Keep current values", so `setMaximum(None)` raises `TypeError` and quits the app ([split_tag_row_widget.py:136](../../../src/views/widgets/split_tag_row_widget.py#L136)).

**Fix:** use the largest number of decimals of all securities while none is selected, as `CashTransferDialog` does for accounts. Compare `CashAmount` instead of its value. Leave the tags empty if the totals differ.

### B15. Saving a security transaction rounds its price

**Confirmed (Qt). Risk:** Medium (wrong data, no message). **Effort:** S. Found during step 3.3.

The price box always has the number of decimals from the settings, four by default ([security_transaction_dialog.py:89-91](../../../src/views/dialogs/security_transaction_dialog.py#L89-L91)). A price of 0.123456789 is shown as 0.1235, and OK saves that, even if only the description was changed. Duplicating has the same effect. Prices with more decimals come from a CSV import, or from a time when the setting was higher.

[test_save_price_with_many_decimals](../../../tests/presenters/dialog/test_edit_dialogs.py) is marked as an expected failure because of this finding.

**Fix:** as in B12: use the larger of the setting and the decimals of the edited prices.

## 3. Smaller issues

| ID | Where | Issue | Risk | Effort |
|---|---|---|---|---|
| L1 | [cash_transaction_dialog.py:602-608](../../../src/views/dialogs/cash_transaction_dialog.py#L602-L608) | Clicking Remove on the last split tag row keeps the tag, now with the full amount. If this is meant as "undo split", use a different icon or tooltip; otherwise clear the tag. | Low-Medium | S |
| L2 | [cash_transaction_dialog.py:677-680](../../../src/views/dialogs/cash_transaction_dialog.py#L677-L680) | After a row is removed, the list of fixed rows can be full. The next edit may then drop the row being edited, and its new amount is overwritten. Move an edited row to the end of the list before shortening it. | Low-Medium | S |
| L3 | [cash_transaction_dialog.py:635-645](../../../src/views/dialogs/cash_transaction_dialog.py#L635-L645) | Rounding up can exceed a small total: 3 JPY in 5 rows gives 5 × 1, and the first row cannot go below 0. The rows then do not add up. Round down and give the rest to the first row. | Low | S |
| L4 | [multiple_tags_selector_widget.py:45](../../../src/views/widgets/multiple_tags_selector_widget.py#L45) | Checks for empty names before stripping, so `Food; ` contains an empty tag and the transaction is rejected. Strip first, then filter. The special case for `("",)` at L62 can then go. | Low-Medium | S |
| L5 | [security_transaction_dialog.py:416-427](../../../src/views/dialogs/security_transaction_dialog.py#L416-L427) | When focus leaves a box, the price is recalculated from the rounded total. Entering 3 shares at 1.2345 turns the price into 1.2333. If the total rounds to 0, the price becomes 0. **Please check the intent.** If the paid total is the reference, a short comment would help; if not, skip this when the user typed the price. | Medium | S |
| L6 | [attribute_report.py:165](../../../src/views/reports/attribute_report.py#L165), [category_report.py:172](../../../src/views/reports/category_report.py#L172), [cashflow_periodic_report.py:118](../../../src/views/reports/cashflow_periodic_report.py#L118) | `setIcon(Qt.ToolButtonStyle...)` should be `setToolButtonStyle(...)` on the button. It would raise `TypeError`, but today nobody calls it with `enabled=False`. | Low | S |
| L7 | [import_transactions_dialog.py:74-76](../../../src/views/dialogs/import_transactions_dialog.py#L74-L76), [load_data_dialog.py:31-33](../../../src/views/dialogs/load_data_dialog.py#L31-L33) | Cancelling the file picker clears the path chosen earlier. | Low | S |
| L9 | [transaction_table_widget.py:426-432](../../../src/views/widgets/transaction_table_widget.py#L426-L432) | Loading the saved column order also moves sections, so "Save Column Order" is enabled although nothing changed. Disable it at the end of `load_column_order`. | Low | S |
| L10 | [pie_chart_view.py:57](../../../src/views/widgets/charts/pie_chart_view.py#L57), [L118-L121](../../../src/views/widgets/charts/pie_chart_view.py#L118-L121) | A click on "(others)" opens an empty transaction table, because L9 in [audit 4](04-presenters.md) does not stop it. Ignore that slice here, and add it only if it is not zero. | Low | S |
| L11 | [pie_chart_view.py:68](../../../src/views/widgets/charts/pie_chart_view.py#L68) | `data_.index(...)` gives two equal entries the same colour and searches the list for every slice. Use `zip(data_, colors_)`. | Low | S |
| L12 | [date_line_chart_view.py:190](../../../src/views/widgets/charts/date_line_chart_view.py#L190) | The distance mixes milliseconds with money, so the vertical distance has practically no effect. Divide each by its axis range. | Low | S |
| L13 | [colors.py:106-117](../../../src/views/colors.py#L106-L117) | The Bezier formula uses `1 - x**2` instead of `(1 - x)**2`. Middle colours are brighter than intended. The colours will change visibly, so check the look after fixing. | Low | S |
| L14 | [helper_functions.py:25-48](../../../src/views/utilities/helper_functions.py#L25-L48) | Codes such as `%I`, `%A` or `%j` are not converted and appear literally. The check at the end cannot detect this, because `toString` does not raise for unknown text. Raise if a `%` is left. | Low | S |
| L15 | [helper_functions.py:18-22](../../../src/views/utilities/helper_functions.py#L18-L22) | **Confirmed in step 3.3; quits the app.** Amounts are read by parsing the *displayed* text, which was written by `QLocale` and is read with Python's `locale`. With the number format `1234.5678` (no separator of thousands), the settings use the locale "C". Qt still writes `1,234.50`, because all amount boxes show the group separator, and Python then raises `InvalidOperation`. **To reach it:** choose this format, restart and type an amount of 1,000 or more. Section 5.3 removes the dependency. [test_read_amount_in_every_number_format](../../../tests/views/utilities/test_helper_functions.py) is marked as an expected failure. | High | S |

## 4. Performance

Nothing was measured. The gains are estimates from the code.

| ID | Finding | Gain | Effort |
|---|---|---|---|
| P1 | Dialogs, menus and busy indicators are never freed | Medium | S |
| P2 | Charts handle each mouse move several times after a reload | Medium | S |
| P3 | Bar chart data is built with nested searches | Medium | S |
| P4 | The line chart checks every point on each mouse move | Medium | S |
| P5 | Completion lists are sorted up to three times per dialog | Low-Medium | S |

### P1. Dialogs, menus and busy indicators are never freed

**Confirmed (Qt).** Audit 4 (P2) describes this for reports, but it applies to almost everything that opens. Each object has a Qt parent that lives as long as the app, so closing only hides it. The only dialog that is deleted is `SelectItemDialog` ([select_item_dialog.py:84](../../../src/views/dialogs/select_item_dialog.py#L84)).

| Created on | What stays in memory |
|---|---|
| Every add, edit or duplicate | The whole dialog, with several copies of all descriptions, payees, categories and tags |
| Every security transaction dialog | Also a connection to `app.focusChanged` ([security_transaction_dialog.py:413-414](../../../src/views/dialogs/security_transaction_dialog.py#L413-L414)): each old dialog still runs code on each focus change |
| Every sort | A `BusyDialog` ([transaction_table_widget.py:391](../../../src/views/widgets/transaction_table_widget.py#L391)), and the same in reports |
| Every right click | A `QMenu`, in 8 classes |

**Fix:**
- **Dialogs:** call `self._dialog.deleteLater()` in the presenter **after** `exec()` returns, as `ask_user_for_selection` does. Avoid `WA_DeleteOnClose` here, because presenters use the dialog after closing it.
- **Busy indicator:** a context manager that opens, closes and deletes it. This is the same helper as in section 5.1 of [audit 4](04-presenters.md).
- **Menus:** create the menu once in `__init__` and only update it. Alternatively, set `WA_DeleteOnClose` on it.

### P2. Charts handle each mouse move several times

**Confirmed.** Four charts connect `signal_mouse_move` inside `load_data`, so each reload adds one more call per mouse move:

| Chart | Connection | Reloaded when |
|---|---|---|
| Periodic cash flow | [cash_flow_periodic_chart_view.py:179](../../../src/views/widgets/charts/cash_flow_periodic_chart_view.py#L179) | The data selection changes |
| Stacked bars | [stacked_bar_chart_view.py:101](../../../src/views/widgets/charts/stacked_bar_chart_view.py#L101) | Income or expense is selected |
| Pie | [pie_chart_view.py:82](../../../src/views/widgets/charts/pie_chart_view.py#L82) | The type or period changes |
| Total cash flow | [cash_flow_total_chart_view.py:122](../../../src/views/widgets/charts/cash_flow_total_chart_view.py#L122) | Loaded once per report, so harmless today |

The periodic chart also adds a new hidden callout to the same chart on every reload (L184), and the stacked bar chart keeps its old `QGraphicsScene` (L103).

**Fix:** connect in `__init__`, as `SunburstChartView` does. The signal is only used inside the class, so `mouseMoveEvent` can simply call `update_callout` directly.

### P3. Bar chart data is built with nested searches

**Confirmed.** For every name and every period, both conversion functions search the period's list from the start ([attribute_report.py:288-302](../../../src/views/reports/attribute_report.py#L288-L302), [category_report.py:304-318](../../../src/views/reports/category_report.py#L304-L318)). The ranking before it also uses `list.index` for each pair. With 500 payees and 60 months this can mean millions of comparisons on the UI thread, each time the type is switched.

**Fix:** one shared function that builds a dictionary per period. It also fixes B10:

```python
balances = {
    period: {name: balance for name, balance in items}
    for period, items in stats.items()
    if period not in {"Total", "Average"}
}
```

Ranking by the total over all periods would be simpler than the sum of ranks, but changes the order of the bars.

The chart itself then gets one bar set and one legend entry **per payee**. Beyond about 20 it is hard to read and probably slow. Consider grouping small ones as "(others)", as the pie chart does.

### P4. The line chart checks every point on each mouse move

**Confirmed.** `_find_nearest_point` converts and measures all points on every mouse move ([date_line_chart_view.py:175-201](../../../src/views/widgets/charts/date_line_chart_view.py#L175-L201)). Ten years of daily prices are about 3,650 points. `mouseMoveEvent` also converts the date format again each time (L144).

**Fix:** keep the x values in a sorted list, use `bisect` to find those within `x_dist_max`, and compare only them. Store the date format in `load_data`. There, `self._series.replace(points)` can replace the `append` calls in a loop.

### P5. Completion lists are sorted up to three times

**Confirmed.** Presenters sort the names, `SmartComboBox.load_items` sorts them with Unicode normalisation, and `SmartCompleter` does the same again ([smart_combo_box.py:31](../../../src/views/widgets/smart_combo_box.py#L31), [smart_completer.py:11-13](../../../src/views/widgets/smart_completer.py#L11-L13)). The description field does this for every distinct description in the file, each time a dialog opens. Every split category row repeats it for all categories.

**Fix:** let `SmartCompleter` accept an already sorted list, and remove the sorting in the presenters. `self.addItems(items)` is faster than adding items in a loop. If opening a dialog still feels slow with a large file, create the description completer on the first key press.

## 5. Elegance and code smells

### 5.1 The five transaction dialogs share no code

Cash transaction, cash transfer, security transaction, security transfer and refund repeat the same parts:

| Repeated | Copies |
|---|---:|
| `datetime_`, `min_datetime`, `description` | 5 |
| Date format with `" hh:mm"` and Monday as first day | 5 |
| Buttons and window title per edit mode | 4 |
| `EditMode` enum and "Keep current values" handling | 4 |
| `_handle_button_box_click`, almost identical | 23 files in `src/views` |

The copies have drifted apart, and B3 and B4 are the result: each was right in one dialog and wrong in others.

**Proposal:** a `TransactionDialog(CustomDialog)` base class with these parts, introduced one dialog at a time. Expected result: about 300 fewer lines. Risk: Medium, as there are no view tests. Effort: M.

### 5.2 "Keep current values"

The code compares displayed text with a constant in every getter, and each caller must remember that the amount may be `None`. Two helpers would put the rule in one place:

```python
def get_optional_decimal(spinbox: QDoubleSpinBox) -> Decimal | None:
    """Returns None if the spin box shows its special value text."""
    if spinbox.specialValueText() and spinbox.value() == spinbox.minimum():
        return None
    return get_spinbox_value_as_decimal(spinbox)
```

The second helper returns `combo.currentText() or None` for bulk edit. `_disable_account` ([cash_transaction_dialog.py:352-354](../../../src/views/dialogs/cash_transaction_dialog.py#L352-L354)) still writes the old constant, which `account_path` would return as a real path. It works only because the presenter overwrites it; remove that line.

Note one change: with this helper, a typed `0` also means "keep". Today that happens only once focus leaves the box. Risk: Low. Effort: S.

### 5.3 Reading numbers from spin boxes

`get_spinbox_value_as_decimal` can work without any locale:

```python
def get_spinbox_value_as_decimal(spinbox: QDoubleSpinBox) -> Decimal:
    spinbox.interpretText()  # commit text that is still being typed
    return Decimal(f"{spinbox.value():.{spinbox.decimals()}f}")
```

The precision is the same, because the displayed text also comes from the same `float`. It never raises and fixes L15. The type hint should be `QDoubleSpinBox`, as `QSpinBox` has no decimals.

`interpretText()` matters once keyboard tracking is off (B1). It can emit `valueChanged`, so check the handlers in the security dialog when introducing it. Risk: Low-Medium, as 19 places use the function. Effort: S.

### 5.4 `CashTransactionDialog` (763 lines)

Split rows take up about half of the class:

- `hasattr(self, "_category_rows")` appears many times because setters run before the rows exist. Set `self._category_rows = []` and `self._tag_rows = []` at the start of `__init__`.
- The form rows are addressed by the fixed numbers 6 and 7. Inserting a field above them would break splitting.
- One attribute, `add_row_widget`, is used for both categories and tags.
- Whether the dialog is in split mode is derived from the number or type of the rows, and each place does it differently.

**Proposal:** two widgets, `CategoryAmountsWidget` and `TagAmountsWidget`. Each stays in the form permanently, switches between single and split mode by itself, and offers `pairs`, `set_total`, `set_currency` and `set_categories` / `set_tag_names`. The dialog then no longer rebuilds its layout, and the amount logic (B1, L2, L3) can be tested separately. Do this after the small fixes. Risk: Medium. Effort: M.

### 5.5 `TransactionFilterForm` (1,027 lines)

The form has 39 signals and 29 actions, and most of the code repeats one pattern per filter: create an action, set its icon, connect it, assign it to a button.

- **Small step:** a helper `_setup_action(button, text, icon, slot) -> QAction` reduces `_initialize_buttons` from about 220 lines to about 60. The search icons and mode combo boxes can be handled in loops. Risk: Low. Effort: S.
- **Larger step:** the tag, payee, currency and security filters are the same widget: mode, search, select all, unselect all, list and a counter in the title. One `CheckableListFilterWidget`, used four times, would replace about 20 signals. The presenters for these filters are already separate, so it fits well. Needs changes to the `.ui` file. Risk: Medium. Effort: M.

### 5.6 `CustomDialog` and `CustomWidget`

- `QDialog` already closes on Escape. `CustomDialog.keyPressEvent` ([custom_dialog.py:11-14](../../../src/views/base_classes/custom_dialog.py#L11-L14)) calls `close()` and then the base method, which rejects the dialog a second time.
- 15 dialogs override `reject` only to log that they are closing.

Both can be replaced by one method in `CustomDialog`, as every way of closing a dialog goes through `done`:

```python
def done(self, result: int) -> None:
    logging.debug(f"Closing {self.__class__.__name__}")
    super().done(result)
```

Risk: Low. Effort: S.

### 5.7 Charts

Five charts repeat the fonts, the render settings, the cursor position calculation and the hover handling. The two callout classes ([general_chart_callout.py](../../../src/views/widgets/charts/general_chart_callout.py), [date_line_chart_callout.py](../../../src/views/widgets/charts/date_line_chart_callout.py)) contain the same 80 lines for drawing the speech bubble.

**Proposal:** a `ChartViewBase(QChartView)` with the settings and `_move_callout_to_cursor()`, and one `Callout` base class with `paint`. The existing classes then only differ in how they set the anchor. This also makes P2 a single fix. Risk: Low. Effort: S-M.

Several charts also call `setScene(...)`, `setChart(...)` and `scene().addItem(chart)`. `QChartView` comes with a scene and `setChart` adds the chart to it, so `setChart` alone should be enough, as in `PieChartView`. Check zoom and callouts after the change.

### 5.8 Reports and forms

- `AttributeReport`, `CategoryReport` and `CashFlowPeriodicReport` share the recalculate action, the transactions action, the context menu, the double click and the column toggle. A small `PeriodicReport` base class would hold these and fix L6 once. `StatsType` is defined twice.
- `PayeeForm` and `TagForm` (92 lines each) and their dialogs (45 lines each) differ only in names, title and icon. One `AttributeForm` and one `AttributeDialog` with an `AttributeType` are enough; `AttributeReport` already works this way. Combine with the presenter change in [audit 4](04-presenters.md).

Risk: Low. Effort: M.

### 5.9 `EventFilter` in the transaction table

To turn off keyboard search, the filter creates a hidden second table, copies each key event twice and compares the results ([transaction_table_widget.py:22-58](../../../src/views/widgets/transaction_table_widget.py#L22-L58)). `keyboardSearch` is a virtual method, so the project's usual override does the same in one line:

```python
self.tableView.keyboardSearch = lambda _: None
```

This replaces about 40 lines. Check afterwards that Delete, Ctrl+A and Escape still work in the table. Risk: Low. Effort: S.

### 5.10 Small clean-ups

All are low risk and effort S.

| Where | Change |
|---|---|
| [transaction_table_widget.py:402](../../../src/views/widgets/transaction_table_widget.py#L402), [attribute_report.py:229](../../../src/views/reports/attribute_report.py#L229), [category_report.py:222](../../../src/views/reports/category_report.py#L222) | `except: raise` before `finally` does nothing; remove it |
| [transaction_table_widget.py:128](../../../src/views/widgets/transaction_table_widget.py#L128) | `active_filters` is a collection of strings, not `str` |
| [main_view.py:209](../../../src/views/main_view.py#L209) | `reversed()` needs a `Sequence`, not a `Collection`; the same applies to the `pairs` setters in the cash dialog, which use indexes |
| [main_view.py:158-159](../../../src/views/main_view.py#L158-L159) | `confirm_close` returns `bool`, never `None` |
| [main_view.py:130-173](../../../src/views/main_view.py#L130-L173) | Both message boxes can use `ask_yes_no_question` and `ask_yes_no_cancel_question` |
| [message_box_functions.py](../../../src/views/utilities/message_box_functions.py) | Choose `QMessageBox.warning` or `.question` once; the rest of both branches is identical |
| [main_view.py:261](../../../src/views/main_view.py#L261) | `actionFilterTransactions` is never used |
| [main_view.py:35](../../../src/views/main_view.py#L35) | Typo: `signal_cash_flow_montly_report` |
| [multiple_tags_selector_widget.py:12](../../../src/views/widgets/multiple_tags_selector_widget.py#L12) | `signal_split_tags` is never emitted |
| [single_tag_row_widget.py:45](../../../src/views/widgets/single_tag_row_widget.py#L45), [single_category_row_widget.py:47](../../../src/views/widgets/single_category_row_widget.py#L47) | `_split_enabled` is never read |
| [smart_combo_box.py:12](../../../src/views/widgets/smart_combo_box.py#L12) | The default parent is `...`, so `SmartComboBox()` fails; use `None` |
| [smart_combo_box.py:59](../../../src/views/widgets/smart_combo_box.py#L59) | Each `load_items` leaves the previous completer behind; delete it or reload its strings |
| [refund_row_widget.py:23](../../../src/views/widgets/refund_row_widget.py#L23) | `addPixmap` changes the shared icon for the whole app; work on `QIcon(icon)` |
| Context menus | `QCursor.pos()` opens the menu at the mouse even when the Menu key is used; use the position from the event |
| [icons.py](../../../src/views/icons.py) | Each icon is declared as `None`, assigned in `setup()` and listed as `global`. A dictionary of names and files, or a class with typed attributes, needs one line per icon and removes the `QIcon \| None` type errors (K2). Marked as REFACTOR by the author. |

## 6. Suggested order

| Step | Change | Covers | Effort |
|---:|---|---|---|
| 1 | Turn off keyboard tracking for the total; remove the link between the filter limits | B1, B5 | S |
| 2 | Helpers for optional values; fix bulk edit in all dialogs | B2, B3, B4, B7, 5.2 | S |
| 3 | Set decimals before values; read numbers without a locale | B6, B12, B15, L15, 5.3 | S |
| 4 | Tag completion and security names | B8, B9, L4 | S |
| 5 | One function for bar chart data; other chart fixes | B10, B11, B13, P2-P4, L10-L13 | S-M |
| 6 | Independent small fixes; decide L1 and L5 | L1-L3, L5-L7, L9, L14 | S |
| 7 | Free dialogs, menus and busy indicators | P1 | S |
| 8 | Easy clean-ups | 5.6, 5.9, 5.10, P5 | S |
| 9 | Shared base classes for dialogs, charts and reports | 5.1, 5.7, 5.8 | M |
| 10 | Separate widgets for split rows and list filters | 5.4, 5.5 | M-L |

Steps 1 to 4 change only a few lines each. Add the tests below before steps 9 and 10.

### Regression tests to add

There are only a few view tests: the main window, the busy dialog and the fatal error handler. The ones below need a `QApplication` but no visible window. Type with `QTest.keyClicks`, because `setValue` does not reproduce B1 and B5.

1. Retype the total of a transaction with a split tag; the tag amount must not shrink.
2. Open each edit dialog in every `EditMode` with equal and with different accounts, change nothing, and save.
3. Step every amount down to its minimum in every `EditMode`; nothing may raise.
4. Retype the maximum in the amount filter; the minimum must stay.
5. Refund dialog for currencies with 0, 3 and 8 decimals.
6. Swap a CZK to JPY transfer twice; the amounts must be unchanged.
7. Tag completion after `Car `, `Food; Car ` and `Food;Car`.
8. Bar chart data with "Insurance" and "Car/Insurance", and with an empty first period (no Qt needed).

### Found outside this folder

`add_missing_parent_category_stats` always adds `stats.category.parent`, even when it has moved on to a grandparent ([category_report_presenter.py:378-389](../../../src/presenters/reports/category_report_presenter.py#L378-L389)). If two levels are missing, the parent is added twice and the grandparent not at all. Use `parent` instead. Confidence: Confirmed. Risk: Low-Medium. Effort: S.
