"""Offline test of files/hawkins-credits.py (#93). Run: python3 -I ansible/tests/test_credits.py

Covers the QA scenarios in docs/credits-design.md section 7 that do not need a PC:
1 game costs FUN and PC 1:1, 2 YouTube focused vs background, 3 sale on a creative app,
4 save grace once a day, 6 awards to the bank, 7 daily FUN max, 8 sick day for one kid,
9 holiday for all, 12 ledger survives a restart, penalties off by default, fail closed.
"""
import datetime as dt
import glob
import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hc", ROOT / "files" / "hawkins-credits.py")
hc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc)

H = 3600
SCHOOL_WIN = {"1": "1615-1930", "2": "1615-1930", "3": "1415-1930", "4": "1615-1930", "5": "1615-1930",
              "6": "0930-1930", "7": "0930-1930"}
CONF = {
    "mode": "enforce", "users": ["ben"], "grace": 120, "bank_max": 3 * H, "penalties_enabled": False,
    "rules": {"school": {"fun_base": 1 * H, "fun_max": 2 * H, "pc_cap": 4 * H, "fun_window": SCHOOL_WIN,
                         "pc_hours": "0730-2000"},
              "offday": {"fun_base": 3 * H, "fun_max": 4 * H, "pc_cap": 6 * H, "fun_window": "0930-1930",
                         "pc_hours": "0830-2000"}},
    "fun_titles": [r" - YouTube( — Mozilla Firefox)?$", r"(?i)\b(poki|crazygames|miniplay)\b"],
    "browser_apps": ["org.mozilla.firefox"],
    "games": [{"mask": ".*reaper SteamLaunch AppId=.*", "name": "Steam games"}],
}
TUE = dt.date(2026, 12, 15)
SAT = dt.date(2026, 12, 19)
FF = "org.mozilla.firefox"
YT = "Cool video - YouTube — Mozilla Firefox"


def check(cond, msg):
    if not cond:
        raise SystemExit("FAIL: " + msg)


# --- time parsing ---
check(hc.window("1615-1930") == (975, 1170) and hc.window(None) is None, "window")
for bad in ("1930-1615", "16:15-19:30", "2500-2600"):
    try:
        hc.window(bad)
    except ValueError:
        continue
    raise SystemExit("FAIL: not rejected " + bad)

# --- calendar: scenarios 8 and 9 ---
inp = {"offdays": {"2026-12-25": "Christmas"}, "user_days": {"ben": {"2026-12-15": {"kind": "sick", "note": "flu"}}},
       "days": {"2026-12-16": "free"}}
check(hc.day_kind(TUE, "ben", inp) == ("offday", "sick day flu"), "sick day gives weekend rules to ben")
check(hc.day_kind(TUE, "ada", inp)[0] == "school", "sick day is for ben only")
check(hc.day_kind(dt.date(2026, 12, 25), "ada", inp) == ("offday", "Christmas"), "holiday for all")
check(hc.day_kind(SAT, "ada", {})[0] == "offday", "weekend")
check(hc.day_kind(dt.date(2026, 12, 16), "ada", inp)[0] == "free", "free day for all")

r_school = hc.day_rules(CONF, "school", 2)
r_wed = hc.day_rules(CONF, "school", 3)
r_off = hc.day_rules(CONF, "offday", 6)
r_free = hc.day_rules(CONF, "free", 6)
check(r_school["fun_window"] == (975, 1170) and r_wed["fun_window"] == (855, 1170), "school windows by weekday")
check(r_off["fun_base"] == 3 * H and r_off["pc_cap"] == 6 * H and r_off["pc_hours"] == (510, 1200), "offday rules")
check(r_free["fun_base"] >= 86400 and r_free["fun_window"] == (570, 1170), "free day: no FUN limit, window holds")

# --- ledger: base, bank, daily max (scenarios 6 and 7) ---
led = hc.new_ledger("2026-12-15", "school", "")
bank = {"balance": 0.0, "seen": []}
check(hc.fun_left(led, bank, r_school) == H, "base 1 h on a school day")
ev = hc.apply_awards(bank, "ben", {"awards": [{"id": "a1", "user": "ben", "seconds": 1800, "by": "Dad"},
                                               {"id": "a2", "user": "ada", "seconds": 600}]}, False, 3 * H)
check(bank["balance"] == 1800 and len(ev) == 1 and ev[0]["by"] == "Dad", "award to ben only")
hc.apply_awards(bank, "ben", {"awards": [{"id": "a1", "user": "ben", "seconds": 1800}]}, False, 3 * H)
check(bank["balance"] == 1800, "an award id counts once")
check(hc.fun_left(led, bank, r_school) == H + 1800, "bank adds to today")
hc.apply_awards(bank, "ben", {"awards": [{"id": "a3", "user": "ben", "seconds": 4 * H}]}, False, 3 * H)
check(bank["balance"] == 3 * H, "bank limit 3 h")
check(hc.fun_left(led, bank, r_school) == 2 * H, "daily max 2 h on a school day, even with a full bank")
hc.charge(led, bank, r_school, 90 * 60, 90 * 60)
check(led["base_used"] == H and led["bank_used"] == 1800 and bank["balance"] == 3 * H - 1800, "base first, then bank")
check(hc.fun_left(led, bank, r_school) == 1800, "30 min left")
hc.charge(led, bank, r_school, 2400, 2400)
check(hc.fun_left(led, bank, r_school) == 0 and led["over"] == 600 and bank["balance"] == 3 * H - 3600, "over the max")

