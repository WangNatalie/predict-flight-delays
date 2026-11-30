"""Lookup tables and demo settings for the API. Airline names follow airlines.csv."""
from datetime import date

THRESHOLD_DEFINITION = "Arrival delay >= 15 minutes"
REPLAY_DATE = date(2015, 12, 17)  # "today" in the demo (a Thursday)
REPLAY_TIME = "16:40"
# The DOT data has no gate numbers, so the gate agent sees one airline at one origin airport.
GATE_SCOPE = {"airline": "AA", "origin": "ORD", "dep_from": 1640, "dep_to": 2040}

AIRLINES = {
    "AA": ("American Airlines Inc.", "American"), "AS": ("Alaska Airlines Inc.", "Alaska"),
    "B6": ("JetBlue Airways", "JetBlue"), "DL": ("Delta Air Lines Inc.", "Delta"),
    "EV": ("Atlantic Southeast Airlines", "Atlantic Southeast"), "F9": ("Frontier Airlines Inc.", "Frontier"),
    "HA": ("Hawaiian Airlines Inc.", "Hawaiian"), "MQ": ("American Eagle Airlines Inc.", "American Eagle"),
    "NK": ("Spirit Air Lines", "Spirit"), "OO": ("Skywest Airlines Inc.", "SkyWest"),
    "UA": ("United Air Lines Inc.", "United"), "US": ("US Airways Inc.", "US Airways"),
    "VX": ("Virgin America", "Virgin America"), "WN": ("Southwest Airlines Co.", "Southwest"),
}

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

# Busiest airports shown on the planner heatmap.
HEATMAP_AIRPORTS = ["ORD", "ATL", "LGA", "EWR", "DFW", "DEN", "SFO", "LAX"]
HEATMAP_HOURS = list(range(5, 24))
