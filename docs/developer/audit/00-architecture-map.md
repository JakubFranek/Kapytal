# Pass 1: architecture map and audit backlog

2026-12-18, branch `develop` at `053be1a`. Updated 2026-12-23 for `refactor/transaction_state` at `36bde77`; line numbers refer to that commit.

IDs are never reused. A missing ID belongs to a finding that has been fixed.

**Method:** static skim only. No app, test or Python code was run, and nothing was profiled. Only some key files were read, so absence from this document does not mean an area is clean.

**Confidence labels**
- **Read:** follows directly from code that was read; not reproduced.
- **Lead:** suspected from a partial read; confirm before fixing.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. Summary

The app is a layered MVP desktop app with a well-tested domain model. The largest risk is the **file load/save lifecycle**, which is untested and can put user data at risk. Start there (H1-H4, details in [audit 1](01-file-lifecycle.md)). Quotes and startup networking (backlog item 2) still need an audit.

## 2. How the app fits together

```text
main.py            locale, logging, settings, QApplication, MainView, MainPresenter
  └─ MainPresenter          composition root and refresh hub
       ├─ FilePresenter     load/save, encryption, recent files, unsaved state
       ├─ AccountTree / Transactions presenters    main window
       ├─ Currency / Security / Category / Tag / Payee / Settings / Quotes forms
       ├─ ReportPresenter   net worth, cash flow, category, attribute reports
       └─ UpdatePresenter   GitHub release check

presenters ──> views (PyQt widgets and generated UI)
           ──> view_models (Qt item models and proxies)
           ──> RecordKeeper ──> accounts, transactions, currencies, securities
           ──> statistics (functions and stats classes over domain objects)
```

| Area | Python lines* | Role |
|---|---:|---|
| [src/models/](../../../src/models/) | 10.4k | Domain objects, `RecordKeeper`, JSON, filters, statistics, settings, quotes |
| [src/presenters/](../../../src/presenters/) | 11.0k | Workflows, validation, coordination |
| [src/views/](../../../src/views/) | 11.5k | Widgets, dialogs, charts |
| [src/view_models/](../../../src/view_models/) | 5.6k | Qt table/tree models and proxies |
| [tests/](../../../tests/) | 15.6k | Mostly models and view models |

\* Tracked files, excluding `ui_files`.

### Key flows

