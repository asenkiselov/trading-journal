# Trading Journal

A self-hosted trading journal for stocks and ETFs: trades built from broker fills, stops and R-multiples,
your own risk rules, and research uploaded by AI agents. Interactive Brokers is the first broker.

**Status: early work.** Trades and results can be worked out through the API; there are no trade
screens yet.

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
| `GET/POST/PATCH/DELETE /api/setups` | Your list of setups |

A trade runs from the first fill until the position is flat. Fills of one order form the entry or one
add, and exits close the oldest shares first. R is shown only for closed trades that have a setup (or
"no plan") and an original stop on every entry and add.

## Disclaimer
This software records and analyses your own trades. It is not financial advice, and it comes with no
warranty.

## License
[AGPL-3.0](LICENSE)
