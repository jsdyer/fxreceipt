from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from daily import parse
from search_pages import options


class DailyTest(unittest.TestCase):
    def test_new_and_historical_choices_and_invalid_rates(self):
        day = date(2026, 1, 5)
        series, row = {}, {"d": day.isoformat()}
        for code in ["USD", "INR", "PLN", "VND"]:
            key = "FX" + code + "CAD"
            series[key] = {"label": code + "/CAD",
                           "description": "historical series" if code == "VND" else "",
                           "metadata": {"unit": "Canadian dollars per unit", "frequency": "Business daily"}}
            if code != "VND":
                row[key] = {"v": "0.5"}
        data = {"groupDetail": {"metadata": {"unit": "Canadian dollars per foreign currency unit"}},
                "seriesDetail": series, "observations": [row]}
        currencies = parse(data, day, day)["currencies"]
        currencies["VND"]["last"] = "2019-12-31"
        choices = options(currencies, "PLN")
        self.assertIn('value="PLN" selected', choices)
        self.assertIn('VND · Unit (through 2019-12-31)', choices)
        for bad in ["NaN", "-1", "0", ""]:
            row["FXPLNCAD"]["v"] = bad
            with self.assertRaises(ValueError):
                parse(data, day, day)
        row["FXPLNCAD"]["v"] = "0.5"
        series["FXPLNCAD"]["label"] = "CAD/PLN"
        with self.assertRaises(ValueError):
            parse(data, day, day)
