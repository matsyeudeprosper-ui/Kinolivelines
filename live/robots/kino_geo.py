"""kino_geo - where a request or a market is in the world, and what time it is there.

12-25 (ChatGPT PM, global matchmaking: "physical jobs prioritize local activity using IANA zones ... retain exploration
everywhere"; the search plan only heard "it is HH:MM UTC" once every 6 h). Reference data, not word matching: a language or
a country maps to the IANA time zones where its people live (rough population weights), zoneinfo does the clocks and DST.

  zones(lang, country)        -> [(iana_zone, weight)]   (country wins when known; [] = unknown geography)
  local_hour(zone, now)       -> 0..23 at that place, DST included
  awake(lang, country, now)   -> 0..1 share of those people in their active hours (08:00-22:59 local)
  geo_key(lang, country)      -> country code, else "lang:xx", else "unknown"
  holiday(country, now)       -> the public holiday's name at that place today (its own date), else ""
  holidays_today(now)         -> {country: name} for the countries above that rest today
  next_working_day(country, now) -> "YYYY-MM-DD", the next local day that is no weekend and no public holiday
  km(lat1, lon1, lat2, lon2)  -> great-circle distance (local radius)

12-25 b (owner/GPT "holidays, local radius, HOT priority"): holidays come from the python-holidays reference tables (local
date in the country's main zone); without the library every day is a working day (never an error).
"""
import time
from zoneinfo import ZoneInfo

ACTIVE = range(8, 23)          # 08:00-22:59 local: when people post and answer

# country -> zones (weights ~ population share); multi-zone countries split
COUNTRY = {
    "US": [("America/New_York", 0.47), ("America/Chicago", 0.29), ("America/Denver", 0.07), ("America/Los_Angeles", 0.17)],
    "CA": [("America/Toronto", 0.62), ("America/Winnipeg", 0.07), ("America/Edmonton", 0.13), ("America/Vancouver", 0.14),
           ("America/Halifax", 0.04)],
    "MX": [("America/Mexico_City", 0.8), ("America/Tijuana", 0.1), ("America/Hermosillo", 0.1)],
    "BR": [("America/Sao_Paulo", 0.9), ("America/Manaus", 0.1)],
    "AU": [("Australia/Sydney", 0.58), ("Australia/Brisbane", 0.2), ("Australia/Perth", 0.11), ("Australia/Adelaide", 0.11)],
    "RU": [("Europe/Moscow", 0.7), ("Asia/Yekaterinburg", 0.12), ("Asia/Novosibirsk", 0.1), ("Asia/Vladivostok", 0.08)],
    "ID": [("Asia/Jakarta", 0.8), ("Asia/Makassar", 0.15), ("Asia/Jayapura", 0.05)],
    "GB": [("Europe/London", 1)], "IE": [("Europe/Dublin", 1)], "FR": [("Europe/Paris", 1)], "DE": [("Europe/Berlin", 1)],
    "ES": [("Europe/Madrid", 1)], "PT": [("Europe/Lisbon", 1)], "IT": [("Europe/Rome", 1)], "NL": [("Europe/Amsterdam", 1)],
    "BE": [("Europe/Brussels", 1)], "CH": [("Europe/Zurich", 1)], "AT": [("Europe/Vienna", 1)], "PL": [("Europe/Warsaw", 1)],
    "SE": [("Europe/Stockholm", 1)], "NO": [("Europe/Oslo", 1)], "DK": [("Europe/Copenhagen", 1)], "FI": [("Europe/Helsinki", 1)],
    "GR": [("Europe/Athens", 1)], "RO": [("Europe/Bucharest", 1)], "TR": [("Europe/Istanbul", 1)], "UA": [("Europe/Kyiv", 1)],
    "CZ": [("Europe/Prague", 1)], "HU": [("Europe/Budapest", 1)], "LU": [("Europe/Luxembourg", 1)],
    "MA": [("Africa/Casablanca", 1)], "DZ": [("Africa/Algiers", 1)], "TN": [("Africa/Tunis", 1)], "EG": [("Africa/Cairo", 1)],
    "SN": [("Africa/Dakar", 1)], "CI": [("Africa/Abidjan", 1)], "CM": [("Africa/Douala", 1)], "GA": [("Africa/Libreville", 1)],
    "CD": [("Africa/Kinshasa", 0.7), ("Africa/Lubumbashi", 0.3)], "NG": [("Africa/Lagos", 1)], "GH": [("Africa/Accra", 1)],
    "KE": [("Africa/Nairobi", 1)], "UG": [("Africa/Kampala", 1)], "TZ": [("Africa/Dar_es_Salaam", 1)], "ZA": [("Africa/Johannesburg", 1)],
    "AE": [("Asia/Dubai", 1)], "SA": [("Asia/Riyadh", 1)], "IL": [("Asia/Jerusalem", 1)], "IN": [("Asia/Kolkata", 1)],
    "PK": [("Asia/Karachi", 1)], "BD": [("Asia/Dhaka", 1)], "LK": [("Asia/Colombo", 1)], "NP": [("Asia/Kathmandu", 1)],
    "TH": [("Asia/Bangkok", 1)], "VN": [("Asia/Ho_Chi_Minh", 1)], "MY": [("Asia/Kuala_Lumpur", 1)], "SG": [("Asia/Singapore", 1)],
    "PH": [("Asia/Manila", 1)], "CN": [("Asia/Shanghai", 1)], "HK": [("Asia/Hong_Kong", 1)], "TW": [("Asia/Taipei", 1)],
    "JP": [("Asia/Tokyo", 1)], "KR": [("Asia/Seoul", 1)], "NZ": [("Pacific/Auckland", 1)],
    "AR": [("America/Argentina/Buenos_Aires", 1)], "CL": [("America/Santiago", 1)], "CO": [("America/Bogota", 1)],
    "PE": [("America/Lima", 1)], "VE": [("America/Caracas", 1)], "HT": [("America/Port-au-Prince", 1)],
}

