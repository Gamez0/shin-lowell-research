"""v0.1 metric formulas. Series are ordered oldest first and source-aligned."""
from datetime import datetime
from math import isfinite, prod, sqrt
import re
from statistics import correlation, covariance, median, stdev, variance

from scripts.screen_v01 import cagr_percent, drawdown_252_percent

VERSION = "0.1.0"


class Unavailable(ValueError):
    """The metric cannot be evaluated with the supplied evidence."""


def require(condition, reason):
    if not condition:
        raise Unavailable(reason)


def ratio(numerator, denominator):
    require(denominator > 0, "nonpositive_denominator")
    return numerator / denominator


def window(values, size):
    require(len(values) == size, "incomplete_period_window")
    return values


def cagr(values, years):
    value = cagr_percent(window(values, years + 1))
    require(value is not None, "nonpositive_cagr_input")
    return value


def revenue_acceleration(quarters):
    r = window(quarters, 12)
    return 100 * (ratio(sum(r[8:]), sum(r[4:8])) - ratio(sum(r[7:11]), sum(r[3:7])))


def margin_change(revenue, profit):
    r, p = window(revenue, 4), window(profit, 4)
    return 100 * (ratio(p[-1], r[-1]) - ratio(p[0], r[0]))


def invested_capital(equity, interest_debt, nonoperating_cash):
    require(interest_debt >= 0 and nonoperating_cash >= 0, "invalid_capital_input")
    return equity + interest_debt - nonoperating_cash


def nopat(ebit, normal_tax):
    require(0 <= normal_tax <= 1, "invalid_normal_tax_rate")
    return ebit * (1 - normal_tax)


def roic(ebit, normal_tax, opening_capital, closing_capital):
    require(min(opening_capital, closing_capital) > 0, "nonpositive_invested_capital")
    return 100 * ratio(nopat(ebit, normal_tax), (opening_capital + closing_capital) / 2)


def annual_roics(ebit, tax, capital):
    window(capital, len(ebit) + 1)
    return [roic(e, t, a, b) for e, t, a, b in zip(ebit, window(tax, len(ebit)),
                                                 capital[:-1], capital[1:], strict=True)]


def average_roic(ebit, tax, capital):
    return sum(annual_roics(window(ebit, 5), tax, capital)) / 5


def incremental_roic(ebit, tax, capital, materiality_usd):
    window(ebit, 6)
    window(tax, 6)
    window(capital, 6)
    require(materiality_usd > 0, "unapproved_incremental_capital_materiality")
    delta = capital[-1] - capital[0]
    require(delta > materiality_usd, "nonpositive_or_immaterial_incremental_capital")
    return 100 * ratio(nopat(ebit[-1], tax[-1]) - nopat(ebit[0], tax[0]), delta)


def wacc(risk_free_pct, beta, erp_pct, cost_debt_pct, tax, equity_value, debt_value):
    require(0 <= tax <= 1 and min(equity_value, debt_value, cost_debt_pct, erp_pct) >= 0,
            "invalid_wacc_inputs")
    return ratio(equity_value * (risk_free_pct + beta * erp_pct)
                 + debt_value * cost_debt_pct * (1 - tax), equity_value + debt_value)


def roic_spread(ebit, tax, capital, wacc_pct):
    return roic(ebit, tax, *window(capital, 2)) - wacc_pct


def positive_pe(price, eps):
    require(price > 0, "nonpositive_equity_price")
    return ratio(price, eps)


def peg(price, eps, forward_eps_growth_pct):
    return ratio(positive_pe(price, eps), forward_eps_growth_pct)


def normalized_pe(price, annual_eps, adjustments, cycle_reviewed):
    require(cycle_reviewed is True and len(annual_eps) >= 5, "normalization_review_or_cycle_missing")
    require(len(annual_eps) == len(adjustments), "normalization_period_mismatch")
    return positive_pe(price, sum(x + y for x, y in zip(annual_eps, adjustments, strict=True)) / len(annual_eps))