# penalties: ignored while off, never applied later
b2 = {"balance": 600.0, "seen": []}
ev = hc.apply_awards(b2, "ben", {"penalties": [{"id": "p1", "user": "ben", "seconds": 900}]}, False, 3 * H)
check(b2["balance"] == 600 and ev[0]["event"] == "penalty_ignored", "penalty off")
hc.apply_awards(b2, "ben", {"penalties": [{"id": "p1", "user": "ben", "seconds": 900}]}, True, 3 * H)
check(b2["balance"] == 600, "an ignored penalty is not applied when switched on later")
hc.apply_awards(b2, "ben", {"penalties": [{"id": "p2", "user": "ben", "seconds": 900}]}, True, 3 * H)
check(b2["balance"] == -300 and hc.fun_left(hc.new_ledger("x", "school", ""), b2, r_school) == H - 300,
      "penalty on: debt cuts the base")

# --- classification: scenarios 1, 2, 3 and fail closed ---
sales = [{"id": "s1", "meter": "pc", "rate": 0.5, "match": {"app": "sweethome3d"}, "from": "2026-12-14", "to": "2026-12-20"},
         {"id": "s2", "meter": "fun", "rate": 0.75, "match": {"game": "steam:427520"}, "users": ["ben"]}]
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, ["steam:570"], [], True, False, True)
check(c["fun"] == 30 and c["pc"] == 30, "game: FUN and PC 1:1 (scenario 1)")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, ["steam:427520"], [], True, False, True)
check(c["fun"] == 22.5, "game on sale at 75%")
c = hc.classify(CONF, sales, "ada", "2026-12-15", 30, ["steam:427520"], [], True, False, True)
check(c["fun"] == 30, "sale for ben only")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, [], [(FF, YT, 30)], True, True, True)
check(c["fun"] == 30 and c["pc"] == 30 and "web:YouTube" in c["items"], "YouTube focused costs FUN (scenario 2)")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, [], [("org.kde.kate", "story.txt", 30)], True, True, True)
check(c["fun"] == 0 and c["pc"] == 30, "YouTube open but not focused: PC only")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, [], [("sweethome3d", "house", 30)], True, False, True)
check(c["fun"] == 0 and c["pc"] == 15, "creative app on sale: half PC TIME (scenario 3)")
c = hc.classify(CONF, sales, "ben", "2026-12-21", 30, [], [("sweethome3d", "house", 30)], True, False, True)
check(c["pc"] == 30, "sale ended")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, [], [(FF, "MELON SANDBOX free online game on Miniplay.com — Mozilla Firefox", 20)], True, True, True)
check(c["fun"] == 20, "web game site counts as FUN")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, [], [], False, True, True)
check(c["fun"] == 30 and c["pc"] == 30, "awatcher down + browser open: fail closed")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, [], [], False, False, True)
check(c["fun"] == 0 and c["pc"] == 30, "awatcher down, no browser: PC only")
c = hc.classify(CONF, sales, "ben", "2026-12-15", 30, ["steam:570"], [], True, False, False)
check(c["fun"] == 30, "a running game costs FUN when the session is locked or switched away")

# focus minus AFK
f = hc.focus_seconds([(0, 20, {"app": FF, "title": YT}), (20, 40, {"app": "kate", "title": "x"})],
                     [(10, 15, {"status": "afk"})], 0, 30)
check(f == [(FF, YT, 15), ("kate", "x", 10)], "focus minus AFK: %r" % f)

# --- Timekpr targets and the save grace (scenario 4) ---
def at(h, m, day=TUE):
    return dt.datetime.combine(day, dt.time(h, m)).astimezone()


led = hc.new_ledger("2026-12-15", "school", "")
bank = {"balance": 0.0}
play, tleft, g = hc.targets(at(12, 0), r_school, led, bank, False, 120)
check(play == 0 and tleft == 4 * H and not g, "outside the window: no games")
play, tleft, g = hc.targets(at(16, 30), r_school, led, bank, True, 120)
check(play == H + 120 and not g, "inside: FUN left plus grace (%d)" % play)
play, _, _ = hc.targets(at(19, 20), r_school, led, bank, True, 120)
check(play == 600, "capped at the window end")
hc.charge(led, bank, r_school, H, H)
play, _, g = hc.targets(at(17, 0), r_school, led, bank, True, 120)
check(play == 120 and g and led["grace_until"], "FUN 0 with a game: grace starts")
play, _, g = hc.targets(at(17, 1), r_school, led, bank, True, 120)
check(play == 60 and not g, "grace counts down")
play, _, _ = hc.targets(at(17, 5), r_school, led, bank, True, 120)
check(play == 0, "after the grace: 0")
led2 = hc.new_ledger("x", "school", "")
hc.charge(led2, bank, r_school, H, H)
play, _, g = hc.targets(at(17, 0), r_school, led2, bank, False, 120)
check(play == 0 and not g, "FUN 0 and no game: no grace for a new game")
led3 = hc.new_ledger("x", "school", "")
hc.charge(led3, bank, r_school, 0, 4 * H)
play, tleft, _ = hc.targets(at(17, 0), r_school, led3, bank, True, 120)
check(tleft == 0 and play == 120, "PC TIME 0: games stop with the grace too")

