**Milestone 1 \- 4675 Prog. for Bus. App AI Project Proposal**

**Team Name:** Flight J2-AGNO  
**Team Members:** Allison Ye (251339668), Gloria Qi (251343995), Jamie Gao (251348283), Jibbe Hamers (251615428), Natalie Wang (251336207), Olivier Bugajski (251615427)

**Project Title:** Delay Ahead: Predicting Flight Delay Risk to Support Airline Operations and Gate Teams

**Dataset**  
2015 Flight Delays and Cancellations ([https\://www\.kaggle.com/datasets/usdot/flight-delays](https://www.kaggle.com/datasets/usdot/flight-delays)), published by the U.S. DOT Bureau of Transportation Statistics. It contains about 5.8 million U.S. domestic flights from 2015\.

Key features: date, airline, flight number, tail number, origin and destination, scheduled times, and distance.  
Limitations: Columns recorded after the flight (actual times, delay causes) will be excluded to avoid data leakage. The data has no weather information and will need to be sampled. It covers only 2015, but core delay patterns such as time-of-day congestion and knock-on delays still apply today.  
License: Public government data released under CC0: Public Domain, so it is freely available for academic use.

**Business Use Case**  
Airlines often react to delays only after they happen, causing missed connections, crew overtime, and rebooking costs. Delay Ahead scores each scheduled flight as low, medium, or high risk of arriving 15+ minutes late, which is the DOT’s standard definition of on-time performance. Planners use the scores to decide which flights get backup crews, extra turnaround time, or a spare aircraft, while gate agents use them to decide when to warn passengers and rebook tight connections.

**Target User Groups**

* Operations Planners plan crews and gates days to weeks ahead. They need a desktop dashboard showing delay risk by route, airport, and time of day.  
* Gate Agents manage one flight in the hours before departure. They need a simple mobile alert with the risk level, the main reasons, and suggested actions, such as notifying passengers with tight connections.

One shared model gives both groups consistent answers to the same question: will this flight be delayed? Planners need combined views across thousands of flights, while agents need one quick answer under time pressure, so each group needs its own interface.

**Outcome Assessment**

1. Accurate delay flags: The model should catch more real delays with fewer false alarms (higher recall and precision) than a simple rule based on each route’s past delay rate. This is tested on held-out flights. It benefits both user groups, because staff will only act on alerts they trust.  
2. Fewer missed connections: Rebookings on flagged flights, measured in a pilot at one hub airport. This benefits gate agents and passengers by lowering rebooking costs and frustration.  
3. Better on-time performance: The share of flights arriving within 15 minutes of schedule, measured during the pilot. This benefits airline leadership, because the rate is publicly reported and influences which airline customers choose.