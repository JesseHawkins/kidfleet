#!/usr/bin/env python3
"""Kid PC guard (#86). Runs as root every minute (hawkins-guard.timer). Stdlib only.

1. Firefox policy: the live policies.json must equal the reference copy Ansible wrote. If it changed
   or vanished, restore it and alert. It turns off the Firefox VPN (IPProtectionAvailable=false),
   blocks YouTube Shorts and locks the add-ons.
2. Firefox VPN and Mozilla account: alert when a kid's Firefox profile shows VPN use (state other than
   off or signed out, an "enable" count that grows) or a Mozilla account sign-in (the VPN needs one).
3. Games closed by Timekpr: read new lines of /var/log/timekpr.log. A Steam game closed within 3
   minutes of its start was an attempt outside game time (or with no time left); one closed later
   ended with game time.
4. Fun credits (#94): the engine's public file older than 3 minutes (PC up 5+ minutes) means the engine
   stopped: alert. A user with an active session whose awatcher is down for 3 minutes: restart it and
   alert (games still cost FUN and an open browser counts as FUN meanwhile: fail closed).

Alerts go to ntfy (topic and write-only token in /etc/hawkins/ntfy.env). A message that cannot be
sent waits in the state file and is retried on the next run for up to 24 hours.
Config: /etc/hawkins/guard.json {"pc": "kidpc-ben", "users": ["ben", "guest"], "policy": ..., "reference": ...}
"""
import datetime
import glob
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), "/usr/local/libexec/hawkins"]
from hawkins_safe import read_env, read_file, sessions  # noqa: E402

CONF = os.environ.get("HAWKINS_GUARD_CONF", "/etc/hawkins/guard.json")
EVIDENCE_BIN = os.environ.get("HAWKINS_EVIDENCE_BIN", "/usr/local/libexec/hawkins-evidence")
NTFY_ENV = os.environ.get("HAWKINS_GUARD_NTFY", "/etc/hawkins/ntfy.env")
STATE = os.environ.get("HAWKINS_GUARD_STATE", "/var/lib/hawkins-guard/state.json")
TIMEKPR_LOG = os.environ.get("HAWKINS_GUARD_TIMEKPR_LOG", "/var/log/timekpr.log")
QUIET_VPN = {"", "unauthenticated", "unavailable", "uninitialized", "disabled"}
LAUNCH_WINDOW = 180      # seconds: a game closed this soon after it started was a launch attempt
GAME_REPEAT = 1800       # seconds: one alert per kid and game in this time
KILL_WAIT = 120           # seconds to wait for the rest of a kill's log lines
OUTBOX_MAX_AGE = 86400
CREDITS_PUBLIC = os.environ.get("HAWKINS_GUARD_CREDITS", "/var/lib/hawkins-credits/public")
ENGINE_STALE = 180       # seconds without an engine update before it counts as stopped
WATCHER_GRACE = 180      # seconds awatcher may be down in an active session (login, restarts)


def read_prefs(text):
    """{pref: value} from a prefs.js. Values: str, int or bool."""
    out = {}
    for m in re.finditer(r'user_pref\("([^"]+)",\s*(.+?)\);\s*$', text, re.M):
        raw = m.group(2).strip()
        if raw in ("true", "false"):
            val = raw == "true"
        elif re.fullmatch(r"-?\d{1,18}", raw):
            val = int(raw)
        else:
            try:
                val = json.loads(raw) if raw.startswith('"') else raw
            except ValueError:
                val = raw
        out[m.group(1)] = val
    return out


def vpn_signals(prefs, signed_in):
    """The VPN facts that matter, as a plain dict (compared between runs)."""
    state = prefs.get("browser.ipProtection.stateCache", "")
    count = prefs.get("browser.ipProtection.userEnableCount", 0)
    return {
        "state": state if isinstance(state, str) else str(state),
        "enables": count if isinstance(count, int) else 0,      # the kid can write any type here
        "enabled_by_user": bool(prefs.get("browser.ipProtection.userEnabled", False)),
        "account": bool(signed_in),
    }


def vpn_alerts(user, profile, old, new):
    """Alert lines for changes from old to new signals (old None = first look: alert only on bad state)."""
    old = old or {"state": "", "enables": new["enables"], "enabled_by_user": False, "account": False}
    out = []
    if new["account"] and not old["account"]:
        out.append("%s signed in to a Mozilla account in Firefox (profile %s). The Firefox VPN needs one." % (user, profile))
    if new["state"] not in QUIET_VPN and new["state"] != old["state"]:
        out.append("%s: Firefox VPN state is now %r (profile %s)." % (user, new["state"], profile))
    if new["enables"] > old["enables"] or (new["enabled_by_user"] and not old["enabled_by_user"]):
        out.append("%s turned on the Firefox VPN (profile %s)." % (user, profile))
    return out


