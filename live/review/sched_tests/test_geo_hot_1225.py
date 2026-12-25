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
print("ALL OK" if not fails else "FAILED %d" % len(fails))
