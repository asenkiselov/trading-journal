# Trading Journal

A self-hosted trading journal for stocks and ETFs: trades built from broker fills, stops and R-multiples,
your own risk rules, and research uploaded by AI agents. Interactive Brokers is the first broker.

**Status: early work.** Trades and results can be worked out through the API; there are no trade
screens yet. Fills can come from Interactive Brokers or be added by hand.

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
- **By hand**: add an execution the broker missed, correct any execution (what was received stays
  visible), or void a typed execution or a whole trade. Voiding cannot be undone.
- **Setups**: your own list. Retire a setup you no longer trade; past trades keep it.
- **Sync**: the last IBKR sync, anything that needs a look, and "Sync now".

"Correct original" fixes a stop that was typed wrongly. To record that you moved a stop, use "Move
stop". Dates and times are US Eastern.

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

## API
Every route needs a signed-in session. Money, prices and quantities are sent and returned as text.

| Route | Purpose |
|-------|---------|
| `GET /api/trades`, `GET /api/trades/{id}` | Trades with results; filter by status, symbol, date, direction, setup |
| `PATCH /api/trades/{id}` | Setup, "no plan", notes |
| `POST /api/trades/{id}/void` | Set a wrong trade aside; nothing is deleted |
| `POST /api/tranches/{id}/stops` | Record the original stop, then each move |
| `POST /api/tranches/{id}/stop-corrections` | Correct an original stop, with a reason |
| `POST /api/fills`, `POST /api/fills/{id}/adjustments` | Add a fill by hand; correct one without changing it |
| `POST /api/fills/{id}/void` | Set aside a fill added by hand |
| `GET/POST/PATCH/DELETE /api/setups` | Your list of setups |
| `GET/PUT /api/connections/ibkr` | Query ID and dates; never the token |
| `POST /api/sync`, `GET /api/sync/status` | Ask for a sync; see the last one and its warnings |

A trade runs from the first fill until the position is flat. Fills of one order form the entry or one
add, and exits close the oldest shares first. R is shown only for closed trades that have a setup (or
"no plan") and an original stop on every entry and add.

## Disclaimer
This software records and analyses your own trades. It is not financial advice, and it comes with no
warranty.

## License
[AGPL-3.0](LICENSE)
