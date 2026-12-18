# Trading Journal

A self-hosted trading journal for stocks and ETFs: trades built from broker fills, stops and R-multiples,
your own risk rules, and research uploaded by AI agents. Interactive Brokers is the first broker.

**Status: early work.** You can see and review your trades, bring fills in from Interactive Brokers or
add them by hand, and keep encrypted backups.

## Development
Requirements: macOS or Linux, `uv`, Node 24, and Docker (Colima works).

```
cp .env.example .env        # then set a password
git config core.hooksPath .githooks
scripts/dev.sh
```

Never commit trade data, broker reports or tokens. `scripts/check_public.py` checks for this.

## Signing in
There is no sign-up page. Create the account on the machine that runs the app; you are asked for a
password of at least 12 characters.

```
scripts/user.sh dev create <username>     # development copy
scripts/user.sh real create <username>    # your own data
```

Forgot the password? Run the same command with `reset` instead of `create`. It also signs you out
everywhere. Five wrong passwords in a row lock the account for five minutes.

Browsers share cookies between all ports of one address, so any other web server running on
`127.0.0.1` receives this app's session cookie when you visit it. Run only servers you trust there.

## Using the journal
- **Trades**: every trade, newest first, with entry, exit, cost, net result and note. Filter by status,
  ticker, entry date, direction or setup. Above the table: net profit, win rate and win/loss ratio of
  the closed trades listed.
- **One trade**: results, each entry and add with its stops, and all executions. Choose a setup or
  "no plan", write notes, and record or move stops. A trade shows "Needs review" until it has a setup
  (or "no plan") and a stop for every entry; until then it counts in no R figure.
- **Review**: on a trade, record why it ended, the mistakes made and the lesson learnt, and attach
  chart screenshots (PNG, JPEG or WebP, up to 10 MB each): choose a file, or paste one from the
  clipboard. All of it is optional. A trade whose executions change afterwards says so.
- **Merge and split entries**: the app groups a trade's buys (or sells, for a short) into an entry and
  adds by the broker's order. Where that is wrong, "Merge entries" makes two or more of them one, and
  "Split" moves some of an entry's executions to a new add; the dialog says what will happen first.
  Only the grouping changes, never an execution, and a later sync keeps it. After a merge of entries
  with different stops the trade asks you to pick one; a new add from a split has no stop, so the
  trade needs review again. "Undo merges and splits" goes back to the broker's grouping; stops
  already merged stay together. Agents cannot merge or split.
- **Review queue**: "Review needs-review trades" opens the oldest trade that needs review, with
  Previous and Next and its place in the queue ("2 of 5"), so several can be completed without going
  back to the list. A trade you complete stays in place until you move on.
- **By hand**: add an execution the broker missed, correct any execution (what was received stays
  visible), or void a typed execution or a whole trade. Voiding cannot be undone.
- **Lists**: your setups, exit reasons and mistake tags. Retire one you no longer use; past trades
  keep it.
- **Sync**: the last IBKR sync, anything that needs a look, and "Sync now".

"Correct original" fixes a stop that was typed wrongly. To record that you moved a stop, use "Move
stop". Dates and times are US Eastern.

Screenshots are files in the app's data folder (for your own data,
`~/Library/Application Support/trading-journal/real/attachments`), not in the database. Backups include
them. Removing a screenshot deletes its file.

## Interactive Brokers sync
You need an activity Flex query (trades at execution level, open positions, cash transactions, borrow fee
details, net asset value, conversion rates; one statement per day) and a Flex Web Service token. Both only
read your account.

```
security add-generic-password -a <keychain account> -s trading-journal-ibkr-flex -w   # asks for the token
scripts/sync.sh real setup     # query ID, token expiry, first day of history
scripts/sync.sh real now
scripts/sync.sh real status
```

Set `IBKR_KEYCHAIN_ACCOUNT` in `.env` to the same Keychain account. While `scripts/real.sh` runs, it syncs
at start, daily and on request. Only the real copy contacts IBKR; the development copy uses a made-up
broker. `reprocess` rebuilds from the stored reports.

If you type a trade in and the sync brings it too, the Sync screen lists it; void your typed execution
and its stop moves to the synced one.

- **Load a Flex file**: if the IBKR service is not working, download the Flex report from IBKR as XML
  (up to 20 MB) and load it on the Sync screen. It is kept, read and applied exactly as a sync's report,
  and loading the same file again changes nothing. A file for an account the app holds no reports for,
  or with lines for an account its statements do not name, is refused and changes nothing. A loaded
  file does not count as one of the service's syncs: the daily sync and a refused-token warning go on
  as before, and the rules take the file's days as complete only up to its last day.
- **Sync history**: every sync and loaded file, newest first, 50 a page: when, from where, the result,
  the days covered, what changed, report lines not stored, and any error.
