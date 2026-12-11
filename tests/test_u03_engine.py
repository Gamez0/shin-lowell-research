import unittest
from datetime import date, datetime, timedelta, timezone

from scripts import screen_metrics as m
from scripts.pilot_prices import adjusted_series, shares_on_terminal_basis, split_plan
from scripts.screen_v01 import load_config, score_team


class Formulas(unittest.TestCase):
    def test_each_equity_formula(self):
        k = m.EQUITY
        cases = {
            "revenue_cagr_3y": (([100,110,121,133.1],),10),
            "operating_income_cagr_3y": (([100,110,121,133.1],),10),
            "revenue_acceleration_pp": (([10]*11+[14],),10),
            "gross_margin_change_pp": (([100]*4,[30,31,32,35]),5),
            "roic_pct": ((20,.2,100,100),16),
            "peg": ((200,10,20),1),
            "fcf_yield_pct": ((150,50,2000),5),
            "normalized_pe": ((120,[4]*5,[2]*5,True),20),
            "drawdown_52w_pct": (([100]*251+[75],),25),
            "net_debt_ebitda": ((100,20,30,10),2),
            "interest_coverage": ((30,5),6),
            "roic_avg_5y_pct": (([20]*5,[.2]*5,[100]*6),16),
            "roic_wacc_spread_pp": ((20,.2,[100,100],10),6),
            "incremental_roic_5y_pct": (([20]*5+[30],[.2]*6,[100]*5+[140],1),20),
            "fcf_per_share_cagr_5y": (([10]*5+[320],[0]*6,[10]*6),100),
            "fcf_positive_years_10y": (([9]*8+[3,1],[3]*10),8),
            "shares_cagr_pct": (([320]*5+[10],),-50),
        }
        self.assertEqual(set(cases) | {"pe_historical_discount_pct"}, set(k))
        for name,(args,want) in cases.items():
            with self.subTest(name=name):
                self.assertAlmostEqual(k[name][2](*args), want)

    def test_invalid_denominators_and_assumptions(self):
        for fn,args in [(m.ratio,(1,0)), (m.peg,(1,1,-1)), (m.leverage,(3,0,0,0)),
                        (m.roic,(5,.3,0,1)), (m.wacc,(4,1,5,1,.2,0,0)),
                        (m.incremental_roic,([1]*6,[.2]*6,[3]*6,1)),
                        (m.normalized_pe,(10,[1]*5,[0]*5,False)),
                        (m.drawdown,([1]*251,)), (m.fcf,(1,-1))]:
            with self.subTest(fn=fn.__name__), self.assertRaises(m.Unavailable):
                fn(*args)
        self.assertAlmostEqual(m.wacc(4,1,6,5,.2,75,25),8.5)
        self.assertEqual(m.issuer_market_cap({"A","C"},{"A":(10,3),"C":(8,2)}),46)
        with self.assertRaisesRegex(m.Unavailable,"issuer_classes"):
            m.issuer_market_cap({"A","B","C"},{"A":(10,3),"C":(8,2)})

    def test_historical_pe_strict_cutoff_window_and_basis(self):
        start = datetime(2021,12,9,21,tzinfo=timezone.utc)
        end = datetime(2026,12,9,21,tzinfo=timezone.utc)
        weekdays = [(start+timedelta(days=i)) for i in range((end-start).days+1)
                    if (start+timedelta(days=i)).weekday() < 5]
        prices = dict.fromkeys(weekdays,100)
        prices[end] = 80
        snapshots = [dict(available_at=d, period_end=d.date(), eps=5, basis="common")
                     for d in weekdays[::60]]
        self.assertAlmostEqual(m.historical_discount(weekdays,prices,snapshots,end,"common"),20)
        with self.assertRaisesRegex(m.Unavailable,"inconsistent"):
            m.historical_discount(weekdays,prices,snapshots,end,"different")
        with self.assertRaisesRegex(m.Unavailable,"future"):
            m.historical_discount(weekdays,prices,
                                  snapshots+[dict(available_at=end+timedelta(seconds=1))],end,"common")
        with self.assertRaisesRegex(m.Unavailable,"incomplete_five_year_prices"):
            m.historical_discount(weekdays,dict(list(prices.items())[1:]),snapshots,end,"common")
        snapshots[0]["source_acceptances"] = [start+timedelta(seconds=1)]
        with self.assertRaisesRegex(m.Unavailable,"future_source"):
            m.historical_discount(weekdays,prices,snapshots,end,"common")

    def test_all_individual_metrics_without_group_score(self):
        c,h = load_config()
        b = {i:(i%7-3)/100 for i in range(156)}
        a = {i:2*v for i,v in b.items()}
        shield = m.INDIVIDUAL["shield"]
        for name,num in (("correlation_3y",1),("downside_beta",2)):
            self.assertAlmostEqual(shield[name](a,b),num)
        self.assertAlmostEqual(shield["downside_correlation"](a,b,b),1)
        self.assertGreater(shield["downside_capture_pct"](a,b),100)
        self.assertAlmostEqual(shield["stress_loss_reduction_pct"](10,6,True),40)
        l = m.INDIVIDUAL["liquidity"]
        samples = {
            "net_yield_gap_pp": ((4,3.5,True),.5), "volatility_pct": (([.01]*252,),0),
            "duration_years": ((.5,),.5), "available_business_days": ((1,3,[1,2,3]),2),
            "roundtrip_cost_pct": ((100,.1,.2),.3), "max_drawdown_pct": (([100]*251+[80],),20),
        }
        for name,(args,want) in samples.items():
            self.assertAlmostEqual(l[name](*args),want)
        for team in m.INDIVIDUAL:
            self.assertEqual(score_team(c,h,team,{})["status"],"group_mapping_pending")
        with self.assertRaisesRegex(m.Unavailable,"unaligned"):
            m.corr(a,{})


