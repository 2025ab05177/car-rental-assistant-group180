"""The five scripted use cases (UC1-UC5) used for the report, the demo video and the tests.

A step is either a user utterance (str) or a control tuple ("outage", True/False) that
toggles the simulated back-end outage.
"""
SCENARIOS = [
    {"id": "UC1", "title": "Book a sedan with details in one message (multi-turn, slot filling)",
     "steps": ["I need a sedan in Hyderabad from 18 Dec to 21 Dec", "28", "Rahul Verma", "yes"]},
    {"id": "UC2", "title": "Requested car unavailable -> alternatives -> user switches car type",
     "steps": ["Hi", "I want an SUV in Goa from 22 Dec to 26 Dec", "ok then take the MPV",
               "I'm 35, name is Priya Nair", "yes"]},
    {"id": "UC3", "title": "User correction after the summary, with an ambiguous date",
     "steps": ["I want a hatchback in Bengaluru from 7 Dec to 10 Dec", "I'm 26", "Arjun Mehta",
               "make it Friday instead", "return", "yes"]},
    {"id": "UC4", "title": "Policy question (retrieval with citations) and booking lookup, incl. not-found",
     "steps": ["Explain the deposit and late return rules for an SUV", "What is the status of CR-900001?",
               "And CR-123456?", "Do you allow pets in the car?"]},
    {"id": "UC5", "title": "Failure handling: unknown city, out-of-scope, invalid age, service outage",
     "steps": ["Book me a car in Jaipur", "Can you also book me a flight to Delhi?", "Delhi",
               "2 Jan to 5 Jan, SUV", "19", "29", "Sneha Iyer", ("outage", True), "yes", ("outage", False), "yes"]},
]