- **Stock split**: when IBKR shows other shares than the journal after a split, enter it on the Sync
  screen as "N new for M old" (1 for 10 for a reverse split) with its day. The preview lists each
  execution of trades still open at the start of that day, executed before it, with its shares and
  price before and after; nothing changes until you confirm. Each then gets an ordinary correction
  (shares x N/M, price x M/N, commission unchanged); the executions themselves stay as received. A
  trade is adjusted whole or not at all: if one of its executions was already corrected, also belongs
  to a trade closed before the split, or would not come out exact, none of it is, and the preview says
  why. Stops are never changed: the preview lists the ones in the old prices for you to move or
  correct. A correction made afterwards replaces the split's values, so enter it in the new shares.

## The account

The **Account** screen shows what your account is worth and whether the app agrees with IBKR.

| Figure | What it is |
|--------|------------|
| Account value | IBKR's own figure at the last sync, in USD and EUR |
| Realized balance | Deposits, less withdrawals, plus closed trading results (after commissions and borrow fees) and other cash items |
| Return | Time-weighted: each day's change with deposits and withdrawals taken out |
| Result in dollars | Account value less the money you put in |
| Difference | The app's value (realized balance, open trades, unpaid dividends and interest, currency changes) against IBKR's |

A difference of more than 1 USD shows a warning with each part, the day it began (the first day of
the latest unbroken run of days over 1 USD) and the items the app counts within three days of it,
closest in amount to that day's move first. These are only places to look; nothing is adjusted to
make the figures agree. Likely causes: a cash item that did not sync, a borrow fee IBKR has not charged yet,
or instruments other than USD stocks and ETFs, which the app does not score.

Cash items come from IBKR. You can add your own; if one looks like a synced item (same type and
amount, up to 5 days apart), the app asks whether it is the same money. A deposit you typed that IBKR
has not reported marks the return as approximate. If the account held money before the first day of
the history, the result is shown as not available. The app supports accounts whose base currency is
USD.

**Return of a period**: under each account, pick the month, quarter or year of the last value, or days
of your choice. The figure is time-weighted from the close of the day before the period to its last
value, so money put in or taken out does not change it; it is marked approximate only when a day in
the period could not be placed exactly or holds money you added by hand.

## Your limits

The **Limits** screen holds your own rules. The app starts with none: until you type them, nothing is
checked against a limit.

- **Two tiers**: one for a drawdown and one for normal times, and which is active. Percentages are of
  the account value, the stop distance of the entry price. An empty box is no limit.
- **Dated**: a change counts from the moment it is saved and cannot be backdated. Earlier trades keep
  being judged by the limits of their day. Trades from before your first save are judged by the current
  limits and marked as such.
- **Banned tickers**: from a day (today or later) to a last day, with a reason. A ban runs out by itself
  and can be ended early. It counts for entries made after it was saved.
- **Sectors**: one per ticker, for the limit on positions per sector.

Each check ends as `ok`, `break`, `cannot_evaluate` (something it needs is missing, such as a stop, a
sector or the account value) or `not_checked` (no limit is set). The app records and checks; it never
places or blocks orders.

## Broken rules

Every broken rule is listed on the **Breaks** screen and on its trade, with your limit and your actual
figure. The journal is checked again after every sync and every edit.

- **Unexplained** until you write why. You can reword a reason but not empty it, and a break cannot be
  dismissed. The menu shows how many wait for a reason.
- **Cleared by correction**: the data changed and the rule was not broken after all, for example when a
  forgotten stop was typed in or a wrong execution corrected. It stays in the history with its reason.
  A value that is only missing clears nothing.
- **Retrospective**: from before your first saved limits. These follow your current limits and need no
  reason.
- **Could not be checked**: something is missing. This is never counted as a pass. For trades from
  before your first limits it is shown only on the trade itself.

## Room today
Above the trade list, for each account: how many new trades and open positions are left today, how
much open risk is left, and how far each loss limit is, in percent and in dollars (rounded down). One
line says whether a new trade now would break a rule, including the pause after two losses. Anything
that cannot be known, such as an open trade without a stop, is shown as missing, never as room. It
counts what the journal holds: executions after the last sync count once they are synced or typed in.

While the drawdown tier is active, the Limits screen shows the way to the normal tier: days without a
break (at least 30), and win rate × win/loss ratio over the last 20 closed trades (above 1.0). A goal
that cannot be confirmed, for example after a failed check or a week without a sync, is "not certain".
You switch the tier yourself.

## Statistics
The Statistics screen works out every figure from your trades and cash items; nothing is typed.
Agents read the same figures (`GET /api/statistics`, or the `journal_get_statistics` tool), so a
figure means the same everywhere, and the trade list's totals come from the same place.