# notices
led = hc.new_ledger("x", "school", "")
n = hc.notices(r_school, led, 14 * 60, True, True, False, at(16, 30))
check([k for k, _, _ in n] == ["fun15"], "15 min notice")
led["sent"].append("fun15")
n = hc.notices(r_school, led, 50, True, True, False, at(16, 30))
check([k for k, _, _ in n] == ["fun1"] and "fun5" in led["sent"], "jump to 1 min: only one notice")
check(n[0][1] == "1 min until the FUN and GAMES stop", "1 min text: %r" % n[0][1])
n = hc.notices(r_school, led, 0, True, True, True, at(16, 30))
check([(k, t) for k, t, _ in n] == [("save", "2 mins to save your game")], "save notice")

# #154: 15 min is a popup; 5 and 1 min and the save warning are center messages, held 2 and 4 sends
check([hc.center_shows(k) for k in ("fun15", "win15", "pc15", None, "empty")] == [0] * 5, "popups")
check([hc.center_shows(k) for k in ("fun5", "fun1", "win5", "win1", "pc5", "pc1")] == [2] * 6, "center 5 and 1")
check(hc.center_shows("save") == 4, "save held 4 sends")
check(hc.center_text("1 min until this computer locks") ==
      "\u2591\u2591\u2591\u2591\u2591\u2592\u2592\u2592\u2593\u2593\u2588   1 min until this computer locks   "
      "\u2588\u2593\u2593\u2592\u2592\u2592\u2591\u2591\u2591\u2591\u2591", "shading ramp both sides")
n = hc.notices(r_free, hc.new_ledger("x", "free", ""), 0, True, True, False, at(16, 30))
check([k for k, _, _ in n if not k.startswith("pc")] == [], "no FUN or game notices on a free day")

# one voice (#139): observe mode warns only about what is enforced today (game window, PC hours), once each
led = hc.new_ledger("x", "school", "")
check(hc.notices(r_school, led, 300, True, True, False, at(16, 30), enforce=False) == [], "observe: no FUN notices")
n = hc.notices(r_school, led, 3600, True, True, False, at(19, 20), enforce=False)
check([(k, t) for k, t, _ in n] == [("win15", "15 mins until the FUN and GAMES stop")], "observe: game window 15 min")
led["sent"] += [k for k, _, _ in n]
n = hc.notices(r_school, led, 3600, True, True, False, at(19, 29) + dt.timedelta(seconds=30), enforce=False)
check([k for k, _, _ in n] == ["win1"] and "win5" in led["sent"], "observe: jump to 1 min, one notice")
led["sent"] += [k for k, _, _ in n]
n = hc.notices(r_school, led, 3600, False, False, False, at(19, 46), enforce=False)
check([(k, t) for k, t, _ in n] == [("pc15", "15 mins until this computer locks")], "observe: PC hours 15 min")
led["sent"] += [k for k, _, _ in n]
check(hc.notices(r_school, led, 3600, False, False, False, at(19, 47), enforce=False) == [], "no repeat")
check(hc.notices(r_school, led, 3600, False, False, False, at(20, 5), enforce=False) == [], "nothing after hours")
n = hc.notices(r_school, hc.new_ledger("x", "school", ""), 3600, False, False, False, at(17, 0), pc_left=240)
check([(k, t) for k, t, _ in n] == [("pc5", "5 mins until this computer locks")], "enforce: PC TIME cap")
n = hc.notices(r_free, hc.new_ledger("x", "free", ""), 0, False, False, False, at(19, 50), enforce=False)
check([k for k, _, _ in n] == ["pc15"], "free day: PC hours still warn")

# --- Steam titles (#145): no screen shows a raw id; a game's window and its process are one game ---
with tempfile.TemporaryDirectory() as home:
    lib = os.path.join(home, ".local/share/Steam/steamapps")
    os.makedirs(lib)
    open(os.path.join(lib, "appmanifest_42910.acf"), "w").write('"AppState"\n{\n\t"appid"\t\t"42910"\n\t"name"\t\t"Magicka"\n}\n')
    titles = hc.steam_titles(home)
check(titles == {"42910": "Magicka"}, "steam titles from manifests")
items = {"steam:42910": 660, "app:steam_app_42910": 420, "app:steam": 480, "app:steam_app_999": 60, "web:YouTube": 3300}
check(hc.item_names(items, titles) == {"steam:42910": "Magicka", "app:steam_app_42910": "Magicka",
                                       "app:steam_app_999": "Steam game 999"}, "item names")
