#!/usr/bin/env bash
# Offline tests: every tests/test_*.py, and timekpr.yml against tests/timekpra-mock (no PCs touched).
# Mock reproduces a kid PC's 0.5.11 output, including --userinfo showing
# PLAYTIME_* booleans as False while the saved file has the real values.
# Usage: bash ansible/tests/run.sh   (from anywhere)
set -euo pipefail
cd "$(dirname "$0")/.."
# House time: the PCs, homelab and the data files (school calendars, test windows) all use it.
# CI runners are on UTC; without this, naive times in the tests shift by 8 hours.
export TZ=America/Los_Angeles
# Tests use the example site settings, never local/site.yml (real names stay out of test output).
KIDFLEET_SITE="$(cd .. && pwd)/site.example.yml"
export KIDFLEET_SITE
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export ANSIBLE_BECOME_ASK_PASS=False HAWKINS_CALENDARS=$PWD/calendars.example
# Send each module over the open connection instead of as a file first. Only faster: same modules, same results.
export ANSIBLE_PIPELINING=True
recap() { grep -E '^localhost +:' | sed 's/  */ /g'; }
fail() { echo "FAIL: $*"; exit 1; }

# A new mock PC in $T/<name>. Sets TK_STATE and TK_DIR (read by the mock) and X (arguments for ansible-playbook).
mock_pc() {
  local d=$T/$1 H="0;1;2;3;4;5;6;7;8;9;10;11;12;13;14;15;16;17;18;19;20;21;22;23"
  export TK_STATE=$d/state.json TK_DIR=$d/cfg
  mkdir -p "$TK_DIR"
  python3 - "$H" "$TK_STATE" <<'PY'
import json, sys
H, st = sys.argv[1], sys.argv[2]
d = {f"ALLOWED_HOURS_{i}": H for i in range(1, 8)}
d.update({"ALLOWED_WEEKDAYS": "1;2;3;4;5;6;7", "LIMITS_PER_WEEKDAYS": ";".join(["86400"] * 7),
          "TRACK_INACTIVE": "False", "HIDE_TRAY_ICON": "False", "LOCKOUT_TYPE": "terminate",
          "PLAYTIME_ENABLED": "False", "PLAYTIME_LIMIT_OVERRIDE_ENABLED": "False",
          "PLAYTIME_UNACCOUNTED_INTERVALS_ENABLED": "True", "PLAYTIME_ALLOWED_WEEKDAYS": "1;2;3;4;5;6;7",
          "PLAYTIME_LIMITS_PER_WEEKDAYS": "0;0;0;0;0;0;0", "PLAYTIME_ACTIVITIES": "", "TIME_LEFT_DAY": "33571"})
json.dump(d, open(st, "w"))
PY
  "$PWD/tests/timekpra-mock" --setlockouttype ben terminate   # writes the saved file
  "$PWD/tests/timekpra-mock" --setlockouttype guest terminate
  : > "$TK_STATE.log"
  printf '[SESSION]\nTIMEKPR_USERS_EXCL = testtimekpr;gdm;gdm3;kdm;lightdm;mdm;lxdm;xdm;sddm;cdm\n[PLAYTIME]\nTIMEKPR_PLAYTIME_ENABLED = False\nTIMEKPR_PLAYTIME_ENHANCED_ACTIVITY_MONITOR_ENABLED = False\n' > "$d/timekpr.conf"
  printf '[kidpcs]\nlocalhost ansible_connection=local kid=ben admin_user=admin ansible_python_interpreter=%s\n' "$(command -v python3)" > "$d/inv.ini"
  X=(-i "$d/inv.ini" -e @group_vars/kidpcs.yml -e ansible_become=false -e timekpra_bin="$PWD/tests/timekpra-mock"
     -e screentime_bin="$d/bin/hawkins-screentime" -e screentime_conf="$d/etc/screentime.json" -e screentime_unit_dir="$d/units" -e screentime_manage_systemd=false -e screentime_owner="$(id -un)"
     -e timekpr_conf="$d/timekpr.conf" -e timekpr_user_dir="$TK_DIR" -e timekpr_manage_service=false -e kid_quiet_manage=false)
}

syntax_and_check_mode() {
  mock_pc check
  ansible-playbook timekpr.yml "${X[@]}" --syntax-check >/dev/null || fail "syntax"
  out=$(ansible-playbook timekpr.yml "${X[@]}" --check 2>&1) || true
  grep -q 'failed=0' <<<"$out" || fail "check mode: $out"
  grep -q -- '--userinfo' "$TK_STATE.log" || fail "check mode never read the mock"
  if grep -qv -- '--userinfo' "$TK_STATE.log"; then fail "check mode sent set commands"; fi
  echo "check mode: sends nothing"
}

apply_twice() {
  mock_pc apply
  r1=$(ansible-playbook timekpr.yml "${X[@]}" 2>&1 | recap) || true; echo "run 1: $r1"; [[ $r1 == *"failed=0"* ]] || fail "run 1"
  r2=$(ansible-playbook timekpr.yml "${X[@]}" 2>&1 | recap) || true; echo "run 2: $r2"; [[ $r2 == *"changed=0"* && $r2 == *"failed=0"* ]] || fail "run 2 not idempotent"
  grep -q '^TIMEKPR_USERS_EXCL = .*;admin$' "$T/apply/timekpr.conf" || fail "admin not excluded"
  test -s "$T/apply/etc/screentime.json" || fail "screentime.json not written"
}

# Jobs that need nothing from each other run side by side: the two mock PCs and every tests/test_*.py
# (a new test file needs no entry here). Each job gets a log, and counts only when it exits with 0.
mkdir "$T/log"
declare -A job
(syntax_and_check_mode) >"$T/log/check" 2>&1 & job[check]=$!
(apply_twice) >"$T/log/apply" 2>&1 & job[apply]=$!
for f in tests/test_*.py; do
  n=$(basename "$f" .py)
  python3 -I "$f" >"$T/log/$n" 2>&1 & job[$n]=$!
done
bad=()
for n in $(printf '%s\n' "${!job[@]}" | sort); do
  if wait "${job[$n]}"; then echo "ok   $n: $(tail -1 "$T/log/$n")"; else bad+=("$n"); fi
done
for n in "${bad[@]}"; do echo "--- $n"; cat "$T/log/$n"; done
[ ${#bad[@]} = 0 ] || fail "${bad[*]}"
echo "PASS"
