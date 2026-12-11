"""Lookup tables and demo settings for the API. Airline names follow airlines.csv."""
import csv

from delay_ahead.config import ROOT, load_config

THRESHOLD_DEFINITION = "Arrival delay >= 15 minutes"
_demo = load_config()["demo"]
REPLAY_TIME = _demo["time"]
_start = int(REPLAY_TIME.replace(":", ""))
GATE_SCOPE = {"airline": _demo["gate"]["airline"], "origin": _demo["gate"]["origin"], "window_hours": _demo["gate"]["window_hours"],
              "dep_from": _start, "dep_to": min(_start + 100 * _demo["gate"]["window_hours"], 2359)}

AIRLINES = {
    "AA": ("American Airlines Inc.", "American"), "AS": ("Alaska Airlines Inc.", "Alaska"),
    "B6": ("JetBlue Airways", "JetBlue"), "DL": ("Delta Air Lines Inc.", "Delta"),
    "EV": ("Atlantic Southeast Airlines", "Atlantic Southeast"), "F9": ("Frontier Airlines Inc.", "Frontier"),
    "HA": ("Hawaiian Airlines Inc.", "Hawaiian"), "MQ": ("American Eagle Airlines Inc.", "American Eagle"),
    "NK": ("Spirit Air Lines", "Spirit"), "OO": ("Skywest Airlines Inc.", "SkyWest"),
    "UA": ("United Air Lines Inc.", "United"), "US": ("US Airways Inc.", "US Airways"),
    "VX": ("Virgin America", "Virgin America"), "WN": ("Southwest Airlines Co.", "Southwest"),
}


def airline_name(code: str) -> str:
    """Full airline name for display, without the legal suffix: "American Airlines"."""
    return AIRLINES[code][0].removesuffix(" Inc.").removesuffix(" Co.")


AIRPORTS = {
    "ORD": "O'Hare", "LGA": "LaGuardia", "SFO": "San Francisco", "MIA": "Miami", "ATL": "Atlanta",
    "DFW": "Dallas/Fort Worth", "DEN": "Denver", "MDW": "Midway", "BOS": "Boston", "LAX": "Los Angeles",
    "GRR": "Grand Rapids", "MSP": "Minneapolis", "DCA": "Washington National", "CLT": "Charlotte",
    "PHL": "Philadelphia", "PHX": "Phoenix", "LAS": "Las Vegas", "MCO": "Orlando", "JFK": "New York JFK",
    "FLL": "Fort Lauderdale", "SEA": "Seattle", "ANC": "Anchorage", "PDX": "Portland", "DTW": "Detroit",
    "MSN": "Madison", "CHS": "Charleston", "EWR": "Newark", "RDU": "Raleigh-Durham", "IAH": "Houston Bush",
    "MSY": "New Orleans", "HNL": "Honolulu", "OGG": "Maui", "KOA": "Kona", "TUL": "Tulsa", "DSM": "Des Moines",
    "STL": "St. Louis", "BWI": "Baltimore", "DAL": "Dallas Love Field", "HOU": "Houston Hobby",
    "SBA": "Santa Barbara", "SLC": "Salt Lake City", "BOI": "Boise", "COS": "Colorado Springs",
}

# Other airports get their city name from airports.csv when the data is downloaded
_AIRPORTS_CSV = ROOT / "data" / "raw" / "airports.csv"
if _AIRPORTS_CSV.exists():
    with open(_AIRPORTS_CSV) as f:
        AIRPORTS = {r["IATA_CODE"]: r["CITY"] for r in csv.DictReader(f)} | AIRPORTS

# Busiest airports shown on the sample planner heatmap.
HEATMAP_AIRPORTS = ["ORD", "ATL", "LGA", "EWR", "DFW", "DEN", "SFO", "LAX"]
HEATMAP_HOURS = list(range(5, 24))