check(hc.top_items(items) == [["web:YouTube", 3300], ["steam:42910", 660], ["app:steam", 480], ["app:steam_app_999", 60]],
      "top drops the window of a counted game")

# --- run_user end to end with fake system calls (scenarios 6, 12; observe vs enforce) ---
with tempfile.TemporaryDirectory() as tmp:
    hc.VAR = tmp
    calls = []
    sysfake = {"games": [], "focus_app": (FF, YT), "session": (True, True), "aw": True, "tk": {"PLAYTIME_LEFT_DAY": 0, "TIME_LEFT_DAY": 45000}}
    hc.pwd.getpwnam = lambda u: type("P", (), {"pw_uid": 1000, "pw_dir": "/nonexistent"})()
    hc.sessions = lambda u: sysfake["session"]
    hc.game_ids = lambda uid, masks: list(sysfake["games"])
    hc.aw_genuine = lambda port, exe: sysfake["aw"]
    hc.aw_events = lambda port, t0, t1: ([(t0 - 100, t1 + 1, {"app": sysfake["focus_app"][0], "title": sysfake["focus_app"][1]})], [], True)
    hc.process_running = lambda uid, names: True
    hc.tk_info = lambda u: dict(sysfake["tk"])
    hc.tk_set = lambda flag, u, s: calls.append((flag, u, s))
    hc.notify = lambda u, uid, t, b, ms=None, urgent=False: calls.append(("notify", t))
    hc.center = lambda u, uid, t, n: calls.append(("center", t, n))

    conf = dict(CONF, mode="observe")
    t = at(16, 20)
    for i in range(11):                                   # 10 steps of 30 s of YouTube
        hc.run_user(conf, {}, "ben", t + dt.timedelta(seconds=30 * i))
    pub = json.load(open(os.path.join(tmp, "public", "ben.json")))
    check(pub["fun_spent"] == 300 and pub["fun_left"] == H - 300 and pub["mode"] == "observe", "observe counts: %r" % pub)
    check(calls == [], "observe mode never touches Timekpr or notifies")
    check(oct(os.stat(os.path.join(tmp, "public", "ben.json")).st_mode & 0o777) == "0o644", "public file readable")
    check(oct(os.stat(os.path.join(tmp, "state", "ben.json")).st_mode & 0o777) == "0o600", "ledger root only")
    dayf = os.path.join(tmp, "days", t.date().isoformat(), "ben.json")
    day = json.load(open(dayf))
    check(day["fun_spent"] == 300 and sum(day["items"].values()) >= 300 and oct(os.stat(dayf).st_mode & 0o777) == "0o600",
          "day snapshot with every item, root only: %r" % day.get("items"))
    os.makedirs(os.path.join(tmp, "days", "2026-09-01"))
    hc.prune_logs(t)
    check(not os.path.exists(os.path.join(tmp, "days", "2026-09-01")) and os.path.exists(dayf), "old day snapshots pruned")

    # observe for the kids, enforce for a test account only (Jesse, Dec 15: kids agree first)
    conf = dict(CONF, mode="observe", users=["ben", "guest"], enforce_users=["guest"])
    hc.run_user(conf, {}, "ben", t + dt.timedelta(seconds=310))
    check(calls == [], "kid not on enforce_users: Timekpr untouched: %r" % calls)
    hc.run_user(conf, {}, "guest", t)
    hc.run_user(conf, {}, "guest", t + dt.timedelta(seconds=30))
    gpub = json.load(open(os.path.join(tmp, "public", "guest.json")))
    check(gpub["mode"] == "enforce" and any(c[1] == "guest" for c in calls if c[0].startswith("--set")),
          "guest enforced: %r %r" % (gpub["mode"], calls))
    check(not any(c[1] == "ben" for c in calls if c[0].startswith("--set")), "ben still untouched")
    calls.clear()

    conf = dict(CONF, mode="enforce")
    sysfake["games"] = ["steam:570"]
    inp = {"awards": [{"id": "a9", "user": "ben", "seconds": 1800, "by": "Mom", "note": "Room cleaned."}]}
    hc.run_user(conf, inp, "ben", t + dt.timedelta(seconds=330))
    check(("notify", "+30 minutes of FUN from Mom") in calls, "award notice: %r" % calls)
    sets = [c for c in calls if c[0] == "--setplaytimeleft"]
    check(sets and abs(sets[-1][2] - (H - 330 + 1800 + 120)) <= 1, "PlayTime set from the ledger: %r" % sets)
    check(("--settimeleft", "ben", int(4 * H - 330)) in calls or any(c[0] == "--settimeleft" for c in calls), "time left set")
    # restart: the ledger keeps its values (scenario 12)
    pub1 = json.load(open(os.path.join(tmp, "public", "ben.json")))
    hc.run_user(conf, inp, "ben", t + dt.timedelta(seconds=360))
    pub2 = json.load(open(os.path.join(tmp, "public", "ben.json")))
    check(pub2["fun_spent"] == pub1["fun_spent"] + 30 and pub2["bank"] == 1800, "ledger and bank persist, award once")
    # long gap (PC off) counts at most 90 s
    hc.run_user(conf, inp, "ben", t + dt.timedelta(seconds=360 + 3600))
    pub3 = json.load(open(os.path.join(tmp, "public", "ben.json")))
    check(pub3["fun_spent"] == pub2["fun_spent"] + 90, "a gap counts 90 s at most")
    # next day: new ledger, bank stays
    hc.run_user(conf, {}, "ben", at(16, 30, dt.date(2026, 12, 16)))
    pub4 = json.load(open(os.path.join(tmp, "public", "ben.json")))
    check(pub4["date"] == "2026-12-16" and pub4["fun_spent"] <= 90 and pub4["bank"] == 1800, "new day: %r" % pub4)
    # fake awatcher on the port: fail closed
    sysfake.update(games=[], aw=False, focus_app=("org.kde.kate", "x"))
    before = json.load(open(os.path.join(tmp, "public", "ben.json")))["fun_spent"]
    hc.run_user(conf, {}, "ben", at(16, 31, dt.date(2026, 12, 16)))
    after = json.load(open(os.path.join(tmp, "public", "ben.json")))
    check(after["fun_spent"] - before == 60 and not after["awatcher_ok"], "not genuine awatcher: browser open is FUN")
    logs = open(os.path.join(tmp, "log", "2026-12-16.jsonl")).read()
    check('"aw_err"' in logs, "awatcher problem logged")