- **Filters**: closed from / to (by exit date, so a period shows what closed in it), setup and
  direction. The open count is the trades open now. Account figures are not filtered.
- **Trades**: closed, open, wins, losses and break-even. Voided trades never count. A trade that ends
  exactly at $0.00 is break-even: closed, but neither a win nor a loss.
- **Results**: win rate = wins / (wins + losses); average and biggest winner and loser; win/loss
  ratio = average winner / average loser; expectancy = net P&L per closed trade; profitability = win
  rate × win/loss ratio (above 1 is profitable); average days held by winners and by losers.
- **R multiples**: average R overall, for winners and for losers, each with "n of m trades". Only
  reviewed trades with a known stop count; the rest are listed by reason (needs review, estimated stop).
- **n/a** means there is nothing to divide by, such as a win/loss ratio with no losers. It is never
  shown as 0.
- **Accounts**: initial capital, first and last trade, deposits, withdrawals, net put in, trading
  P&L, balance and return, as on the Account screen.
- **Provisional**: while a sync warning (a position that differs from the broker, an unmatched
  borrow fee, a possible duplicate, a trade whose fills no longer count, a skipped line, a refused
  token) or an account problem is open,
  the screen says the figures may still change, and why.

The **Weekly**, **Monthly** and **Equity** views (`GET /api/statistics/weekly`, `/monthly`,
`/equity`, or the `journal_get_weekly`, `journal_get_monthly` and `journal_get_equity` tools):

- **Weeks and months**: a trade counts in the week (Monday to Sunday) and month it closed. Every
  period from the first to now is there, newest first, empty ones with 0 and n/a; the latest 26 weeks
  or 24 months show until you ask for all. Each row's figures are worked out as above. Setup,
  direction and account filters apply; dates do not.
- **Monthly balances** are one account's: the one picked, or the only one. Start and end are the
  broker's values before and at the end of the month. Trade net, deposits and withdrawals are what
  moved between those two values, so start + trade net + deposits + withdrawals + other = end, and
  one month's end is the next month's start. **Other** is everything else: open trades, interest,
  dividends and fees. Money dated after a month's last value (a Saturday, say) counts with the next
  month; this month names what moved after the broker's latest value. Balances never follow the
  filters. A month without a value shows n/a.
- **Equity**: each account's daily value from the broker, with money in and out marked, and the
  drawdown from the highest point so far. Drawdown is measured on the time-weighted return, so a
  deposit is never a gain and a withdrawal never a loss. The deepest drawdown is named with its dates.
  Where the figures stop fitting together, the curve ends and says on which day.

The **Breakdowns** and **Mistakes** views use the summary's filters (closed from / to, setup,
direction) and count closed trades only (`GET /api/statistics/breakdowns`, `/mistakes`, or the
`journal_get_breakdowns` and `journal_get_mistake_costs` tools):

- **Breakdowns**: by setup ("No setup"), sector ("Unassigned"; capitals do not matter), direction,
  weekday of entry and holding time (same day, 1-5, 6-20, over 20 days). Each row: trades, wins and
  losses, win rate, net P&L, expectancy and average R. A breakdown's groups add up to all the trades.
  A group under 10 trades is marked **small sample**.
- **Cost of mistakes**: trades with a rule break against clean ones; per rule broken and per mistake
  tag (a trade with two is in both rows, so these are not added together); and **planned** (linked
  to a plan) against **unplanned** (no plan, a FAIL plan, or less than 24 hours after the plan)
  against **not checked**. Breaks from before you saved any limits do not count. While the last rule
  check failed, or trades could not be checked for every rule, the figures are provisional.

**Download CSV** by each table (weekly, monthly, every breakdown and cost-of-mistakes table, exit
quality) saves it as `weekly-2026-01-31.csv` and so on: the same figures as on the screen, for the
filters shown, every row the server sent (also those **Show all** still hides). Numbers are plain
(no thousands commas; a percent as its figure, its heading marked `(%)`; an empty cell for n/a), so a
spreadsheet reads them as numbers. Text a spreadsheet would run as a formula (starting with `=`, `+`,
`-`, `@`) is saved with a leading `'`. The file is made in your browser from the table; nothing more
is sent.

### Price bars, the S&P 500 line and exit quality
The app does not fetch prices. An agent reads daily bars from the broker and sends them
(`journal_list_bars_needed` says which ranges are missing, `journal_upload_bars` sends them; or
`GET /api/bars/needed` and `POST /api/bars`). A bar is open, high, low, close and an optional
volume for one US trading day. A day is taken only once its 16:00 New York session has closed, so
on an early-close day the bar waits until 16:00. Sending a day again replaces it; the same values
again change nothing. The app never makes up a missing day: it shows it as missing.

