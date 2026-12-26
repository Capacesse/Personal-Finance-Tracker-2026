# Testing

## Approach

The app is tested at three levels. Each check sits at the cheapest level that can catch the problem.

| Level | Tested with | Why |
| ----- | ----------- | --- |
| Data logic (`core/`, `dashboard/data.py`) | pytest | Pure functions on DataFrames and SQLite. Fast, and a failure points at one function. |
| The whole page, without a browser | pytest with Streamlit's own test tool (`tests/test_app.py`) | Runs the page as a visitor would, in about a second. Suits checks such as "this filter does not crash the page". |
| The running dashboard | Playwright | Only a real browser shows whether the pieces work together: upload, rerun, cache, widgets. |

Most checks run without a browser (252 tests, less than a minute). The browser suite is kept small (43 tests, about four minutes) and covers user journeys rather than repeating the other checks.

Two kinds of tests go beyond "does it work":

- **Accessibility:** can people who see badly, or who use a screen reader, work with the page? (`08-accessibility.spec.ts`)
- **Volume:** does it still work with ten years of statements, which is 18,000 transactions instead of 13? (`tests/test_volume.py`)

Expected values are worked out by hand from `bank_export_sample.csv`, not copied from the app's output. For example, total spend of SGD 548.45 is the sum of the eleven withdrawal rows in that file.

## Running the tests

```bash
# Unit tests
pip install -r requirements-dev.txt
pytest

# Browser tests
cd e2e
npm install
npx playwright install chromium     # first time only
npx playwright test                 # headless
npx playwright test --headed        # watch the browser
npx playwright test --ui            # step through tests interactively
npx playwright show-report          # open the last HTML report
```

On macOS or Linux, where Python is `python3`, run the browser tests as `PYTHON=python3 npx playwright test`.

## How the browser tests are set up

