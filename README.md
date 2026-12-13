# Trading Journal

A self-hosted trading journal for stocks and ETFs: trades built from broker fills, stops and R-multiples,
your own risk rules, and research uploaded by AI agents. Interactive Brokers is the first broker.

**Status: early work.** The app is being built and is not usable yet.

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

## Disclaimer
This software records and analyses your own trades. It is not financial advice, and it comes with no
warranty.

## License
[AGPL-3.0](LICENSE)
