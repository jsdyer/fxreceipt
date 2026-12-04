"""Refresh daily currency choices and the dated fallback from the same official group."""
from datetime import date, datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
from urllib.request import urlopen

PATH = Path(__file__).resolve().parents[1] / "web/boc-snapshot.json"
SOURCE = "https://www.bankofcanada.ca/valet/observations/group/FX_RATES_DAILY/json"


def parse(payload, start, end):
    if payload["groupDetail"]["metadata"]["unit"] != "Canadian dollars per foreign currency unit":
        raise ValueError("Unexpected exchange rate direction")
    currencies = {"CAD": {"name": "Canadian dollar", "historical": False}}
    for key, series in payload["seriesDetail"].items():
        code = key[2:5]
        unit = series["metadata"]["unit"]
        prefix = "Canadian dollars per "
        if (not re.fullmatch(r"FX[A-Z]{3}CAD", key) or code == "CAD" or
                series["label"] != code + "/CAD" or not unit.startswith(prefix) or
                series["metadata"]["frequency"] != "Business daily" or not unit[len(prefix):].strip()):
            raise ValueError(f"Unexpected daily series {key}")
        name = unit[len(prefix):]
        currencies[code] = {"name": name[0].upper() + name[1:],
                            "historical": "historical series" in series["description"].lower()}
    rows = []
    for item in payload["observations"]:
        day = date.fromisoformat(item["d"])
        if not start <= day <= end or (rows and day.isoformat() <= rows[-1]["date"]):
            raise ValueError("Unexpected daily observation date")
        row = {"date": day.isoformat()}
        for key in payload["seriesDetail"]:
            value = item.get(key, {}).get("v")
            if value in (None, ""):
                continue
            rate = float(value)
            if not math.isfinite(rate) or rate <= 0:
                raise ValueError(f"Unexpected daily observation for {key}")
            row[key[2:5]] = rate
        if len(row) > 1:
            rows.append(row)
    active = {code for code, info in currencies.items() if not info["historical"]} - {"CAD"}
    if (not rows or not {"USD", "INR"} <= active or not active <= rows[-1].keys()
            or date.fromisoformat(rows[-1]["date"]) < end - timedelta(days=7)
            or date.fromisoformat(rows[0]["date"]) > start + timedelta(days=7)):
        raise ValueError("Incomplete or stale daily observations")
    return {"currencies": currencies, "rows": rows}


def refresh():
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=90)
    source = f"{SOURCE}?start_date={start}&end_date={end}"
    with urlopen(source, timeout=45) as response:
        data = parse(json.load(response), start, end)
    historical = [code for code, info in data["currencies"].items() if info["historical"]]
    if historical:
        keys = ",".join(f"FX{code}CAD" for code in historical)
        archive = f"https://www.bankofcanada.ca/valet/observations/{keys}/json?start_date=2017-01-01"
        with urlopen(archive, timeout=45) as response:
            observations = json.load(response)["observations"]
        for code in historical:
            days = [date.fromisoformat(row["d"]) for row in observations if row.get(f"FX{code}CAD", {}).get("v")]
            data["currencies"][code]["last"] = max(days).isoformat()
    previous = json.loads(PATH.read_text())
    if not set(previous.get("currencies", {})) <= data["currencies"].keys():
        raise ValueError("A currency disappeared from the daily group. Review before replacing it.")
    data.update(source=source, retrieved=datetime.now(timezone.utc).isoformat())
    temporary = PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(PATH)


if __name__ == "__main__":
    refresh()
