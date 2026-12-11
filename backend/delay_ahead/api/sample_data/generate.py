"""Generate the sample flight file used until the trained model is plugged in.

Every field uses the column names from the Kaggle 2015 DOT flights.csv
(https://www.kaggle.com/datasets/usdot/flight-delays). Two engineered fields are
added: LEG_OF_DAY (the aircraft's trip number that day, from TAIL_NUMBER) and
ROUTE_DELAY_RATE (share of training flights on this route that arrived 15+ min late).

`sample_contributions` are SHAP-style values in probability points for the
reference date, Thu 17 Dec 2015. MONTH and DAY_OF_WEEK are added by the scorer.

Run:  python -m delay_ahead.api.sample_data.generate
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "sample_flights.json"
KEYS = ["DEP_HOUR", "ORIGIN_VOLUME", "DEST_VOLUME", "LEG_OF_DAY", "ROUTE_RATE", "AIRLINE", "DISTANCE"]

# Hand-tuned flights shown in the design reviews (keep the numbers stable).
# airline, flight, origin, dest, dep, arr, sched_min, distance, tail, leg, route_rate, contributions
HAND = [
    ("AA", 1482, "ORD", "LGA", 1845, 2200, 135, 733, "N842AA", 4, 0.31, [0.16, 0.11, 0.03, 0.09, 0.04, 0, -0.01]),
    ("UA", 905, "ORD", "SFO", 1915, 2150, 275, 1846, "N437UA", 3, 0.29, [0.17, 0.10, 0.02, 0.06, 0.03, 0, -0.03]),
    ("AA", 3304, "ORD", "MIA", 2030, 30, 180, 1197, "N3FKAA", 5, 0.52, [0.12, 0.06, 0.01, 0.08, 0.07, -0.01, -0.01]),
    ("DL", 2210, "ATL", "ORD", 1705, 1810, 125, 606, "N953DL", 3, 0.27, [0.09, 0.03, 0.08, 0.04, 0.02, -0.03, 0]),
    ("AA", 377, "ORD", "DFW", 1710, 1940, 150, 802, "N4XCAA", 2, 0.24, [0.09, 0.08, 0.01, 0.01, 0.01, 0, -0.02]),
    ("WN", 1120, "DEN", "MDW", 1450, 1805, 135, 895, "N8605E", 4, 0.22, [0.04, 0.03, 0.02, 0.06, 0, -0.02, -0.01]),
    ("OO", 4410, "ORD", "GRR", 1625, 1830, 65, 137, "N441SY", 5, 0.21, [0.05, 0.05, -0.02, 0.07, 0, -0.03, -0.02]),
    ("AA", 640, "ORD", "BOS", 1950, 2310, 140, 867, "N573AA", 2, 0.26, [0.07, 0.03, -0.01, -0.02, 0, 0, -0.02]),
    ("AA", 58, "ORD", "LAX", 2035, 2300, 265, 1744, "N119AN", 1, 0.20, [0.07, 0.02, -0.01, -0.07, -0.01, 0, -0.04]),
    ("DL", 1801, "MSP", "ORD", 720, 900, 100, 334, "N370NB", 1, 0.18, [-0.09, -0.01, 0.02, -0.05, -0.01, 0, 0]),
    ("AA", 712, "ORD", "DCA", 655, 955, 120, 612, "N4YMAA", 1, 0.16, [-0.11, -0.01, 0, -0.05, -0.02, 0, 0.02]),
]

# airline, origin, dest, distance, sched_min, tz_shift_hours, dep, leg, flight
GEN = [
    ("US", "CLT", "PHL", 449, 100, 0, 1730, 3, 1872), ("US", "PHL", "BOS", 280, 85, 0, 1915, 4, 2041),
    ("US", "CLT", "DCA", 331, 80, 0, 815, 1, 1784), ("US", "PHX", "LAX", 370, 85, -1, 1320, 2, 603),
    ("F9", "DEN", "LAS", 628, 115, -1, 1810, 3, 1237), ("F9", "DEN", "MCO", 1546, 230, 2, 705, 1, 766),
    ("F9", "DEN", "ORD", 888, 145, 1, 1545, 2, 1340), ("F9", "DEN", "PHX", 602, 110, 0, 2105, 4, 429),
    ("B6", "JFK", "BOS", 187, 75, 0, 1955, 4, 1018), ("B6", "JFK", "FLL", 1069, 185, 0, 830, 1, 401),
    ("B6", "BOS", "MCO", 1121, 190, 0, 1240, 2, 1153), ("B6", "JFK", "LAX", 2475, 380, -3, 1730, 2, 323),
    ("AS", "SEA", "LAX", 954, 165, 0, 1010, 1, 474), ("AS", "SEA", "ANC", 1448, 215, -1, 1925, 3, 97),
    ("AS", "SEA", "SFO", 679, 130, 0, 1600, 3, 320), ("AS", "SEA", "PDX", 129, 55, 0, 615, 1, 2350),
    ("NK", "FLL", "ATL", 581, 120, 0, 1350, 2, 436), ("NK", "LAS", "ORD", 1514, 215, 2, 2255, 3, 618),
    ("NK", "DTW", "FLL", 1127, 180, 0, 1720, 3, 353), ("NK", "FLL", "LGA", 1076, 175, 0, 1845, 4, 230),
    ("EV", "ORD", "MSN", 108, 55, 0, 1830, 5, 4512), ("EV", "ATL", "CHS", 259, 75, 0, 1105, 2, 5219),
    ("EV", "EWR", "RDU", 416, 95, 0, 1740, 4, 4185), ("EV", "IAH", "MSY", 305, 75, 0, 705, 1, 4321),
    ("HA", "HNL", "OGG", 100, 40, 0, 700, 1, 122), ("HA", "HNL", "LAX", 2556, 330, 2, 1415, 1, 2),
    ("HA", "OGG", "HNL", 100, 40, 0, 1735, 4, 295), ("HA", "HNL", "KOA", 163, 45, 0, 1210, 2, 356),
    ("MQ", "DFW", "TUL", 237, 65, 0, 2010, 4, 3241), ("MQ", "ORD", "DSM", 299, 80, 0, 1650, 3, 3517),
    ("MQ", "ORD", "STL", 258, 70, 0, 940, 1, 3412), ("MQ", "LGA", "RDU", 431, 100, 0, 1525, 2, 3101),
    ("VX", "SFO", "LAX", 337, 85, 0, 1700, 3, 928), ("VX", "SFO", "JFK", 2586, 330, 3, 800, 1, 12),
    ("VX", "LAX", "SFO", 337, 85, 0, 2140, 4, 939), ("VX", "SFO", "SEA", 679, 125, 0, 1225, 2, 752),
    ("UA", "EWR", "SFO", 2565, 390, -3, 1835, 2, 1615), ("UA", "DEN", "SFO", 967, 165, -1, 1205, 2, 488),
    ("UA", "IAH", "EWR", 1400, 205, 1, 610, 1, 1080), ("UA", "ORD", "DEN", 888, 160, -1, 1730, 3, 1209),
    ("DL", "ATL", "LGA", 762, 140, 0, 1900, 3, 1530), ("DL", "ATL", "MCO", 404, 90, 0, 920, 1, 1885),
    ("DL", "DTW", "ATL", 594, 120, 0, 1535, 2, 1123), ("DL", "MSP", "DTW", 528, 105, 1, 1300, 2, 2312),
    ("DL", "JFK", "LAX", 2475, 385, -3, 700, 1, 423),
    ("AA", "DFW", "LAX", 1235, 210, -2, 1655, 3, 2410), ("AA", "MIA", "LGA", 1096, 185, 0, 1820, 3, 1066),
    ("AA", "ORD", "PHX", 1440, 235, -1, 1720, 2, 1295),
    ("WN", "MDW", "BWI", 611, 110, 1, 1810, 4, 2135), ("WN", "LAS", "PHX", 255, 65, 1, 1345, 3, 1609),
    ("WN", "DAL", "HOU", 239, 65, 0, 730, 1, 1), ("WN", "BWI", "ATL", 577, 115, 0, 2015, 5, 3720),
    ("OO", "SFO", "SBA", 262, 75, 0, 1440, 3, 5402), ("OO", "SLC", "BOI", 291, 70, 0, 2120, 4, 4613),
    ("OO", "DEN", "COS", 72, 45, 0, 1000, 2, 5650),
]
BUSY = {"ORD": .08, "ATL": .06, "LGA": .09, "EWR": .09, "JFK": .07, "SFO": .07, "DFW": .05, "DEN": .05, "BOS": .04,
        "MIA": .04, "LAX": .05, "MDW": .03, "PHL": .04, "CLT": .03, "FLL": .03, "MCO": .02, "LAS": .02, "DCA": .02,
        "DTW": .02, "BWI": .02, "IAH": .03, "SEA": .01, "PHX": .01, "MSP": .01}
AIR = {"NK": .04, "B6": .03, "F9": .03, "VX": .02, "EV": .02, "MQ": .01, "WN": .01, "UA": 0, "AA": 0, "OO": 0,
       "US": -.01, "DL": -.03, "AS": -.04, "HA": -.07}
TAIL_SUFFIX = {"US": "US", "F9": "FR", "B6": "JB", "AS": "AS", "NK": "NK", "EV": "EV", "HA": "HA", "MQ": "AE",
               "VX": "VA", "UA": "UA", "DL": "DN", "AA": "AA", "WN": "WN", "OO": "SK"}
MONTH_DOW_AT_REFERENCE = 0.07  # December +0.04, Thursday +0.03
BASE_RATE = 0.19


def dep_effect(hour: int) -> float:
    if hour < 9:
        return -0.09 + (hour - 6) * 0.01
    if hour < 12:
        return -0.03
    if hour < 17:
        return 0.03 + (hour - 12) * 0.01
    if hour < 21:
        return 0.10 + (hour - 17) * 0.02
    return 0.08


def record(al, fn, org, dst, dep, arr, sched, dist, tail, leg, route_rate, contrib):
    return {
        "id": f"{al}{fn}",
        "AIRLINE": al, "FLIGHT_NUMBER": fn, "TAIL_NUMBER": tail,
        "ORIGIN_AIRPORT": org, "DESTINATION_AIRPORT": dst,
        "SCHEDULED_DEPARTURE": dep, "SCHEDULED_ARRIVAL": arr, "SCHEDULED_TIME": sched, "DISTANCE": dist,
        "LEG_OF_DAY": leg, "ROUTE_DELAY_RATE": route_rate,
        "sample_contributions": {k: round(v, 2) for k, v in zip(KEYS, contrib)},
    }


def main() -> None:
    rows = [record(*h) for h in HAND]
    for al, org, dst, dist, sched, tzh, dep, leg, fn in GEN:
        hour = dep // 100
        busy = lambda code: BUSY.get(code, -0.02)  # noqa: E731
        route_rate = round(min(.55, max(.08, .14 + busy(org) * .8 + busy(dst) * .5 + AIR[al] * .8 + ((fn * 7) % 5 - 2) * .01)), 2)
        c = [round(dep_effect(hour), 2), round(busy(org) * (1 if hour >= 15 else 0.5), 2), round(busy(dst) * 0.5, 2),
             round((leg - 2) * 0.03, 2), round((route_rate - BASE_RATE) * 0.5, 2), AIR[al],
             -0.03 if dist > 1500 else (0.01 if dist < 300 else -0.01)]
        p = BASE_RATE + MONTH_DOW_AT_REFERENCE + sum(c)
        c[0] = round(c[0] + min(0.9, max(0.04, p)) - p, 2)  # keep the probability inside 4–90%
        dep_min = (dep // 100) * 60 + dep % 100
        arr_min = (dep_min + sched + tzh * 60) % 1440
        tail = "N%d%s" % ((fn * 37) % 900 + 100, TAIL_SUFFIX[al])
        rows.append(record(al, fn, org, dst, dep, (arr_min // 60) * 100 + arr_min % 60, sched, dist, tail, leg, route_rate, c))
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), "duplicate flight ids"
    OUT.write_text(json.dumps(rows, indent=1))
    print(f"wrote {len(rows)} flights to {OUT}")


if __name__ == "__main__":
    main()
