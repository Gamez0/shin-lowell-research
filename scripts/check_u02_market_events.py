"""Verify documented event examples against locally exported rows at the pinned commit."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from lxml import html


def by_session(path):
    with path.open(newline="") as file:
        return {(row["act_symbol"], row["date"]): Decimal(row["close"]) for row in csv.DictReader(file)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exports", type=Path, required=True)
    p.add_argument("--actions", type=Path, required=True)
    p.add_argument("--history", type=Path)
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    exporters = json.loads((a.exports / "exports.json").read_text())
    for name in ("transition.csv", "delist-window.csv", "delist-last.csv", "symbols.csv"):
        if sha256((a.exports / name).read_bytes()).hexdigest() != exporters["exports"][name]["sha256"]:
            raise ValueError(f"Exported input hash mismatch: {name}")
    history_path = a.history or a.exports / "history.csv"
    history_receipt = json.loads((history_path.parent / "exports.json").read_text())
    if (history_receipt["revision"] != exporters["revision"]
            or sha256(history_path.read_bytes()).hexdigest() != history_receipt["exports"][history_path.name]["sha256"]):
        raise ValueError("History export revision or SHA-256 mismatch")
    history = by_session(history_path)
    actions = {}
    for name, receipt in json.loads(a.actions.read_text()).items():
        body = (a.actions.parent / receipt["file"]).read_bytes()
        if sha256(body).hexdigest() != receipt["sha256"]:
            raise ValueError(f"Corporate action receipt hash mismatch: {name}")
        actions[name] = {(r["act_symbol"], r["ex_date"]): r for r in json.loads(body)["rows"]}
    results = {}

    def source(name, filename, ok, verified_gap=False, **evidence):
        digest = sha256((a.evidence / filename).read_bytes()).hexdigest()
        results[name] = dict(status="ok" if ok else "verified_gap" if verified_gap else "unverified", source_file=filename,
                             source_sha256=digest, **evidence)

    def text(name):
        return " ".join(html.parse(str(a.evidence / name)).getroot().text_content().split()).lower()

    split = actions["split"]["WMT", "2024-02-26"]
    factor = Decimal(split["to_factor"]) / Decimal(split["for_factor"])
    before, after = history.get(("WMT", "2024-02-23")), history.get(("WMT", "2024-02-26"))
    ratio = after * factor / before if before and after else None
    source("WMT-split", "wmt.raw", ratio is not None and factor == 3 and Decimal(".8") <= ratio <= Decimal("1.2")
           and "feb. 26, 2024" in text("wmt.raw") and "3-for-1" in text("wmt.raw"),
           factor=factor, prior_close=before, ex_close=after, adjusted_gross_return=ratio)
    for prior, ex, issuer_date in (
        ("2026-05-08", "2026-05-11", "may 11, 2026 may 14, 2026 $0.27"),
        ("2026-08-07", "2026-08-10", "august 10, 2026 august 13, 2026 $0.27"),
    ):
        before, after = history.get(("AAPL", prior)), history.get(("AAPL", ex))
        amount = Decimal(actions["dividend"]["AAPL", ex]["amount"])
        gross = (after + amount) / before if before and after else None
        source("AAPL-dividend-" + ex, "aapl.raw", gross is not None and amount == Decimal(".27")
               and ("AAPL", ex) not in actions["split"] and issuer_date in text("aapl.raw"), amount=amount,
               prior_close=before, ex_close=after, cash_reinvestment_gross_return=gross)

    transition = by_session(a.exports / "transition.csv")
    fb = transition.get(("FB", "2022-06-08"))
    meta = transition.get(("META", "2022-06-09"))
    historical_meta = transition.get(("META", "2022-06-08"))
    has_prior = bool(fb or historical_meta)
    conflict = bool(fb and historical_meta and fb != historical_meta)
    confirmed = "prior to market open on june 9, 2022" in text("meta-investor.html")
    missing = [day for day in ("2022-06-09", "2022-06-10") if ("META", day) not in transition]
    with (a.exports / "symbols.csv").open(newline="") as f:
        symbol_metadata = {row["act_symbol"]: row for row in csv.DictReader(f)}
    gap = confirmed and has_prior and bool(missing) and ("META", "2022-06-13") in transition and not conflict
    source("META-ticker-transition", "meta-investor.html",
           confirmed and has_prior and bool(meta) and not conflict and not missing, verified_gap=gap,
           old_symbol_prior_close=fb, new_symbol_prior_close=historical_meta, new_symbol_current_close=meta,
           prior_alias_mismatch=conflict, backfilled_new_symbol=bool(historical_meta),
           missing_expected_sessions=missing,
           old_symbol_current_identity=symbol_metadata.get("FB", {}).get("security_name"))
    with (a.exports / "delist-last.csv").open(newline="") as f:
        latest = {row["act_symbol"]: row for row in csv.DictReader(f)}
    block = by_session(a.exports / "delist-window.csv")
    for symbol, last_day, path in (("TWTR", "2022-10-27", "twtr-form25.html"),
                                   ("ATVI", "2023-10-12", "atvi-close-8k.html")):
        last = latest.get(symbol, {})
        disclosure = text(path)
        confirmed = ("twitter, inc." in disclosure and "2022-10-28" in disclosure) if symbol == "TWTR" else (
            "requested that nasdaq" in disclosure and "october 13, 2023" in disclosure
        )
        verified = confirmed and last.get("last_date") == last_day and (symbol, last_day) in block
        source(symbol + "-delist", path, verified, expected_last_day=last_day, provider=last,
               terminal_delisting_return="not_verified")
    a.output.write_text(json.dumps(results, indent=2, default=str) + "\n")
    print({name: row["status"] for name, row in results.items()})
    return 0 if all(row["status"] in {"ok", "verified_gap"} for row in results.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