def parse_kills(lines):
    """[(time_text, uid, [pids])] from Timekpr log lines, in order."""
    out = []
    for line in lines:
        m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\.\d+: killing \d+ PT processes for uid \"(\d+)\"", line)
        if m:
            out.append((m.group(1), int(m.group(2)), []))
            continue
        m = re.match(r"\S+ \S+: sending terminate signal to process (\d+)", line)
        if m and out:
            out[-1][2].append(int(m.group(1)))
    return out


def settled(data, since_text):
    """How many bytes of new log text to use now. The rest waits for the next run.

    Waits: a line without its end, and a kill whose "sending terminate signal" lines are not all there yet.
    Without them the alert cannot name the game. A kill from before since_text is used as it is.
    """
    end = data.rfind(b"\n") + 1
    pos, open_kill = 0, None                    # open_kill: (start of its line, lines still to come, its time)
    for raw in data[:end].splitlines(keepends=True):
        line = raw.decode("utf-8", "replace")
        m = re.match(r"(\S+ \S+)\.\d+: killing (\d+) PT processes", line)
        if m:
            open_kill = (pos, int(m.group(2)), m.group(1))
        elif open_kill and ": sending terminate signal to process" in line:
            open_kill = (open_kill[0], open_kill[1] - 1, open_kill[2])
        pos += len(raw)
    if open_kill and open_kill[1] > 0 and open_kill[2] > since_text:
        return open_kill[0]
    return end


def steam_starts(journal_lines):
    """{pid: (start_epoch, appid)} from `journalctl -o short-unix` lines of Steam."""
    out = {}
    for line in journal_lines:
        m = re.match(r"(\d+(?:\.\d+)?) \S+ steam\[\d+\]: Adding process (\d+) for gameID (\d+)", line)
        if m:
            out[int(m.group(2))] = (float(m.group(1)), m.group(3))
    return out


