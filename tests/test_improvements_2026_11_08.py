"""The ten improvements of 2026-11-08, each a defect seen in that day's feeds.

Ten of the fourteen fail on the code before (checked by stashing the fixes);
the other four are controls that must keep passing.
"""

import argparse
import ast
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from farewatch import alerts, parse, places, render, score, watch  # noqa: E402
from farewatch.models import Deal  # noqa: E402
import build_data  # noqa: E402
import fw  # noqa: E402

from test_pipeline import PROFILE, make_deal, make_rates  # noqa: E402

TZ = "https://www.travelzoo.com/vacations/x/"


def reason(title, url=TZ, summary=""):
    return parse.build_detailed({"title": title, "link": url, "summary": summary,
                                 "source": "travelzoo", "trust_url_kind": True})


class GuidedToursAreOffers(unittest.TestCase):
    """1. "guide" in a tour's own headline threw out 7 of 8 news rejects."""

    def test_a_tour_selling_a_guide_is_kept(self):
        for title in ("$1349 -- Tour Portugal incl. guide, tapas tasting & more",
                      "$999 -- Explore Scotland with a guide, $600 off",
                      "$2566 & up -- 16 nights in Southeast Asia w/ guide + flights"):
            deal, why = reason(title)
            self.assertIsNone(why, title)
            self.assertIsNotNone(deal)

    def test_an_article_called_a_guide_is_still_news(self):
        for title in ("$499 -- The ultimate guide to Lisbon on a budget",
                      "Guide: $99 hotels for a Paris weekend"):
            _deal, why = reason(title)
            self.assertEqual(why, parse.REJECT_NEWS, title)


class PlacesTravelzooNames(unittest.TestCase):
    """2 and 3. Unknown places were dropped; regions fell to the capital."""

    def test_named_places_resolve(self):
        for text, key in (("Machu Picchu & Lake Titicaca 9-nt. tour", "cusco"),
                          ("Weeklong Oahu & Kauai vacation", "honolulu"),
                          ("Ski season: Breckenridge 4-star hotel", "denver"),
                          ("Kruger 5-star all-inclusive safari", "johannesburg"),
                          ("Madagascar: 11 nights", "antananarivo"),
                          ("St. Pete Beach Hilton, 50% off", "tampa")):
            self.assertEqual(places.find_all(text)[0][0], key, text)

    def test_an_italian_region_is_not_rome(self):
        self.assertEqual(places.find_all(
            "Top-rated 4 country hotel in the Garda Lake, Italy")[0][0], "milan")
        self.assertEqual(places.find_all(
            "Beachfront resort in beautiful Sardinia, Italy")[0][0], "naples")


class HardCeiling(unittest.TestCase):
    """4. The ceiling was checked before the USD price existed."""

    def test_a_deal_over_the_ceiling_is_dropped(self):
        # Per person, two travellers: the party's deal prices are $1,000 and $1,800.
        profile = dict(PROFILE, hard_price_ceiling=1200)
        ranked = score.rank([make_deal(price=500, url="http://a"),
                             make_deal(price=900, url="http://b")],
                            profile, make_rates())
        self.assertEqual([d.price for d in ranked], [500])

    def test_no_ceiling_keeps_everything(self):
        ranked = score.rank([make_deal(price=500, url="http://a"),
                             make_deal(price=900, url="http://b")],
                            PROFILE, make_rates())
        self.assertEqual(len(ranked), 2)


def alert_deal(dest, price, score_, affordable):
    d = Deal(source="t", title="%s %s" % (dest, price), url="http://x/" + dest,
             kind="flight", price=price, currency="USD", destination=dest,
             origin="chicago", cabin="economy", nights=7)
    d.price_usd = price
    d.score = score_
    d.parts = {"affordable": affordable}
    d.trip = {"deal_home": price, "nights": 7, "total_home": price * 2}
    return d


