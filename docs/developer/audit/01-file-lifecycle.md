# Audit 1: file lifecycle

2026-12-19, branch `develop` at `7e8a2b8`. Updated 2026-12-30 after steps 2.1 to 2.11 and phase 3 of the [plan](07-plan.md), `develop` at `45a223f`; line numbers refer to that commit.

Fixed findings have been removed, so some IDs are missing. H1-H4, H8 and N1-N3 were closed in phase 1. H8 needed no fix: a check in the running app and a test showed that the worker's signals are handled in the UI thread.

**Scope:** backlog item 1 of the [architecture map](00-architecture-map.md): loading, saving, passwords, backups and the busy dialog.

**Method:** static reading. N5 was also reproduced in the running app. "Confirmed" means the faulty path follows directly from the code.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. Summary

| ID | Finding | Verdict | Risk | Effort |
|---|---|---|---|---|
| H9 | Backups share one size quota per file type per folder | **Confirmed** | Medium | S |
| N4 | Files with a dot in their name escape the backup quota | **Confirmed** | Low | S |
| N5 | A damaged settings file stops the app from starting | **Confirmed**, reproduced | Medium | S |

**How loading and saving work now**, for anyone changing [file_presenter.py](../../../src/presenters/file_presenter.py):

- Each operation gets its own path and `EncryptionSession`. They become current only when it succeeds, always together.
- Data, settings and recent files are written with `write_atomically` ([atomic_write.py](../../../src/utilities/atomic_write.py)).
- Only one operation can run at a time, and only the app can close a `BusyDialog`.
- Demos and templates are loaded with `as_template=True`, so they have no save path.

## 2. Findings

### H9. Backups share a size quota

**Risk:** Medium. **Effort:** S.

The pruning loop ([general.py:70-99](../../../src/utilities/general.py#L70-L99)) never checks which file a backup belongs to. It deletes the oldest backup until the total fits, so frequent saves of one file can remove another file's only backup. Opening demo files uses the same quota.

The quota is shared per file type, not across the whole folder. The timestamp check at [L78](../../../src/utilities/general.py#L78) uses the current file's suffix, so saving a `.json` file ignores `.json.enc` backups and vice versa. A folder can therefore hold up to twice the configured limit.

**Related:**

- Backup names contain only the file name, so `a/finance.json` and `b/finance.json` cannot be told apart.
- Backups are made before a file is known to be readable. Repeatedly opening a damaged file can push out good copies.

**Fix:** always keep the newest few backups of each file, then apply the size limit to the rest across both file types. Telling same-named files apart needs a short path hash in the backup name.

### N4. Files with a dot in their name escape the backup quota

**Risk:** Low. **Effort:** S.

The filter at [general.py:77](../../../src/utilities/general.py#L77) joins *all* suffixes. For `my.budget.json` the result is `.budget.json`, which matches neither allowed value. These backups are never counted or deleted, so they grow without limit.

**Fix:** compare with `name.endswith((".json", ".json.enc"))`.

### N5. A damaged settings file stops the app from starting

**Risk:** Medium. **Effort:** S.

`user_settings.load()` does not handle errors ([user_settings.py:32-38](../../../src/models/user_settings/user_settings.py#L32-L38)) and runs before `QApplication` exists ([main.py:65-69](../../../main.py#L65-L69)). The global handler then tries to show a message box without a `QApplication`, and Qt aborts the process (exit code 134). The user sees no message, and the app does not start until the file is deleted by hand.

Saves are atomic now, so the app should no longer damage this file itself. It can still be damaged from outside, or become unreadable after a table column is removed or renamed (L15 in [audit 2](02-src-models.md)).

**Fix:** if loading fails, log it, keep the damaged file under another name, start with default settings, and tell the user once the main window is open. Recent files already behave in a similar way (`_initialize_recent_paths`).

## 3. Suggested fix

One branch, step 4.7 of the [plan](07-plan.md). It also covers the timestamp bug in H10 of the map, which is in the same file.

### Regression tests to add

Loading, saving and failing backup folders are covered by [test_file_presenter.py](../../../tests/presenters/test_file_presenter.py). Still missing:

1. Pruning keeps the newest backup of every file, including names with dots.
2. The app starts with default settings if the settings file is damaged, and keeps the damaged file.

## 4. Left for other audits

- File versions and migration (A4) were not assessed here. [Audit 2](02-src-models.md) (5.2 and step 9) suggests adding a schema version when serialization is extracted.
