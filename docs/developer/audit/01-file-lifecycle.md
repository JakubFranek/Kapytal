# Audit 1: file lifecycle

2026-12-19, branch `develop` at `7e8a2b8`. Checked again on 2026-12-23 against `refactor/transaction_state` at `36bde77`: none of the files cited here has changed, so all findings are still open.

**Scope:** backlog item 1 of the [architecture map](00-architecture-map.md): loading, saving, passwords, backups and the busy dialog.

**Method:** static reading only. Nothing was run or reproduced, and no source code was changed. "Confirmed" means the faulty path follows directly from the code. Where a finding also relies on Qt or platform behaviour, the text says so.

Effort: S = under half a day, M = 1-2 days, L = longer.

## 1. Summary

| ID | Finding | Verdict | Risk | Effort |
|---|---|---|---|---|
| H1 | Failed load retargets Save | **Confirmed**, worse than described | Critical | S-M |
| H2 | Saves are not atomic | **Confirmed** | High | S |
| H3 | Failure cleanup is incomplete | **Confirmed** | High | S |
| H4 | Password Cancel is inferred from stored state | **Confirmed** | High | S |
| H8 | Worker callbacks may run off the UI thread | **Unresolved**, needs a runtime check | High | S |
| H9 | Backups share one size quota | **Confirmed, with a correction**: one quota per file type per folder | Medium | S |
| N1 | Escape closes the busy dialog during a load or save | New | High | S |
| N2 | An unavailable backup folder blocks loading and quits the app | New | High | S |
| N3 | Save As can overwrite a file without asking | New | High | S |
| N4 | Files with a dot in their name escape the backup quota | New | Low | S |

**Is every failure and cancel path safe?** No. The worst case combines H1 and H4: a mistyped password can lead to the target file being overwritten with another file's data (section 2, H1, scenario A).

**Main recommendation:** treat a load or save as a transaction. Keep the new path and password as candidates, and make them current only when the operation succeeds. Do not fix H1 by restoring the path alone; see the warning under H1.

## 2. Findings from the map

### H1. A failed load retargets Save: confirmed

**Risk:** Critical. **Effort:** S-M.