# --- QA Dec 15: a hanging notify-send must not stop counting or enforcement ---
with tempfile.TemporaryDirectory() as tmp:
    hc.VAR = tmp
    calls = []
    sysfake.update(games=["lutris-wrapper"], aw=True, focus_app=(FF, YT), session=(True, True),
                   tk={"PLAYTIME_LEFT_DAY": 0, "TIME_LEFT_DAY": 45000})
    def hang(u, uid, t, b, ms=None):
        raise subprocess.TimeoutExpired("notify-send", 10)
    hc.notify = hang
    hc.center = lambda u, uid, t, n: hang(u, uid, t, None)
    conf = dict(CONF, mode="observe", users=["guest"], enforce_users=["guest"])
    inp = {"user_days": {"guest": {TUE.isoformat(): {"kind": "offday", "note": "QA"}}}}
    t = at(12, 52)
    hc.run_user(conf, inp, "guest", t)
    led_path = os.path.join(tmp, "state", "guest.json")
    led = json.load(open(led_path)); led["base_used"] = led["fun_spent"] = 3 * H - 200; json.dump(led, open(led_path, "w"))
    for i in range(1, 6):
        hc.run_user(conf, inp, "guest", t + dt.timedelta(seconds=30 * i))
    g = json.load(open(os.path.join(tmp, "public", "guest.json")))
    check(g["fun_left"] <= 200 - 120 and g["playing"] == ["lutris-wrapper"], "counting goes on when notify hangs: %r" % g["fun_left"])
    check(g["reason"] == "no school: QA", "reason wording: %r" % g["reason"])
    check(any(c[0] == "--setplaytimeleft" for c in calls), "enforcement goes on when notify hangs")
    check("notify_err" in open(os.path.join(tmp, "log", TUE.isoformat() + ".jsonl")).read(), "notify error logged")

# --- #98: no game time left and a browser open: flush the DNS cache, at most every 2 minutes ---
with tempfile.TemporaryDirectory() as tmp:
    hc.VAR = tmp
    flushes = []
    hc.dns_flush = lambda: flushes.append(1) or True
    sysfake.update(games=[], aw=True, focus_app=(FF, YT), session=(True, True))
    conf = dict(CONF, mode="enforce")
    for i in range(6):                                    # 09:00 on a school day: outside the FUN window
        hc.run_user(conf, {}, "ben", at(9, 0) + dt.timedelta(seconds=30 * i))
    check(len(flushes) == 2, "flush at most every 2 minutes outside the window: %d" % len(flushes))
    flushes.clear()
    hc.run_user(dict(CONF, mode="observe"), {}, "ben", at(9, 10))
    check(flushes == [], "observe mode never flushes")