# language -> where its speakers live (country, weight); used only when the country is not shown
LANG = {
    "en": [("US", 0.55), ("GB", 0.12), ("IN", 0.1), ("CA", 0.06), ("AU", 0.05), ("NG", 0.05), ("PH", 0.04), ("ZA", 0.03)],
    "fr": [("FR", 0.55), ("CA", 0.08), ("BE", 0.05), ("CH", 0.03), ("CI", 0.07), ("SN", 0.05), ("CM", 0.07), ("CD", 0.07), ("MA", 0.03)],
    "es": [("MX", 0.3), ("ES", 0.12), ("CO", 0.12), ("AR", 0.11), ("US", 0.12), ("PE", 0.08), ("VE", 0.07), ("CL", 0.08)],
    "pt": [("BR", 0.9), ("PT", 0.1)], "de": [("DE", 0.8), ("AT", 0.1), ("CH", 0.1)], "it": [("IT", 1)], "nl": [("NL", 0.7), ("BE", 0.3)],
    "ja": [("JP", 1)], "ko": [("KR", 1)], "zh": [("CN", 0.85), ("TW", 0.1), ("HK", 0.05)], "ru": [("RU", 0.85), ("UA", 0.15)],
    "uk": [("UA", 1)], "pl": [("PL", 1)], "tr": [("TR", 1)], "ar": [("EG", 0.3), ("SA", 0.2), ("MA", 0.15), ("DZ", 0.15), ("AE", 0.2)],
    "hi": [("IN", 1)], "bn": [("BD", 1)], "ur": [("PK", 1)], "id": [("ID", 1)], "ms": [("MY", 1)], "th": [("TH", 1)],
    "vi": [("VN", 1)], "tl": [("PH", 1)], "sv": [("SE", 1)], "no": [("NO", 1)], "nb": [("NO", 1)], "da": [("DK", 1)],
    "fi": [("FI", 1)], "el": [("GR", 1)], "ro": [("RO", 1)], "cs": [("CZ", 1)], "hu": [("HU", 1)], "he": [("IL", 1)],
    "sw": [("KE", 0.5), ("TZ", 0.5)], "ca": [("ES", 1)], "eu": [("ES", 1)], "gl": [("ES", 1)],
}


def zones(lang="", country=""):
    c = str(country or "").upper()[:2]
    if c in COUNTRY:
        return list(COUNTRY[c])
    lg = str(lang or "").lower().split("-")[0][:3]
    out = []
    for cc, w in LANG.get(lg, []):
        out += [(z, w * zw) for z, zw in COUNTRY.get(cc, [])]
    return out


def local_hour(zone, now=None):
    import datetime
    return datetime.datetime.fromtimestamp(now or time.time(), ZoneInfo(zone)).hour


def awake(lang="", country="", now=None):
    """share of the people behind this language/country in their active hours; None = unknown geography"""
    Z = zones(lang, country)
    if not Z:
        return None
    tot = sum(w for _, w in Z) or 1.0
    return sum(w for z, w in Z if local_hour(z, now) in ACTIVE) / tot


def main_zone(lang="", country=""):
    Z = zones(lang, country)
    return max(Z, key=lambda x: x[1])[0] if Z else ""


def geo_key(lang="", country=""):
    c = str(country or "").upper()[:2]
    if c:
        return c
    lg = str(lang or "").lower().split("-")[0][:3]
    return ("lang:" + lg) if lg in LANG else "unknown"


def _local_date(country, now=None):
    import datetime
    z = main_zone("", country) or "UTC"
    return datetime.datetime.fromtimestamp(now or time.time(), ZoneInfo(z)).date()


_HOL = {}
HOL_ERR = {}         # 12-25 c (GPT acceptance: "holiday dependency health"): why holiday data is missing - shown, never silent


def holidays_ok():
    """-> (True, version) | (False, why): is the python-holidays library usable here. Fail-safe either way: no data =
    nobody is treated as resting (no job is held back), and the gap is said aloud by whoever reads it"""
    try:
        import holidays as _h
        return True, "holidays %s" % getattr(_h, "__version__", "?")
    except Exception as e:
        return False, "holiday data unavailable (python-holidays: %s)" % str(e)[:80]


def _table(country):
    c = str(country or "").upper()[:2]
    if c not in _HOL:
        try:
            import holidays as _h
            _HOL[c] = _h.country_holidays(c, language="en_US") if c else None
        except Exception as e1:
            try:
                import holidays as _h
                _HOL[c] = _h.country_holidays(c)
            except Exception as e2:
                _HOL[c] = None
                if c:
                    HOL_ERR[c] = "%s / %s" % (str(e1)[:60], str(e2)[:60])
    return _HOL[c]


def holiday(country, now=None):
    t = _table(country)
    if t is None:
        return ""
    try:
        return str(t.get(_local_date(country, now)) or "")
    except Exception:
        return ""


def holidays_today(now=None):
    out = {}
    for c in COUNTRY:
        h = holiday(c, now)
        if h:
            out[c] = h
    return out


def next_working_day(country, now=None):
    import datetime
    d = _local_date(country, now)
    t = _table(country)
    for _ in range(14):
        d = d + datetime.timedelta(days=1)
        if d.weekday() < 5 and not (t is not None and d in t):
            return d.isoformat()
    return d.isoformat()


def km(lat1, lon1, lat2, lon2):
    import math
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp, dl = p2 - p1, math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(a)))
