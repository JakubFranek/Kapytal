# Plan: working through the audits

2026-12-28, branch `develop` at `995cc9c`. Updated 2026-12-30, `develop` at `45a223f`.

**Phases 0 and 1 are done. Phase 2: 11 of 17 steps are done, open are 2.12 to 2.17. Phase 3: only 3.6 is open.** The order of the open steps is in section 5, and what they need from you in section 10.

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
| [ ] | 3 | Broad test coverage | 6 | Refactoring is safe |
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

Line numbers in the audits and in this plan were updated on 2026-12-30 (`45a223f`), but they drift again with every branch. The first step of every branch is to find the code again and confirm that the bug still exists.

**Prompt to start a branch:**

> Implement step 2.17 from docs/developer/audit/07-plan.md. Confirm the findings still exist, write the failing test first, then make the smallest fix. Follow section 2 of the plan, and stop before merging.

## 3. Phase 0: baseline

| Done | Step | Covers | Where | Risk | Effort |
|---|---|---|---|---|---|
| [x] | **0.1** Restore handling of a missing base currency. According to audit 2, this makes two failing tests pass. A good first branch: small, and the tests already exist. | 02-B12 | [attribute_stats.py:225](../../../src/models/statistics/attribute_stats.py#L225), [category_stats.py:166](../../../src/models/statistics/category_stats.py#L166) | Medium | S |
| [x] | **0.2** Point settings, backups and logs to a temporary folder in all tests. Presenter tests could otherwise overwrite your real settings, so this must come before 1.4. | 06-B9 | [conftest.py](../../../tests/conftest.py), [constants.py:167](../../../src/utilities/constants.py#L167) | Medium | S-M |
| [x] | **0.3** Turn on branch coverage and turn off one false ty error (section 8). Run the full suite and write the coverage per folder into this file. | 06-L2 | [pyproject.toml:19](../../../pyproject.toml#L19) | Low | S |

Coverage, measured with step 3.6 (full suite: 1,495 passed, 4 skipped, 15 expected failures). The columns "phase 0" show the state before phase 1 (869 passed):

| Folder | Statements | Lines, phase 0 | Lines | Branches, phase 0 | Branches |
|---|---:|---:|---:|---:|---:|
| `src/models` | 5,446 | 92.3% | 99.0% | 89.0% | 96.0% |
| `src/presenters` | 6,535 | 19.5% | 72.1% | 3.2% | 50.1% |
| `src/utilities` | 291 | 38.8% | 71.5% | 22.4% | 56.5% |
| `src/view_models` | 3,404 | 40.1% | 86.7% | 22.8% | 81.7% |
| `src/views` without `ui_files` | 7,275 | 36.4% | 81.9% | 3.2% | 56.2% |
| **Total without `ui_files`** | **22,951** | **45.2%** | **83.7%** | **34.2%** | **73.6%** |

The first version of this table showed 61.9% of the lines for phase 0. That was too high: files that no test imported were missing (about 6,100 statements), because `src` has no `__init__.py` files. The setting `include_namespace_packages` in [pyproject.toml](../../../pyproject.toml) now counts them as 0%.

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

After phase 1 (full suite, without coverage): **1,011 passed**, 2 skipped, 1 expected failure for 02-B18.

Found on the way and added to the audits: a damaged settings file stops the app from starting (01-N5, step 4.7), and files saved earlier with the name "Total" still cannot be opened (02-L18, step 4.8).

## 5. Phase 2: no crashes or silently wrong numbers

**Order of the open steps: 2.17, 2.14, 2.15, 2.12, then 2.13 and 2.16.**

- 2.17, 2.14 and 2.15 are small and stop crashes.
- 2.15 comes before 2.12, because both change how the dialogs handle amounts.
- 2.13 and 2.16 need something from you first, see section 10.

Presenter tests can use the fixtures in [tests/presenters/conftest.py](../../../tests/presenters/conftest.py). For the transaction dialogs, extend [test_edit_dialogs.py](../../../tests/presenters/dialog/test_edit_dialogs.py). For forms and reports, extend [test_forms_and_reports.py](../../../tests/presenters/test_forms_and_reports.py).

| Done | Step | Covers | Where | Risk | Effort |
|---|---|---|---|---|---|
| [x] | **2.1** Busy dialog helper; a missing exchange rate shows a message | 04-B1, 04-5.1 | [net_worth_report_presenter.py](../../../src/presenters/reports/net_worth_report_presenter.py) and others | High | S |
| [x] | **2.2** Safe CSV import | 04-B2, B3, B10, L4 | [import_transactions_presenter.py](../../../src/presenters/dialog/import_transactions_presenter.py) | High | S-M |
| [x] | **2.3** Transaction table: selection, sorting, selected total | 03-B1, B2, B3, B5, L1, P1 | [transaction_table_model.py](../../../src/view_models/transaction_table_model.py) | High | S |
| [x] | **2.4** Typing an amount no longer changes split tags or the filter minimum | 05-B1, 05-B5 | [cash_transaction_dialog.py](../../../src/views/dialogs/cash_transaction_dialog.py), [transaction_filter_form.py](../../../src/views/forms/transaction_filter_form.py) | High | S |
| [x] | **2.5** Bulk editing works in all transaction dialogs | 05-B2, B3, B4, B7, 5.2 | [cash_transfer_dialog.py](../../../src/views/dialogs/cash_transfer_dialog.py), [security_transaction_dialog.py](../../../src/views/dialogs/security_transaction_dialog.py) | High | S-M |
| [x] | **2.6** Securities form, asset report and amount filter; includes the first net worth tests | 02-B7, B14, B15, B18, 06-B5 | [security_stats.py](../../../src/models/statistics/security_stats.py), [net_worth_stats.py](../../../src/models/statistics/net_worth_stats.py) | High | M |
| [x] | **2.7** Cash flow report, with its first tests | 02-B8, 06-B5 | [cashflow_stats.py](../../../src/models/statistics/cashflow_stats.py) | High | M |
| [x] | **2.8** Average price, IRR and opposite transfers | 02-B5, B9, B11, P1 | [security_objects.py](../../../src/models/model_objects/security_objects.py), [security_stats.py](../../../src/models/statistics/security_stats.py) | High | M |
| [x] | **2.9** Edits either succeed completely or change nothing | 02-B10, B13, L3 | [record_keeper.py](../../../src/models/record_keeper.py) | High | M |
| [x] | **2.10** Exchange rate quotes keep their precision. Audit this area first; it is still open in the map. | 00-H5, 02-L17, 06-B5 | [functions.py](../../../src/models/online_quotes/functions.py) | High | S-M |
| [x] | **2.11** No UI events while the account tree is half updated. Try to reproduce it first. | 03-B4, L10 | [account_tree_presenter.py](../../../src/presenters/widget/account_tree_presenter.py) | High | S-M |
| [ ] | **2.12** Bulk editing keeps shared values as they are (found during 2.5) | 05-B14 | [security_transaction_dialog.py:511](../../../src/views/dialogs/security_transaction_dialog.py#L511) | High | S |
| [ ] | **2.13** Check the currency of downloaded quotes (found during 2.10) | 08-B1 | [quotes_update_form_presenter.py:116](../../../src/presenters/form/quotes_update_form_presenter.py#L116) | High | S |
| [ ] | **2.14** Exchange rates that are multiples of ten (found during 2.11) | 02-B19 | [currency_objects.py:421](../../../src/models/model_objects/currency_objects.py#L421) | High | S |
| [ ] | **2.15** Read amounts without a locale (found during 3.3) | 05-L15, 5.3 | [helper_functions.py:18](../../../src/views/utilities/helper_functions.py#L18) | High | S |
| [ ] | **2.16** Moving average cost: the average buy price starts again after everything is sold. Settle the decisions listed in the finding first. | 02-B21 | [security_objects.py:517](../../../src/models/model_objects/security_objects.py#L517), [security_stats.py:176](../../../src/models/statistics/security_stats.py#L176) | Medium | M |
| [ ] | **2.17** Close the main window before the app exits (from a crash report) | 04-B17 | [main_view.py:232](../../../src/views/main_view.py#L232), [main_presenter.py:115](../../../src/presenters/main_presenter.py#L115) | Medium | S |

### Tests that wait for a fix

These tests are marked with `xfail(strict=True)` and the ID of the finding, so they fail as soon as the bug is gone. The step that fixes the bug removes the mark.

| Step | Finding | File |
|---|---|---|
| 2.12 | 05-B14 | [test_edit_dialogs.py](../../../tests/presenters/dialog/test_edit_dialogs.py) |
| 2.15 | 05-L15 | [test_helper_functions.py](../../../tests/views/utilities/test_helper_functions.py) |
| 4.2 | 03-B6, B7 | [test_account_tree_model.py](../../../tests/view_models/test_account_tree_model.py), [test_checkable_account_tree_model.py](../../../tests/view_models/test_checkable_account_tree_model.py) |
| 4.3 | 05-B6, B15 | [test_edit_dialogs.py](../../../tests/presenters/dialog/test_edit_dialogs.py) |
| 4.4 | 02-B20, 03-B8 | [test_owned_securities_tree_model.py](../../../tests/view_models/test_owned_securities_tree_model.py) |
| 4.4 | 03-B9 | [test_periodic_category_stats_tree_model.py](../../../tests/view_models/test_periodic_category_stats_tree_model.py) |
| 4.4 | 04-B16 | [test_forms_and_reports.py](../../../tests/presenters/test_forms_and_reports.py) |
| 4.8 | 02-L6 | [test_filter_equality.py](../../../tests/models/transaction_filters/test_filter_equality.py) |

Steps 2.13, 2.14, 2.16 and 2.17 have no such test yet. The first commit of each adds one.

## 6. Phase 3: broad test coverage

| Done | Step | Covers | Risk | Effort |
|---|---|---|---|---|
| [x] | **3.1** Correct weak assertions: filters that match, running balances, wrong checks | 06-B4, B6, B8 | High | M |
| [x] | **3.2** View models: load real data, check text and sort values, cover the five untested models | 06-B7 | Medium | M |
| [x] | **3.3** Open all five transaction dialogs in every edit mode, change nothing, save | [Audit 5](05-views.md), section 6 | Medium | M |
| [x] | **3.4** Open every form and report with an empty file, a normal file and a missing exchange rate | [Audit 4](04-presenters.md), section 6 | Medium | M |
| [x] | **3.5** Remove random failures and generate the missing cases | 06-B9, B10, B11, B12 | Medium | M |
| [ ] | **3.6** Measure the coverage again, update the table in section 3 and choose targets per folder | Section 3 | Low | S |

After steps 2.1 to 2.11 and 3.1 to 3.5 (full suite, without coverage): **1,450 passed**, 4 skipped, 20 expected failures. `bash .claude/pytest_parallel.sh` needs about 20 s.

- **Tests that hit a bug from a later step** get `@pytest.mark.xfail(strict=True)` and the finding's ID as the reason, and a row in the table at the end of section 5.
- **Targets are set per folder, not as one overall number.** No folder may drop below its target. `src/views/ui_files` is generated and doesn't count.

| Folder | Lines now | Target now | Target before phase 6 |
|---|---:|---:|---:|
| `src/models` | 99.0% | 95% | 95% |
| `src/view_models` | 86.7% | 85% | 85% |
| `src/views` without `ui_files` | 81.9% | 80% | 80% |
| `src/presenters` | 72.1% | 70% | 80% |
| `src/utilities` | 71.5% | 70% | 70% |

- **The largest gap is in the form presenters.** The tests open the forms, but hardly add, edit or delete anything in them. Phase 6 wants to merge or share parts of this code, so test each one before refactoring it: [security](../../../src/presenters/form/security_form_presenter.py) (48% of 443 statements), [currency](../../../src/presenters/form/currency_form_presenter.py) (43% of 383), [category](../../../src/presenters/form/category_form_presenter.py) (43% of 302), [transaction table](../../../src/presenters/form/transaction_table_form_presenter.py) (44% of 190), [payee](../../../src/presenters/form/payee_form_presenter.py) (50% of 172) and [settings](../../../src/presenters/form/settings_form_presenter.py) (46% of 114).
- **Small dialogs are the other gap** (for example [select_item_dialog.py](../../../src/views/dialogs/select_item_dialog.py) with 27%). Tests that add and edit in the forms above will also open many of them.

## 7. Phase 4: remaining bugs

| Done | Step | Covers | Risk | Effort |
|---|---|---|---|---|
| [ ] | **4.1** The filter holds the account state, not the form | 04-B6, B7, B8, B9, P3 | Medium | M |
| [ ] | **4.2** Account tree | 03-B6, B7, L2, L3, 04-B11 | Medium | S-M |
| [ ] | **4.3** Dialogs: decimals, tag completion, security names | 05-B6, B8, B9, B12, B15, B17, L4 | Medium | S-M |
| [ ] | **4.4** Reports and charts | 02-B20, 03-B8, B9, B11, L4, 04-B16, L18, 05-B10, B11, B13, B16, P2-P4, L10-L13 | Medium | M |
| [ ] | **4.5** Stable and cached currency routes | 02-B16, P2 | Medium | S-M |
| [ ] | **4.6** Rows move to their new sort position | 03-B10, P3 | Medium | M |
| [ ] | **4.7** Backup pruning, timestamp parsing and damaged settings | 01-H9, N4, N5, 00-H10 | Medium | S |
| [ ] | **4.8** Everything small that is left, one branch per audit | 04-B14, B15, B18, 08-B2, B3 and the other L items | Low | M |

05-L1 and 05-L5 in step 4.8 need your decision, see section 10.

Step 4.4 includes both of your [known issues](known-issues.md): 05-B16 (no bubble in the pie chart) and 03-B11 (row header too narrow). Both are small and independent, so they can also be done earlier.

## 8. Phase 5: ty and ruff

Measured on 2026-12-28 with ty 1.5.0 and ruff 0.17.7: **1,626 ty errors** and **230 ruff errors** (157 of them in `src`). After phase 1: **1,335** and **202**. On 2026-12-30: **1,289** and **166** (144 in `src`). The numbers below are from 2026-12-30.

It looks worse than it is. `src/models` has no ty errors at all, and the four open causes below explain more than 40% of the total:

| Done | Step | ty errors | Effort |
|---|---|---:|---|
| [x] | **5.1** `pyqtSignal` "missing argument". The installed PyQt6 type stub marks `arguments` as required, so the code is fine. Ignore `missing-argument` for `src/views`, `src/presenters` and `src/view_models` in the ty settings; today this rule reports nothing else. Remove the setting when PyQt6 corrects it. Done as part of 0.3. | 266 | S |
| [ ] | **5.2** Icons declared as `QIcon \| None` in [icons.py](../../../src/views/icons.py) (05-5.10) | 232 | S |
| [ ] | **5.3** `horizontalHeader()` and similar can return `None` according to PyQt6. Add one small helper that returns the header or raises. | 143 | S |
| [ ] | **5.4** Two annotations in [composites.py:116-117](../../../tests/models/test_assets/composites.py#L116-L117) do not allow `float`, `Decimal` or `int` | 95 | S |
| [ ] | **5.5** `parent: QModelIndex = ...` (03-L11) | 74 | S |

Then:

| Done | Step | Effort |
|---|---|---|
| [ ] | **5.6** Remaining ty errors, one folder at a time: about 130 in presenters, 150 in view models, 330 in views, 140 in tests. Some are real bugs: `setIcon` with a button style at [attribute_report.py:165](../../../src/views/reports/attribute_report.py#L165) is 05-L6. | M-L |
| [ ] | **5.7** ruff. 64 of the 144 errors in `src` are `BLE001` (broad `except`) in presenters. Catching everything there is mostly deliberate, so ignore the rule for that folder. | S |

**Until then, one rule:** a branch may not add ty or ruff errors, and `src/models` stays at zero.

Risk is Low for all of phase 5, but 5.2, 5.3 and 5.5 touch many files. Keep them purely mechanical so that you can review them quickly.

## 9. Phase 6: performance and refactoring

Only start once phase 3 covers the code in question. **Measure before and after** any performance change with your largest file, or with a generated one: `.venv/bin/python -m tests.stress_data.generate`. Read the warning about backups at the top of [generate.py](../../../tests/stress_data/generate.py) first.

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

## 10. What Claude Code needs from you

| Step | Needed | Why |
|---|---|---|
| 2.13 (also 08-B2) | The answer of Yahoo Finance for a share from London, such as `VOD.L`, saved to a file: `curl -H "User-Agent: Mozilla/5.0" "https://query1.finance.yahoo.com/v8/finance/chart/VOD.L?interval=1d&range=1d"` | The names of the fields and of the currency (`GBp`) are from memory, and agents may not use the internet in this project |
| 2.16 | Four decisions about the average buy price, listed at the end of 02-B21. Each has a recommendation, so "use the recommendations" is enough | They change the numbers you see |
| 3.6 | Permission to run the tests with coverage | [CLAUDE.md](../../../.claude/CLAUDE.md) allows it only if you ask for it |
| 4.8 | 05-L1: does Remove on the last split tag mean "undo split"? | Both are plausible |
| 4.8 | 05-L5: is the price or the total the reference? | Both are plausible |

Jakub's comments:

- for 2.13: I did this for you. The response is at aux_stuff/curl_yahoo_query.txt
- for 3.6: permission granted and CLAUDE.md updated
- for 2.16: I put my notes into the 02 file into B21
- for 4.8 05-L1: it means undo split, maybe the icon is not great but the way it works now is as intended
- for 4.8 05-L5: I added my note into the 05 file into L5
