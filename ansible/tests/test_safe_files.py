"""files/hawkins_safe.py, and the root scripts that use it: a kid's odd files must not stop or redirect them.

A pipe in place of a file would make a plain open() wait for ever, so each script runs with a time limit.
Run: python3 -I ansible/tests/test_safe_files.py
"""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import types

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "files"))
import hawkins_safe as hs  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "files" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def refused(path, **kw):
    try:
        hs.read_file(str(path), **kw)
    except OSError:
        return True
    return False


with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    (d / "plain").write_text("hello world")
    (d / "link").symlink_to(d / "plain")
    os.mkfifo(d / "pipe")
    assert hs.read_file(str(d / "plain"), owner=os.getuid()) == b"hello world"
    assert hs.read_file(str(d / "plain"), 5) == b"hello"
    assert refused(d / "link") and refused(d / "pipe") and refused(d) and refused(d / "missing") and refused("/dev/zero")
    assert refused(d / "plain", owner=os.getuid() + 1)

    # Engine: a pipe as a Steam manifest. The other titles still load.
    apps = d / "home/.local/share/Steam/steamapps"
    apps.mkdir(parents=True)
    os.mkfifo(apps / "appmanifest_1.acf")
    (apps / "appmanifest_2.acf").write_text('"name"  "Good\nGame"')
    assert load("hawkins-credits").steam_titles(str(d / "home"), os.getuid()) == {"2": "Good Game"}

    # Display helper: a link at the temp name must not reach its target, a pipe must not hold the boot.
    root = d / "root"
    (root / "etc/hawkins").mkdir(parents=True)
    plug = {"edidIdentifier": "PLUG", "edidHash": "p", "uuid": "u"}
    (root / "etc/hawkins/dummy-display.json").write_text(json.dumps({"edid_ids": ["PLUG"], "users": [], "template": plug}))
    cfg = {u: root / "var/home" / u / ".config/kwinoutputconfig.json" for u in ("a", "b", "c", "e")}
    for f in cfg.values():
        f.parent.mkdir(parents=True)
    good = json.dumps([{"name": "outputs", "data": [{"edidIdentifier": "MON", "edidHash": "m", "uuid": "x"}]}])
    target = d / "target"
    target.write_text("precious")
    target.chmod(0o600)
    cfg["a"].write_text(good)
    pathlib.Path(str(cfg["a"]) + ".hawkins-tmp").symlink_to(target)
    os.mkfifo(cfg["b"])
    cfg["c"].write_text('{"not": ["a", "list"]}')
    cfg["e"].write_text(good)
    r = subprocess.run([sys.executable, "-I", str(ROOT / "files/hawkins-dummy-display.py"), "--root", str(root)],
                       capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    assert target.read_text() == "precious" and target.stat().st_mode & 0o777 == 0o600, "the link's target changed"
    assert "PLUG" in cfg["a"].read_text() and "PLUG" in cfg["e"].read_text(), r.stdout
    assert not cfg["a"].is_symlink() and r.stdout.count("skipped") == 2, r.stdout

# Playbooks: a registered output of a program that ran in a kid's session must not become shell text.
for f in [*ROOT.glob("*.yml"), *ROOT.glob("tasks/*.yml")]:
    for m in re.finditer(r"\{\{[^}]*\bstdout\b[^}]*\}\}", f.read_text()):
        line = f.read_text()[:m.start()].rsplit("\n", 1)[-1]
        assert re.match(r"\s*(WANT|loop|msg|fail_msg|dest|content):", line), "%s: %s%s" % (f.name, line, m.group(0))
# Every task that works in the kid's session has a time limit.
for name in ("kid-quiet", "kid-desktop"):
    for t in yaml.safe_load((ROOT / "tasks" / (name + ".yml")).read_text()):
        text = json.dumps(t)
        if re.search(r"cat |hawkins-kid-desktop (\{\{|wall)|readconfig6 --file (krunnerrc|\{\{)|\"wallpaper\"", text):
            assert "timeout" in t, "%s: %s" % (name, t["name"])

# sessions(): what loginctl says about a user's screen.
def screen(**kw):
    p = dict({"Class": "user", "Type": "wayland", "Active": "yes", "LockedHint": "no"}, **kw)
    hs.subprocess.run = lambda argv, **k: types.SimpleNamespace(
        stdout="3 1000 ben seat0\n" if argv[1] == "list-sessions" else "".join("%s=%s\n" % i for i in p.items()))
    return hs.sessions("ben")


real_run = hs.subprocess.run
assert screen() == (True, True) and screen(LockedHint="yes") == (True, False) and screen(Active="no") == (True, False)
assert screen(Type="tty") == (False, False) and screen(Class="manager") == (False, False) and hs.sessions("ada") == (False, False)
hs.subprocess.run = real_run
print("safe files: PASS")
