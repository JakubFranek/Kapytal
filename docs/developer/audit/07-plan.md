# Plan: working through the audits

2026-12-28, branch `develop` at `995cc9c`. Updated 2026-12-29 after phase 1, `develop` at `235c97c`.

**Phases 0 and 1 are done. Next: phase 2.**

This file decides the **order** of the work. The audits hold the details. `02-B7` means finding B7 in [02-src-models.md](02-src-models.md), and `00-H5` means H5 in the [architecture map](00-architecture-map.md). Fixed findings are removed from the audits, so the IDs of finished steps can be found only in the Git history.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. The approach

**Write tests first, but one area at a time, and fix the data loss bugs before raising coverage in general.**

- **Some bugs could destroy your data.** A mistyped password could overwrite another file, and renaming a tag could make a file unloadable. These could not wait until coverage is better, so they came first (phase 1, done).
- **Broad tests on code with known bugs are awkward.** They either fail or record the wrong behaviour as correct, and you would review them again after each fix.
- **Coverage alone is a weak guide.** Audit 6 found many tests that run the right lines but would pass with a wrong result.

So for bugs, each fix brings its own test. Before refactoring, broad tests do come first. That is phase 3, and it is where your original idea fits.

| Done | Phase | Goal | Branches | You can stop here because |
|---|---|---|---:|---|
| [x] | 0 | Green, safe baseline | 3 | Test results can be trusted |
| [x] | 1 | No lost or unloadable files | 9 | **Your data is safe** |
| [ ] | 2 | No crashes or silently wrong numbers | 17 | **All Critical and High bugs are fixed** |
| [ ] | 3 | Broad test coverage | 5 | Refactoring is safe |
| [ ] | 4 | Remaining bugs | 8 | All known bugs are fixed |
| [ ] | 5 | ty and ruff | about 7 | New errors stand out |
| [ ] | 6 | Performance and refactoring | pick | Everything here is optional |

Do phases 0 to 4 in order. Phase 5 is independent and suits days when you want something easy.

## 2. Working so that you can review every line

1. **One branch per row** in the tables below.
2. **Small diffs.** Aim for under about 200 changed lines in `src`. If a branch grows beyond that, split it.
3. **Separate commits**, so you can read them one by one:
   1. the test that shows the bug
   2. the fix
   3. clean-up, if any
4. **Never mix mechanical and logical changes.** Renames, moves and type annotations get their own commit or branch.
5. **Bugs found on the way** are added to the audit, not fixed in the same branch.
6. **You merge.** Then remove the finding from its audit, as you do now, and tick the row here.

Each branch should be handed to you with: the findings covered, proof that the new test fails without the fix, the pytest, ruff and ty results, and the lines that deserve your closest look.

Line numbers in the audits and in this plan were updated after phase 1 (`235c97c`), but they drift again with every branch. The first step of every branch is to find the code again and confirm that the bug still exists.

**Prompt to start a branch:**

> Implement step 2.1 from docs/developer/audit/07-plan.md. Confirm the findings still exist, write the failing test first, then make the smallest fix. Follow section 2 of the plan, and stop before merging.

## 3. Phase 0: baseline

