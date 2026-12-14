"""Made-up IBKR reports. No value here comes from a real account."""

ACCOUNT = "U0000001"


def _element(tag, **attributes):
    body = " ".join(f'{name}="{value}"' for name, value in attributes.items())
    return f"<{tag} {body} />"


def trade(
    ref,
    side,
    quantity,
    price,
    day="20240304",
    time="100000",
    symbol="AAA",
    order="1",
    commission="-1",
    category="STK",
    sub="COMMON",
    currency="USD",
    level="EXECUTION",
    kind="ExchTrade",
    commission_currency=None,
    account=ACCOUNT,
):
    signed = f"-{quantity}" if side.startswith("SELL") else str(quantity)
    return _element(
        "Trade",
        accountId=account,
        symbol=symbol,
        assetCategory=category,
        subCategory=sub,
        currency=currency,
        dateTime=f"{day};{time}",
        reportDate=day,
        buySell=side,
        quantity=signed,
        tradePrice=price,
        ibCommission=commission,
        ibCommissionCurrency=commission_currency or currency,
        ibExecID=ref,
        ibOrderID=order,
        multiplier="1",
        levelOfDetail=level,
        transactionType=kind,
    )


def cash(
    ref,
    kind,
    amount,
    day="20240304",
    currency="USD",
    symbol="",
    rate="1",
    reported=None,
    description="made up",
):
    return _element(
        "CashTransaction",
        accountId=ACCOUNT,
        transactionID=ref,
        type=kind,
        amount=amount,
        currency=currency,
        fxRateToBase=rate,
        dateTime=day,
        reportDate=reported or day.split(";")[0],
        symbol=symbol,
        description=description,
        levelOfDetail="DETAIL",
    )


def borrow(symbol, amount, day="20240304"):
    return _element(
        "HardToBorrowDetail",
        accountId=ACCOUNT,
        symbol=symbol,
        valueDate=day,
        borrowFee=amount,
        currency="USD",
    )


def position(symbol, quantity, day="20240304", mark="10"):
    return _element(
        "OpenPosition",
        accountId=ACCOUNT,
        symbol=symbol,
        assetCategory="STK",
        position=quantity,
        markPrice=mark,
        reportDate=day,
        side="Short" if str(quantity).startswith("-") else "Long",
        levelOfDetail="SUMMARY",
    )


def value(total, day="20240304", currency="USD", **accruals):
    """`accruals` are dividendAccruals and interestAccruals, when the report has them."""
    return _element(
        "EquitySummaryByReportDateInBase",
        accountId=ACCOUNT,
        currency=currency,
        reportDate=day,
        cash="100",
        stock="0",
        total=total,
        **accruals,
    )


def rate(source="EUR", to_usd="1.1", day="20240304"):
    return _element(
        "ConversionRate", fromCurrency=source, toCurrency="USD", rate=to_usd, reportDate=day
    )


SECTIONS = {
    "trades": "Trades",
    "positions": "OpenPositions",
    "cash": "CashTransactions",
    "borrow": "HardToBorrowDetails",
    "values": "EquitySummaryInBase",
    "rates": "ConversionRates",
}


def statement(day="20240304", without=(), **content):
    sections = "".join(
        f"<{tag}>{''.join(content.get(name, []))}</{tag}>"
        for name, tag in SECTIONS.items()
        if name not in without
    )
    return (
        f'<FlexStatement accountId="{ACCOUNT}" fromDate="{day}" toDate="{day}" '
        f'whenGenerated="{day};235959">{sections}</FlexStatement>'
    )


def report(*statements, generated=None):
    text = "".join(statements)
    if generated:
        start = text.find('whenGenerated="')
        while start != -1:
            begin = start + len('whenGenerated="')
            text = text[:begin] + generated + text[text.index('"', begin) :]
            start = text.find('whenGenerated="', begin + len(generated))
    return (
        '<FlexQueryResponse queryName="made-up" type="AF">'
        f'<FlexStatements count="{len(statements)}">{text}</FlexStatements></FlexQueryResponse>'
    ).encode()