def historical_discount(sessions, prices, eps_snapshots, valuation, expected_basis):
    # Caller supplies the complete exchange-calendar sessions for the five-year window.
    require(len(sessions) >= 1200 and sessions == sorted(set(sessions)), "incomplete_five_year_calendar")
    require(1820 <= (valuation.date() - sessions[0].date()).days <= 1830, "wrong_five_year_window")
    require(tuple(prices) == tuple(sessions), "incomplete_five_year_prices")
    require(sessions[-1] == valuation, "wrong_valuation_session")
    snapshots = sorted(eps_snapshots, key=lambda row: row["available_at"])
    seen = set()
    for stamp in (row["available_at"] for row in snapshots):
        require(stamp not in seen and stamp <= valuation, "duplicate_or_future_eps_snapshot")
        seen.add(stamp)
    index, current, values = 0, None, []
    for session in sessions:
        while index < len(snapshots) and snapshots[index]["available_at"] <= session:
            current = snapshots[index]
            index += 1
        require(current is not None and current["basis"] == expected_basis, "missing_or_inconsistent_pit_eps")
        require(all(stamp <= current["available_at"] for stamp in current.get("source_acceptances", [])),
                "future_source_inside_eps_snapshot")
        age = (session.date() - current["period_end"]).days
        require(0 <= age <= 180, "stale_or_future_pit_eps_period")
        # Accounted-for negative or zero EPS is excluded from the median, never imputed.
        require(current["eps"] is not None and isfinite(prices[session]) and prices[session] > 0 and isfinite(current["eps"]),
                "invalid_historical_valuation")
        if current["eps"] > 0:
            values.append(positive_pe(prices[session], current["eps"]))
    require(values, "no_positive_historical_pe")
    return 100 * (1 - ratio(positive_pe(prices[valuation], current["eps"]), median(values)))


def fcf(cfo, capex):
    require(capex >= 0, "invalid_capex_sign")
    return cfo - capex


def fcf_yield(cfo, capex, issuer_market_cap):
    return 100 * ratio(fcf(cfo, capex), issuer_market_cap)


def issuer_market_cap(expected_classes, observed):
    require(bool(expected_classes) and set(expected_classes) == set(observed), "incomplete_issuer_classes")
    require(all(price > 0 and shares > 0 for price, shares in observed.values()), "invalid_class_price_or_shares")
    return sum(price * shares for price, shares in observed.values())


def leverage(debt, cash, ebit, da):
    require(min(debt, cash, da) >= 0, "invalid_debt_cash_or_da")
    return ratio(debt - cash, ebit + da)


def per_share_fcf_growth(cfo, capex, shares):
    for inputs in (cfo, capex, shares):
        window(inputs, 6)
    return cagr([ratio(fcf(c, p), s) for c, p, s in zip(cfo, capex, shares, strict=True)], 5)


def positive_fcf_years(cfo, capex):
    return sum(fcf(c, p) > 0 for c, p in zip(window(cfo, 10), window(capex, 10), strict=True))


def drawdown(values):
    result = drawdown_252_percent(values)
    require(result is not None, "invalid_or_incomplete_252_session_prices")
    return result


def paired_returns(asset, benchmark, downside=False, market=None):
    require(asset.keys() == benchmark.keys() and len(asset) == 156, "unaligned_156_week_returns")
    if market is not None:
        require(asset.keys() == market.keys() and all(isfinite(r) and r >= -1 for r in market.values()),
                "unaligned_market_downside_calendar")
    condition = market if market is not None else benchmark
    pairs = [(asset[d], benchmark[d]) for d in sorted(asset) if not downside or condition[d] < 0]
    require(len(pairs) >= 2 and all(-1 < v for pair in pairs for v in pair), "invalid_or_insufficient_returns")
    return tuple(zip(*pairs))


def corr(asset, benchmark, downside=False, market=None):
    a, b = paired_returns(asset, benchmark, downside, market)
    require(variance(a) > 0 and variance(b) > 0, "zero_return_variance")
    return correlation(a, b)


def downside_beta(asset, benchmark):
    a, b = paired_returns(asset, benchmark, True)
    return ratio(covariance(a, b), variance(b))


def downside_capture(asset, benchmark):
    a, b = paired_returns(asset, benchmark, True)
    return -100 * (prod(1 + r for r in a) ** (1 / len(a)) - 1) / (
        1 - prod(1 + r for r in b) ** (1 / len(b))
    )


def stress_reduction(baseline_loss, replacement_loss, comparable):
    require(comparable is True, "equal_weight_and_stress_basis_unverified")
    return 100 * (1 - ratio(replacement_loss, baseline_loss))


def yield_gap(asset_net_pct, benchmark_net_pct, comparable):
    require(comparable is True, "currency_or_tax_basis_mismatch")
    return asset_net_pct - benchmark_net_pct


def price_volatility(daily_returns):
    window(daily_returns, 252)
    require(all(r > -1 for r in daily_returns), "invalid_price_return")
    return 100 * stdev(daily_returns) * sqrt(252)


def acquisition_days(sale_day, buying_day, ordered_sessions):
    require(sale_day in ordered_sessions and buying_day in ordered_sessions
            and ordered_sessions == sorted(set(ordered_sessions)), "unverified_availability_calendar")
    days = ordered_sessions.index(buying_day) - ordered_sessions.index(sale_day)
    require(days >= 0, "buying_precedes_sale")
    return days


def nonnegative(value):
    require(value >= 0, "negative_duration_or_cost")
    return value


def roundtrip_cost(traded_notional, buy_cost, sell_cost):
    return 100 * ratio(nonnegative(buy_cost) + nonnegative(sell_cost), traded_notional)