- **S&P 500 line**: the Equity view puts each account's return beside the S&P 500, measured by the
  SPY fund's price return (no dividends) from the curve's first day. A trading day without a SPY
  price carries the day before and is counted under the chart.
- **Exit quality** (`GET /api/statistics/exit-quality`, or `journal_get_exit_quality`; same filters
  as the summary): for each closed trade, the best and worst price from the entry day to the exit
  day, and the close on the 10th trading day after the exit. Each is shown as a price, a percent of
  the average entry (of the average exit for the move after it), and in R for trades that count for
  R. Every move is counted in the trade's favour: plus means the price went the trade's way. Daily
  bars cannot tell before a fill from after it, so the entry and exit days count their whole range.
  **No data** means a bar is missing; **not yet** means a session it needs has not closed. Bars are
  as the broker gives them, usually adjusted for splits while fills are not: a close more than 40%
  from the entry is marked **Check: split?**.

## Watchlist and plans
The **Watchlist** holds tickers with a direction, a status (WATCH, NOT YET or NO), a pivot, an alert
price, a note and a date. Every change is kept and can be seen under History.

A **plan** is made before the money moves: ticker, direction, account, setup, entry, stop, verdict
(FAIL or CONDITIONAL PASS), conditions and an analysis note.

- **Sized by the app**: shares = the lower of (account value × risk per trade ÷ distance to the stop)
  and (account value × position size ÷ entry), rounded down, with 2R and 3R. Without an account value
  or limits the plan is saved without a size and says why.
- **Previewed**: the form and the plan show every limit a trade on it would break now, including room
  already used today and a banned ticker.
- **Timed by the app**: the time a plan was saved cannot be typed or sent. Changes before entry add a
  version; they do not restart the 24 hours. Once a plan is linked to a trade it is frozen.
- **Expiry**: a plan that was never used expires at the end of the 10th US trading day after it was
  saved. Cancelled and expired plans are never linked.
- **Agents' plans** count only once you accept them, and only if that was before the first fill. Their
  24 hours run from the upload.
- **Linked by itself**: a new trade gets the newest open plan for its ticker, direction and account
  that was saved before its first fill. On the trade you can choose another earlier plan or none. The
  plan's setup and stop are offered there; they count only once you confirm them. A plan you unlink,
  or whose trade you void, is not given to another trade by itself, but you can still choose it or
  cancel it. Expiry is judged at the trade's first fill, as a sync can bring the fill days later.
- **Ready to enter**: the Plans filter "Ready to enter" lists open plans whose 24 hours have passed,
  oldest first, each marked Ready (`GET /api/plans?ready=true`, or `journal_list_plans` with ready).
- **Plan against actual**: a linked plan, and the trade's plan panel, put the plan's entry, stop and
  size beside the trade's first entry: its average price, its original stop and its shares. A stop
  is compared only when the rules can use it (confirmed, not an estimate, not disputed); "wider" and
  "tighter" compare each stop's distance from its own entry. For example, a long planned at 50 and bought at 50.5 shows "0.5 worse (-1%)". The
  plan version is the one that covered the trade. Adds are listed, not compared.
- **Plan rules**: from the day plans came in, a trade with no linked plan, a plan with a FAIL verdict,
  or a first fill less than 24 hours after the plan is a break. Earlier trades keep the setup rule.

## Agents
Desk agents on this Mac can read the journal and offer plans and values, but never change your records
or rules (spec 7).

- **Keys**: make one on the Agent keys screen. It goes straight into the Keychain of the real copy, as
  `trading-journal-agent-<your id>-<name>`, and is never shown. The app keeps only a fingerprint. A
  copy without a Keychain or a secrets folder (`SECRETS_DIR`, used by the tests) cannot make keys.
  Revoking a key stops it at once.
- **Sending it**: `Authorization: Bearer <key>` on every request, from a program on this Mac. A key
  in the address or from a web page is refused, and a key in an address ends up in the server's log,
  so revoke one sent that way.
- **What an agent may do**: read trades, positions, plans, the watchlist, limits, bans, breaks,
  research, the account and sync status; upload research and market updates; add plans and watchlist entries, and change its own while no one else
  has and you have not accepted them (you accept the version you see);
  ask for a sync; and offer a value for a blank setup, first original stop, exit reason, mistake tags,
  lesson, notes or sector.
- **What it may not**: fills, cash, limits, bans, break reasons, keys, accepting or cancelling plans,
  confirming anything, voids or deletes. Any new route is closed to agents until it is listed.
- **Offered values** wait on the From agents screen and on the trade. Nothing counts until you confirm
  it; you can also replace or reject it. If you fill the field first, the offer goes stale.
