"""Round two of 2026-11-08: ten more defects, each seen in that day's feeds.

Sixteen of the twenty fail on the code before the round (checked by stashing the
fixes); the rest are controls that must keep passing.
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from farewatch import cruise, parse, places, render  # noqa: E402

TZ_CRUISE = "https://www.travelzoo.com/cruises/x/"
TZ_PACKAGE = "https://www.travelzoo.com/vacations/x/"


def build(title, url=TZ_PACKAGE, summary="", source="travelzoo", trust=True,
          source_kind="mixed"):
    return parse.build_detailed({"title": title, "link": url, "summary": summary,
                                 "source": source, "trust_url_kind": trust,
                                 "source_kind": source_kind})


class CruiseLineNamesAreNotPlaces(unittest.TestCase):
    """1. "Holland America" put four Caribbean sailings in Amsterdam."""

    def test_holland_america_sails_the_caribbean(self):
        deal, why = build("Holland America 7-Night Eastern Caribbean Cruise for From $898 for 2",
                          TZ_CRUISE)
        self.assertIsNone(why)
        self.assertEqual(deal.destination, "nassau")

    def test_royal_caribbean_in_alaska_is_alaska(self):
        deal, _why = build("$899 -- Royal Caribbean 7-night Alaska cruise", TZ_CRUISE)
        self.assertEqual(cruise.region(deal)[0], "alaska")

    def test_island_groups_are_places(self):
        deal, why = build("$1449 & up -- 11-night Windward & Leeward Islands cruise", TZ_CRUISE)
        self.assertIsNone(why)
        self.assertEqual(deal.destination, "st. maarten")


class BoardAtTheFirstPort(unittest.TestCase):
    """2. "Perth to Auckland" was priced as a flight to Auckland."""

    def test_a_to_b_boards_at_a(self):
        deal, _why = build("$1600 -- Perth to Auckland 17-night cruise", TZ_CRUISE)
        self.assertEqual(cruise.candidate_ports(deal)[0], ["perth"])

    def test_a_named_port_still_wins(self):
        deal, _why = build("$849 & up -- 7-night Baja Peninsula cruise from San Diego",
                           TZ_CRUISE)
        self.assertIn("san diego", cruise.candidate_ports(deal)[0])


class IncludedLists(unittest.TestCase):
    """3. "Wi-fi, tips and choice of drinks ... are included" was missed."""

    def test_a_list_ending_are_included(self):
        deal, _why = build("$1600 -- Perth to Auckland 17-night cruise", TZ_CRUISE,
                           "Wi-fi, tips and choice of drinks or an $800 excursion "
                           "credit are included.")
        got = cruise.costs(deal, {"travelers": 2, "travel_style": "mid"}, 17)
        self.assertEqual(got["gratuities_usd"], 0.0)
        self.assertTrue(got["drinks_included"])

    def test_tips_in_another_sentence_are_charged(self):
        deal, _why = build("$899 -- 7-night Caribbean cruise", TZ_CRUISE,
                           "Tips are extra. Wi-fi is included.")
        got = cruise.costs(deal, {"travelers": 2, "travel_style": "mid"}, 7)
        self.assertGreater(got["gratuities_usd"], 0)


class ACreditIsNotAFare(unittest.TestCase):
    """"35% off -- Perth to Auckland" took its $800 fare from "an $800
    excursion credit" in the summary."""

    def test_a_named_credit_is_not_the_price(self):
        self.assertEqual(parse.extract_price(
            "Tips and choice of drinks or an $800 excursion credit are included."),
            (None, None))
        self.assertEqual(parse.extract_price("$1699 -- cruise w/$300 shore credit"),
                         (1699.0, "USD"))


class AirfareSaysWhatItIs(unittest.TestCase):
    """4. A modelled fare to the ship read as measured."""

    def detail(self, source):
        deal, _why = build("$899 -- 7-night Caribbean cruise", TZ_CRUISE)
        trip = {"cabin": "inside", "deal_home": 898, "travelers": 2,
                "port_cost_home": 1253,
                "cruise_port": {"how": "fly", "port_name": "Fort Lauderdale",
                                "source": source, "via": None}}
        return render._cruise_detail(deal, trip, "USD")

    def test_a_modelled_fare_is_marked(self):
        self.assertIn("airfare est.", self.detail("scaled"))

    def test_a_dot_fare_is_named(self):
        self.assertIn("DOT average paid", self.detail("measured"))