class OverBudgetIsNotNews(unittest.TestCase):
    """5. A $12,698 trip scored 69 against a $6,000 budget and was alert grade."""

    CFG = alerts.settings({"alerts": {"new_deal_min_score": 65, "drop_pct": 15,
                                      "track_min_score": 50, "max_per_run": 3}})

    def test_new_over_budget_deal_is_silent(self):
        before = alerts.snapshot([alert_deal("tokyo", 800, 60, 0.6)])
        after = alerts.snapshot([alert_deal("tokyo", 800, 60, 0.6),
                                 alert_deal("hanoi", 6000, 69, 0.0)])
        self.assertEqual(alerts.detect(before, after, self.CFG), [])

    def test_new_in_budget_deal_still_alerts(self):
        before = alerts.snapshot([alert_deal("tokyo", 800, 60, 0.6)])
        after = alerts.snapshot([alert_deal("tokyo", 800, 60, 0.6),
                                 alert_deal("lisbon", 400, 69, 0.7)])
        self.assertEqual([a.kind for a in alerts.detect(before, after, self.CFG)], ["new"])


def cruise_deal(total, nights, port):
    d = make_deal(kind="cruise", destination="nassau", origin=None,
                  title="7-night Caribbean cruise", price=total / 2)
    d.trip = {"total_home": total, "nights": nights, "cruise_port": port}
    return d


class WatchShowsWhatFits(unittest.TestCase):
    """6 and 9. Matches showed only a title and a total."""

    def test_match_facts_name_length_and_port(self):
        d = cruise_deal(3785, 7, {"port_name": "Fort Lauderdale", "how": "fly"})
        self.assertEqual(watch.match_facts(d), ["7 nights", "from Fort Lauderdale (fly)"])
        d = cruise_deal(3000, 5, {"how": "included", "port": None})
        self.assertEqual(watch.match_facts(d), ["5 nights", "flights included"])

    def test_the_report_carries_them(self):
        state = {"sale": {"name": "Black Friday", "start": "2026-11-26",
                          "end": "2026-12-01"},
                 "sailings": [], "feeds": [{"id": 1, "name": "Gulf week",
                                            "regions": ["caribbean"]}]}
        d = cruise_deal(3785, 7, {"port_name": "Mobile", "how": "drive"})
        html = render.watch_html(state, {1: [d]}, PROFILE, make_rates(), None)
        self.assertIn("7 nights", html)
        self.assertIn("from Mobile (drive)", html)

    def test_watch_list_prints_current_matches(self):
        state = {"sale": {"name": "Black Friday", "start": "2026-11-26",
                          "end": "2026-12-01"},
                 "sailings": [], "feeds": [{"id": 1, "name": "Gulf week",
                                            "regions": ["caribbean"]}],
                 "alerted": {}, "reminded": []}
        d = cruise_deal(3785, 7, {"port_name": "Mobile", "how": "drive"})
        real_load, real_find = watch.load, fw._feed_matches_from_cache
        watch.load = lambda *a, **k: state
        fw._feed_matches_from_cache = lambda s: {1: [d]}
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                fw.cmd_watch(argparse.Namespace(action=None))
        finally:
            watch.load, fw._feed_matches_from_cache = real_load, real_find
        self.assertIn("7-night Caribbean cruise", out.getvalue())
        self.assertIn("from Mobile (drive)", out.getvalue())


class ConsoleText(unittest.TestCase):
    """7 and 8. Reasons cut mid-word; typographic punctuation printed as "?"."""

    def test_plain_keeps_the_meaning(self):
        self.assertEqual(fw._plain("You\u2019ve flown"), "You've flown")
        self.assertEqual(fw._plain("$1649 & up\u2014These trips"), "$1649 & up -- These trips")
        self.assertNotIn("?", fw._plain("Top-rated 4\u2728 hotel"))


class DataFileInStep(unittest.TestCase):
    """10. A place added to build_data.py but never rebuilt is silently absent,
    and a repeated alias key silently overrides the first ("big island")."""

    def test_destinations_json_is_what_build_data_makes(self):
        with open(os.path.join(ROOT, "data", "destinations.json"), encoding="utf-8") as fh:
            on_disk = json.load(fh)
        self.assertEqual(on_disk, json.loads(json.dumps(build_data.build())),
                         "data/destinations.json is stale: run py tools/build_data.py")

    def test_no_alias_is_defined_twice(self):
        with open(os.path.join(ROOT, "tools", "build_data.py"), encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "ALIASES":
                keys = [k.value for k in node.value.keys]
                twice = sorted({k for k in keys if keys.count(k) > 1})
                self.assertEqual(twice, [], "aliases defined twice: %s" % twice)
                return
        self.fail("ALIASES not found")


if __name__ == "__main__":
    unittest.main()