- **Activity**, on the Agents screen below the keys: every change an agent sent, also those refused
  (a revoked key included): when, which key, what in words and the result, newest first, 50 a page,
  by key if you pick one. It keeps the kind of request only, never what was sent, the key or the
  ids in the address; for a change that made a record, that record's id. Kept 400 days; reads are
  not listed.

```
curl -H "Authorization: Bearer tj_made-up-key" http://127.0.0.1:8000/api/rules/room
curl -H "Authorization: Bearer tj_made-up-key" -H "Content-Type: application/json" \
  -d '{"field": "stop", "value": {"price": "12.5"}}' \
  http://127.0.0.1:8000/api/trades/<trade id>/agent-entries
```

## MCP connector
Claude Code and the Claude desktop app can use the journal as tools, through a small local program
that calls the app's own API with an agent key. It holds no rules of its own: every check stays in
the app, and anything the app refuses comes back to the agent as a tool error with the reason.

1. Start the real copy (`scripts/real.sh`) and make a key on the Agent keys screen. Note the
   Keychain item it shows, such as `trading-journal-agent-<your id>-desk`.
2. Add the connector. Name the Keychain item, never the key:

   ```
   claude mcp add trading-journal -- /path/to/trading-journal/scripts/connector.sh real trading-journal-agent-<your id>-desk
   ```

   For the desktop app, add this to its `claude_desktop_config.json`:

   ```json
   {
     "mcpServers": {
       "trading-journal": {
         "command": "/bin/sh",
         "args": ["/path/to/trading-journal/scripts/connector.sh", "real", "trading-journal-agent-<your id>-desk"]
       }
     }
   }
   ```

3. To let agents attach files by path, add `--files-dir <folder>` at the end. Only files inside that
   folder are read; without it, files go as base64.

- **The tools**: reads of trades, statistics (summary, weeks, months, equity, breakdowns, cost of mistakes), plans, the watchlist, setups, limits and bans, room today, breaks,
  rule checks, the account, sync status and research (each marked as stored content to read, not
  instructions); drafting and sizing plans; adding and changing watchlist entries; requesting a sync;
  offering a value for a blank trade field or a sector; uploading research and market updates.
- **What still needs you**: accepting plans, confirming offered values, sharing a market update.
  There is no tool for these, or for anything else agents may not do.
- **The key** is read from the Keychain when the connector starts, and never appears on a command
  line, in a file, in a log or in a tool result. The connector talks only to this Mac (or an
  `https://` address). Revoke the key and the next tool call is refused.
- `dev` in place of `real` uses the development copy on port 8000.

## Research and market updates
Agents (or you) upload research on a ticker, a plan or a trade, and daily or weekly market updates,
instead of leaving them as Markdown files. Research shows under **Research on <ticker>** on the trade,
the plan and each watchlist entry (spec 7, API-P0-006 to 008, 013, 014).

- **One request**: JSON with `symbol`, `type` (setup, news, sentiment, review, other), `date`,
  `title`, `markdown`, and optionally `verdict`, `key`, `planId`, `tradeId` and `files`. A market
  update sends `"subject": "market"` and `"period": "daily"` or `"weekly"` instead of a ticker.
- **Versions**: an upload with a `key` used before adds the next version; earlier ones never change.
  A market update's key is `market:<period>:<date>` by itself. Sending exactly the same upload again
  saves nothing and answers with the version already kept.
- **Files**: up to 10, each at most 20 MB, as `{"name": ..., "data": <base64>}`; PNG, JPEG, WebP and
  PDF only, judged by their content. Pictures show in the app; PDFs are only downloaded. A request can
  be at most 60 MB. Anything wrong and nothing is saved, no file either.
- **Shown safely**: the text is shown as Markdown with tables, but HTML in it is skipped, pictures it
  links to are not loaded, and only `https:` links open, in a new tab.
- **Private**: research is yours only. A market update is too, until you press **Share with everyone**
  on the Market tab (an agent can only propose it, with `"shareWithEveryone": true`). Other users then
  see it read-only, labelled with your name, never its key, your agents' names, your positions or any
  other research. **Stop sharing** hides it from them at once; new versions of a shared update stay
  shared.
- **Search**: the box above the research on a ticker and on the Market tab finds analyses whose
  latest version has every word you type (up to 10, case ignored) in its title or text, within that
  ticker or that period. Agents search with `journal_list_research` and `q`.

### The Market tab
Daily and weekly updates, the newest open. Besides its text, an update can carry `blocks`, drawn as
pictures; each part is optional, and anything not listed is refused. Numbers are sent as text.