class EuropeanCitiesFares(unittest.TestCase):
    """5. Fares from "many European cities" ranked as if from Huntsville."""

    def test_they_leave_from_europe(self):
        deal, _why = build("Great fares! Flights from many European cities to Cape Town "
                           "from €370 return",
                           "https://www.fly4free.com/flight-deals/europe/x/",
                           source="fly4free", trust=False)
        self.assertEqual((deal.origin, deal.origin_is_departure),
                         (parse.EUROPE_GATEWAY, True))


class ShowsAndQuestions(unittest.TestCase):
    """6 and 7. A show's "return" and a forum question ranked as flights."""

    def test_a_show_returning_is_not_a_flight(self):
        _deal, why = build("$50 & up -- The Rockettes return to Radio City",
                           "https://www.travelzoo.com/entertainment/new-york/x/")
        self.assertEqual(why, parse.REJECT_NOT_TRAVEL)

    def test_a_local_deal_with_a_flight_is_still_one(self):
        deal, why = build("$199 -- Roundtrip flights to Las Vegas",
                          "https://www.travelzoo.com/local-deals/x/")
        self.assertIsNone(why)
        self.assertEqual(deal.kind, "flight")

    def test_a_question_is_not_an_offer(self):
        _deal, why = build("YYZ/ORD/DTW to Shanghai, 2x business - Oct 2027: is EgyptAir "
                           "really the best option?",
                           "https://www.reddit.com/r/awardtravel/comments/x/",
                           "Points: Amex MR. EgyptAir 102.5k + ~C$129 per person",
                           source="reddit-awardtravel", trust=False, source_kind="flight")
        self.assertEqual(why, parse.REJECT_NEWS)


class DeparturesAndDestinations(unittest.TestCase):
    """8, 9 and 10."""

    def test_a_departure_is_not_the_destination(self):
        deal, why = build("$4495 -- From LA: 5 nights on a private Tahitian island")
        self.assertIsNone(why)
        self.assertEqual((deal.origin, deal.destination, deal.origin_is_departure),
                         ("los angeles", "papeete", True))

    def test_la_in_spanish_is_not_los_angeles(self):
        self.assertNotIn("los angeles", [k for k, _ in places.find_all(
            "From Tamarindo beaches to hot springs of Rincón de la Vieja")])
        self.assertEqual(places.find_all("Flights from LA to Tokyo")[0][0], "los angeles")
        self.assertEqual(places.find_all("Costa Rican escape")[0][0], "san jose")

    def test_city_flights_in_a_package_title_is_the_departure(self):
        deal, _why = build("$699 -- Azores weeklong trip w/car & Boston flights")
        self.assertEqual((deal.origin, deal.destination, deal.origin_is_departure),
                         ("boston", "azores", True))

    def test_a_hotel_or_cruise_from_a_city_is_there(self):
        deal, why = build("$89 & up -- Easy fall getaways from Detroit",
                          "https://www.travelzoo.com/hotels/x/")
        self.assertIsNone(why)
        self.assertEqual(deal.destination, "detroit")
        deal, why = build("$849 & up -- 7-night Baja Peninsula cruise from San Diego",
                          TZ_CRUISE)
        self.assertIsNone(why)
        self.assertEqual(deal.destination, "san diego")

    def test_flights_from_in_a_summary_is_the_departure(self):
        deal, _why = build("$6095 -- Overwater suite in South Pacific Ocean with flights",
                           summary="Flights from Los Angeles are included.")
        self.assertEqual((deal.origin, deal.origin_is_departure), ("los angeles", True))

    def test_an_itinerary_in_a_summary_is_not_a_departure(self):
        deal, _why = build("$2248 & up -- French Riviera: 1-week vacation w/air & tours",
                           summary="Experience the south of France. From Nice, Antibes, "
                                   "Cannes, Monaco and St. Tropez, admire the beaches.")
        self.assertFalse(deal.origin_is_departure)


if __name__ == "__main__":
    unittest.main()
