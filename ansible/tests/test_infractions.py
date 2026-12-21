#!/usr/bin/env python3
"""Tests for admin/kidpc-infractions.py (#86). No network: pure functions only."""
import datetime as dt
import importlib.util
import json
import pathlib
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
spec = importlib.util.spec_from_file_location("inf", REPO / "admin/kidpc-infractions.py")
inf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inf)

text = """# header
[block]
# Portals (big ones)
# second line of the same note
poki.com
miniplay.com  # inline

# Feeds
kick.com
[block-services]
# Social
tiktok
[always]
# Gambling
stake.com
[always-services]
kik
[youtube-restricted]
moderate
[ask]
discord.com
"""
cats = inf.parse_categories(text)
assert cats == {"poki.com": ("block", "Portals"), "miniplay.com": ("block", "Portals"), "kick.com": ("block", "Feeds"),
                "tiktok": ("block-services", "Social"), "stake.com": ("always", "Gambling"),
                "kik": ("always-services", "always-services")}, cats
real = inf.parse_categories((REPO / "admin/webgames-blocklist.txt").read_text())
assert real["vpn.mozilla.org"] == ("always", "Firefox built-in VPN"), real["vpn.mozilla.org"]
assert real["melonsandbox.com"][0] == "block" and "discord.com" not in real

services = [{"id": "tiktok", "name": "TikTok", "rules": ["||tiktok.com^", "||tiktokcdn.com^", "|exact.tt^", "||x.com^$dnstype=A"]},
            {"id": "kik", "name": "Kik", "rules": ["||kik.com^"]}]
idx = inf.build_index(cats, services)
assert idx["tiktok.com"] == ("block", "Social", "TikTok") and idx["kik.com"] == ("always", "social and video apps", "Kik")
assert "exact.tt" not in idx and "x.com" not in idx

assert inf.match("www.poki.com", idx) == ("block", "Portals", "poki.com")
assert inf.match("poki.com.", idx) == ("block", "Portals", "poki.com")
assert inf.match("cdn.poki.com", idx) is None                 # embed or asset, not the site
assert inf.match("api.stake.com", idx) == ("always", "Gambling", "stake.com")   # always: any host
assert inf.match("m.tiktok.com", idx)[2] == "TikTok" and inf.match("v16.tiktokcdn.com", idx) is None
assert inf.match("example.org", idx) is None

now = dt.datetime(2026, 12, 14, 14, 0, tzinfo=dt.timezone.utc)
t = lambda m: now - dt.timedelta(minutes=m)
rows = [(t(5), "ben", "www.poki.com"), (t(4), "ben", "poki.com"), (t(3), "ben", "api.stake.com"),
        (t(3), "ada", "cdn.poki.com"), (t(2), "cleo", "www.tiktok.com")]
found, sent = inf.collect(rows, idx, {}, now)
assert [(s, n) for _, s, _, _, n in found["ben"]] == [("poki.com", 2), ("stake.com", 1)], found
assert "ada" not in found and found["cleo"][0][1] == "TikTok"
assert set(sent) == {"ben|poki.com", "ben|stake.com", "cleo|TikTok"}
again, sent2 = inf.collect(rows, idx, sent, now + dt.timedelta(minutes=30))
assert again == {}                                              # within the hour: quiet
later, _ = inf.collect(rows, idx, sent, now + dt.timedelta(minutes=61))
assert set(later) == {"ben", "cleo"}
_, old = inf.collect([], idx, {"ben|poki.com": (now - dt.timedelta(days=2)).isoformat()}, now)
assert old == {}                                                # old entries are dropped

title, prio, body = inf.message("ben", found["ben"])
assert title == "ben: blocked 2 sites" and prio == 4, (title, prio)
assert body.splitlines()[0] == "13:55 poki.com (Portals): blocked outside game time, 2 lookups", body
assert "stake.com (Gambling): blocked all hours, 1 lookup" in body and "embeds" in body.splitlines()[-1]
assert inf.message("cleo", found["cleo"])[:2] == ("cleo: blocked TikTok", 3)


# A server that does not answer keeps its time: the next run reads what it blocked in the gap.
start = now - dt.timedelta(minutes=10)
log = {"ORIGIN": [], "REPLICA": [(now - dt.timedelta(minutes=5), "ben", "stake.com", True)]}
down = {"REPLICA"}


def fetch(since, which):
    if which in down:
        raise OSError("no answer")
    return [row for row in log[which] if row[0] >= since]


rows, since, errors = inf.read_blocked(fetch, {"ORIGIN": start, "REPLICA": start}, now)
assert rows == [] and since == {"ORIGIN": now, "REPLICA": start} and len(errors) == 1, (since, errors)
down.clear()
rows, since, errors = inf.read_blocked(fetch, since, now + dt.timedelta(minutes=2))
assert [r[2] for r in rows] == ["stake.com"] and not errors and len(set(since.values())) == 1, rows

# The state file: none, the older form, and a broken one.
inf.STATE_FILE = pathlib.Path(tempfile.mkdtemp()) / "state.json"
assert inf.load_state(now) == {"since": {"ORIGIN": now, "REPLICA": now}, "sent": {}}
inf.STATE_FILE.write_text(json.dumps({"since": start.isoformat(), "sent": {"ben|x": start.isoformat()}}))
assert inf.load_state(now) == {"since": {"ORIGIN": start, "REPLICA": start}, "sent": {"ben|x": start.isoformat()}}
for broken in ('{"since": "20', "[]", '{"since": 5}'):
    inf.STATE_FILE.write_text(broken)
    assert inf.load_state(now)["since"]["ORIGIN"] == now, broken

print("infractions: PASS")