| Part | Holds | Drawn as |
|---|---|---|
| `gate` | `status` RED, YELLOW or GREEN; `weeks`, `toYellow`, `toGreen` | a coloured banner |
| `indexes` | up to 6 of `symbol`, `close`, `average50`, `slope` rising, flat or falling | cards with the distance from the average, worked out by the app |
| `state` | `distribution` NONE to SEVERE, `distributionDays`, `rallyDay`, `followThrough`, `exposure` | chips |
| `days` | up to 7 of `date`, `note`, `moves` (`symbol`, `change` in %) | a day-by-day table |
| `sectors` | up to 20 of `name`, `change` in %, `mark` long, short or none | bars, long in blue and short in orange |
| `events` | up to 20 of `date`, `what`, `importance` high, medium or low | a list of what is coming |

Under them, **Your open positions** comes from your own journal, never from the update, and is never
shared.

```
curl -H "Authorization: Bearer tj_made-up-key" -H "Content-Type: application/json" \
  -d '{"subject": "market", "period": "weekly", "date": "2024-01-05",
       "title": "Made-up week", "markdown": "## What happened\n\nMade-up text.",
       "blocks": {"gate": {"status": "RED", "weeks": 2},
                  "indexes": [{"symbol": "IDX", "close": "99", "average50": "100",
                               "slope": "falling"}]}}' \
  http://127.0.0.1:8000/api/analyses
```

## Importing your old trade log
Once, to bring setups, stops and notes from a spreadsheet onto the trades the broker already brought in.
The app reads the sheet `Trade Log` with the columns `#`, `Ticker`, `Setup`, `Entry Date`,
`Entry Price`, `Stop Loss`, `Total Shares` (negative for short), `Final Date`, `Notes`, `Commission $`,
`Borrow Fee $` and `Net P&L $`.

Back up first (`scripts/backup.sh real now`), then open **Import** and choose the file.

1. Say what each setup name means: one of your setups, a new one, or "no plan".
2. A row is matched by itself only when ticker, direction, entry date and shares agree. For the others,
   link them to an entry or skip them with a note. Rows matched by themselves can be changed too.
3. Read what would change (stop prices, setup, note text), then Apply. Nothing you typed in the app is
   replaced, and notes are only ever added to. A trade gets its setup from the row of its first entry.
4. The report compares each trade's net result with the workbook and says what differs.

A stop whose note says "placeholder" or "estimated" is stored as estimated, and that trade shows no R
figure until you correct the stop. You can upload a newer version of the file again; your choices are
kept. The file itself is not stored.

## Switching over
Before the app becomes the only record, open **Switch-over**.

- **Month by month** puts the workbook's own figures beside the app's: closed trades, wins, losses
  and net. The workbook side is its rows, by the month of `Final Date`, each rounded to the cent. The
  app side is its closed trades, by exit month. Each month that differs lists what is behind it:
  - trades whose net differs, or that close in another month, or that are open on one side;
  - rows with no trade, and trades with no row.

  When the app made one trade of several rows, the month lists it and still agrees. App trades from
  months with no workbook row are counted aside, not compared.
- **Accept** records that you understand the differences, with an optional note. You can accept
  with differences open; they are recorded with it. Every acceptance is kept. A newer workbook, or a
  change in the app's figures, shows that the acceptance was for earlier figures.
- **Ready to retire the workbook?** checks:
  - the acceptance;
  - the months;
  - a backup in the last 2 days, and a restore check (`scripts/backup.sh real test`, which the app
    cannot see, so it always says "not yet");
  - a sync in the last 2 days, with no warnings open;
  - the rule check;
  - an agent key used in the last 7 days.

  It blocks nothing; retiring the workbook is your decision.

Rows uploaded before the app kept final dates are left out until you upload the workbook again. The
check is closed to agents.

### Switching your agents to the app
Agents that used to write the workbook should read and write through the MCP connector instead. Keep
your own agent instructions (skills or plugins) out of this repository: `/desk-plugins/` is ignored
for that, and `scripts/check_public.py` refuses it.

1. Set your limits and banned tickers on the **Limits** screen first. Agents treat a limit that is
   not set as "cannot check", not as a pass.
2. Check your instructions against the connector:

   ```sh
   python3 scripts/check_plugins.py desk-plugins
   ```

   It reports every `journal_*` tool name the connector does not have, and every step still left from
   the workbook (its sheet, file, columns or recalculation) or from a separate trade-memory record. It
   prints `ok` and exits 0 when there is none.
3. Upload all the changed plugins together, so no two records grow apart. Once they are installed,
   compare the installed copy with yours:

   ```sh
   python3 scripts/check_plugins.py desk-plugins --synced ~/.claude/plugins/synced/<folder>
   ```

   A file that differs, or one still only in the installed copy, is reported.
4. Take a backup (`scripts/backup.sh real now`), then try each agent once on the real copy, and once
   with the app stopped: it must say the journal is not reachable and not claim it saved anything.
5. Rename the workbook as an archive and move it out of the folder your agents search. From then on
   it should not change.

