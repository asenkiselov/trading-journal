"""Field check prints names and counts only, never values."""

import inspect_report

XML = """<FlexQueryResponse><FlexStatements><FlexStatement accountId="U0000001">
<Trades><Trade symbol="AAA" tradePrice="123.45" ibExecID="e1" ibOrderID="o1" brokerageOrderID=""/>
<Trade symbol="BBB" tradePrice="67.89" ibExecID="e2" ibOrderID="" brokerageOrderID=""/></Trades>
</FlexStatement></FlexStatements></FlexQueryResponse>"""


def test_summary_counts_filled_fields():
    s = inspect_report.summarise(XML)
    assert s["Trade"]["count"] == 2
    assert s["Trade"]["fields"]["ibOrderID"] == 1
    assert s["Trade"]["fields"]["brokerageOrderID"] == 0


def test_output_has_no_values():
    text = inspect_report.render(inspect_report.summarise(XML))
    for secret in ("U0000001", "123.45", "67.89", "e1", "o1"):
        assert secret not in text.split()
    assert "123.45" not in text and "U0000001" not in text


def test_execution_ids_compared_between_downloads():
    assert inspect_report.same_executions(XML, XML) is True
    assert inspect_report.same_executions(XML, XML.replace('"e2"', '"e3"')) is False


def test_no_trades_is_not_counted_as_stable():
    empty = "<FlexQueryResponse/>"
    assert inspect_report.same_executions(empty, empty) is False
