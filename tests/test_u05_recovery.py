import unittest
from datetime import date

from scripts.collect_u05 import NEW, register
from scripts.u05_recovery import apple_q4
from scripts.run_u05 import price_inputs, reason_group
from scripts.screen_metrics import revenue_acceleration


class U05Tests(unittest.TestCase):
    def test_three_month_eps_extracted_independently_of_fy(self):
        blob = b"""<table><tr><td>Three Months Ended</td><td>Twelve Months Ended</td></tr>
        <tr><td>September 25,2021</td></tr><tr><td>Earnings per share:</td></tr>
        <tr><td>Basic</td><td>1.25</td></tr>
        <tr><td>Diluted</td><td>1.24</td><td>.73</td><td>5.61</td><td>3.28</td></tr></table>"""
        end,q4,fy = apple_q4(blob,2021)
        self.assertEqual(end,date(2021,9,25))
        self.assertEqual(str(q4),"1.24")
        self.assertEqual(str(fy),"5.61")
        with self.assertRaises(ValueError):
            apple_q4(blob,2020)

    def test_registration_preserves_thirty_then_twenty(self):
        symbols=[f"P{i}" for i in range(30)]+list(NEW)+[f"T{i}" for i in range(450)]
        universe=[dict(ticker=s,issuer_id=f"{i+1:010}") for i,s in enumerate(symbols)]
        universe.extend(dict(ticker=f"A{i}",issuer_id=f"{i+1:010}") for i in range(3))
        plan=register(universe,universe[:30])
        self.assertEqual(plan[:50],universe[:50])
        self.assertEqual(len({x["issuer_id"] for x in plan}),500)

    def test_unconfirmed_split_blocks_252_score_and_keeps_raw(self):
        days=[f"2026-01-{i:03d}" for i in range(251)]+["2026-12-09"]
        prices=dict.fromkeys(days,10)
        values,reason=price_inputs(prices,{days[200]:2},True,days,{}, "hash")
        self.assertEqual(reason,"unreviewed_split_in_252_sessions")
        self.assertNotIn("value",values["split_close_252"])
        self.assertEqual(values["close"]["value"],10)

    def test_missing_categories_and_growth_convention(self):
        self.assertEqual(reason_group({"reason":"sec_collection_failure","status":"missing"}),"collection_failure")
        self.assertEqual(reason_group({"reason":"wacc_policy_pending","status":"missing"}),"assumption_unapproved")
        q=[float(i) for i in range(1,13)]
        self.assertAlmostEqual(revenue_acceleration(q),100*(42/26-38/22))
        self.assertNotEqual(revenue_acceleration(q),100*((42/26-1)-(26/10-1)))

    def test_cover_recognizes_both_participating_classes(self):
        from scripts.u05_classes import cover_census
        def context(identifier, member, instant):
            return (f'<xbrli:context id="{identifier}"><xbrldi:explicitMember>{member}</xbrldi:explicitMember>'
                    f'<xbrli:instant>{instant}</xbrli:instant></xbrli:context>')
        html = "".join(context(f"c{k}",f"us-gaap:CommonClass{k}Member","2026-11-01") for k in "AB")
        for k,value in (("A",20),("B",500)):
            html += (f'<ix:nonNumeric contextRef="c{k}" name="dei:Security12bTitle">Class {k} Common Stock</ix:nonNumeric>'
                     f'<ix:nonNumeric contextRef="c{k}" name="dei:TradingSymbol">BRK.{k}</ix:nonNumeric>'
                     f'<ix:nonFraction contextRef="c{k}" name="dei:EntityCommonStockSharesOutstanding">{value}</ix:nonFraction>')
        got=cover_census(html.encode(),"BRK-B")
        self.assertEqual({k:v["shares"] for k,v in got.items()},{"BRK.A":20,"BRK.B":500})
        with self.assertRaisesRegex(ValueError,"Incomplete"):
            cover_census(html.replace(">500</ix:nonFraction>"," >500</ix:nonFraction>").replace(
                'contextRef="cB" name="dei:EntityCommonStockSharesOutstanding"','contextRef="cB" name="other"').encode(),"BRK-B")
