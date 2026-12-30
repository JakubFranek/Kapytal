# Audit 8: online quotes

2026-12-29, branch `fix/quote-precision`. This is backlog item 2 of the [architecture map](00-architecture-map.md) and was done as the first part of step 2.10 of the [plan](07-plan.md).

**Scope:** [functions.py](../../../src/models/online_quotes/functions.py), [quotes_update_form_presenter.py](../../../src/presenters/form/quotes_update_form_presenter.py). Both were read in full.

**Method:** static reading, and tests with fake responses. Nothing was downloaded, so everything about the content of Yahoo Finance responses is from memory. Check it with a real response before fixing B1 or B2.

Effort: S = under half a day, M = 1-2 days, L = longer.

## Fixed in step 2.10

- **Rounding (00-H5):** quotes of both exchange rates and securities were rounded to two decimals. Quotes below 0.005 became 0. Saving a rate of 0 raised `ValueError`, which quit the app without saving. Quotes now keep seven significant digits, and at least two decimals.
- **Missing prices (02-L17):** a `null` price is skipped. If there is no price at all, or if the response has an unexpected structure, the item is listed as failed.

## Open findings

| ID | Finding | Confidence | Risk | Effort |
|---|---|---|---|---|
| B1 | The currency of a quote is not checked | Confirmed, response from memory | High | S |
| B2 | The date of a quote uses the time zone of the user | Confirmed, response from memory | Low-Medium | S |
| B3 | A failed download keeps the previous quote | Confirmed | Low | S |

### B1. The currency of a quote is not checked

**Risk:** High (wrong numbers, no message). **Effort:** S.

`get_latest_quote` returns only the number, and `_download_security_quote` assumes that it is in the currency of the security ([quotes_update_form_presenter.py:116-117](../../../src/presenters/form/quotes_update_form_presenter.py#L116-L117)). Yahoo sends the currency in `result["meta"]["currency"]`. Two cases save a wrong price:

- **Another listing:** a EUR security with the symbol of its USD listing gets the USD price as EUR.
- **Pence:** prices from London are often in `GBp`, so a GBP security gets a price that is 100 times too high. Johannesburg (`ZAc`) and Tel Aviv (`ILA`) are similar.

**Fix:** return the currency too. Convert `GBp`, `ZAc` and `ILA` to the main unit, and list the item as failed if the currency still differs. Say why in the message.

### B2. The date of a quote uses the time zone of the user

**Risk:** Low-Medium. **Effort:** S.

The time of the quote is converted to the time zone from the settings before the date is taken ([functions.py:44-45](../../../src/models/online_quotes/functions.py#L44-L45)). A price from New Zealand can get the previous day in Europe. Exchange rates can get the previous day in America.

**Fix:** use the time zone of the exchange, `result["meta"]["exchangeTimezoneName"]`.

### B3. A failed download keeps the previous quote

**Risk:** Low. **Effort:** S.

If an item is downloaded twice and the second download fails, its row shows "Error!", but the first quote stays in `_quotes` and is saved ([quotes_update_form_presenter.py:102-112](../../../src/presenters/form/quotes_update_form_presenter.py#L102-L112)).

**Fix:** remove the quote of an item before downloading it. Do it together with 04-L6.