# --- #95: asks for more FUN and messages from the parents ---
with tempfile.TemporaryDirectory() as tmp:
    hc.VAR = tmp
    me = os.getuid()
    hc.pwd.getpwnam = lambda u: type("P", (), {"pw_uid": me, "pw_dir": "/nonexistent"})()
    notes, posts = [], []
    hc.notify = lambda u, uid, t, b, ms=None, urgent=False: notes.append(t)
    hc.center = lambda u, uid, t, n: notes.append(t)
    hc.post_ask = lambda user, text, summary: posts.append((user, text, summary))
    sysfake.update(games=[], aw=True, focus_app=(FF, YT), session=(True, True))
    asks = os.path.join(tmp, "asks")
    os.makedirs(asks)
    def ask(name, text):
        pathlib.Path(asks, name).write_text(text)
    conf = dict(CONF, mode="enforce")
    ask("ben.1", "Finish my   castle\nplease")
    hc.run_user(conf, {}, "ben", at(17, 0))
    check(posts and posts[0][:2] == ("ben", "Finish my castle please") and "FUN left" in posts[0][2], "ask posted: %r" % posts)
    check("Sent to Mom and Dad" in notes and not os.listdir(asks), "kid told, file removed")
    pub = json.load(open(os.path.join(tmp, "public", "ben.json")))
    check(pub["asks_left"] == 1, "asks_left %r" % pub["asks_left"])
    def boom(*a):
        raise OSError("ntfy down")
    hc.post_ask = boom
    ask("ben.2", "again")
    hc.run_user(conf, {}, "ben", at(17, 1))
    check(os.listdir(asks) == ["ben.2"], "failed send keeps the ask for the next run")
    hc.post_ask = lambda user, text, summary: posts.append((user, text, summary))
    hc.run_user(conf, {}, "ben", at(17, 2))
    ask("ben.3", "third")
    hc.run_user(conf, {}, "ben", at(17, 3))
    check(len(posts) == 2 and "You asked 2 times today" in notes and not os.listdir(asks), "2 a day: %r" % notes)
    inp = {"messages": [{"id": "m1", "user": "ben", "text": "Not this time."}, {"id": "m2", "user": "ada", "text": "x"}]}
    notes.clear()
    hc.run_user(conf, inp, "ben", at(17, 4))
    hc.run_user(conf, inp, "ben", at(17, 5))
    check(notes.count("From Mom and Dad") == 1, "message shown once, only to its kid: %r" % notes)
    # observe mode: asks wait, nothing is sent
    ask("ben.4", "observe")
    posts.clear()
    hc.run_user(dict(CONF, mode="observe"), {}, "ben", at(17, 6))
    check(posts == [] and os.listdir(asks) == ["ben.4"], "observe mode sends no asks")

# --- #136: a game Timekpr closed gets one clear notice, at most once a minute ---
check(hc.closed_text(r_school, 3600, at(6, 47)) == "Games are closed now. FUN starts at 4:15 PM", "before the window")
check(hc.closed_text(r_school, 3600, at(19, 40)) == "Games are closed for today", "after the window")
check(hc.closed_text(r_school, 0, at(17, 0)) == "No FUN left today", "FUN used up")
check(hc.closed_text(r_free, 0, at(10, 0)) == "No FUN left today", "free day: FUN used up")
check(hc.center_shows("closed") == 2, "closed is a center message")
with tempfile.TemporaryDirectory() as tmp:
    hc.VAR = tmp
    hc.TK_LOG = os.path.join(tmp, "timekpr.log")
    with open(hc.TK_LOG, "w") as f:
        f.write('2026-12-17 06:00:00.0: killing 2 PT processes for uid "1000" \n')
    check(hc.timekpr_kills() == {}, "first run starts at the end: old kills not replayed")
    with open(hc.TK_LOG, "a") as f:
        f.write('2026-12-17 06:47:06.9: killing 3 PT processes for uid "1000" \n'
                '2026-12-17 06:47:06.9: killing 0 PT processes for uid "1001" \n'
                '2026-12-17 06:47:07.0: sending terminate signal to process 21656\n'
                '2026-12-17 06:47:07.1: killing 1 PT processes for uid "1002"')   # line not complete yet
    check(hc.timekpr_kills() == {1000: 1}, "new kill lines; 0 kills ignored; half line waits")
    with open(hc.TK_LOG, "a") as f:
        f.write(' \n')
    check(hc.timekpr_kills() == {1002: 1}, "the completed line is read next run")
    check(hc.timekpr_kills() == {}, "nothing new")
    os.rename(hc.TK_LOG, hc.TK_LOG + ".1")                # log rotation: a new file
    with open(hc.TK_LOG, "w") as f:
        f.write('2026-12-18 07:00:00.0: killing 1 PT processes for uid "1000" \n')
    check(hc.timekpr_kills() == {1000: 1}, "after rotation the new file is read from the start")

    calls = []
    sysfake.update(games=[], session=(True, True), tk={"PLAYTIME_LEFT_DAY": 0, "TIME_LEFT_DAY": 45000})
    hc.sessions = lambda u: sysfake["session"]
    hc.game_ids = lambda uid, masks: list(sysfake["games"])
    hc.center = lambda u, uid, t, n: calls.append(("center", t, n))
    hc.notify = lambda u, uid, t, b, ms=None, urgent=False: calls.append(("notify", t))
    conf = dict(CONF, mode="enforce")
    hc.run_user(conf, {}, "ben", at(6, 47), {me: 1})       # getpwnam above returns me
    check(calls[-1:] == [("center", hc.center_text("Games are closed now. FUN starts at 4:15 PM"), 2)], "kill notice: %r" % calls)
    n = len(calls)
    hc.run_user(conf, {}, "ben", at(6, 47) + dt.timedelta(seconds=30), {me: 1})
    check(not [c for c in calls[n:] if "closed" in c[1]], "at most once a minute")
    hc.run_user(conf, {}, "ben", at(6, 49), {me + 1: 1})   # another uid
    check(not [c for c in calls[n:] if "closed" in c[1]], "another user's kill: no notice")
    hc.run_user(dict(CONF, mode="observe"), {}, "ben", at(6, 50), {me: 1})
    check(calls[-1:] == [("center", hc.center_text("Games are closed now. FUN starts at 4:15 PM"), 2)], "observe mode explains too")
    # sticky parent message (a rejected chore, #167): critical urgency; a plain one stays normal
    urg = []
    hc.notify = lambda u, uid, t, b, ms=None, urgent=False: urg.append((b, urgent))
    inp2 = {"messages": [{"id": "m1", "user": "ben", "text": "Not accepted yet: Feed the dog.", "sticky": True},
                         {"id": "m2", "user": "ben", "text": "Not this time."}]}
    hc.run_user(conf, inp2, "ben", at(6, 55))
    check(("Not accepted yet: Feed the dog.", True) in urg and ("Not this time.", False) in urg, "sticky notice urgency: %r" % urg)