def max_drawdown(prices):
    window(prices, 252)
    peak, worst = 0, 0
    for price in prices:
        require(price > 0, "nonpositive_price")
        peak = max(price, peak)
        worst = max(worst, 1 - price / peak)
    return 100 * worst


# Input keys match the SEC/market adapter and document the required shape.
EQUITY = {
    "revenue_cagr_3y": ("%", ("annual_revenue_4",), lambda v: cagr(v, 3)),
    "operating_income_cagr_3y": ("%", ("annual_ebit_4",), lambda v: cagr(v, 3)),
    "revenue_acceleration_pp": ("pp", ("quarter_revenue_12",), revenue_acceleration),
    "gross_margin_change_pp": ("pp", ("annual_revenue_4", "annual_gross_profit_4"), margin_change),
    "roic_pct": ("%", ("annual_ebit", "normal_tax", "opening_capital", "closing_capital"), roic),
    "peg": ("ratio", ("close", "ttm_eps", "forward_eps_growth_pct"), peg),
    "pe_historical_discount_pct": ("%", ("five_year_sessions", "five_year_price", "pit_eps", "valuation", "split_basis"), historical_discount),
    "fcf_yield_pct": ("%", ("ttm_cfo", "ttm_capex", "issuer_cap"), fcf_yield),
    "normalized_pe": ("ratio", ("close", "cycle_eps", "cycle_adjustments", "cycle_reviewed"), normalized_pe),
    "drawdown_52w_pct": ("%", ("split_close_252",), drawdown),
    "net_debt_ebitda": ("ratio", ("interest_debt", "cash", "ttm_ebit", "ttm_da"), leverage),
    "interest_coverage": ("ratio", ("ttm_ebit", "ttm_interest"), ratio),
    "roic_avg_5y_pct": ("%", ("annual_ebit_5", "tax_5", "capital_6"), average_roic),
    "roic_wacc_spread_pp": ("pp", ("annual_ebit", "normal_tax", "capital_2", "wacc_pct"), roic_spread),
    "incremental_roic_5y_pct": ("%", ("annual_ebit_6", "tax_6", "capital_6", "increment_materiality"), incremental_roic),
    "fcf_per_share_cagr_5y": ("%", ("annual_cfo_6", "annual_capex_6", "diluted_shares_6"), per_share_fcf_growth),
    "fcf_positive_years_10y": ("years", ("annual_cfo_10", "annual_capex_10"), positive_fcf_years),
    "shares_cagr_pct": ("%", ("diluted_shares_6",), lambda v: cagr(v, 5)),
}

INDIVIDUAL = {
    "shield": {"correlation_3y": corr, "downside_correlation": lambda a, b, market: corr(a, b, True, market),
               "downside_beta": downside_beta, "downside_capture_pct": downside_capture,
               "stress_loss_reduction_pct": stress_reduction},
    "liquidity": {"net_yield_gap_pp": yield_gap, "volatility_pct": price_volatility,
                  "duration_years": nonnegative, "available_business_days": acquisition_days,
                  "roundtrip_cost_pct": roundtrip_cost, "max_drawdown_pct": max_drawdown},
}


def evaluate(name, inputs, cutoff: datetime, industry_exception=None):
    unit, keys, fn = EQUITY[name]
    found = [inputs[key] for key in keys if key in inputs]
    refs = [ref for item in found for ref in item.get("refs", [])]
    issues = {key: inputs.get(key, {}).get("reason", f"missing:{key}") for key in keys
              if "value" not in inputs.get(key, {}) or not inputs[key].get("refs")}
    result = {"unit": unit, "formula_version": VERSION, "input_refs": refs, "input_issues": issues}
    if industry_exception:
        return dict(result, status="not_applicable", reason=industry_exception)
    if issues:
        return dict(result, status="missing", reason=next(iter(issues.values())))
    required = {"accession", "tag", "unit", "period_start", "period_end", "revision", "sha256", "available_at"}
    if any(not required <= ref.keys() or not re.fullmatch(r"[0-9a-f]{64}", str(ref["sha256"]))
           or not ref["tag"] or not ref["revision"] for ref in refs):
        return dict(result, status="missing", reason="incomplete_input_provenance")
    stamps = [datetime.fromisoformat(ref["available_at"]) for ref in refs]
    if any(stamp.tzinfo is None or stamp > cutoff for stamp in stamps):
        return dict(result, status="missing", reason="future_or_untimed_input")
    if any(ref["period_end"] and ref["period_end"][:10] > cutoff.date().isoformat() for ref in refs):
        return dict(result, status="missing", reason="future_input_period")
    try:
        value = fn(*(inputs[key]["value"] for key in keys))
        require(isfinite(value), "nonfinite_metric")
    except Unavailable as error:
        return dict(result, status="missing", reason=str(error))
    return dict(result, status="ok", value=value)
