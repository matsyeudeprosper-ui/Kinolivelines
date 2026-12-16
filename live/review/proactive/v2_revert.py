"""restore the daily ceiling raised for the v2 validation round (owner 12-16); safe to run twice"""
import json, os, time
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "robots", "kino_economy_config.json")
j = json.load(open(p, encoding="utf-8"))
o = j.pop("_v2_round_override", None)
if o:
    j.setdefault("ceilings", {})["total_usd_day"] = float(o.get("was_total_usd_day") or 80.0)
    json.dump(j, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(r"C:\Projects\KinoLab-Bridge\tests\proactive_v2\round.log", "a", encoding="utf-8").write(
        time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()) + " ceiling restored: total_usd_day %s\n" % j["ceilings"]["total_usd_day"])