# --- odd data from the kid's watcher or files: that user fails closed, the next user is still counted ---
def event(**kw):
    return dict({"timestamp": "2026-12-15T17:00:00+00:00", "duration": 5, "data": {"app": FF, "title": YT}}, **kw)


check(hc.aw_event(event())[2] == {"app": FF, "title": YT}, "a normal event")
check(hc.aw_event(event(data={"app": None}))[2] == {"app": "", "title": ""}, "missing text counts as empty")
for odd in (event(data={"app": ["x"], "title": ""}), event(data={"app": FF, "title": 5}), event(data=[1]),
            event(duration=float("nan")), event(duration=float("inf"))):
    try:
        hc.aw_event(odd)
    except ValueError:
        continue
    raise SystemExit("FAIL: odd event accepted: %r" % odd)

with tempfile.TemporaryDirectory() as d:
    hc2 = importlib.util.module_from_spec(spec)          # a fresh copy: the tests above replaced some functions
    spec.loader.exec_module(hc2)
    hc2.VAR, hc2.CONF, hc2.TK_LOG = d, os.path.join(d, "conf.json"), os.path.join(d, "none.log")
    pathlib.Path(hc2.CONF).write_text(json.dumps(dict(CONF, mode="observe", users=["ben", "guest", "ada"])))
    hc2.pwd.getpwnam = lambda u: type("P", (), {"pw_uid": os.getuid(), "pw_dir": d})
    hc2.sessions, hc2.game_ids, hc2.process_running = lambda u: (True, True), lambda *a: [], lambda *a: True
    hc2.aw_genuine, hc2.notify, hc2.center = lambda *a: True, lambda *a, **k: None, lambda *a, **k: None
    answers = {"buckets": ["aw-watcher-window_x", "aw-watcher-afk_x"], "events": [event(data={"app": FF, "title": 5})]}
    hc2.aw_json = lambda url: answers["events" if "/events" in url else "buckets"]
    def boom(user):
        if user == "guest":
            raise TypeError("unexpected")
        return None
    real_kind = hc2.day_kind
    hc2.day_kind = lambda day, user, inp: boom(user) or real_kind(day, user, inp)
    for u in ("ben", "ada"):
        hc2.save(os.path.join(d, "state", u + ".json"), dict(hc2.new_ledger(dt.date.today().isoformat(), "school", ""),
                                                            last=dt.datetime.now().timestamp() - 30))
    status = hc2.main()
    led = {u: json.loads(pathlib.Path(d, "state", u + ".json").read_text()) for u in ("ben", "ada")}
    midnight = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
    if dt.datetime.now().timestamp() - midnight > 60:   # a step never reaches back over midnight
        for u in led:
            check(led[u]["fun_spent"] + led[u]["over"] > 25 and led[u]["aw_down"] > 25, "%s fails closed: %r" % (u, led[u]))
    check(status == 1, "main reports the user it could not run")

# --- checks that must stay: who is at the screen, which watcher, whose process, whose ask ---
hc3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc3)
host = hc3.socket.gethostname()
own = {"aw-watcher-window_" + host: [event()], "aw-watcher-afk_" + host: []}
seen_urls = []


def fake_json(buckets):
    def get(url):
        seen_urls.append(url)
        return next((v for k, v in buckets.items() if "/%s/" % k in url), None) if "/events" in url else buckets
    return get


hc3.aw_json = fake_json(dict({"aw-watcher-window_a": [event(data={"app": "x", "title": "x"})]}, **own))
t0 = dt.datetime.fromisoformat(event()["timestamp"]).timestamp()
wins, afk, ok = hc3.aw_events(1, t0, t0 + 5)
check(ok and [w[2]["app"] for w in wins] == [FF], "only the watcher's own bucket counts: %r" % wins)
hc3.aw_json = fake_json({"aw-watcher-window_a": []})
check(hc3.aw_events(1, t0, t0 + 5)[2] is False, "without the own window bucket the watcher is down")