| Done | Step | Covers | Where | Risk | Effort |
|---|---|---|---|---|---|
| [x] | **0.1** Restore handling of a missing base currency. According to audit 2, this makes two failing tests pass. A good first branch: small, and the tests already exist. | 02-B12 | [attribute_stats.py:225](../../../src/models/statistics/attribute_stats.py#L225), [category_stats.py:166](../../../src/models/statistics/category_stats.py#L166) | Medium | S |
| [x] | **0.2** Point settings, backups and logs to a temporary folder in all tests. Presenter tests could otherwise overwrite your real settings, so this must come before 1.4. | 06-B9 | [conftest.py](../../../tests/conftest.py), [constants.py:167](../../../src/utilities/constants.py#L167) | Medium | S-M |
| [x] | **0.3** Turn on branch coverage and turn off one false ty error (section 8). Run the full suite and write the coverage per folder into this file. | 06-L2 | [pyproject.toml:19](../../../pyproject.toml#L19) | Low | S |

Coverage after phase 0 (full suite: 869 passed, 2 skipped, 1 expected failure for 02-B18):

| Folder | Statements | Lines | Branches |
|---|---:|---:|---:|
| `src/models` | 4,939 | 98.7% | 94.6% |
| `src/presenters` | 3,674 | 34.4% | 5.1% |
| `src/utilities` | 191 | 52.9% | 26.0% |
| `src/view_models` | 2,621 | 51.9% | 29.4% |
| `src/views` without `ui_files` | 5,116 | 51.6% | 4.8% |
| **Total without `ui_files`** | **16,541** | **61.9%** | **44.3%** |

Run it with `QT_QPA_PLATFORM=offscreen .venv/bin/pytest --cov`. `main.py` is not measured, because listing it broke the import of `pyxirr`.

## 4. Phase 1: no lost or unloadable files

| Done | Step | Covers | Where | Risk | Effort |
|---|---|---|---|---|---|
| [x] | **1.1** Real save/load round-trip tests (tests only). They protect every later change to the file format. | 06-B3 | [test_json_serdes.py](../../../tests/models/json/test_json_serdes.py) | High | S-M |
| [x] | **1.2** Refuse the name "Total" when renaming; load refunds after other transactions | 02-B3, 02-B5 (part 1) | [name_mixin.py](../../../src/models/mixins/name_mixin.py), [record_keeper.py](../../../src/models/record_keeper.py) | Critical | S |
| [x] | **1.3** Tag identity; merging tags used in refunds | 02-B2, 02-B6 | [attributes.py](../../../src/models/model_objects/attributes.py), [record_keeper.py](../../../src/models/record_keeper.py) | Critical | M |
| [x] | **1.4** Change the path and password only after success; respect Cancel; clean up after failures. Includes the **first presenter tests**. | 01-H1, H3, H4 | [file_presenter.py](../../../src/presenters/file_presenter.py) | Critical | M |
| [x] | **1.5** Atomic writes for data, settings and recent files | 01-H2 | [file_presenter.py](../../../src/presenters/file_presenter.py), [user_settings.py](../../../src/models/user_settings/user_settings.py) | High | S |
| [x] | **1.6** Block Escape and overlapping file operations; check which thread the callbacks use | 01-N1, 01-H8 | [busy_dialog.py](../../../src/views/dialogs/busy_dialog.py), [file_presenter.py](../../../src/presenters/file_presenter.py) | High | S |
| [x] | **1.7** Backup errors are not fatal; Save As asks before overwriting | 01-N2, 01-N3 | [general.py](../../../src/utilities/general.py), [main_view.py](../../../src/views/main_view.py) | High | S |
| [x] | **1.8** Demos and templates open without a save path; Save As updates Recent Files | 04-B4, 04-B12 | [main_presenter.py](../../../src/presenters/main_presenter.py), [file_presenter.py](../../../src/presenters/file_presenter.py) | High | S |
| [x] | **1.9** Reliable fatal exit; the startup update check cannot raise | 04-B5, 04-B13, 00-H6, 00-H10 (part 1), 05-L8 | [handle_exception.py](../../../src/views/utilities/handle_exception.py), [update_presenter.py](../../../src/presenters/update_presenter.py) | High | S |

After phase 1 (full suite, without coverage): **1,011 passed**, 2 skipped, 1 expected failure for 02-B18. The coverage table above has not been updated.

Found on the way and added to the audits: a damaged settings file stops the app from starting (01-N5, step 4.7), and files saved earlier with the name "Total" still cannot be opened (02-L18, step 4.8).

## 5. Phase 2: no crashes or silently wrong numbers

The order may change. If you use a feature every week, move its row up.

Presenter tests can use the fixtures in [tests/presenters/conftest.py](../../../tests/presenters/conftest.py). [test_tag_form_presenter.py](../../../tests/presenters/form/test_tag_form_presenter.py) is a short example.

| Done | Step | Covers | Where | Risk | Effort |
|---|---|---|---|---|---|
| [ ] | **2.1** Busy dialog helper; a missing exchange rate shows a message | 04-B1, 04-5.1 | [net_worth_report_presenter.py:74](../../../src/presenters/reports/net_worth_report_presenter.py#L74) and others | High | S |
| [ ] | **2.2** Safe CSV import | 04-B2, B3, B10, L4 | [import_transactions_presenter.py:82](../../../src/presenters/dialog/import_transactions_presenter.py#L82), [L215](../../../src/presenters/dialog/import_transactions_presenter.py#L215) | High | S-M |
| [ ] | **2.3** Transaction table: selection, sorting, selected total | 03-B1, B2, B3, B5, L1, P1 | [transaction_table_model.py:216](../../../src/view_models/transaction_table_model.py#L216), [L377](../../../src/view_models/transaction_table_model.py#L377), [L589](../../../src/view_models/transaction_table_model.py#L589) | High | S |
| [ ] | **2.4** Typing an amount no longer changes split tags or the filter minimum | 05-B1, 05-B5 | [cash_transaction_dialog.py:666](../../../src/views/dialogs/cash_transaction_dialog.py#L666), [transaction_filter_form.py:504](../../../src/views/forms/transaction_filter_form.py#L504) | High | S |
| [ ] | **2.5** Bulk editing works in all transaction dialogs | 05-B2, B3, B4, B7, 5.2 | [cash_transfer_dialog.py:218](../../../src/views/dialogs/cash_transfer_dialog.py#L218), [security_transaction_dialog.py:447](../../../src/views/dialogs/security_transaction_dialog.py#L447) | High | S-M |
| [ ] | **2.6** Securities form, asset report and amount filter; includes the first net worth tests | 02-B7, B14, B15, B18, 06-B5 | [security_stats.py:404](../../../src/models/statistics/security_stats.py#L404), [net_worth_stats.py:52](../../../src/models/statistics/net_worth_stats.py#L52) | High | M |
| [ ] | **2.7** Cash flow report, with its first tests | 02-B8, 06-B5 | [cashflow_stats.py:134](../../../src/models/statistics/cashflow_stats.py#L134), [L183](../../../src/models/statistics/cashflow_stats.py#L183) | High | M |
| [ ] | **2.8** Average price, IRR and opposite transfers | 02-B5, B9, B11, P1 | [security_objects.py:546](../../../src/models/model_objects/security_objects.py#L546), [security_stats.py:561](../../../src/models/statistics/security_stats.py#L561) | High | M |
| [ ] | **2.9** Edits either succeed completely or change nothing | 02-B10, B13, L3 | [record_keeper.py:1035](../../../src/models/record_keeper.py#L1035), [L1064](../../../src/models/record_keeper.py#L1064) | High | M |
| [ ] | **2.10** Exchange rate quotes keep their precision. Audit this area first; it is still open in the map. | 00-H5, 02-L17, 06-B5 | [functions.py:27](../../../src/models/online_quotes/functions.py#L27) | High | S-M |
| [ ] | **2.11** No UI events while the account tree is half updated. Try to reproduce it first. | 03-B4, L10 | [account_tree_presenter.py:151](../../../src/presenters/widget/account_tree_presenter.py#L151) | High | S-M |
| [ ] | **2.12** Bulk editing keeps shared values as they are (found during 2.5) | 05-B14 | [security_transaction_dialog.py:511](../../../src/views/dialogs/security_transaction_dialog.py#L511) | High | S |
| [ ] | **2.13** Check the currency of downloaded quotes (found during 2.10) | 08-B1 | [quotes_update_form_presenter.py:116](../../../src/presenters/form/quotes_update_form_presenter.py#L116) | High | S |
| [ ] | **2.14** Exchange rates that are multiples of ten (found during 2.11) | 02-B19 | [currency_objects.py:421](../../../src/models/model_objects/currency_objects.py#L421) | High | S |
| [ ] | **2.15** Read amounts without a locale (found during 3.3) | 05-L15, 5.3 | [helper_functions.py:18](../../../src/views/utilities/helper_functions.py#L18) | High | S |
| [ ] | **2.16** Moving average cost: the average buy price starts again after everything is sold. Do it after 2.8, and settle the decisions listed in the finding first. | 02-B21 | [security_objects.py:517](../../../src/models/model_objects/security_objects.py#L517), [security_stats.py:176](../../../src/models/statistics/security_stats.py#L176) | Medium | M |
| [ ] | **2.17** Close the main window before the app exits (from a crash report) | 04-B17 | [main_view.py:232](../../../src/views/main_view.py#L232), [main_presenter.py:115](../../../src/presenters/main_presenter.py#L115) | Medium | S |

## 6. Phase 3: broad test coverage

| Done | Step | Covers | Risk | Effort |
|---|---|---|---|---|
| [ ] | **3.1** Correct weak assertions: filters that match, running balances, wrong checks | 06-B4, B6, B8 | High | M |
| [ ] | **3.2** View models: load real data, check text and sort values, cover the five untested models | 06-B7 | Medium | M |
| [ ] | **3.3** Open all five transaction dialogs in every edit mode, change nothing, save | [Audit 5](05-views.md), section 6 | Medium | M |
| [ ] | **3.4** Open every form and report with an empty file, a normal file and a missing exchange rate | [Audit 4](04-presenters.md), section 6 | Medium | M |
| [ ] | **3.5** Remove random failures and generate the missing cases | 06-B9, B10, B11, B12 | Medium | M |

- **3.3 and 3.4 are the best value for untested code.** Most of `src/presenters` and `src/views` is never run by a test. Simple "does it open and save" tests cover a lot of it and catch the kind of crash that audits 3 to 5 found.
- **First finish reading the code.** The presenters of the transfer, security transaction and account group dialogs had never been audited. This was done together with 3.3.
- **Tests that hit a bug from phase 4** get `@pytest.mark.xfail(strict=True)` and the finding's ID as the reason. pytest then reports when the bug is gone.
- **Set targets per folder, not one overall number.** Suggested: keep `src/models` above 95% and never let any folder drop. Choose targets for presenters and views after 0.3 shows where they stand. Leave out `src/views/ui_files`, which is generated.

## 7. Phase 4: remaining bugs

| Done | Step | Covers | Risk | Effort |
|---|---|---|---|---|
| [ ] | **4.1** The filter holds the account state, not the form | 04-B6, B7, B8, B9, P3 | Medium | M |
| [ ] | **4.2** Account tree | 03-B6, B7, L2, L3, 04-B11 | Medium | S-M |
| [ ] | **4.3** Dialogs: decimals, tag completion, security names | 05-B6, B8, B9, B12, B15, L4 | Medium | S-M |
| [ ] | **4.4** Reports and charts | 02-B20, 03-B8, B9, L4, 04-B16, 05-B10, B11, B13, P2-P4, L10-L13 | Medium | M |
| [ ] | **4.5** Stable and cached currency routes | 02-B16, P2 | Medium | S-M |
| [ ] | **4.6** Rows move to their new sort position | 03-B10, P3 | Medium | M |
| [ ] | **4.7** Backup pruning, timestamp parsing and damaged settings | 01-H9, N4, N5, 00-H10 | Medium | S |
| [ ] | **4.8** Everything small that is left, one branch per audit | 04-B14, B15, 08-B2, B3 and the other L items | Low | M |

Two items need **your decision**, not only a fix: 05-L1 (does Remove on the last split tag mean "undo split"?) and 05-L5 (is the price or the total the reference?).

## 8. Phase 5: ty and ruff

Measured on 2026-12-28 with ty 1.5.0 and ruff 0.17.7: **1,626 ty errors** and **230 ruff errors** (157 of them in `src`). After phase 1: **1,335** and **202**.

It looks worse than it is. `src/models` has no ty errors at all, and five causes explain half of the total:

| Done | Step | ty errors | Effort |
|---|---|---:|---|
| [x] | **5.1** `pyqtSignal` "missing argument". The installed PyQt6 type stub marks `arguments` as required, so the code is fine. Ignore `missing-argument` for `src/views`, `src/presenters` and `src/view_models` in the ty settings; today this rule reports nothing else. Remove the setting when PyQt6 corrects it. Done as part of 0.3. | 266 | S |
| [ ] | **5.2** Icons declared as `QIcon \| None` in [icons.py](../../../src/views/icons.py) (05-5.10) | about 230 | S |
| [ ] | **5.3** `horizontalHeader()` and similar can return `None` according to PyQt6. Add one small helper that returns the header or raises. | 141 | S |
| [ ] | **5.4** Two annotations in [composites.py:98-99](../../../tests/models/test_assets/composites.py#L98-L99) do not allow `Decimal` or `int` | 92 | S |
| [ ] | **5.5** `parent: QModelIndex = ...` (03-L11) | 74 | S |

Then:

| Done | Step | Effort |
|---|---|---|
| [ ] | **5.6** Remaining ty errors, one folder at a time: about 150 each in presenters and view models, 360 in views, 160 in tests. Some are real bugs: `float()` of a possible `None` at [cash_transfer_dialog.py:219](../../../src/views/dialogs/cash_transfer_dialog.py#L219) is 05-B2. | M-L |
| [ ] | **5.7** ruff. 62 of the 157 errors in `src` are `BLE001` (broad `except`) in presenters. Catching everything there is mostly deliberate, so ignore the rule for that folder. Step 2.1 should remove most of the 15 `TRY203`. | S |

**Until then, one rule:** a branch may not add ty or ruff errors, and `src/models` stays at zero.

Risk is Low for all of phase 5, but 5.2, 5.3 and 5.5 touch many files. Keep them purely mechanical so that you can review them quickly.

## 9. Phase 6: performance and refactoring

Only start once phase 3 covers the code in question. **Measure before and after** any performance change with your largest file.

| Priority | Work | Source | Risk | Effort |
|---|---|---|---|---|
| Worth it | Small speed-ups: search delay, row lookup, double refresh, hidden forms | 03-P2 (step 1), P4, P6, P7, P9, 04-P1, P4 | Low | M |
| Worth it | Free closed dialogs, menus and reports | 05-P1, 04-P2 | Medium | M |
| Worth it | Share the logic of the two transaction tables | 04-5.2 | Low | M |
| Worth it | Move serialization out of `RecordKeeper`; add a schema version and an account opening date | 02-5.2, 02-B17, 00-A4 | Medium | M |
| Worth it | Batch updates for import and bulk edits | 02-P3 | Medium | M |
| If you enjoy it | Shared base classes for trees, dialogs, charts and reports; merged payee and tag forms | 03-6.1, 05-5.1, 5.7, 5.8, 04-5.3, 5.4 | Low-Medium | M each |
| Probably skip | Separate widgets for split rows and filter lists | 05-5.4, 5.5 | Medium | M-L |

02-B17 is a bug, but it changes the file format, so it waits for the schema version.

Other clean-ups are best done when you are already working in that file. Not every suggestion has to be implemented: decline one by deleting it from its audit with a short reason in the commit message.
