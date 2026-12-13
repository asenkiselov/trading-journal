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

## Disclaimer
This software records and analyses your own trades. It is not financial advice, and it comes with no
warranty.

## License
[AGPL-3.0](LICENSE)
