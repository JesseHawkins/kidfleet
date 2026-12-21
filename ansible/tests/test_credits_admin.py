"""Offline test of admin/kidpc-credits.py (#96, #97). Run: python3 -I ansible/tests/test_credits_admin.py"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import types
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[2]
os.environ["KIDPC_CREDITS_DATA"] = os.path.join(tempfile.mkdtemp(), "parents.json")
spec = importlib.util.spec_from_file_location("kc", ROOT / "admin" / "kidpc-credits.py")
kc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kc)
real_push = kc.push
kc.push = lambda quiet=False: 0          # never touch the PCs from a test


class FixedDate(dt.date):                         # the test dates are fixed, so "today" must be too
    @classmethod
    def today(cls):
        return cls(2026, 12, 15)


kc.dt = types.SimpleNamespace(date=FixedDate, datetime=dt.datetime, timedelta=dt.timedelta)
applied = []
kc.apply_schedule_now = lambda: applied.append(1)  # never start the real schedule job

cal_dir = pathlib.Path(tempfile.mkdtemp())
os.environ["HAWKINS_CALENDARS"] = str(cal_dir)
(cal_dir / "kids.txt").write_text("ben: elem\nada: elem\ncleo: middle   # older kid, other school\n")
(cal_dir / "elem.txt").write_text("# x\nout of school: 2026-12-19 to 2027-01-03   # winter break\nout of school: 2027-01-18  # MLK Day\n")
(cal_dir / "middle.txt").write_text("out of school: 2026-12-16\n")

kc.main(["award", "ben", "30", "Room", "cleaned", "--by", "Dad"])
kc.main(["award", "all", "15"])
kc.main(["day", "ada", "2026-12-16", "sick", "fever"])
kc.main(["day", "all", "2026-12-17", "free"])
kc.main(["sale", "--meter", "pc", "--rate", "0.5", "--match", "app=krita", "--from", "2026-12-14", "story", "art"])
d = json.load(open(os.environ["KIDPC_CREDITS_DATA"]))
assert [a["user"] for a in d["awards"]] == ["ben", "ben", "ada", "cleo"] and d["awards"][0]["seconds"] == 1800
assert d["awards"][0]["by"] == "Dad" and d["awards"][0]["note"] == "Room cleaned"
assert len({a["id"] for a in d["awards"]}) == 4, "unique ids"
assert d["user_days"]["ada"]["2026-12-16"]["kind"] == "sick" and d["days"]["2026-12-17"]["kind"] == "free"
assert d["sales"][0]["to"] == "2026-12-20" and d["sales"][0]["users"] == ["*"]
assert oct(os.stat(os.environ["KIDPC_CREDITS_DATA"]).st_mode & 0o777) == "0o600"
inp = kc.build_inputs(d, dt.date(2026, 12, 15), "ben")
off = inp["offdays"]
assert off["2026-12-19"] == "winter break" and off["2027-01-03"] == "winter break", off
assert off["2027-01-18"] == "MLK Day" and "2026-12-18" not in off and len(off) == 17, len(off)
assert kc.build_inputs(d, dt.date(2026, 12, 15), "cleo")["offdays"] == {"2026-12-16": "no school"}, "per school"
assert "next day off: 2026-12-19 (winter break)" in kc.next_off("ada", dt.date(2026, 12, 15))
assert inp["user_days"]["ada"]["2026-12-16"]["kind"] == "sick" and inp["sales"][0]["match"] == {"app": "krita"}
inp = kc.build_inputs(d, dt.date(2027, 1, 30), "ben")
assert inp["sales"] == [] and inp["days"] == {}, "old days and sales drop out"
for bad in (["award", "ben", "0"], ["award", "bob", "10"], ["sale", "--meter", "fun", "--rate", "2", "--match", "app=x", "n"]):
    try:
        kc.main(bad)
    except SystemExit as e:
        assert e.code not in (0, None)
        continue
    raise SystemExit("FAIL: accepted " + " ".join(bad))
assert applied == [], "a day in the future does not re-apply the schedule"
kc.main(["day", "cleo", "today", "sick"])
assert applied == [1], "a day set for today re-applies the schedule now"
kc.main(["award", "guest", "10"])
d = json.load(open(os.environ["KIDPC_CREDITS_DATA"]))
assert d["awards"][-1]["user"] == "guest", "guest by name"
assert "guest" not in kc.kids("all"), "all is the kids only"

# A sale the PCs cannot use is refused: a bad pattern, a bad date, an unknown kid, an end before the start.
sale = ["sale", "--meter", "fun", "--rate", "0.5"]
for bad in (["--match", "title=*minecraft*", "n"], ["--match", "app=x", "--to", "12/27", "n"],
            ["--match", "app=x", "--users", "ben,bob", "n"], ["--match", "app=x", "--to", "2026-12-01", "n"]):
    try:
        kc.main(sale + bad)
    except SystemExit as e:
        assert isinstance(e.code, str), e.code                # words for the parent, not an exit number
        continue
    raise SystemExit("FAIL: accepted " + " ".join(bad))
kc.main(sale + ["--match", "title=^Mine", "--users", "ben,ada", "--to", "2026-12-20", "ok"])
assert json.load(open(kc.DATA))["sales"][-1]["users"] == ["ada", "ben"]

# Writers at the same time: no change is lost.
before = len(json.load(open(kc.DATA))["awards"])
with ThreadPoolExecutor(8) as ex:
    list(ex.map(lambda i: kc.main(["award", "ben", "1", "n%d" % i]), range(40)))
assert len(json.load(open(kc.DATA))["awards"]) == before + 40, "an award was lost"

# push: a PC that is off is normal, any other failure is an error.
kc.push = real_push
Result = types.SimpleNamespace
for code, err, want, text in ((0, "", 0, "pushed"), (255, "timed out", 0, "not reachable, the next push catches up"),
                              (1, "sudo: a password is required\n", 1, "FAILED: sudo: a password is required")):
    kc.kidlib.ssh_run = lambda *a, **k: Result(returncode=code, stderr=err, stdout="")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert kc.push() == want, (code, err)
    assert text in out.getvalue(), out.getvalue()

# A broken ledger stops the command. It is never replaced by an empty one.
kc.DATA.write_text('{"awards": [')
for cmd in (["award", "ben", "5"], ["push"]):
    try:
        kc.main(cmd)
        raise AssertionError("ran on a broken ledger")
    except SystemExit as e:
        assert "cannot read the ledger" in str(e.code), e.code
assert kc.DATA.read_text() == '{"awards": ['
print("credits admin tests: PASS")
