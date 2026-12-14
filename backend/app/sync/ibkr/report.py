"""Reads an IBKR Flex activity report (one statement per day)."""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.sync import connector as c

EASTERN = ZoneInfo("America/New_York")
SECTIONS = {
    "Trades": "Trades",
    "OpenPositions": "Open Positions",
    "CashTransactions": "Cash Transactions",
    "HardToBorrowDetails": "Borrow Fee Details",
    "EquitySummaryInBase": "Net Asset Value",
    "ConversionRates": "Conversion Rates",
}
CASH_KINDS = {
    "Dividends": "dividend",
    "Payment In Lieu Of Dividends": "dividend",
    "Withholding Tax": "tax",
    "Broker Interest Paid": "interest",
    "Broker Interest Received": "interest",
    "Bond Interest Paid": "interest",
    "Bond Interest Received": "interest",
    "Other Fees": "fee",
    "Commission Adjustments": "fee",
}
# IBKR names no type for it, so the charge is told by its description
BORROWING = re.compile(r"\b(hard to borrow|borrow fees?|stock borrow)\b", re.IGNORECASE)


def _number(element, name):
    try:
        value = Decimal(element.get(name, ""))
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite() or abs(value) >= Decimal("1e11"):
        raise c.ReportError(f"The report has an unusable {name} in {element.tag}.")
    return value


def _optional(element, name):
    return _number(element, name) if element.get(name) else None


def _required(element, name):
    value = element.get(name)
    if not value:
        raise c.ReportError(f"The report has no {name} in {element.tag}; add the field.")
    return value


def _moment(text):
    """'20240304' or '20240304;093000', in US Eastern as IBKR writes it."""
    shape = "%Y%m%d;%H%M%S" if ";" in text else "%Y%m%d"
    try:
        return datetime.strptime(text, shape).replace(tzinfo=EASTERN)
    except ValueError:
        raise c.ReportError("The report has a date in an unknown format.") from None


def _day(element, name):
    return _moment(_required(element, name)).date()


def parse(raw):
    try:
        root = ElementTree.fromstring(raw, forbid_dtd=True)
    except (ElementTree.ParseError, DefusedXmlException):
        raise c.ReportError("The report is not readable XML.") from None
    statements = root.findall("./FlexStatements/FlexStatement")
    if root.tag != "FlexQueryResponse" or not statements:
        raise c.ReportError("The report holds no statements.")
    for tag, label in SECTIONS.items():
        if all(s.find(tag) is None for s in statements):
            raise c.ReportError(f"The report has no {label} section; add it to the Flex query.")

    report = c.Report(
        accounts=sorted({_required(s, "accountId") for s in statements}),
        period_from=min(_day(s, "fromDate") for s in statements),
        period_to=max(_day(s, "toDate") for s in statements),
        generated_at=max(_moment(_required(s, "whenGenerated")) for s in statements),
    )
    for element in root.iter("Trade"):
        if element.get("levelOfDetail") == "EXECUTION":
            _trade(report, element)
    for element in root.iter("CashTransaction"):
        if element.get("levelOfDetail", "DETAIL") == "DETAIL":
            report.cash.append(_cash(element))
    for element in root.iter("HardToBorrowDetail"):
        amount = -_number(element, "borrowFee")
        if amount:
            report.borrow.append(
                c.BorrowFee(
                    element.get("accountId"),
                    _required(element, "symbol"),
                    _day(element, "valueDate"),
                    amount,
                )
            )
    for element in root.iter("OpenPosition"):
        if element.get("levelOfDetail", "SUMMARY") == "SUMMARY":
            report.positions.append(
                c.Position(
                    element.get("accountId"),
                    _day(element, "reportDate"),
                    _required(element, "symbol"),
                    _number(element, "position"),
                    _number(element, "markPrice"),
                )
            )
    for element in root.iter("EquitySummaryByReportDateInBase"):
        report.values.append(
            c.AccountValue(
                element.get("accountId"),
                _day(element, "reportDate"),
                _number(element, "total"),
                _number(element, "cash"),
                _number(element, "stock"),
                element.get("currency", "USD"),
                _optional(element, "dividendAccruals"),
                _optional(element, "interestAccruals"),
            )
        )
    _rates(report, root)
    return report


