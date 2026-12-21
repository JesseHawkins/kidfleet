"""Offline test of admin/kidpc-ctl.py (#96). Run: python3 -I ansible/tests/test_ctl.py"""
import datetime as dt
import http.server
import importlib.util
import json
import os
import pathlib
import tempfile
import threading
import time
import types

ROOT = pathlib.Path(__file__).resolve().parents[2]
tmp = tempfile.mkdtemp()
os.environ["KIDPC_CREDITS_DATA"] = os.path.join(tmp, "parents.json")
os.environ["KIDPC_CTL_STATE"] = os.path.join(tmp, "ctl-state.json")
os.environ["HAWKINS_CALENDARS"] = str(ROOT / "ansible/calendars.example")
spec = importlib.util.spec_from_file_location("ctl", ROOT / "admin" / "kidpc-ctl.py")
ctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctl)
ctl.kc.push = lambda quiet=False: print("kidpc-cleo: not reachable, the next push catches up") or 0
ctl.kc.apply_schedule_now = lambda: print("schedule: applying now (about a minute)")  # never start the real job

T = dt.date(2026, 12, 15)
assert ctl.parse("award ben 30 room cleaned", T) == ["award", "ben", "30", "room", "cleaned"]
assert ctl.parse("+15 Ada", T) == ["award", "ada", "15"]
assert ctl.parse("Sick ben", T) == ["day", "ben", "2026-12-15", "sick"]
assert ctl.parse("free all tomorrow", T) == ["day", "all", "2026-12-16", "free"]
assert ctl.parse("clear cleo 2026-12-24", T) == ["day", "cleo", "2026-12-24", "clear"]
assert ctl.parse(" status ", T) == ["status"]
assert ctl.parse("offday all snow day", T) == ["day", "all", "2026-12-15", "offday", "snow", "day"]
assert ctl.parse("sick ben tomorrow flu", T) == ["day", "ben", "2026-12-16", "sick", "flu"]
for bad in ("clear ben oops", "sick"):
    try:
        ctl.parse(bad, T)
        raise AssertionError(bad)
    except ValueError:
        pass
assert ctl.parse("no ben", T) == ["message", "ben", "Not this time. You can ask again another day."]
assert ctl.parse("No ada after dinner", T) == ["message", "ada", "after dinner"]
assert ctl.parse("+15 ben Yes to your ask.", T) == ["award", "ben", "15", "Yes", "to", "your", "ask."]
for bad in ("", "award ben", "award ben ten", "sick", "sick ben tomorow", "sick ben 12/16", "rm -rf /", "clear ben oops"):
    try:
        ctl.parse(bad, T)
    except ValueError:
        continue
    raise SystemExit("FAIL: accepted %r" % bad)

r = ctl.execute("award ben 30 room cleaned")
assert r.startswith("Done: award 30 min for ben") and "cleo off or not reachable" in r, r
assert ctl.execute("award bob 30").startswith("Not done: unknown kid"), "kid names checked"
assert ctl.execute("award ben 999").startswith("Not done: minutes must be"), "minutes checked"
assert ctl.execute("sick ada").startswith("Done: ada %s: sick" % dt.date.today().isoformat())
assert ctl.execute("; reboot").startswith("Not done: unknown command")
assert "award KID|all MINUTES" in ctl.execute("help")
d = json.load(open(os.environ["KIDPC_CREDITS_DATA"]))
assert len(d["awards"]) == 1 and d["awards"][0]["seconds"] == 1800 and d["awards"][0]["note"] == "room cleaned"