real_run = subprocess.run
hc3.subprocess.run = lambda argv, **k: type("R", (), {"stdout": 'LISTEN 0 5 *:1 *:* users:(("x",pid=%d,fd=3))' % os.getpid()})()
check(hc3.aw_genuine(1, os.path.realpath("/proc/self/exe")) and not hc3.aw_genuine(1, "/usr/bin/true"), "program on the port")
hc3.subprocess.run = real_run
masks = [{"mask": ".*test_credits.*", "name": "Self"}]
check(hc3.game_ids(os.getuid(), masks) == ["self"] and hc3.game_ids(os.getuid() + 1, masks) == [], "own processes only")

with tempfile.TemporaryDirectory() as d:
    hc3.VAR = d
    ask = pathlib.Path(d, "asks", "ben.1")
    ask.parent.mkdir()
    ask.write_text("please")
    check([x for _, x in hc3.ask_files("ben", os.getuid())] == ["please"], "own ask")
    check(hc3.ask_files("ben", os.getuid() + 1) == [] and not ask.exists(), "an ask of another user is deleted unread")

# --- a damaged state file, a wrong clock, a bad sale, an empty timekpra answer ---
with tempfile.TemporaryDirectory() as d:
    hc3.VAR, hc3.CONF, hc3.TK_LOG = d, os.path.join(d, "conf.json"), os.path.join(d, "none.log")
    hc3.pwd.getpwnam = lambda u: type("P", (), {"pw_uid": 1000, "pw_dir": "/nonexistent"})()
    hc3.sessions, hc3.process_running = lambda u: (True, True), lambda *a: False
    hc3.game_ids = lambda *a: ["steam:570"]
    hc3.aw_genuine, hc3.aw_events = lambda *a: True, lambda *a: ([], [], True)
    hc3.notify, hc3.center = lambda *a, **k: None, lambda *a, **k: None
    sets, tk = [], {"PLAYTIME_LEFT_DAY": 0, "TIME_LEFT_DAY": 0}
    hc3.tk_info, hc3.tk_set = lambda u: dict(tk), lambda flag, u, s: sets.append(flag)
    ledger, bankf = os.path.join(d, "state", "ben.json"), os.path.join(d, "state", "ben.bank.json")
    inp = {"awards": [{"id": "a1", "user": "ben", "seconds": 600, "by": "", "note": "", "at": "2026-12-15T10:00:00+00:00"}]}
    step = lambda n, day=TUE, i=inp: hc3.run_user(CONF, i, "ben", at(16, 20, day).astimezone() + dt.timedelta(seconds=30 * n))
    pub = lambda: json.load(open(os.path.join(d, "public", "ben.json")))
    for n in range(4):
        step(n)
    first = pub()
    check(first["fun_spent"] == 90 and first["bank"] == 600, "start: %r" % first)
    pathlib.Path(ledger).write_text('{"date": "20')
    step(4)
    check(90 <= pub()["fun_spent"] <= 120 and pub()["bank"] == 600, "a damaged ledger keeps the day: %r" % pub())
    b = json.load(open(bankf))
    pathlib.Path(bankf).write_text(json.dumps(dict(b, balance=200.0)))      # as if 400 s were spent
    step(4)
    pathlib.Path(bankf).write_text("")
    step(5)
    check(pub()["bank"] == 200, "a damaged bank keeps the balance and pays no award again: %r" % pub())
    late = dict(inp, awards=inp["awards"] + [dict(inp["awards"][0], id="a2", at="2027-01-01T00:00:00+00:00")])
    step(6, i=late)
    check(pub()["bank"] == 800, "a newer award is still paid")
    check(os.path.exists(ledger + ".bad") and "state_damaged" in open(glob.glob(os.path.join(d, "log", "*"))[0]).read(), "kept and logged")
    spent = pub()["fun_spent"]
    step(7, day=TUE - dt.timedelta(days=1))                  # the clock was a day behind for one run
    step(8)
    check(pub()["date"] == TUE.isoformat() and pub()["fun_spent"] >= spent, "the day goes on after a wrong clock: %r" % pub())
    # a step never reaches back over midnight
    led = json.load(open(ledger))
    led.update(date="2026-12-16", last=dt.datetime(2026, 12, 15, 23, 59, 30).timestamp(), fun_spent=0.0)
    pathlib.Path(ledger).write_text(json.dumps(led))
    r = hc3.run_user(CONF, inp, "ben", dt.datetime(2026, 12, 16, 0, 0, 10).astimezone())
    check(r["step"] == 10.0, "midnight: %r" % r["step"])
    # timekpra without values: nothing is set, and the record says so
    sets.clear()
    tk.clear()
    r = step(9)
    check(sets == [] and "PLAYTIME_LEFT_DAY" in r["tk_err"], "%r %r" % (sets, r))
    good = {"meter": "fun", "rate": 0.5, "match": {"title": "^Mine"}}
    check(hc3.usable_sales([{"match": {"title": "*bad*"}}, good, {"match": {"app": 5}}]) == [good], "bad sales are skipped")
print("credits tests: PASS")