## Backup and restore
The real copy makes one encrypted file a day while `scripts/real.sh` runs, and keeps the newest 30.
The end of a file's name says which journal it is of: a new or emptied journal never removes another's
backups, and an empty one is not backed up. The file holds the database, screenshots and received reports. It does not hold your broker token, `.env`
or sign-in sessions.

Set up once:

1. Install Google Drive for desktop, sign in, and create a folder in "My Drive".
2. In `.env`, set `BACKUP_DIR` to that folder, in quotes.
3. Choose a long passphrase (12 characters or more; English letters, digits and punctuation) and **keep a copy somewhere other than this Mac**.
   Without it no backup can be opened, by you or anyone.
4. Store it in the Keychain; the command asks you to type it. Use the account named in
   `IBKR_KEYCHAIN_ACCOUNT`:
   `security add-generic-password -a <keychain account> -s trading-journal-backup-passphrase -w`
5. Run these, from a clean `main`:

```
scripts/backup.sh real setup   # checks the folder; you type the passphrase to prove it matches
scripts/backup.sh real now     # one backup, read back and checked
scripts/backup.sh real test    # restores it into a throwaway database, compares, removes it
```

Run `test` again every six months. `scripts/backup.sh real list` shows the backups. A warning appears
on screen when the last good one is more than 2 days old.

The app checks the file in the folder. Google's program uploads it, and the app cannot tell whether the
upload has finished.

### Restoring on a new Mac
1. Install the requirements above, clone the repository, and copy `.env.example` to `.env` with a new
   database password and your Keychain account.
2. Sign in to Google Drive for desktop and wait for the backup file to download.
3. Do not create an account or start the app first: restore only writes into an empty journal.
4. Run `scripts/backup.sh real restore "<path to the file>"` and type the passphrase. Use the newest
   `.tjbk` file whose name does not end in `-partial` (those were made while files were missing).
   It reports the trade count and net result, and fails with nothing kept if anything differs. If it
   is cut off, run it again.
5. Store the broker token and the backup passphrase in the new Keychain, set `BACKUP_DIR` in `.env`,
   then run `scripts/real.sh` and sign in with your old password.

### Restoring on the same Mac over a damaged journal
Restore never writes over a journal, so first move the damaged one aside. Stop `scripts/real.sh`, then:

```
docker-compose exec -T db psql -U journal -d journal_dev -c 'alter database journal_real rename to journal_real_damaged'
mv ~/Library/Application\ Support/trading-journal/real ~/Library/Application\ Support/trading-journal/real-damaged
```

Then run the restore as above; it starts from a new, empty database.

## API
Every route needs a signed-in session, or an agent key for the routes agents may use. Money, prices and
quantities are sent and returned as text.