[file_presenter.py:246](../../../src/presenters/file_presenter.py#L246) sets `_current_file_path` before the file is opened. Neither the missing-file branch ([L313-L315](../../../src/presenters/file_presenter.py#L313-L315)) nor `_worker_operation_failed` ([L371-L383](../../../src/presenters/file_presenter.py#L371-L383)) restores it. The old `RecordKeeper` stays active.

**Scenario A: wrong password.** File A is open with unsaved changes.

1. Open `B.json.enc` and answer No to "Save changes?".
2. Enter a wrong password. Decryption fails, and L381 calls `load_from_file` again.
3. A's changes are still unsaved, so the same question appears again. Answer Yes this time.
4. `save_to_file` runs with `save_as=False` and the current path is now B. **A's data overwrites B, encrypted with the mistyped password.**

**Scenario B: failed load at startup.** The welcome dialog closes as soon as a load *starts*, because `load_from_file` returns `True` at that point ([main_presenter.py:95-100](../../../src/presenters/main_presenter.py#L95-L100)). If the load then fails, the user is left with an empty document whose save path is the file that failed. The first edit enables Save, and saving replaces the file with nearly empty data.

**Scenario C: misleading title.** With A open, a failed load of B does not refresh the title. The window still shows A, but Ctrl+S writes to B.

**Save As has the same flaw.** The path changes at [L219](../../../src/presenters/file_presenter.py#L219) before the save succeeds, so after a failed Save As, later saves go to the new path.

**What limits the damage:** `_open_file` backs up the target before loading it ([L317](../../../src/presenters/file_presenter.py#L317)). Recovery is possible if a backup folder is configured and the copy has not been pruned (H9).

**Warning: restoring only the path would create a new bug.** The password is also changed before the load succeeds:

- Opening a `.json` file clears the password ([L479-L481](../../../src/presenters/file_presenter.py#L479-L481)). If that load failed and the path went back to `A.json.enc`, the next Save would skip the password check and write A **unencrypted** to a `.enc` file.
- Opening a `.json.enc` file replaces the password (L522). The next Save of A would use B's password or the mistyped one.

**Fix**

- Pass a candidate path and a separate candidate `EncryptionSession` to the worker. Assign both to the presenter only in the completion handler.
- On a wrong password, retry only the password prompt and the load, without repeating the unsaved-changes check.
- As a safeguard, refuse to write to a `.enc` path when no password is set.
- Close the welcome dialog when a load succeeds, not when it starts.

### H2. Saves are not atomic: confirmed

**Risk:** High. **Effort:** S.

Both writers truncate the target when they open it ([file_presenter.py:158-168](../../../src/presenters/file_presenter.py#L158-L168)). The unencrypted writer is more exposed because it streams JSON into the truncated file. The encrypted writer finishes encrypting before it opens the file, so only the write itself is at risk.

- **Backups do not always help.** They are made on load and *after* a successful save. If Save As replaces an existing file that was never opened in the app, no backup of it exists.
- **A damaged encrypted file looks like a wrong password.** Truncated data usually fails authentication (`InvalidTag`), so the user is told to check the password and enters the loop in H4.
- **Damaged helper files can block startup.** Recent files ([L451-L455](../../../src/presenters/file_presenter.py#L451-L455)) and settings ([user_settings.py:40-45](../../../src/models/user_settings/user_settings.py#L40-L45)) are written the same way. Both are read at startup without error handling ([file_presenter.py:444-447](../../../src/presenters/file_presenter.py#L444-L447), [main.py:118-119](../../../main.py#L118-L119)), so a truncated file would stop the app from starting until it is deleted by hand.

**Fix:** add one shared helper that writes to a temporary file in the target's folder, flushes and calls `os.fsync`, then calls `os.replace`. Use it for all three file types. Resolve symlinks first, otherwise `os.replace` replaces the link itself, and keep the existing file permissions. Treat unreadable recent files as an empty list.

### H3. Failure cleanup is incomplete: confirmed

**Risk:** High. **Effort:** S.

- **Frozen views.** Load and save both disable updates of the account tree and transaction table (L327, L407). `_worker_operation_failed` never enables them again, so after *any* failed load or save they stop repainting until a later load or save succeeds.
- **Suppressed logs.** If `RecordKeeper.deserialize` raises, `logging.disable(NOTSET)` at [L109](../../../src/presenters/file_presenter.py#L109) is skipped. Debug and info messages stay off for the whole app until a later load succeeds, which hides the information needed to diagnose the failure.

Two things are already correct: a failed save keeps the unsaved flag, and it does not continue with the pending Quit, Open or New action.

**Fix:** re-enable view updates first in the failure handler, and restore logging in a `finally` block.

### H4. Password Cancel is inferred from stored state: confirmed

**Risk:** High. **Effort:** S.

`_run_password_dialog` ignores the dialog's result and checks whether a password is stored ([file_presenter.py:504-517](../../../src/presenters/file_presenter.py#L504-L517)).

| Situation | What happens |
|---|---|
| Cancel after a wrong password | Counts as accepted. The wrong password is tried again, fails and prompts again. With no unsaved changes, only the correct password or killing the app ends the loop. |
| Cancel while another encrypted file is open | That file's password is tried. If both files share a password, the file opens despite Cancel. |
| Save As to a new `.enc` file with the same password as before | Treated as cancelled. Nothing is saved and no message appears. This also happens after New File, which keeps the old password. |

Each pass through the loop also creates another backup (L317), which can push out older ones (H9).

**Fix:** use the result of `exec()`. `accept()` is already called only for a valid password (L523), and Cancel closes the dialog, which Qt reports as rejected. Ideally the method returns the password or `None`, which also provides the candidate password needed for H1.

### H8. Worker callbacks may run off the UI thread: unresolved

**Risk:** High if true. **Effort:** S, including the check.

The code was read, but the evidence points both ways:

- **For:** `FilePresenter` is not a `QObject`, and its callbacks are connected after the worker has moved to its thread ([file_presenter.py:320-326](../../../src/presenters/file_presenter.py#L320-L326), [L397-L406](../../../src/presenters/file_presenter.py#L397-L406)). As far as I know, PyQt runs such callbacks in the sender's thread, here the worker. I could not check this against the PyQt source because the download was blocked.
- **Against:** `_file_load_completed` schedules deletion of the thread (L348) before its long UI update (L350). If it ran in the worker, the UI thread could delete a `QThread` that is still running, which Qt treats as a fatal error. Ordinary loads would then be expected to crash.

**Check (needs approval to run):** temporarily log whether `QThread.currentThread()` equals `QApplication.instance().thread()` in these four places, then load and save once:

- `_update_load_progress`
- `_file_load_completed`
- `_file_save_completed`
- `_worker_operation_failed`

**Fix, worthwhile whatever the result:** make `FilePresenter` a `QObject` that lives in the UI thread, use decorated slots, and replace the lambda at L402 with a slot and a stored callback. This makes the thread explicit. Also delete the thread from its own `finished` signal rather than straight after `quit()`.

### H9. Backups share a size quota: confirmed, with a correction

**Risk:** Medium. **Effort:** S.

The pruning loop ([general.py:50-79](../../../src/utilities/general.py#L50-L79)) never checks which file a backup belongs to. It deletes the oldest backup until the total fits, so frequent saves of one file can remove another file's only backup. Opening demo files uses the same quota.

**Correction to the map:** the quota is shared per file type, not across the whole folder. The timestamp check at L58 uses the current file's suffix, so saving a `.json` file ignores `.json.enc` backups and vice versa. A folder can therefore hold up to twice the configured limit.

**Related:**

- Backup names contain only the file name, so `a/finance.json` and `b/finance.json` cannot be told apart.
- Backups are made before a file is known to be readable. Repeatedly opening a damaged file can push out good copies.

**Fix:** always keep the newest few backups of each file, then apply the size limit to the rest across both file types. Telling same-named files apart needs a short path hash in the backup name.

## 3. New findings

### N1. Escape closes the busy dialog during a load or save

**Risk:** High. **Effort:** S.

`BusyDialog` is a plain `QDialog` and does not override `reject()` or handle Escape ([busy_dialog.py:8-34](../../../src/views/dialogs/busy_dialog.py#L8-L34)). By default, Qt closes a dialog on Escape. The worker keeps running, but the main window is usable again:

- **Lost edits:** an edit made while saving may not be in the saved file, yet completion clears the unsaved flag ([file_presenter.py:431](../../../src/presenters/file_presenter.py#L431)). The app then allows quitting without a warning.
- **Inconsistent save:** the worker may read the `RecordKeeper` while the user changes it.
- **Possible crash:** a second load or save replaces `_thread` and `_worker` while the first is running.

**Fix:** ignore `reject()` and close events in `BusyDialog` unless the app closes it, and check that the normal `close()` calls still work. Also refuse to start a file operation while another is running.

### N2. An unavailable backup folder blocks loading and quits the app

**Risk:** High. **Effort:** S.

`backup_json_file` does not handle errors, and one failing folder stops the loop over the others ([general.py:32-48](../../../src/utilities/general.py#L32-L48)). A disconnected drive, missing permission or full disk is enough to trigger this.

- **On load** ([file_presenter.py:317](../../../src/presenters/file_presenter.py#L317)): the error reaches the global handler, which tells the user that the app will quit. The file cannot be opened until the folder is available or removed in Settings.
- **After a save** ([L434](../../../src/presenters/file_presenter.py#L434)): the save succeeded, but the user is told that the app will quit "without saving".

**Fix:** handle errors per folder, continue with the others, then show one non-fatal warning listing the folders that failed. A load can safely continue without a backup once H1 and H2 are fixed.

### N3. Save As can overwrite a file without asking

**Risk:** High. **Effort:** S.

`get_save_path` adds the extension *after* the file dialog closes ([main_view.py:77-111](../../../src/views/main_view.py#L77-L111)). If the user types `finance`, the dialog checks whether `finance` exists, but the app then writes `finance.json.enc`. An existing file with that name is replaced without a question, and possibly without a backup (H2).

This depends on the platform: some native file dialogs add the extension themselves before checking. Changing the file type in the dialog while keeping an old extension has the same effect.

**Fix:** if the final path differs from the one the dialog returned and already exists, ask before overwriting.

### N4. Files with a dot in their name escape the backup quota

**Risk:** Low. **Effort:** S.

The filter at [general.py:57](../../../src/utilities/general.py#L57) joins *all* suffixes. For `my.budget.json` the result is `.budget.json`, which matches neither allowed value. These backups are never counted or deleted, so they grow without limit.

**Fix:** compare with `name.endswith((".json", ".json.enc"))`.

## 4. Suggested fix order

| Step | Change | Covers | Effort |
|---:|---|---|---|
| 1 | Use the password dialog's result; complete the failure cleanup | H3, H4 | S |
| 2 | Make path and password changes transactional; block unencrypted writes to `.enc` | H1 | S-M |
| 3 | Add the shared atomic write helper | H2 | S |
| 4 | Block dismissal of the busy dialog and overlapping operations | N1 | S |
| 5 | Make backup errors non-fatal; confirm overwrites after adding the extension | N2, N3 | S |
| 6 | Run the thread check, then convert `FilePresenter` to a `QObject` | H8 | S |
| 7 | Rework backup pruning | H9, N4 | S |

Steps 1 and 2 belong together: step 1 alone ends the password loop but leaves the save path pointing at the wrong file.

### Regression tests to add

No tests currently cover `FilePresenter` or backups.

1. After a failed load (missing file, invalid JSON, wrong password), the path, password and `RecordKeeper` are unchanged.
2. With unsaved changes in A, a wrong password for B can never lead to a write to B.
3. Cancel in the password dialog aborts, both after a wrong password and with another encrypted file open.
4. Save As with an unchanged password saves the file.
5. An error during writing leaves the original file byte-for-byte intact.
6. After a failed load or save, view updates and logging are enabled again.
7. A failing backup folder does not stop a load, a save or backups to other folders.
8. Pruning keeps the newest backup of every file, including names with dots.

## 5. Left for other audits

- **Item 2:** `MainView.closeEvent` always ignores the close event ([main_view.py:203-205](../../../src/views/main_view.py#L203-L205)). This may cancel `app.quit()` and explain the "sometimes does not quit" bug in H10. See B5 in [audit 4](04-presenters.md); it still needs a runtime check.
- **Item 4:** file versions and migration (A4) were not assessed here. [Audit 2](02-src-models.md) (5.2 and step 9) suggests adding a schema version when serialization is extracted.