class Evidence(unittest.TestCase):
    def test_future_na_and_weight_coverage(self):
        cutoff = datetime.fromisoformat("2026-12-09T21:00:00+00:00")
        ref = dict(available_at="2026-12-09T21:00:01+00:00", sha256="a"*64, accession="test",
                   tag="synthetic", unit="USD", period_start=None, period_end="2026-01-01", revision="test")
        inputs = {"ttm_ebit":{"value":10,"refs":[ref]}, "ttm_interest":{"value":2,"refs":[ref]}}
        self.assertEqual(m.evaluate("interest_coverage",inputs,cutoff)["reason"],"future_or_untimed_input")
        self.assertEqual(m.evaluate("interest_coverage",inputs,cutoff,"bank")["status"],"not_applicable")
        ref["available_at"] = cutoff.isoformat()
        self.assertEqual(m.evaluate("interest_coverage",inputs,cutoff)["value"],5)
        c,h=load_config()
        p={k:{"status":"ok","value":10,"input_refs":[ref]} for k in
           ("revenue_cagr_3y","operating_income_cagr_3y","gross_margin_change_pp","revenue_acceleration_pp")}
        r=score_team(c,h,"pioneer",p)
        self.assertEqual((r["coverage"],r["status"]),(.8,"eligible"))
        del p["gross_margin_change_pp"]
        self.assertEqual(score_team(c,h,"pioneer",p)["status"],"partial")

    def test_duplicate_split_counts_once_and_dividend_is_separate(self):
        plan,suppressed=split_plan([("2026-01-01",2),("2026-01-03",2)],("2026-01-03",2))
        self.assertEqual((plan,suppressed),({"2026-01-03":2},["2026-01-01"]))
        layer=adjusted_series({"2026-01-02":100,"2026-01-03":50},["2026-01-02","2026-01-03"],
                              plan,{"2026-01-03":1})
        self.assertEqual(layer["2026-01-02"]["raw_close"],100)
        self.assertEqual(layer["2026-01-02"]["split_close"],50)
        self.assertAlmostEqual(layer["2026-01-03"]["daily_total_return"],.02)
        self.assertEqual(split_plan([("2026-01-01",2)],None)[0],{})
        with self.assertRaises(ValueError):
            split_plan([("2026-01-01",2),("2026-01-01",2)],None)

    def test_share_basis_moves_in_opposite_direction_to_price(self):
        self.assertEqual(shares_on_terminal_basis([("2026-01-02",10),("2026-01-03",20)],
                                                {"2026-01-03":2},"2026-01-02"),[20,20])
        with self.assertRaisesRegex(ValueError,"coverage"):
            shares_on_terminal_basis([("2026-01-01",10)],{},"2026-01-02")


if __name__ == "__main__":
    unittest.main()
