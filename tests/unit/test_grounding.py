import pytest

from agents.grounding import check

EVIDENCE = [{"markets": [{"market_name": "Brazil", "revenue_usd": 246612.4, "growth": -0.3589, "change_usd": -138300.0}, {"market_name": "Germany", "revenue_usd": 1_244_000.0, "growth": 0.124}],
             "product": "Marlowe & Pike Deodorant Select 079", "start": "2026-07-01"}]


@pytest.mark.parametrize("text", [
    "Brazil fell 35.9% to $246.6K, a drop of $138.3K.", "Brazil: \u221235.9%, -$138.3K", "Germany made $1.24M, up 12.4 percent.", "Germany made $1,244,000.", "In Q3 2026 two markets were compared.",
    "1. Brazil\n2. Germany", "Marlowe & Pike Deodorant Select 079 sold well.", "Between 2026-07-01 and 30 September 2026.", "Growth was +12.4 percentage points."])
def test_supported(text):
    assert check(text, EVIDENCE).unsupported == []


@pytest.mark.parametrize("text,bad", [("Brazil fell 36.9%.", "36.9%"), ("Revenue was $9.9M.", "$9.9M"), ("Germany made $1.25M.", "$1.25M"), ("We sold 4,512 units.", "4,512")])
def test_invented_figures_are_caught(text, bad):
    g = check(text, EVIDENCE)
    assert g.unsupported == [bad] and not g.ok


def test_figures_from_the_question_are_allowed():
    assert check("Accounts above 750 units: none.", EVIDENCE, "accounts above 750 units").ok