def _rates(report, root):
    # the report lists every currency; keep those an item could be in and those used
    used = set(c.CURRENCIES) | {f.currency for f in report.fills}
    for item in report.cash:
        used |= {item.currency, item.other_currency, item.fee_currency}
    for element in root.iter("ConversionRate"):
        source = element.get("fromCurrency")
        if element.get("toCurrency") == "USD" and source in used - {"USD"}:
            report.rates.append(
                c.Rate(source, _day(element, "reportDate"), _number(element, "rate"))
            )


def _trade(report, element):
    account, ref = _required(element, "accountId"), _required(element, "ibExecID")
    side = _required(element, "buySell")
    if "(Ca.)" in side or element.get("transactionType") == "TradeCancel":
        if element.get("assetCategory") == "CASH":
            report.cancelled_cash.append((account, f"fx:{ref}"))
        else:
            report.cancelled.append((account, ref))
        return
    side = side.lower()
    if side not in ("buy", "sell"):
        raise c.ReportError("The report has a trade that is neither a buy nor a sale.")
    category, symbol = _required(element, "assetCategory"), _required(element, "symbol")
    signed, price = _number(element, "quantity"), _number(element, "tradePrice")
    commission = -_number(element, "ibCommission")
    moment = _moment(_required(element, "dateTime"))
    currency = _required(element, "currency")
    if category == "CASH":
        base, quote = symbol.split(".") if "." in symbol else (symbol, currency)
        report.cash.append(
            c.CashItem(
                account=account,
                reference=f"fx:{ref}",
                kind="fx",
                day=moment.date(),
                amount=signed,
                currency=base,
                symbol=symbol,
                other_amount=-signed * price,
                other_currency=quote,
                fee=commission,
                fee_currency=element.get("ibCommissionCurrency") or None,
                report_day=_day(element, "reportDate"),
            )
        )
        return
    if not signed or price <= 0:
        report.skipped.append(
            f"{symbol} {moment:%Y-%m-%d}: an execution with no price was not stored"
        )
        return
    if category == "STK":
        kind = "ETF" if element.get("subCategory") == "ETF" else "STK"
        if currency != "USD":
            kind = "FOREIGN"  # results are in USD, so these are kept but not scored
    else:
        kind = category[:10]
    if element.get("ibCommissionCurrency") not in (None, "", currency):
        report.skipped.append(f"{symbol} {moment:%Y-%m-%d}: the commission is in another currency")
    report.fills.append(
        c.ReportFill(
            account=account,
            execution_ref=ref,
            order_ref=element.get("ibOrderID") or None,
            symbol=symbol,
            instrument_type=kind,
            side=side,
            quantity=abs(signed),
            price=price,
            commission=commission,
            currency=currency,
            executed_at=moment,
            report_day=_day(element, "reportDate"),
            # IBKR corrects an execution by raising the last part of its ID
            series=ref.rsplit(".", 1)[0] if "." in ref else None,
        )
    )


def _cash(element):
    amount = _number(element, "amount")
    name = _required(element, "type")
    kind = CASH_KINDS.get(name, "other")
    if name == "Deposits/Withdrawals":
        kind = "deposit" if amount > 0 else "withdrawal"
    elif kind in ("fee", "interest", "other") and BORROWING.search(element.get("description", "")):
        kind = "borrow"
    rate = element.get("fxRateToBase")
    return c.CashItem(
        account=_required(element, "accountId"),
        reference=_required(element, "transactionID"),
        kind=kind,
        day=_day(element, "dateTime"),
        report_day=_day(element, "reportDate"),
        amount=amount,
        currency=_required(element, "currency"),
        rate_to_usd=_number(element, "fxRateToBase") if rate else None,
        symbol=element.get("symbol", ""),
        description=element.get("description", "")[:200],
    )