- **The suite starts and stops the app itself** (`global-setup.ts`) on port 8601, pointed at a throwaway database in `e2e/.tmp/`. A real `finance.db` is never touched. Server output is written to `e2e/.tmp/server.log`.
- **Every run starts from the same data.** `global-setup.ts` deletes the test database, and the app rebuilds it from the sample CSV on first load.
- **Tests run one at a time, in file-name order.** They share one server and one database, and the later spec files change data. The read-only specs (`01` to `03`) run first; `04` restores what it changes; `05` adds rows; `06` saves budgets; `07` adds an unknown merchant; `08` only looks; `09` adds three years of payments and runs last.
- **Selectors live in one place.** `e2e/pages/dashboard.ts` is a page object. Tests say what the user does; the page object knows which element to click.
- **Messages must stay, not only appear.** A page refresh can wipe a message just after it shows, and a normal visibility check passes on that flash. `expectMessageStays` looks again two seconds later. Before it was added, the tests for defects 2 and 7 sometimes passed with the defect put back.
- **Some checks look at the screen, not only the text.** Text that is cut off on screen is still complete in the page, so `toHaveText` passes. `cutOffValues` and `hiddenLabels` compare sizes and positions instead, in a window the size of a small laptop. `isCovered` checks whether something lies on top of a button.
- **A tool finds only some barriers.** [axe](https://github.com/dequelabs/axe-core) found the pale small text and the headings that skip a level. It couldn't judge the text inside the charts, and it doesn't mind a chart without a description. `paleChartLabels` therefore works out the contrast from the two colours, in light and in dark mode, and another test asks for each chart by its description, as a screen reader would.
- **Wait until the page is finished.** While Streamlit is still drawing, parts of the page are missing or paler. On a busy computer, one of the accessibility tests first failed for that reason. `finished()` waits for the whole page, and the checks look again for up to 15 seconds.
- **The transaction table is a canvas.** Playwright cannot read pixels, so the tests read the hidden HTML table the grid keeps for screen readers, and edit cells by keyboard the way a keyboard user would.

## The live demo

Streamlit puts a free app to sleep after 12 hours without visitors, and the next visitor sees a wake-up button instead of the dashboard. `.github/workflows/live-demo.yml` therefore opens the public demo every six hours with one Playwright test (`e2e/live/`). It wakes the demo if needed, and fails if the totals of the sample data do not appear, or if visitors do not get their own copy of it. To run it by hand:

```bash
cd e2e
npx playwright test --config playwright.live.config.ts
```

## Defect log

Defects 1 to 7 were found while writing these tests, 8 on the live demo, 9 in a later code review, and 10 and 11 by working through a written test plan. Defects 12 to 24 came from [an experiment](https://github.com/Capacesse/AI-Test-Evaluation-2026): AI agents were each asked to write a test suite for this app, without seeing these tests, this log or each other's work. The first two agents found 12 to 20. Ten more then worked on the version with those fixed, and found 21 to 24. Defects 25 to 29 are display faults that every test had missed. They were found by looking at the live demo on a small laptop screen. Defects 30 to 35 come from ten more agents, who were also given a written test plan. Defects 36 to 52 come from a second round with 14 agents, ten of whom got a general list of risks instead. The exceptions are 37 and 52, which turned up while the others were being fixed. Defects 53 to 55 were found by checking whether the page is accessible, and 56 by opening it with ten years of data. All are fixed. Each has a regression test, checked by putting the defect back on its own and confirming that the test fails.

| # | Defect | Impact | Found by | Fix |
| - | ------ | ------ | -------- | --- |
| 1 | **ISO dates read as day-first on pandas 3.** `2025-01-02` became 1 February. Did not occur on pandas 2.2, and `requirements.txt` allowed either. | The 13 January sample transactions were spread across twelve months. Any ISO-dated export would be silently wrong. | `test_iso_date_is_not_read_as_day_first` and 11 other unit tests | ISO dates are parsed as written, other formats day-first (`_parse_dates`). Versions pinned. |
| 2 | **Upload error replaced by a success message.** The cleanup, "Database updated successfully" and page rerun sat inside the `except` block. | A rejected file showed a green success message, so the user believed bad data had loaded. | `05-upload.spec.ts`: rejected file | Error handling restructured: errors stay on screen, success is only reported on success. |
| 3 | **Dashboard not refreshed after a successful upload.** Same misplaced block: the cache clear and rerun only ran on failure. | New transactions did not appear until the 60-second cache expired. | `05-upload.spec.ts`: valid statement | Cache cleared and page rerun on success. |
| 4 | **Uploaded statement left on disk.** `temp_upload.csv` was only deleted on failure, and had been committed to the repository. | A user's bank statement stayed in the project folder in plain text. | Code review while fixing 2 and 3 | Uploads are read from memory. No temp file is written. |
| 5 | **Two identical purchases on one day stored as one.** The deduplication hash used date, amount and description only. | Two SGD 1.09 bus rides on the same day became a single transaction, so spend was under-reported. | `test_two_identical_purchases_on_one_day_are_both_kept` | Repeats within a file get an occurrence number that is part of the hash. Re-imports still add nothing, and existing databases keep working. |
| 6 | **App unusable on first run.** With no database the app stopped at an error before the upload box was drawn. | A fresh clone or cloud deployment could not be used without the command line. | `01-dashboard.spec.ts`: first load | Demo database is built from the sample CSV when none exists (`core/bootstrap.py`). |
| 7 | **Budget save confirmation never shown.** The page reran immediately after displaying "Budgets successfully updated!", wiping the message before it could be seen. | The budget was saved, but the user got no feedback and could not tell whether the save had worked. | Writing `06-budgets.spec.ts`: the test had nothing on screen to wait for after pressing Save | The confirmation is stored and shown after the rerun. |
| 8 | **App crashed for a second visitor during first start.** The app treated the database as ready as soon as its file existed, but the file appears before its tables do. | Anyone who opened the demo while another visitor's session was still building the database saw a database error or no transactions. | Restarting the live demo | The database is built under a temporary name and renamed once complete, and other visitors wait for it (`core/bootstrap.py`). |
| 9 | **Category save confirmation wiped almost at once.** The page refreshes twice after a save, which removed the message about half a second after it appeared. | The change was saved, but the user had almost no time to see that it had worked. | Code review, while reusing the app in another project | The time of the save is remembered, and the message is shown on every refresh in the next five seconds. |
| 10 | **Unreadable rows dropped without a word.** An amount such as 1,234.50 could not be read because of its comma. It counted as zero, and the row was dropped. Rows with an unreadable date were dropped too. | Transactions could go missing while the app reported success. | Working through a written test plan | Thousands commas are read. Any row that still cannot be read is left out, and the user is told which lines to fix. Uploading the corrected file adds only those rows. |
| 11 | **Internal error for some files that cannot be imported,** such as a statement with headings but no transactions. | The user saw "Cannot set a DataFrame with multiple columns to the single column transaction_hash" instead of a reason. | Working through a written test plan | These files are rejected with a reason, such as "This file has no transactions to import." |
| 12 | **Page crashed when there was no spending to show.** Two empty charts were identical, so Streamlit gave them the same ID. | Selecting only the Income category, or opening a database with only income, showed an error instead of the dashboard. | Both AI-written suites | Every chart has its own key, and an empty budget table keeps its column types. |
| 13 | **Log search read its text as a pattern.** | Searching for `(` crashed the page, and `GOOGLE*YOUTUBE` found nothing although it was in the log. | Both AI-written suites | The text is searched for exactly as typed. |
| 14 | **New categories could not get a budget.** Once budgets had been saved, the table listed only the categories saved then. | A category that first appeared in a later statement had no row, so no limit could be set for it. | Both AI-written suites | Every spending category gets a row. Saved limits are kept. |
| 15 | **Log closed when the last uncategorised merchant was given a category.** The table above it disappeared at that moment, which moved the log and reset it. | The change was saved, but the log snapped shut and hid the confirmation. | Both AI-written suites | The section above keeps its place on the page. |
| 16 | **Other year-first dates read as day-first.** Defect 1 was only fixed for dates written like `2025-01-05`. `2025/01/05`, `2025.01.05` and `20250105` still became 1 May. | Such a statement was imported with day and month swapped, without a warning. | One AI-written suite | Any date that starts with the year is read as year, month, day. |
| 17 | **Grab descriptions cut in the wrong place.** The clean-up removed the letters A to F as if they were part of a reference code, so `GRAB*FOOD` became `GRAB OOD`. | GrabFood orders were filed under Transport. Rides with a reference starting with `A-` kept most of it in the name, so every ride was a separate merchant. | One AI-written suite | A Grab reference must contain a digit, and `GRAB*FOOD` is recognised as food. |
| 18 | **182 transaction codes never recognised.** The bank lists some codes together, such as `ACO / ACOE`, and each group was read as one long code. | Payments with these codes relied on a keyword match, or stayed uncategorised. | One AI-written suite | Every code in a group is stored on its own. |
| 19 | **One month's budget compared with several months of spending.** | With two or more months selected, categories looked over budget when they were not. | One AI-written suite | The limit is multiplied by the number of months shown, and the chart title says how many. |
| 20 | **The first transfer with a person decided all later ones.** A category belongs to a merchant and was set by the first transaction. | Paying a friend who had paid you before was filed as income. | Both AI-written suites | Every transaction is put through the category rules, and the merchant's stored category is only used where the user has changed it. The first fix covered transfers only, which six of the ten later suites pointed out: a purchase from someone who once paid you was still hidden from spending. |
| 21 | **Impossible dates guessed instead of reported.** `12/31/2025` was read month first and `2025` became 1 January. A date without a year, such as `06/03`, made the app reject the whole file. | A statement in another date format was imported with some dates right and others swapped, without a warning. | 6 of 10 AI-written suites | Only a fixed list of date formats is accepted. Any other date is reported as unreadable. |
| 22 | **SP Group not recognised as Singapore Power.** The clean-up removed the word "GROUP" before the shop names were looked up. | One company appeared as two merchants. | 3 of 10 AI-written suites | Names are looked up before words are removed. |
| 23 | **Every insurance code filed under Government & CPF.** The keyword `ura`, a government agency, was found inside the word "insurance". | Insurance payments were counted in the wrong category, for all 12 insurance codes. | 3 of 10 AI-written suites | A short keyword must be a word of its own. |
| 24 | **Short keywords matched inside shop names.** | A purchase at CENTURY SQUARE was Education because of `ntu`, and one at NESPRESSO was Transport because of `esso`. | 1 of 10 AI-written suites | The same rule as for defect 23, now shared by both keyword lists. |
| 25 | **Totals cut off on a small screen.** Streamlit shortens a value that does not fit. | In a window 1,280 pixels wide, Total Income read `SGD 3,501…`. The tests passed, because the full text is still in the page. | Looking at the live demo | Smaller text that may continue on a second line. |
| 26 | **No readable label on the longest bar.** Plotly cuts labels off at the edge of the plot. | The amounts for the biggest category and the top merchant were missing. | Looking at the live demo | Labels may run on into the margin. |
| 27 | **Month axis labelled `00:00:00 Jan 1, 2025`.** Plotly read the month `2025-01` as a date. | With one month selected, the axis looked broken. | Looking at the live demo | Months are treated as names. |
| 28 | **Bars in the wrong order.** Plotly ordered them by colour group. | "Top Merchants" listed Watsons (SGD 23) above FairPrice (SGD 45), and "Spend by Category" had its longest bar at the bottom. | Looking at the live demo | Bars are sorted by length, longest first. |
| 29 | **A colour meant something else in each chart.** Every chart handed out its colours in its own order, and the legend of "Top Merchants" covered its lowest bars. | Light blue was Food & Drink in one chart and Subscriptions in the chart beside it. | Looking at the live demo | Each category has one fixed colour, and the two charts share a legend. |
| 30 | **Card numbers shown on screen.** Only the ending of payments in Singapore was cut off, so a shop abroad was called `UNIQLO LONDON GBR 08DEC 5264-7110-0000-0000`. The log and its CSV export also showed every description in full. | A screenshot of your own data would give away your card number. Every purchase abroad also counted as a new merchant. | 1 of 10 AI-written suites with a test plan; the log, while fixing it | Names end before the country and the date. Card numbers are masked, except for the last four digits. |
| 31 | **Known shops hidden by the bank's code.** 357 of the 928 codes only say how the money moved, such as `BILL` for "Bill Payment", and have no category of their own. | A bill paid to StarHub was Uncategorised, although the app knows StarHub. | 1 of 10 AI-written suites with a test plan | With such a code, the shop decides the category. |
| 32 | **A new merchant for every payment.** Reference numbers stayed in some names, such as `SPOTIFY P1D2E3F4` and `BUS/MRT 123456789`. This used to be listed as a known limitation. | A year of Spotify counted as twelve merchants. | All 10 AI-written suites with a test plan | A word of six or more letters and digits, with at least four digits, is removed as a reference. |
| 33 | **Extra spaces broke the clean-up rules.** | `FAIRPRICE SI  SGP` became a second merchant, "FAIRPRICE SI". | 5 of 10 AI-written suites with a test plan | Spaces are tidied before the other rules. |
| 34 | **Words cut out of longer words.** Removing "GROUP" and "SINGAPORE" ignored where a word ends. | THE GROUPER HOUSE became "THEER HOUSE". | 1 of 10 AI-written suites with a test plan | Only whole words are removed. |
| 35 | **Impossible years accepted.** | A typing mistake such as `05/01/0205` put the transaction in the year 205. | 3 of 10 AI-written suites with a test plan | Years before 2000 or after next year are reported as unreadable. |
| 36 | **`--reset` deleted the database before it read the statement.** | If the file was missing or was not a statement, all data was gone. The dashboard itself recommended this command. | 9 of 14 agents in the second round | The statement is read first. If that fails, nothing is deleted. |
| 37 | **`--reset` threw away your own categories and budgets,** although the milestones say that they survive it. | Every correction had to be made again. | Comparing the milestones with the app, while fixing 36 | They are read before the reset and put back afterwards. |
| 38 | **A budget was lost when someone else saved first.** The next click loaded their limits, and that emptied the table's memory of unsaved edits. | The limit was gone, but the page said "Budgets successfully updated!" | 9 of 14 agents in the second round | Unsaved edits are kept under the name of their row (`dashboard/editing.py`), and only limits that have changed are written. |
| 39 | **A failed save erased every budget.** All limits were deleted first and then written again. | One error at the wrong moment, and they were gone. | 4 of 14 agents in the second round | Both steps are one transaction, so an error undoes everything. |
| 40 | **Searching the log dropped unsaved category changes.** | After correcting several merchants, with a search for each, only the last change was left. | 7 of 14 agents in the second round | The same as for defect 38. The page also says how many unsaved changes are not shown. |
| 41 | **Some categories could not be chosen.** The app recognised your choice only if it differed from the rule for the merchant's first transaction. | Choosing "Income" for someone whose first transfer was income changed nothing, although the page said it was saved. | 3 of 14 agents in the second round | The database notes which categories you chose. Older databases are updated the next time the app starts. |
| 42 | **Budget rows without a category.** The table offered a new row, but its category could not be filled in. | A limit without a name was saved, and showed up in the chart as "0". | 10 of 14 agents in the second round | Rows can no longer be added, because every category already has one. |
| 43 | **Impossible amounts accepted.** | `inf` broke every total, and a withdrawal of -45.30 was stored as income. | 11 of 14 agents in the second round | They are reported as unreadable. |
| 44 | **Line numbers in a warning too low** when an earlier description contains a line break. This used to be listed as a known limitation. | The user was sent to the wrong line of the file. | 6 of 14 agents in the second round | Line breaks inside a row are counted. |
| 45 | **No upload box when the database has no transactions.** | The page showed an error and a command to type, so it could not be used without the command line. | 4 of 14 agents in the second round | The upload box is always there. |
| 46 | **A negative net flow had a green arrow pointing up.** Streamlit looks for a minus sign at the start of the text, but it started with "SGD". | Spending more than you earn looked like good news. | 5 of 14 agents in the second round | The minus sign comes first. |
| 47 | **Python errors instead of a reason.** | An empty or wrongly saved file gave "'utf-8' codec can't decode byte 0xc9". Saving while another program used the database showed a page of code. | 10 of 14 agents in the second round | The page says what is wrong and what to do, and unsaved changes stay. |
| 48 | **The sidebar covered the page on a phone.** | Someone who opened the demo on a phone saw only the filters. | 5 of 14 agents in the second round | On a small screen, it starts closed. |
| 49 | **The table's own buttons covered the export button** as soon as the mouse was over the table. | A click on "Export" could hit something else. | 1 of 14 agents in the second round | There is now a line of text between them. |
| 50 | **Merchants without a name.** The clean-up could remove the whole description, as in `#12345`. | A blank name in the log and the charts. | 4 of 14 agents in the second round | In that case, the description is the name. |
| 51 | **Bills paid to Grab counted as transfers to a person.** The code `GRB` means "Bill Payment to GrabTaxi". | They were missing from spending. | 1 of 14 agents in the second round | The code is off that list. Checking the whole list showed that `GRO` and three codes for cash withdrawals were missing from theirs. |
| 52 | **The summary of `etl.py` disagreed with the dashboard.** The fix for defect 20 had only reached the dashboard. | Money from and to the same person ended up in one category. | Code review, while fixing 37 | Both now use the same function (`read_transactions` in `core/loader.py`). |
| 53 | **Pale grey text.** Streamlit's small text and all labels in the charts, including the amounts, had a contrast of about 3.8 to 1. The accessibility guidelines (WCAG) ask for at least 4.5 to 1. | Hard to read for people with weak eyesight, and for anyone in bright sunlight. | Small text: axe. Charts: our own check, because axe can't judge text inside a drawing | Both take over the colour of the other text, also in dark mode (`dashboard/style.py`). |
| 54 | **Charts without a description.** | With a screen reader, seven charts were only loose numbers and names. | Reading the page the way a screen reader does | Every chart says in words what it shows, such as "Spend by Category: Utilities SGD 145; Food & Drink SGD 68". |
| 55 | **Headings that skipped a level.** | People who jump from heading to heading with a screen reader may think that they have missed one. | axe | The levels follow the order of the page. |
| 56 | **Names of the months reached into the legend.** With many months, Plotly turned them upright. | After a few years of statements, neither could be read. | Opening the page with ten years of data | At most seven months are named, and they stay level. |

## Known limitations

**A row that a bank export genuinely duplicates is now counted twice.** Keeping identical same-day purchases (defect 5) means the pipeline can no longer tell a real repeat purchase from a faulty export that lists one transaction twice. Real repeat purchases are common and faulty exports are not, so the pipeline keeps both and logs how many repeats it saw.

**A short reference stays in the merchant name.** Only words of six or more characters with at least four digits are removed, so that shop names such as 4FINGERS are safe.

## Not covered

- **The length of the bars.** The tests check the labels, order and colours, and the numbers behind the charts are unit tested, but nothing measures the drawn bars.
- **Tables longer than one screen.** The canvas grid only exposes rows scrolled into view, so the table helpers work for roughly the first eleven rows. Row counts use the "N rows shown" caption instead.
- **Banks other than DBS/POSB.** The OCBC and UOB mappings are placeholders and have no tests.
- **Browsers other than Chromium.**
- **Real users of a screen reader.** Automatic checks find missing descriptions, but not whether the page is pleasant to use without seeing it. Nobody who depends on a screen reader has tried it yet.