sent, real_post = [], ctl.post
ctl.post = lambda env, title, body, prio=2: sent.append((title, body))
state, now = {}, time.time()
assert ctl.handle({}, {"event": "keepalive", "id": "k1"}, state, now) is None
assert ctl.handle({}, {"event": "message", "id": "m1", "time": now - 5, "message": "+15 cleo"}, state, now).startswith("Done")
assert ctl.handle({}, {"event": "message", "id": "m1", "time": now - 5, "message": "+15 cleo"}, state, now) is None, "replay"
assert ctl.handle({}, {"event": "message", "id": "m2", "time": now - 700, "message": "+15 cleo"}, state, now) is None, "old"
assert json.load(open(os.environ["KIDPC_CTL_STATE"]))["last_id"] == "m2" and len(sent) == 1, sent
d = json.load(open(os.environ["KIDPC_CREDITS_DATA"]))
assert [a["user"] for a in d["awards"]] == ["ben", "cleo"], d["awards"]
assert ctl.execute("no cleo").startswith("Done: message for cleo")
d = json.load(open(os.environ["KIDPC_CREDITS_DATA"]))
assert d["messages"][-1]["user"] == "cleo" and "Not this time" in d["messages"][-1]["text"]
# apply N: only stored weekly-report proposals run, once, within a week
assert ctl.parse("Apply 2", T) == ["apply", 2]
assert ctl.execute("apply 1", T).startswith("Not done: no weekly report proposals")
json.dump({"week_end": "2026-12-20", "items": [{"n": 1, "text": "Half PC TIME for Art apps", "argv": [
    "sale", "--meter", "pc", "--rate", "0.5", "--match", "app=krita|pinta", "--from", "2026-12-21", "--to", "2026-12-27",
    "Half PC TIME: Art"]}], "applied": []}, open(ctl.PROPOSALS, "w"))
assert ctl.execute("apply 2", dt.date(2026, 12, 20)) == "Not done: no proposal 2 this week"
assert ctl.execute("apply 1", dt.date(2026, 12, 20)) == "Done: Half PC TIME for Art apps"
assert ctl.execute("apply 1", dt.date(2026, 12, 20)).startswith("Already applied")
assert "more than a week old" in ctl.execute("apply 1", dt.date(2027, 1, 5))
d = json.load(open(os.environ["KIDPC_CREDITS_DATA"]))
assert len(d["sales"]) == 1 and d["sales"][0]["match"] == {"app": "krita|pinta"} and d["sales"][0]["from"] == "2026-12-21", d["sales"]
try:
    ctl.parse("apply 1; rm", T)
    raise AssertionError("apply takes one number")
except ValueError:
    pass

# A note may start with a dash; argparse must not take it for an option.
r = ctl.execute("award ben 10 cleaned -room")
assert r.startswith("Done: award 10 min for ben"), r
assert ctl.execute("award -h 30").startswith("Not done: unknown kid"), "a kid name is never an option"
# A PC that refuses the push is named in the reply: it is on, so waiting does not help.
ctl.kc.push = lambda quiet=False: print("kidpc-ada: FAILED: sudo: a password is required") or 1
assert "Saved, but not sent to kidpc-ada: FAILED: sudo" in ctl.execute("award ada 5")

# The reply arrives when the command holds a character outside Latin-1 (phones type curly apostrophes).
class Ntfy(http.server.BaseHTTPRequestHandler):
    posts, gets = [], []

    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        Ntfy.posts.append(self.headers["Title"].encode("latin-1").decode())
        self.send_response(200)
        self.end_headers()

    def do_GET(self):                                        # a stream that ends at once, without an error
        Ntfy.gets.append(1)
        self.send_response(200)
        self.end_headers()


srv = http.server.HTTPServer(("127.0.0.1", 0), Ntfy)
threading.Thread(target=srv.serve_forever, daemon=True).start()
env = {"NTFY_URL": "http://127.0.0.1:%d" % srv.server_port, "NTFY_TOPIC": "kidpcs", "NTFY_CTL_TOPIC": "kidpcs-ctl",
       "NTFY_CTL_TOKEN": "t"}
ctl.post = real_post
ctl.handle(env, {"event": "message", "id": "m9", "time": now, "message": "award ada 15 Cleaned Ada\u2019s room \U0001f9f9"}, state, now)
assert Ntfy.posts == ["kidpcs-ctl: award ada 15 Cleaned Ada\u2019s room \U0001f9f9"], Ntfy.posts


# listen waits after a clean end of the stream too, and waits longer each time.
class Stop(Exception):
    pass


waits = []


def fake_sleep(s):
    waits.append(s)
    if len(waits) == 4:
        raise Stop


envfile = pathlib.Path(tmp, "ctl.env")
envfile.write_text("".join("%s=%s\n" % kv for kv in env.items()))
ctl.ENV = envfile
ctl.time = types.SimpleNamespace(sleep=fake_sleep, monotonic=time.monotonic, time=time.time)
try:
    ctl.listen()
except Stop:
    pass
assert waits == [5, 10, 20, 40] and len(Ntfy.gets) == 4, (waits, len(Ntfy.gets))
print("ctl tests: PASS")
