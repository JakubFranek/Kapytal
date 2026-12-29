# Pass 1: architecture map and audit backlog

2026-12-18, branch `develop` at `053be1a`. Updated 2026-12-29 after phase 1 of the [plan](07-plan.md), `develop` at `235c97c`; line numbers refer to that commit.

IDs are never reused. A missing ID belongs to a finding that has been fixed.

**Method:** static skim only. No app, test or Python code was run, and nothing was profiled. Only some key files were read, so absence from this document does not mean an area is clean.

**Confidence labels**
- **Read:** follows directly from code that was read; not reproduced.
- **Lead:** suspected from a partial read; confirm before fixing.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. Summary

The app is a layered MVP desktop app with a well-tested domain model. The largest risk was the file load/save lifecycle, which was fixed and tested in phase 1 of the [plan](07-plan.md). The largest remaining risks are crashes and wrong numbers in reports, import and dialogs (phase 2). Quotes (backlog item 2) still need an audit.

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
- **Load:** JSON or AES-GCM file → worker in a `QThread` → `RecordKeeper.deserialize` ([record_keeper.py:1595](../../../src/models/record_keeper.py#L1595)) → `MainPresenter._load_record_keeper` ([main_presenter.py:119](../../../src/presenters/main_presenter.py#L119)) passes the new object to each presenter. Balance updates are suspended until all transactions exist.
- **Save:** worker serializes `RecordKeeper`, writes to the target path, then the presenter makes a backup. The new path and password become current only when a load or save succeeds.

### Conventions to know

- Two notification systems coexist: Qt signals (view to presenter) and the synchronous list-based `Event` ([event.py](../../../src/presenters/utilities/event.py)).
- `RecordKeeper` is the main mutation entry point, but not the only one: presenters can also mutate domain objects directly, such as `set_price` in [quotes_update_form_presenter.py:189](../../../src/presenters/form/quotes_update_form_presenter.py#L189).
- User settings are process-global state, read from models as well as UI code.

## 3. Risk hotspots

### Bugs and data safety

| ID | Finding | Confidence | Risk | Effort |
|---|---|---|---|---|
| H5 | **Exchange rate quotes are rounded to 2 decimals**, as `get_latest_quote` serves both securities and FX ([functions.py:32](../../../src/models/online_quotes/functions.py#L32)). A rate of 0.0412 becomes 0.04, distorting converted balances. | Read | High | S |
| H9 | **Backups of all files share one size quota per folder** ([general.py:70-99](../../../src/utilities/general.py#L70-L99)), so frequent saves of one file can delete another file's only backup. | Read | Medium | S |
| H10 | **A known bug is marked in code:** timestamp parsing fails for legitimate logs ([general.py:127](../../../src/utilities/general.py#L127)). | Author note | Low-Medium | S |

### Architecture

| ID | Finding | Risk | Effort |
|---|---|---|---|
| A1 | **Layers are inverted in small places.** Models import `Event` from presenters ([balance_mixin.py:3](../../../src/models/mixins/balance_mixin.py#L3), [currency_objects.py:11](../../../src/models/model_objects/currency_objects.py#L11)), and settings import a column enum from views ([user_settings_class.py:12](../../../src/models/user_settings/user_settings_class.py#L12)). Moving `Event` to a neutral module is a cheap fix. | Low | S |
| A2 | **`RecordKeeper` has many jobs** (2,129 lines): store, validation, CRUD, hierarchy and serialization ([record_keeper.py:47](../../../src/models/record_keeper.py#L47)). Serialization ([L1492-L1911](../../../src/models/record_keeper.py#L1492-L1911)) is the clearest extraction candidate. Its size alone does not justify a rewrite. | Medium | L |
| A3 | **Refresh is broad and order-dependent.** `_data_changed` and `_load_record_keeper` are hand-maintained lists, so a new presenter is easy to omit ([main_presenter.py:119](../../../src/presenters/main_presenter.py#L119), [301](../../../src/presenters/main_presenter.py#L301)). | Medium | M |
| A4 | **No schema version or migration step was seen in the load path.** The app version is saved, but the presenter only logs it on load ([file_presenter.py:401](../../../src/presenters/file_presenter.py#L401)). Compatibility appears to rely on per-field defaults. | Medium | M |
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
| T1 | **Most presenters have no tests.** Phase 1 added the first ones: file, main window, update check and tag form ([tests/presenters/](../../../tests/presenters/)). Import, quotes, reports, dialogs and the filter form are still untested. | High | M |
| T2 | No tests exist for quote parsing or for deleting old backups ([functions.py](../../../src/models/online_quotes/functions.py), [general.py](../../../src/utilities/general.py)). | High | S |
| T3 | Statistics tests cover security, attribute and category stats. No dedicated files exist for cash flow or net worth ([cashflow_stats.py](../../../src/models/statistics/cashflow_stats.py), [net_worth_stats.py](../../../src/models/statistics/net_worth_stats.py)). | Medium | M |
| T4 | No GitHub Actions workflow is in the repository (no `.github/`), so tests, lint and type checks appear to be run manually. | Medium | S |

**Strengths to preserve:** broad domain, record keeper, filter and view-model tests; property-based testing with Hypothesis; `Decimal` money values; authenticated encryption; automatic backups.

## 4. Ranked audit backlog

Each row is sized for one fresh session. Effort covers the audit plus small fixes, not larger refactors. The last column shows where the results are. "Audited" does not mean that the findings are fixed.

| # | Audit | Start with | Questions to settle | Risk | Effort | Status |
|---:|---|---|---|---|---|---|
| 1 | **File lifecycle** | [file_presenter.py](../../../src/presenters/file_presenter.py), [general.py](../../../src/utilities/general.py) | H9. Is every failure and cancel path safe? | Medium | S | Audited: [1](01-file-lifecycle.md). Fixed except backup pruning and damaged settings |
| 2 | **Quotes** | [functions.py](../../../src/models/online_quotes/functions.py), [quotes_update_form_presenter.py](../../../src/presenters/form/quotes_update_form_presenter.py) | H5, P3. Null prices, quote currency mismatch, bad responses? | High | S-M | **Open**, step 2.10 of the plan. The update check and the fatal error exit were fixed in phase 1 |
| 4 | **RecordKeeper and serialization** | [record_keeper.py](../../../src/models/record_keeper.py), [src/models/json/](../../../src/models/json/) | A2, A4. Are bulk edits all-or-nothing? Do old files load? | High | M | Audited: [2](02-src-models.md) |
| 5 | **Currency conversion and statistics** | [currency_objects.py](../../../src/models/model_objects/currency_objects.py), [src/models/statistics/](../../../src/models/statistics/) | P5, T3. Cache invalidation, date boundaries, IRR edge cases? | High | M | Audited: [2](02-src-models.md) |
| 6 | **Transaction import and dialogs** | [import_transactions_presenter.py](../../../src/presenters/dialog/import_transactions_presenter.py), [src/presenters/dialog/](../../../src/presenters/dialog/) | What remains after a partial import failure? Are updates batched? | Medium | M | Mostly audited: [4](04-presenters.md), [5](05-views.md). Open: presenters of the transfer, security transaction and account group dialogs |
| 7 | **Refresh and event flow** | [main_presenter.py](../../../src/presenters/main_presenter.py), [transactions_presenter.py](../../../src/presenters/widget/transactions_presenter.py), [event.py](../../../src/presenters/utilities/event.py) | A1, A3, P2, P4. Stale subscriptions after reload? | Medium | M | Audited: [4](04-presenters.md) |
| 8 | **Qt models and filtering** | [transaction_table_model.py](../../../src/view_models/transaction_table_model.py), [account_tree_model.py](../../../src/view_models/account_tree_model.py), [transaction_filter.py](../../../src/models/transaction_filters/transaction_filter.py) | Reset/insert/remove correctness, work per `data()` call, large tables? | Medium | M | Audited: [3](03-view-models.md), filter logic in [2](02-src-models.md) |
| 9 | **Reports and charts** | [src/presenters/reports/](../../../src/presenters/reports/), [charts/](../../../src/views/widgets/charts/) | P4. Repeated calculation, object lifetime, empty data? | Medium | M | Audited: [4](04-presenters.md), [5](05-views.md) |
| 10 | **Tooling and test safety net** | [pyproject.toml](../../../pyproject.toml), [tests/](../../../tests/), [packaging/](../../../packaging/) | A5, T1, T2, T4. Which small regression tests pay off first? | Medium | M | Tests audited: [6](06-tests.md). Open: tooling and packaging |

Add focused regression tests together with each fix. Audits 1 to 5 end with a list of suggested tests.