- **Edit:** view signal → presenter → `RecordKeeper` → domain object updates accounts → `Event` callbacks → `MainPresenter._data_changed` ([main_presenter.py:301](../../../src/presenters/main_presenter.py#L301)) refreshes the UI and marks the file unsaved.
- **Balances:** a transaction change rebuilds the account history (`CashAccount.update`, [cash_objects.py:250](../../../src/models/model_objects/cash_objects.py#L250); `SecurityAccount.update`, [security_objects.py:456](../../../src/models/model_objects/security_objects.py#L456)). `event_balance_updated` then propagates up through account groups.
- **Load:** JSON or AES-GCM file → worker in a `QThread` → `RecordKeeper.deserialize` ([record_keeper.py:1589](../../../src/models/record_keeper.py#L1589)) → `MainPresenter._load_record_keeper` ([main_presenter.py:122](../../../src/presenters/main_presenter.py#L122)) passes the new object to each presenter. Balance updates are suspended until all transactions exist.
- **Save:** worker serializes `RecordKeeper`, writes to the target path, then the presenter makes a backup.

### Conventions to know

- Two notification systems coexist: Qt signals (view to presenter) and the synchronous list-based `Event` ([event.py](../../../src/presenters/utilities/event.py)).
- `RecordKeeper` is the main mutation entry point, but not the only one: presenters can also mutate domain objects directly, such as `set_price` in [quotes_update_form_presenter.py:189](../../../src/presenters/form/quotes_update_form_presenter.py#L189).
- User settings are process-global state, read from models as well as UI code.

## 3. Risk hotspots

### Bugs and data safety

| ID | Finding | Confidence | Risk | Effort |
|---|---|---|---|---|
| H1 | **A failed load retargets Save.** The current path is set before loading ([file_presenter.py:246](../../../src/presenters/file_presenter.py#L246)) and not restored if the file is missing (L313) or loading fails (L371). The old `RecordKeeper` stays active, so a later Save can write the old data over the file that failed to load. | Read | Critical | S |
| H2 | **Saves are not atomic.** Both writers open the target with truncation ([file_presenter.py:158-168](../../../src/presenters/file_presenter.py#L158-L168)). A crash, full disk or mid-stream JSON error can destroy the current file. Backups made on load and after save reduce the damage, if those backups are intact. Settings and recent files use the same pattern ([user_settings.py:42](../../../src/models/user_settings/user_settings.py#L42), [file_presenter.py:453](../../../src/presenters/file_presenter.py#L453)). | Read | High | S |
| H3 | **Failure cleanup is incomplete.** `_worker_operation_failed` ([file_presenter.py:371](../../../src/presenters/file_presenter.py#L371)) never re-enables item view updates. A failed deserialize also skips `logging.disable(NOTSET)` (L104-L113), leaving INFO and below suppressed. | Read | High | S |
| H4 | **Password dialog cancel is inferred from stored state** ([file_presenter.py:491-517](../../../src/presenters/file_presenter.py#L491-L517)). After a wrong password, Cancel still counts as accepted because the wrong password remains set, so the retry loops. Save As with the same password as before is treated as cancelled. | Read | High | S |
| H5 | **Exchange rate quotes are rounded to 2 decimals**, as `get_latest_quote` serves both securities and FX ([functions.py:32](../../../src/models/online_quotes/functions.py#L32)). A rate of 0.0412 becomes 0.04, distorting converted balances. | Read | High | S |
| H6 | **The startup update check can raise outside its handlers.** JSON is parsed before the status check ([update_presenter.py:63](../../../src/presenters/update_presenter.py#L63)), so a non-JSON reply (captive portal, proxy) or an empty release list (L77) raises. It is called before `app.exec()` ([main.py:104-106](../../../main.py#L104-L106)), where the global handler tries to exit the app. | Read | High | S |
| H8 | **File worker callbacks may run off the UI thread.** `FilePresenter` is not a `QObject`, yet its methods and a lambda receive worker signals and touch widgets ([file_presenter.py:318-329](../../../src/presenters/file_presenter.py#L318-L329), [395-409](../../../src/presenters/file_presenter.py#L395-L409)). Which thread they run on depends on PyQt's slot handling; needs a runtime check. | Lead | High | M |
| H9 | **Backups of all files share one size quota per folder** ([general.py:50-79](../../../src/utilities/general.py#L50-L79)), so frequent saves of one file can delete another file's only backup. | Read | Medium | S |
| H10 | **Two known bugs are marked in code:** the critical error handler sometimes does not quit ([handle_exception.py:31](../../../src/views/utilities/handle_exception.py#L31)), and timestamp parsing fails for legitimate logs ([general.py:107](../../../src/utilities/general.py#L107)). | Author note | Medium | S-M |

### Architecture

| ID | Finding | Risk | Effort |
|---|---|---|---|
| A1 | **Layers are inverted in small places.** Models import `Event` from presenters ([balance_mixin.py:3](../../../src/models/mixins/balance_mixin.py#L3), [currency_objects.py:11](../../../src/models/model_objects/currency_objects.py#L11)), and settings import a column enum from views ([user_settings_class.py:12](../../../src/models/user_settings/user_settings_class.py#L12)). Moving `Event` to a neutral module is a cheap fix. | Low | S |
| A2 | **`RecordKeeper` has many jobs** (2,129 lines): store, validation, CRUD, hierarchy and serialization ([record_keeper.py:47](../../../src/models/record_keeper.py#L47)). Serialization ([L1486-L1900](../../../src/models/record_keeper.py#L1486-L1900)) is the clearest extraction candidate. Its size alone does not justify a rewrite. | Medium | L |
| A3 | **Refresh is broad and order-dependent.** `_data_changed` and `_load_record_keeper` are hand-maintained lists, so a new presenter is easy to omit ([main_presenter.py:122](../../../src/presenters/main_presenter.py#L122), [301](../../../src/presenters/main_presenter.py#L301)). | Medium | M |
| A4 | **No schema version or migration step was seen in the load path.** The app version is saved, but the presenter only logs it on load ([file_presenter.py:356](../../../src/presenters/file_presenter.py#L356)). Compatibility appears to rely on per-field defaults. | Medium | M |
| A5 | **Dependency drift:** `packaging` is imported ([update_presenter.py:4](../../../src/presenters/update_presenter.py#L4)) and pinned in [requirements.txt:26](../../../requirements.txt#L26), but is missing from the runtime dependencies in [pyproject.toml](../../../pyproject.toml). | Low | S |

### Performance (candidates, not measurements)

| ID | Finding | Risk | Effort |
|---|---|---|---|
| P1 | Each unbatched transaction change re-sorts and rebuilds the whole account history; security accounts also copy the holdings dictionary per transaction ([security_objects.py:456](../../../src/models/model_objects/security_objects.py#L456)). Check that import and bulk edits batch updates. | Medium | M |
| P2 | Every data change reloads the filter form's models and updates the account tree, whatever changed ([main_presenter.py:301](../../../src/presenters/main_presenter.py#L301)). | Medium | M |
| P3 | Quote downloads run one by one on the UI thread, with a 10 s timeout per request and up to two requests per exchange rate ([quotes_update_form_presenter.py:102](../../../src/presenters/form/quotes_update_form_presenter.py#L102)). The startup update check also blocks. | Medium | M |
| P4 | Reports, filtering and forms compute on the UI thread behind busy dialogs, using `processEvents()`, which also allows re-entrant user actions ([transactions_presenter.py:600](../../../src/presenters/widget/transactions_presenter.py#L600)). | Medium | M-L |
| P5 | Dated currency conversions bypass the factor cache and repeat the exchange-rate path search ([currency_objects.py:117](../../../src/models/model_objects/currency_objects.py#L117)). This likely matters most for net worth over time ([net_worth_stats.py:174](../../../src/models/statistics/net_worth_stats.py#L174)). | Medium | S-M |

### Tests

| ID | Finding | Risk | Effort |
|---|---|---|---|
| T1 | **No presenter tests were found**, although presenters are about 11k lines and own file safety, import and quotes. First target: [file_presenter.py](../../../src/presenters/file_presenter.py). | High | M |
| T2 | No dedicated tests were found for quote parsing, backups or the update check ([functions.py](../../../src/models/online_quotes/functions.py), [general.py](../../../src/utilities/general.py), [update_presenter.py](../../../src/presenters/update_presenter.py)). | High | S |
| T3 | Statistics tests cover security, attribute and category stats. No dedicated files exist for cash flow or net worth ([cashflow_stats.py](../../../src/models/statistics/cashflow_stats.py), [net_worth_stats.py](../../../src/models/statistics/net_worth_stats.py)). | Medium | M |
| T4 | No GitHub Actions workflow is in the repository (no `.github/`), so tests, lint and type checks appear to be run manually. | Medium | S |

**Strengths to preserve:** broad domain, record keeper, filter and view-model tests; property-based testing with Hypothesis; `Decimal` money values; authenticated encryption; automatic backups.

## 4. Ranked audit backlog

Each row is sized for one fresh session. Effort covers the audit plus small fixes, not larger refactors. The last column shows where the results are. "Audited" does not mean that the findings are fixed.

| # | Audit | Start with | Questions to settle | Risk | Effort | Status |
|---:|---|---|---|---|---|---|
| 1 | **File lifecycle** | [file_presenter.py](../../../src/presenters/file_presenter.py), [general.py](../../../src/utilities/general.py), [busy_dialog.py](../../../src/views/dialogs/busy_dialog.py) | H1-H4, H8, H9. Is every failure and cancel path safe? | Critical | M | Audited: [1](01-file-lifecycle.md) |
| 2 | **Quotes, updates and fatal errors** | [functions.py](../../../src/models/online_quotes/functions.py), [quotes_update_form_presenter.py](../../../src/presenters/form/quotes_update_form_presenter.py), [update_presenter.py](../../../src/presenters/update_presenter.py), [handle_exception.py](../../../src/views/utilities/handle_exception.py) | H5, H6, H10, P3. Null prices, quote currency mismatch, bad responses? | High | S-M | **Open** |
| 4 | **RecordKeeper and serialization** | [record_keeper.py](../../../src/models/record_keeper.py), [src/models/json/](../../../src/models/json/) | A2, A4. Are bulk edits all-or-nothing? Do old files load? | High | M | Audited: [2](02-src-models.md) |
| 5 | **Currency conversion and statistics** | [currency_objects.py](../../../src/models/model_objects/currency_objects.py), [src/models/statistics/](../../../src/models/statistics/) | P5, T3. Cache invalidation, date boundaries, IRR edge cases? | High | M | Audited: [2](02-src-models.md) |
| 6 | **Transaction import and dialogs** | [import_transactions_presenter.py](../../../src/presenters/dialog/import_transactions_presenter.py), [src/presenters/dialog/](../../../src/presenters/dialog/) | What remains after a partial import failure? Are updates batched? | Medium | M | Mostly audited: [4](04-presenters.md), [5](05-views.md). Open: presenters of the transfer, security transaction and account group dialogs |
| 7 | **Refresh and event flow** | [main_presenter.py](../../../src/presenters/main_presenter.py), [transactions_presenter.py](../../../src/presenters/widget/transactions_presenter.py), [event.py](../../../src/presenters/utilities/event.py) | A1, A3, P2, P4. Stale subscriptions after reload? | Medium | M | Audited: [4](04-presenters.md) |
| 8 | **Qt models and filtering** | [transaction_table_model.py](../../../src/view_models/transaction_table_model.py), [account_tree_model.py](../../../src/view_models/account_tree_model.py), [transaction_filter.py](../../../src/models/transaction_filters/transaction_filter.py) | Reset/insert/remove correctness, work per `data()` call, large tables? | Medium | M | Audited: [3](03-view-models.md), filter logic in [2](02-src-models.md) |
| 9 | **Reports and charts** | [src/presenters/reports/](../../../src/presenters/reports/), [charts/](../../../src/views/widgets/charts/) | P4. Repeated calculation, object lifetime, empty data? | Medium | M | Audited: [4](04-presenters.md), [5](05-views.md) |
| 10 | **Tooling and test safety net** | [pyproject.toml](../../../pyproject.toml), [tests/](../../../tests/), [packaging/](../../../packaging/) | A5, T1, T2, T4. Which small regression tests pay off first? | Medium | M | Tests audited: [6](06-tests.md). Open: tooling and packaging |

Add focused regression tests together with each fix. Audits 1 to 5 end with a list of suggested tests.