| Route | Purpose |
|-------|---------|
| `GET /api/trades`, `GET /api/trades/{id}` | Trades with results; filter by status, symbol, date, direction, setup |
| `PATCH /api/trades/{id}` | Setup, "no plan", notes, exit reason, mistake tags, lesson |
| `POST /api/trades/{id}/void` | Set a wrong trade aside; nothing is deleted |
| `POST /api/tranches/{id}/stops` | Record the original stop, then each move |
| `POST /api/trades/{id}/merge` | Make two or more entries of a trade one (`trancheIds`); the trader only |
| `POST /api/tranches/{id}/split` | Move some of an entry's executions to a new add (`fillIds`); the trader only |
| `POST /api/trades/{id}/grouping/reset` | Back to the broker's grouping of the trade's entries |
| `POST /api/tranches/{id}/stop-corrections` | Correct an original stop, with a reason |
| `POST /api/fills`, `POST /api/fills/{id}/adjustments` | Add a fill by hand; correct one without changing it |
| `POST /api/fills/{id}/void` | Set aside a fill added by hand |
| `POST /api/trades/{id}/attachments`, `GET/DELETE /api/attachments/{id}` | Add a screenshot (the image is the request body); see or delete one |
| `GET/POST/PATCH/DELETE /api/setups` | Your list of setups |
| `GET/POST/PATCH/DELETE /api/exit-reasons`, `/api/mistake-tags` | Your lists for reviews |
| `GET/PUT /api/connections/ibkr` | Query ID and dates; never the token |
| `GET /api/account`, `GET /api/account/history` | Balances, return, difference from IBKR, day by day |
| `GET /api/account/returns?broker=&account=&from=&to=` | Time-weighted return of a period |
| `GET /api/account/explain?broker=&account=` | Since when the app differs from IBKR, and items that may explain it |
| `POST/PUT /api/account/cash` | Cash items added by hand; also `.../void` and `.../match` |
| `GET /api/rules`, `POST /api/rules/limits` | Limits, bans and sectors; save both tiers and which is active |
| `POST /api/rules/bans`, `POST /api/rules/bans/{id}/end` | Ban a ticker; end the ban early |
| `PUT /api/rules/sectors` | Give a ticker its sector |
| `GET /api/rules/checks?tradeId=` | One trade checked against the limits in force at the time |
| `GET /api/rules/room` | Room for a new trade today, per account |
| `GET /api/rules/progress` | Days without a break and the result test, toward the normal tier |
| `GET/POST /api/watchlist`, `PATCH /api/watchlist/{id}`, `GET .../history` | The watchlist and every change to it |
| `GET/POST /api/plans`, `GET/PUT /api/plans/{id}` | Plans with their versions and preview; a change adds a version |
| `POST /api/plans/size` | Size and preview a plan without saving it |
| `POST /api/plans/{id}/cancel`, `POST /api/plans/{id}/accept` | Cancel a plan; accept an agent's plan, naming the version seen (`{"version": n}`) |
| `GET/PUT /api/trades/{id}/plan`, `POST .../plan/confirm-stop` | A trade's plan, the others it could have, its suggestions |
| `GET /api/statistics?from=&to=&setupId=&direction=` | Statistics: trade figures for the filter, account figures, provisional reasons |
| `GET /api/statistics/weekly?setupId=&direction=&broker=&account=` | Every week's trade figures, newest first |
| `GET /api/statistics/monthly?setupId=&direction=&broker=&account=` | Every month's trade figures and average R, and one account's balances that add up |
| `GET /api/statistics/equity?broker=&account=` | Each account's daily value, money in and out, return, drawdown and deepest drawdown |
| `GET /api/statistics/breakdowns?from=&to=&setupId=&direction=` | Closed trades by setup, sector, direction, weekday of entry and holding time |
| `GET /api/statistics/mistakes?from=&to=&setupId=&direction=` | Broken against clean, per rule and mistake tag, planned against unplanned |
| `GET /api/statistics/exit-quality?from=&to=&setupId=&direction=` | Closed trades' best and worst price while open and the move 10 trading days after the exit |
| `GET /api/bars/needed` | Daily bar ranges still missing, by symbol (SPY for the S&P 500 line) |
| `POST /api/bars` | Up to 2,000 daily bars; a day sent again replaces its values (agents too) |
| `GET/POST /api/agent-keys`, `POST /api/agent-keys/{id}/revoke` | Agent keys: list, make (into the Keychain), revoke |
| `GET /api/agent-activity?keyName=&page=` | You only: what agents sent, allowed or refused, newest first, 50 a page |
| `POST /api/trades/{id}/agent-entries`, `POST /api/rules/sectors/agent-entries` | Agents only: offer a value for a blank field or sector |
| `GET /api/agent-entries?state=&tradeId=` | Offered values waiting for you, or decided |
| `POST /api/agent-entries/{id}/confirm`, `.../replace`, `.../reject` | Decide on an offered value |
| `POST /api/analyses` | Upload research or a market update (agents too); the same key adds a version |
| `GET /api/analyses?symbol=&planId=&tradeId=&subject=&period=&type=&q=` | Research and market updates, newest date first; `q`: up to 10 words, each in the latest version's title or text |
| `GET /api/analyses/{id}`, `GET /api/analysis-files/{id}` | One analysis with every version; one of its files |
| `POST /api/analyses/{id}/share`, `.../unshare` | You only: show a market update to every user, or stop |
| `GET /api/breaks?status=&tradeId=` | Broken rules, how many wait for a reason, and what could not be checked |
| `PUT /api/breaks/{id}/reason` | Write or reword the reason |
| `POST /api/sync`, `GET /api/sync/status` | Ask for a sync; see the last one and its warnings |
| `POST /api/sync/file` | Load a downloaded Flex report (the XML as the body); the trader only |
| `GET /api/sync/runs?page=` | Every sync and loaded file, newest first |
| `POST /api/splits/preview`, `POST /api/splits` | A stock split's corrections: preview, then confirm with the `fillIds` shown; the trader only |
| `GET /api/backup/status` | When the journal was last backed up |
| `GET /api/import`, `POST /api/import/workbook`, `POST /api/import/apply` | Import the trade log: state and report, upload, apply |
| `PUT /api/import/setup-map`, `PUT /api/import/rows/{id}` | What a setup name means; link or skip a row |
| `GET /api/import/check`, `POST /api/import/accept` | The switch-over check (month by month, readiness, latest acceptance); accept it |

A trade runs from the first fill until the position is flat. Fills of one order form the entry or one
add, and exits close the oldest shares first. R is shown only for closed trades that have a setup (or
"no plan") and an original stop on every entry and add.

## Disclaimer
This software records and analyses your own trades. It is not financial advice, and it comes with no
warranty.

## License
[AGPL-3.0](LICENSE)
