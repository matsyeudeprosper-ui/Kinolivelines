"""12-25 b: holidays, local radius, HOT priority (synthetic data only)"""
import os, sys, calendar
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots"))
import kino_geo as G
import kino_match as KM
fails = []


def ok(c, m):
    print(("ok   " if c else "FAIL ") + m)
    c or fails.append(m)


xmas = calendar.timegm((2026, 12, 25, 12, 0, 0))
plain = calendar.timegm((2026, 12, 9, 12, 0, 0))            # a Wednesday, no holiday in FR
ok(G.holiday("FR", xmas) != "", "Christmas is a holiday in FR")
ok(G.holiday("FR", plain) == "", "an ordinary Wednesday is not")
ok(G.holiday("", xmas) == "", "unknown country: never a holiday")
ok(G.next_working_day("FR", xmas) == "2026-12-28", "next working day after FR Christmas skips the weekend")
ok("FR" in G.holidays_today(xmas) and "JP" not in G.holidays_today(xmas), "holidays_today: FR yes, JP no")
ok(abs(G.km(48.8566, 2.3522, 45.764, 4.8357) - 392) < 5, "Paris-Lyon about 392 km")

paris = {"remote": "no", "country": "FR", "lat": 48.8566, "lon": 2.3522}
evry = {"remote": "no", "country": "FR", "lat": 48.6293, "lon": 2.4406}
lyon = {"remote": "no", "country": "FR", "lat": 45.764, "lon": 4.8357}
ok(KM._compatible({"read": paris}, {"read": evry}), "Paris-Evry local job (~26 km) matches")
ok(not KM._compatible({"read": paris}, {"read": lyon}), "Paris-Lyon local job beyond 40 km does not")
ok(KM._compatible({"read": paris}, {"read": dict(lyon, radius_km=500)}), "a provider who travels 500 km does")
ok(KM._compatible({"read": dict(paris, remote="yes")}, {"read": dict(lyon, remote="yes")}), "remote work ignores distance")
ok(KM._compatible({"read": {"remote": "no", "country": "FR"}}, {"read": lyon}), "unknown coordinates: never too far")
ok(not KM._compatible({"read": dict(paris, country="FR")}, {"read": dict(evry, country="BE")}), "different countries, local: no")

ok("public holiday" in KM.rest_note({"read": {"country": "FR", "remote": "no"}}, xmas), "holiday note for a local job")
ok(KM.rest_note({"read": {"country": "FR", "remote": "yes"}}, xmas) == "", "no holiday note for remote work")

now = plain
base = {"side": "demand", "state": "open", "fresh": "hot", "first": now - 60}
A = dict(base, read={"urgency": "flexible", "remote": "yes"})
B = dict(base, read={"urgency": "now", "remote": "yes"})
C = dict(base, mandate={"provider": "x"}, read={"urgency": "flexible", "remote": "yes"})
ok(KM.hot_priority(C, now) > KM.hot_priority(B, now) > KM.hot_priority(A, now), "mandate > urgency now > flexible")
night = calendar.timegm((2026, 12, 9, 2, 0, 0))              # 03:00 in Paris
L = dict(base, first=night - 60, read={"urgency": "now", "remote": "no", "country": "FR"})
R = dict(base, first=night - 60, read={"urgency": "now", "remote": "yes", "country": "FR"})
ok(KM.hot_priority(R, night) > KM.hot_priority(L, night), "at night a remote job goes before a local one")
old = dict(B, first=now - 6 * 3600)
ok(KM.hot_priority(B, now) > KM.hot_priority(old, now), "fresher first")

# 12-25 c: holiday dependency health - a broken library is visible and fail-safe
ok(G.holidays_ok()[0] is True, "python-holidays importable here: %s" % G.holidays_ok()[1])
_saved = sys.modules.get("holidays")
sys.modules["holidays"] = None                               # import now fails, as on a box without the library
G._HOL.clear(); G.HOL_ERR.clear()
hok, hwhy = G.holidays_ok()
ok(hok is False and "unavailable" in hwhy, "missing library is reported: %s" % hwhy)
ok(G.holiday("FR", xmas) == "" and G.next_working_day("FR", xmas) == "2026-12-28", "fail-safe: nobody held back, weekdays still skip")
ok("FR" in G.HOL_ERR, "the failure is kept per country (HOL_ERR)")
ok("not checked" in KM.rest_note({"read": {"country": "FR", "remote": "no"}}, xmas), "his judgement is told holidays were not checked")
import kino_demand as KD
KD.LOG = os.path.join(__import__("tempfile").mkdtemp(prefix="geo_"), "d.log")
ok("NOT known" in KD.awake_line(xmas), "the search plan is told holidays are not known")
if _saved is not None:
    sys.modules["holidays"] = _saved
else:
    del sys.modules["holidays"]
G._HOL.clear(); G.HOL_ERR.clear()
ok(G.holiday("FR", xmas) != "", "library back -> holidays back")

# 12-25 c: language is never a country
ok(G.geo_key("en", "") == "lang:en" and G.geo_key("fr", "") == "lang:fr", "no country shown -> lang bucket, not US/FR")
ok(G.geo_key("en", "FR") == "FR", "a shown country wins over the language")
ok(all(z.startswith("Europe/") for z, _ in G.zones("en", "FR")), "English post from France -> French clock only")
ok(KM._compatible({"read": {"remote": "no", "country": "FR"}}, {"read": {"remote": "no", "country": "US"}}) is False,
   "FR job and US provider (both stated) do not match locally")
ok("never its country" in KM.READ_SYS if hasattr(KM, "READ_SYS") else True, "reader prompt says language is not country")

# 12-25 c: a fresh HOT wakes the fast lane at once (file change), whatever the round timer says
KM._FAST_ST.clear(); KM._FAST_EV.clear()
KM._FAST_ST["due"] = now + 3600                              # the lane's own timer is far away
KM._FAST_ST["src"] = (1, 1)
_orig = KM._fast_src
KM._fast_src = lambda path: (2, 1)                          # kino_demand.json just changed (a new lead)
ok(KM.fast_skip("contact", now, path=os.devnull) is False, "new lead file -> the fast lane runs now, not at its timer")
ok(KM.fast_skip("contact", now, path=os.devnull) is True, "nothing new -> it waits for its timer")
KM._fast_src = _orig
fresh = dict(base, first=now - 30, read={"urgency": "unknown", "remote": "yes"})
stale = dict(base, fresh="warm", first=now - 2 * 3600, read={"urgency": "flexible", "remote": "yes"})
ok(KM.hot_priority(fresh, now) > KM.hot_priority(stale, now), "a fresh HOT goes before an older warm in the queue")
print("ALL OK" if not fails else "FAILED %d" % len(fails))
