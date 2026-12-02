"""Pre-filled search links to well-known flight sites. No prices are shown and nothing is scraped: these are ordinary links the
user opens themselves, so FareFair is never empty even before a price API is connected. Site URL formats can change."""
from datetime import date
from functools import partial
from urllib.parse import quote, urlencode as _urlencode

urlencode = partial(_urlencode, quote_via=quote, safe="/")  # keep dd/mm/yyyy slashes readable

from app import reference as ref

CABIN = {"economy": "e", "premium_economy": "w", "business": "b", "first": "f"}


def sites(origin: str, destination: str, day: date, adults: int = 1, children: int = 0, infants: int = 0, cabin: str = "economy") -> list[dict]:
    o, d = origin.upper(), destination.upper()
    domestic = ref.is_domestic(o, d)
    ddmmyyyy, yymmdd = day.strftime("%d%m%Y"), day.strftime("%y%m%d")
    c = CABIN.get(cabin, "e")
    return [
        {"name": "Google Flights", "note": "Compares many airlines and agents",
         "url": "https://www.google.com/travel/flights?" + urlencode({"q": f"Flights from {o} to {d} on {day.isoformat()}", "curr": "INR"})},
        {"name": "MakeMyTrip", "note": "Indian travel agency",
         "url": "https://www.makemytrip.com/flight/search?" + urlencode({"itinerary": f"{o}-{d}-{day.strftime('%d/%m/%Y')}", "tripType": "O",
                                                                       "paxType": f"A-{adults}_C-{children}_I-{infants}", "intl": str(not domestic).lower(),
                                                                       "cabinClass": c.upper()})},
        {"name": "ixigo", "note": "Indian flight search",
         "url": "https://www.ixigo.com/search/result/flight?" + urlencode({"from": o, "to": d, "date": ddmmyyyy, "adults": adults, "children": children,
                                                                          "infants": infants, "class": c, "source": "Search Form"})},
        {"name": "Skyscanner", "note": "Global comparison site",
         "url": f"https://www.skyscanner.co.in/transport/flights/{quote(o.lower())}/{quote(d.lower())}/{yymmdd}/?adultsv2={adults}{('&childrenv2=' + '|'.join(['8'] * children)) if children else ''}&cabinclass={cabin.replace('_', '')}"},
        {"name": "Kayak", "note": "Global comparison site",
         "url": f"https://www.kayak.co.in/flights/{o}-{d}/{day.isoformat()}/{adults}adults" + (f"/{children}children" if children else "")},
        {"name": "Cleartrip", "note": "Indian travel agency",
         "url": "https://www.cleartrip.com/flights/results?" + urlencode({"adults": adults, "childs": children, "infants": infants, "class": cabin.title().replace("_", " "),
                                                                          "depart_date": day.strftime("%d/%m/%Y"), "from": o, "to": d, "intl": "n" if domestic else "y"})},
    ]


def aviasales_round_trip(origin: str, destination: str, out_day, ret_day, adults: int, marker: str | None) -> str:
    """Aviasales short search URL: /search/{ORIGIN}{DDMM}{DEST}{DDMM}{adults}. Opens the seller comparison with both dates filled in.
    Format is not covered by a stability guarantee, so callers must also offer the per-leg links."""
    url = f"https://www.aviasales.com/search/{origin}{out_day:%d%m}{destination}{ret_day:%d%m}{adults}"
    return url + (f"?marker={marker}" if marker else "")
