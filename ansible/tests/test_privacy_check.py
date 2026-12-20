"""admin/privacy-check.py: finds a private value in tracked files, passes when there is none."""
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
TOOL = ROOT / "admin/privacy-check.py"
EXAMPLE = (ROOT / "site.example.yml").read_text()


def run(extra):
    with tempfile.TemporaryDirectory() as d:
        site = pathlib.Path(d, "site.yml")
        site.write_text(EXAMPLE.replace("private_terms: []", "private_terms: %s" % extra))
        env = dict(os.environ, KIDFLEET_SITE=str(site))
        return subprocess.run([sys.executable, "-I", str(TOOL)], env=env, capture_output=True, text=True)


# The example names are in the repo on purpose; as private terms they must be found.
r = run('["Example Kid Words That Are Nowhere", "kidpc-ada"]')
assert r.returncode == 1 and "kidpc-ada" in r.stdout, r.stdout
# Kid names from the site file are private terms too.
assert "'ada'" in r.stdout, r.stdout
# Word boundaries: "bench" is not "ben".
with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d, "t.txt")
    sys.path.insert(0, str(ROOT / "admin"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("pc", TOOL)
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)
    rx = pc.pattern(["ben", "192.0.2.21"])
    assert not rx.search("bench 192.0.2.210 kidpc-bend")
    assert rx.search("Ben's PC") and rx.search("ip 192.0.2.21,")
# The example file itself means nothing private: pass.
env = dict(os.environ, KIDFLEET_SITE=str(ROOT / "site.example.yml"))
r = subprocess.run([sys.executable, "-I", str(TOOL)], env=env, capture_output=True, text=True)
assert r.returncode == 0 and "nothing private" in r.stdout, r.stdout
print("privacy-check: PASS")