def kill_alerts(kills, starts, names, users, now_text_to_epoch):
    """[(key, priority, title, body)] for game kills. names: appid -> game name. users: uid -> name."""
    out = []
    for when, uid, pids in kills:
        t = now_text_to_epoch(when)
        user = users.get(uid, "uid %d" % uid)
        games = {}
        for pid in pids:
            if pid in starts:
                st, app = starts[pid]
                games[app] = min(st, games.get(app, st))
        if not games:
            out.append(("%s|other" % user, 3, "%s: game closed by Timekpr" % user,
                        "%s: a game was closed at %s: outside game time or no game time left. Not a Steam game "
                        "(Minecraft or Lutris)." % (user, when[11:16])))
            continue
        for app, st in sorted(games.items()):
            name = names.get(app, "Steam game %s" % app)
            age = t - st
            if age <= LAUNCH_WINDOW:
                out.append(("%s|%s" % (user, app), 3, "%s tried to play %s" % (user, name),
                            "%s started %s at %s. Timekpr closed it after %d s: outside game time or no game "
                            "time left." % (user, name, time.strftime("%H:%M", time.localtime(st)), max(0, int(age)))))
            else:
                out.append(("%s|%s|end" % (user, app), 2, "%s: game time over" % user,
                            "%s was closed at %s after %d min: game time ended." % (name, when[11:16], int(age // 60))))
    return out


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    """Root only: the state says what the guard noticed."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    os.chmod(os.path.dirname(path), 0o700)
    tmp = path + ".tmp"
    with open(tmp, "w", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        os.chmod(tmp, 0o600)
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def header(text):
    """Text for an HTTP header: one line, UTF-8 bytes as ntfy expects. A game's name can hold anything."""
    return "".join(c if c.isprintable() else " " for c in text).encode("utf-8", "replace").decode("latin-1")


def send(env, msg):
    req = urllib.request.Request(
        "%s/%s" % (env["NTFY_URL"].rstrip("/"), env["NTFY_TOPIC"]), data=msg["body"].encode(),
        headers={"Authorization": "Bearer " + env["NTFY_TOKEN"], "Title": header(msg["title"]),
                 "Priority": str(msg["priority"]), "Tags": msg.get("tags", "")})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.status == 200


def session_active(user):
    """True when user has an active, unlocked graphical session."""
    return sessions(user)[1]


def restart_watcher(user):
    """Restart the user's awatcher unit. Not `systemctl --user -M user@`: from a system service that
    failed with "Connection reset by peer" (cleo, Dec 15). runuser with the user's bus works."""
    uid = pwd.getpwnam(user).pw_uid
    r = subprocess.run(["runuser", "-u", user, "--", "env", "XDG_RUNTIME_DIR=/run/user/%d" % uid,
                        "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/%d/bus" % uid,
                        "systemctl", "--user", "restart", "hawkins-awatcher.service"],
                       capture_output=True, text=True, timeout=30)
    if r.returncode:
        print("restart awatcher for %s: %s" % (user, r.stderr.strip()[:200]), file=sys.stderr)
    return r.returncode == 0


def uptime():
    with open("/proc/uptime") as f:
        return float(f.read().split()[0])


def check_credits(conf, state, alerts, now=None, active=session_active, restart=restart_watcher, up=uptime):
    now = now or time.time()
    st = state.setdefault("credits", {})
    pc = conf["pc"]
    for user in conf.get("users", []):
        pub = load_json(os.path.join(CREDITS_PUBLIC, user + ".json"), None)
        if pub is None:
            continue
        try:
            age = now - datetime.datetime.fromisoformat(pub["updated"]).timestamp()
        except (KeyError, ValueError, TypeError):
            age = 0
        if age > ENGINE_STALE and up() > 300:
            if now - st.get("stale_alert", 0) > 6 * 3600:
                st["stale_alert"] = now
                alerts.append({"title": "%s: screen-time engine stopped" % pc, "priority": 4, "tags": "warning",
                               "body": "No update for %d min. Meters and limits are not counted. "
                                       "Check: systemctl status hawkins-credits.timer" % (age // 60)})
            continue                    # a stale file says nothing about the watcher
        key = "down_" + user
        if pub.get("awatcher_ok") or not active(user):
            st.pop(key, None)
            continue
        st.setdefault(key, now)
        if now - st[key] >= WATCHER_GRACE:
            ok = restart(user)
            st[key] = now               # give the restart its own grace
            if now - st.get("watch_alert_" + user, 0) > 3600:
                st["watch_alert_" + user] = now
                alerts.append({"title": "%s: activity watcher down for %s" % (pc, user), "priority": 3, "tags": "eyes",
                               "body": "%s. Until it runs, an open browser counts as FUN." %
                                       ("Restarted it" if ok else "Restart failed")})


def check_policy(conf, alerts):
    live, ref = conf.get("policy"), conf.get("reference")
    if not live or not ref or not os.path.exists(ref):
        return
    if time.time() - os.path.getmtime(ref) < 120:
        return  # Ansible is writing the policy now (reference first, then the live file)
    want = open(ref, "rb").read()
    try:
        have = open(live, "rb").read()
    except OSError:
        have = None
    if have == want:
        return
    os.makedirs(os.path.dirname(live), exist_ok=True)
    tmp = live + ".hawkins-tmp"
    shutil.copyfile(ref, tmp)
    os.chmod(tmp, 0o644)
    os.replace(tmp, live)
    alerts.append({"priority": 4, "tags": "warning", "title": "%s: Firefox policy restored" % conf["pc"],
                   "evidence": ["@seat"], "reason": "Firefox policy file changed",
                   "body": "The Firefox policy file was %s. The guard restored it (VPN off, Shorts blocked, no "
                           "add-ons). Firefox uses it at its next start." % ("missing" if have is None else "changed")})


def check_vpn(conf, state, alerts):
    seen = state.setdefault("vpn", {})
    for key in [k for k in seen if not os.path.isdir(k.split("|", 1)[1])]:
        del seen[key]  # profile deleted
    for user in conf.get("users", []):
        try:
            pw = pwd.getpwnam(user)
        except KeyError:
            continue
        home = pw.pw_dir
        for prefs_js in sorted(glob.glob(home + "/.var/app/org.mozilla.firefox/config/mozilla/firefox/*/prefs.js")
                               + glob.glob(home + "/.var/app/org.mozilla.firefox/.mozilla/firefox/*/prefs.js")
                               + glob.glob(home + "/.mozilla/firefox/*/prefs.js")):
            prof = os.path.dirname(prefs_js)
            try:
                prefs = read_prefs(read_file(prefs_js, owner=pw.pw_uid).decode("utf-8", "replace"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as e:      # one odd profile must not hide the others
                print("%s: Firefox profile not checked: %s" % (user, e), file=sys.stderr)
                continue
            new = vpn_signals(prefs, os.path.exists(os.path.join(prof, "signedInUser.json")))
            key = "%s|%s" % (user, prof)
            for line in vpn_alerts(user, os.path.basename(prof), seen.get(key), new):
                alerts.append({"priority": 4, "tags": "rotating_light", "title": "%s: Firefox VPN or account" % user,
                               "body": line, "evidence": [user], "reason": line[:200]})
            seen[key] = new


def check_games(conf, state, alerts):
    pos = state.get("timekpr", {})
    try:
        st = os.stat(TIMEKPR_LOG)
    except OSError:
        return
    if pos.get("inode") != st.st_ino or pos.get("offset", 0) > st.st_size:
        if not pos:  # first run: start at the end, do not replay old days
            state["timekpr"] = {"inode": st.st_ino, "offset": st.st_size}
            return
        pos = {"inode": st.st_ino, "offset": 0}  # log rotated: read the new file from the start
    with open(TIMEKPR_LOG, "rb") as f:
        f.seek(pos.get("offset", 0))
        data = f.read()
    data = data[:settled(data, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - KILL_WAIT)))]
    state["timekpr"] = {"inode": st.st_ino, "offset": pos.get("offset", 0) + len(data)}
    kills = parse_kills(data.decode("utf-8", "replace").splitlines())
    if not kills:
        return
    try:
        jr = subprocess.run(["journalctl", "--since", "-6h", "--no-pager", "-o", "short-unix", "SYSLOG_IDENTIFIER=steam"],
                            capture_output=True, text=True, timeout=60).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        jr = []
    starts = steam_starts(jr)
    names = {}
    for acf in glob.glob("/home/*/.local/share/Steam/steamapps/appmanifest_*.acf") + glob.glob("/home/*/.steam/steam/steamapps/appmanifest_*.acf"):
        try:
            m = re.search(r'"name"\s+"([^"]+)"', read_file(acf, 1 << 20).decode("utf-8", "replace"))
        except OSError:
            continue
        num = re.search(r"appmanifest_(\d+)", acf)
        if m and num:
            names[num.group(1)] = " ".join(m.group(1).split())
    users = {p.pw_uid: p.pw_name for p in pwd.getpwall()}
    recent = state.setdefault("games", {})
    now = time.time()
    for key, prio, title, body in kill_alerts(kills, starts, names, users,
                                             lambda s: time.mktime(time.strptime(s, "%Y-%m-%d %H:%M:%S"))):
        if now - recent.get(key, 0) < GAME_REPEAT:
            continue
        recent[key] = now
        alerts.append({"priority": prio, "tags": "video_game", "title": title, "body": body})
    for k in [k for k, v in recent.items() if now - v > 86400]:
        del recent[k]


def take_evidence(alerts, run=None):
    """Rule broken (#113): one screenshot per named user with an unlocked screen; say so in the alert."""
    run = run or (lambda argv: subprocess.run(argv, capture_output=True, text=True, timeout=60).stdout.strip())
    for m in alerts:
        users = m.pop("evidence", None) or []
        reason = m.pop("reason", m.get("title", ""))
        saved = []
        for user in users:
            try:
                out = run([EVIDENCE_BIN, user, reason])
            except (OSError, subprocess.SubprocessError):
                continue
            if out.startswith("/"):
                saved.append(out.rsplit("-", 1)[-1][:-4] if user == "@seat" else user)
        if saved:
            m["body"] += "\nScreenshot saved on the PC (%s), kept 7 days." % ", ".join(saved)


def main():
    conf = load_json(CONF, None)
    if not conf:
        sys.exit("no config %s" % CONF)
    state = load_json(STATE, {})
    alerts = []
    for check in (lambda: check_policy(conf, alerts), lambda: check_vpn(conf, state, alerts),
                  lambda: check_games(conf, state, alerts), lambda: check_credits(conf, state, alerts)):
        try:
            check()
        except Exception as e:  # one broken check must not stop the others
            print("check failed: %r" % e, file=sys.stderr)
    try:
        take_evidence(alerts)
    except Exception as e:  # noqa: BLE001 (the alert matters more than the picture)
        print("evidence failed: %r" % e, file=sys.stderr)
    now = time.time()
    outbox = [m for m in state.get("outbox", []) if now - m.get("t", now) < OUTBOX_MAX_AGE]
    outbox += [dict(m, t=now) for m in alerts]
    try:
        env = read_env(NTFY_ENV)
    except OSError:
        env = None
    state["outbox"] = outbox[-50:]
    save_json(STATE, state)             # before sending: a run that dies here must not read the same logs again
    left, down = [], False
    for m in state["outbox"]:
        print("%s [p%d] %s: %s" % (conf["pc"], m["priority"], m["title"], m["body"]))
        try:
            if down or not env or not send(env, m):
                raise OSError("ntfy does not answer" if down else "ntfy refused" if env else "no ntfy config")
        except Exception as e:  # noqa: BLE001 (one bad message must not stop the others)
            print("not sent, will retry: %s" % e, file=sys.stderr)
            left.append(m)
            # No answer at all (not an HTTP error): do not wait 15 s for each of the other messages too.
            down = down or (isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError))
    state["outbox"] = left
    save_json(STATE, state)


if __name__ == "__main__":
    main()
