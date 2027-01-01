# Operator handover: kidfleet

For a new Claude session (or person) that must run, watch and fix this system without the build history.
Read this file first. It is the summary; the other docs are the detail. Written Dec 18, 2026, the day the
system went live. Update it when something here changes.

## 1. What this is

Three kid desktops (Bazzite KDE, a custom image) with screen time, game time, web filtering, a
fun-credit economy and parent controls from the phone. Live in enforce mode for all three kids since
Dec 18, 2026, 07:41. Phase now: maintenance and polish.

The kids use these PCs every day. Treat every PC, the homelab timers and `main` as production.

## 2. How to read in (protect your context)

| Order | File | Why |
| --- | --- | --- |
| 1 | `docs/handover.md` (this) | What runs, how to check it, the rules |
| 2 | `CLAUDE.md` | Autonomy, hard limits, git flow, testing |
| 3 | `docs/tooling-guide.md` | Which command for which job |
| 4 | `docs/plan.md` | Decisions and lessons, by date. **Do not read it whole.** `grep -n '#<issue>'` or a keyword, then read that section |
| as needed | `docs/credits-design.md` | The credit engine rules (FUN, PC TIME, bank, sales) |
| as needed | `docs/parent-cheat-sheet.md` | What the parents can do from the phone |
| as needed | `docs/wall-display.md` | Kindle wall display |

Open work: `gh issue list`, grouped by [milestone](https://github.com/JesseHawkins/kidfleet/milestones);
`parking-lot` = ideas, not scheduled. Issue numbers: `#N` is an issue in this repo, `old#N` one of the private repo
(list: `docs/history.md`). In `docs/plan.md`, and in code comments from before Dec 20, 2026, a bare `#N` is an old number.
`python3 admin/kidpc-state.py` shows the 3 PCs side by side; it is the fastest way to see "now".

## 3. Inventory

| Thing | Where | Notes |
| --- | --- | --- |
| kidpc-cleo, kidpc-ben, kidpc-ada | LAN .20, .21, .22 | Same hardware: 512 GB NVMe (`/var/home`), 1 TB HDD (`sda`). Bazzite F45, Plasma 6 Wayland. Autologin to the kid |
| Accounts on each PC | `jesse` (uid 1001, wheel), the kid (uid 1000), `guest` | Root login off. SSH key only: `ssh jesse@kidpc-<name>` |
| homelab (Fedora 45) | runs the repo clone, the user timers, Ansible | **Never reboot, suspend or power off homelab** |
| Repo | github.com/JesseHawkins/kidfleet | **PUBLIC.** `main` is protected and is production |
| Image | built by GitHub Actions (BlueBuild) on every merge that touches `recipes/` or `files/` (a catalog change writes `files/`), and nightly | PCs pull it in the nightly window |
| AdGuard Home | origin .250, replica .251 | Kid DNS filter. Credentials: `/srv/homelab/config/secrets/adguard.env` (never print) |
| ntfy | `https://ntfy.example.com` (on the NAS) | Topics `kidpcs` (alerts, replies), `kidpcs-ctl` (parent commands) |
| TidyQuest | `tidyquest.example.com`, a container on homelab (on the NAS until Dec 18) | Chores. The bridge is connected (Dec 21); the chore list is still empty (#49). Kid IPs skip Authentik (front Caddy `@kids` rule); TidyQuest login still applies |
| UniFi (USG-Pro-4) | gateway | Key: `/srv/homelab/config/secrets/unifi.env`. Traffic rules do not work on this gateway (plan.md, Dec 14) |
| NAS | holds ntfy, AdGuard replica logs, `automation-support` share | **Never delete or change NAS data** |

## 4. What runs, where, when

### On each PC

| Unit | When | Does |
| --- | --- | --- |
| `hawkins-credits.timer` (root) | every 30 s | Credit engine `/usr/local/libexec/hawkins-credits`: FUN and PC TIME meters, sets Timekpr, sends warnings. Config `/etc/hawkins/credits.json`; data `/var/lib/hawkins-credits/` (log 14 days, days 60 days) |
| Timekpr-nExT | always | Enforces PC hours and PlayTime (kills games). Log `/var/log/timekpr.log` |
| `hawkins-screentime` timer | every minute | Game windows to the minute (off in enforce mode; the engine does it) |
| `hawkins-guard.timer` (root) | every minute | Restores the Firefox policy if changed; alerts on Firefox VPN, Mozilla account, watcher down |
| `hawkins-awatcher.service` (user, kid and guest) | in each graphical session | awatcher 0.4.0 (built from source, pinned sha256): focused window, idle. Port 20000+uid |
| `hawkins-aw-web.socket` (user, kid only) | always in the kid's session | Forwards 127.0.0.1:5600 (aw-watcher-web in Firefox) to the kid's awatcher |
| uupd | 22:00 daily | Downloads and stages the new image and Flatpaks |
| `hawkins-maintenance-reboot` | 22:50 daily | Reboots to apply. Skips when uupd still runs, the screen is unlocked, or `/run/hawkins-hold-reboot` exists |

Kid hours (`timekpr_schedule_sets` in `ansible/group_vars/kidpcs.yml`): school days PC 07:30-20:00,
games 16:15-19:30 (Wed 14:15). Out of school and weekends PC 08:30-20:00, games 09:30-19:30.
School breaks come from `local/calendars/` (gitignored). Winter break: Dec 19, 2026 to Jan 3, 2027.

### On homelab (user units of `jesse`, files in `admin/systemd/`)

| Timer | When | Does |
| --- | --- | --- |
| `kidpc-webgames` | every minute | Writes the managed web-games section of the AdGuard rules for the kid IPs |
| `kidpc-infractions` | every 2 min | Blocked-site alerts to ntfy |
| `kidpc-credits` | every 5 min | Pushes parent inputs (awards, days, sales) to the PCs |
| `kidpc-wall` | every 5 min | Kindle wall display image |
| `kidpc-schedule` | 00:10 | Applies the day's Timekpr schedule from the school calendar |
| `kidpc-usage-snapshot` | 20:10, 23:50 | Day files of DNS, Firefox, Steam, apps per kid in `local/usage/` |
| `kidpc-weekly` | 23:55 daily, Sun 18:00 | Collects day files and website minutes; sends the weekly report on Sunday |
| `kidpc-build-check` | 12:00 | Fails when the newest image build of `main` failed or the last good one is over 26 hours old. The failure goes to ntfy `infra` |
| `kidpc-ctl.service` | always | Listens on `kidpcs-ctl` for parent commands |
| `kidpc-tidyquest.service` | always (polls 20 s) | Chore ticks to ntfy approvals to FUN awards |

The main clone on homelab (the folder `kidpc-schedule-timer.sh install` ran from) runs these
timers. `git pull` in it deploys `admin/` changes. Work in worktrees, not in the main clone.

## 5. Data

| Data | Where | Sensitivity | Backup |
| --- | --- | --- | --- |
| Secrets (ntfy tokens, kid passwords, TidyQuest, calendar URL) | `local/secrets/` (0600, gitignored) | High | **Unknown: check that homelab's backup covers the repo clone's `local/`** |
| Parent ledger, awards, proposals | `local/credits/` | Kid data | same |
| Usage history (DNS, web, games per day) | `local/usage/` | Kid data | same |
| School calendars | `local/calendars/` | Says which school the kids attend: keep out of git | same |
| Engine state, logs, day files | each PC, `/var/lib/hawkins-credits/` | Kid data | **None.** The nightly collect copies day files to homelab |
| Kid home folders (art, music, saves) | each PC, `/var/home/<kid>` | Kid data | **None.** Restic is planned, not built (#6, #13) |
| ActivityWatch data | each PC, kid's `~/.local/share/activitywatch` | Kid data | None |

**`local/` is a real folder in the main clone** (since Dec 21, 2026). It holds the only current copy of every `local/`
row above. Never run `git clean -x` or `-X` in the main clone, and never delete the clone: both would erase it.
The old private clone next to it keeps a copy from the day of the move. It gets no new data.

## 6. Health checks (run these; compare with the expected result)

| Check | Command | Healthy |
| --- | --- | --- |
| PCs match each other | `python3 admin/kidpc-state.py` | `0 row(s) differ` (a `!` row is drift) |
| Meters and watchers | `python3 admin/kidpc-credits.py status` | every kid has a mode `enfor`, no `(watcher not running)` |
| Engine errors today | `ssh jesse@kidpc-<pc> "sudo -n grep -c -e tk_err -e aw_err -e notify_err /var/lib/hawkins-credits/log/$(date +%F).jsonl"` | 0 |
| Last night's update and reboot | `ssh jesse@kidpc-<pc> 'journalctl -b -1 -u hawkins-maintenance-reboot -o cat; rpm-ostree status --booted'` | Rebooted at 22:50 or a logged reason to skip; booted image = newest build |
| Image build | `gh run list -w build.yml -b main -L 5` | Newest run is green and from the last 30 hours (GitHub starts the nightly build up to 9 hours late). If it failed: "When the image build fails" below |
| Guard | `ssh jesse@kidpc-<pc> 'sudo -n journalctl -u hawkins-guard --since today -o cat'` | No restores, no alerts you cannot explain |
| Web-games DNS section | `python3 admin/kidpc-webgames-dns.py --status` | Both AdGuard servers in step; verdicts as listed |
| Homelab timers | `systemctl --user list-timers 'kidpc-*'; systemctl --user --failed` | All scheduled; no failed units |
| Chores bridge | `python3 admin/kidpc-tidyquest.py status` | Runs without an error; `pending` lists ticks waiting for a parent |
| Ansible drift | `cd ansible && ansible-playbook <playbook>.yml --check` | `changed=0` |
| Offline tests | `bash ansible/tests/run.sh` | `PASS` |
| PC disk | `ssh jesse@kidpc-<pc> df -h /var/home` | Under 80 %. **`/` shows 100 %: normal** (read-only composefs image) |

**When the NAS is off** (power outage, Dec 20): alerts and phone commands stop, because ntfy runs there. The
kids' limits still hold (the PCs count by themselves), and the web filter works through the origin server. Expect
`kidpc-webgames` and `kidpc-weekly` as failed units: both catch up by themselves when the NAS is back (seen that night).

### When the image build fails

The PCs keep the last good image, so a failed night is not urgent. They miss that day's OS updates until a build passes.

1. Find the failed run: `gh run list -w build.yml -b main -L 5`.
2. Read the error: `gh run view <run-id> --log-failed | grep -iE 'error|unknown' | tail -30`.
3. Use the row that matches. For any other error, find the cause first. Do not rerun blindly.

| Error | Meaning | Do |
| --- | --- | --- |
| `failed to push` with `blob unknown to registry` | The image was built. GHCR did not find layers that it had just received. Probably a short GHCR fault | Follow the steps below |
| `More than one provenance artifact found for ghcr.io/blue-build/cli` | The BlueBuild action v1.15.0 rejects its own CLI image before the build starts. Seen on Dependabot PR #56, not on `main` (v1.14.2) | Do not merge the PR. Do not turn off `verify_install`. Rerun the PR build after a new BlueBuild CLI or action release |

For `blob unknown to registry`:

1. Compare the commits: `gh run view <run-id> --json headSha -q .headSha` and `git ls-remote origin main`.
2. Same commit: `gh run rerun <run-id> --failed`. Different commit: `gh workflow run build.yml --ref main`, because a
   rerun builds the old commit and would publish an old image.
3. Wait: `gh run watch <run-id> --exit-status`. A build takes about 4 to 5 minutes.
4. Prove it. The date must be today and the signature must verify:
   `skopeo inspect --no-tags docker://ghcr.io/jessehawkins/kidfleet:latest | jq -r .Created` and
   `cosign verify --key cosign.pub ghcr.io/jessehawkins/kidfleet:latest`.
5. Add a row to the log below.
6. If the second try fails the same way, check <https://www.githubstatus.com>, wait an hour and try one more time.
   Then stop and open an issue.
7. If the log shows 3 failures in 30 days, open an issue to fix the cause. `retry_push_count` in `build.yml` does not help: BlueBuild
   CLI v0.9.45 ignores it for Docker builds (read in its source, Dec 31). Check a newer CLI first.

| Date | Run | Result |
| --- | --- | --- |
| Dec 31, 2026 | [#36](https://github.com/JesseHawkins/kidfleet/actions/runs/52976234711) | Push failed on 12 layers. Same commit and same Bazzite base as the good build of Dec 30. Hours later GHCR had all 12. The rerun passed with no change; date and signature checked |

## 7. Alerts that already exist (consume them; do not duplicate)

All go to ntfy `kidpcs`: blocked-site lookups (homelab, 2 min), Firefox VPN or Mozilla account or
policy change (PC guard, 1 min), awatcher down 3 min in an active session (guard restarts it),
games closed by Timekpr, TidyQuest down 15 min, TidyQuest strict mode off, chore approvals.
One alert goes to the homelab topic `infra` (Jesse only): a failed or missing image build, daily at 12:00 until it is fixed (#59).
Parents read `kidpcs` on their phones. Do not flood it: an IT alert channel should be a separate topic.

## 8. Rules of engagement for an automated operator

- Inherit the hard limits in `CLAUDE.md`: no secrets in the repo, no NAS data changes, homelab never
  reboots, no force pushes, no rewriting `main`. PCs may reboot, but see the next rule.
- **Kid time is off limits for changes.** Kids use the PCs from 07:30 (08:30 off school) to 20:00.
  Make changes that a kid could notice (reboots, Firefox restarts, Plasma restarts, Timekpr runs) in
  the 22:00 to 23:00 window, or when Jesse says a PC is free. Reading state is fine at any time.
- `timekpr.yml` resets the allowed hours: it ends any extension or gift a parent gave today. Do not
  run it in kid hours without a reason.
- Steam: normal launches only. No client automation, nothing that risks a ban or lock of the kids'
  accounts.
- Kid passwords (`local/secrets/kid-passwords.env`) are for real-screen tests only. Never on a command
  line, never in output. `admin/kidpc-input.py` handles them.
- **GitHub issues in this repo are public.** Security findings (exposed ports, weak config, intrusion
  signs) and anything with names of family accounts go to a private tracker, not here.
- Kid data (usage, ledgers, calendars, screenshots) stays in `local/` or on the PCs. Never in git, never
  in an outside service.
- Other Claude sessions may work on this repo at the same time (Dec 18: a TidyQuest session). Pull
  first; one branch per issue; resolve conflicts by keeping both sides' notes in plan.md.
- Ansible: `--check -l kidpc-ben`, apply to ben, second run `changed=0`, then ada and cleo.
- Prove on the PC, not only in CI. Say what is proven and what is not.

## 9. Known risks and debt (security first)

| Risk | Issue | Note |
| --- | --- | --- |
| Passwordless sudo for `jesse` on the PCs (build mode) | #42, `build-sudo.yml` | Must go when the build ends. The usage snapshot and daily timer depend on it: choose a replacement first (narrow sudoers rules) |
| Secrets in plain env files on homelab | #9 | Ansible Vault or similar planned |
| No backups of PCs or kid files | #6, #13 | Restic to NAS and local HDD planned, not built |
| `local/` on homelab backup unverified | none | Holds secrets and all kid history |
| Secure Boot: firmware lacks the 2023 Microsoft UEFI CA | old#133 | `bootloader-update.service` is skipped while nothing waits. A failed unit means a bootloader update waits on the certificate: do not ignore it |
| TidyQuest trusts kid IPs (no Authentik) | plan.md Dec 18 old#167 | Registration is off; a new LAN device on a kid IP would skip Authentik |
| Firefox extensions install as "latest" from addons.mozilla.org | firefox-policy.yml | Not pinned; Firefox updates them |
| aw-watcher-web sends to a fixed port 5600 | old#94 | Guest browsing during a kid session can land in the kid's data until upstream PR ActivityWatch/aw-watcher-web#277 ships |
| Engine logs warnings for users without a session | #32 | Log noise; a late guest login misses the 15-minute warning |
| No monitoring agent on the PCs | #7 | Health is read over SSH today |
| Remote desktop needs manual steps | #8 | |
| Steam seemed to run overnight (servers contacted until 01:20, Dec 6) | none | Unexplained |
| GitHub stops the nightly image build after 60 days with no repo activity | `build.yml` | The PCs then get no OS updates. Check the date of the last build each month; `gh workflow enable build.yml` turns it on again |

## 10. Gotchas that cost hours

- rpm-ostree: `/usr` is read-only. Files under `/var` and `%post` groups in the image do not reach
  installed PCs: use `/usr/share/factory` + `tmpfiles.d` and `sysusers.d`. `/etc` changed on a PC is
  not replaced by image updates.
- Timekpr: trust `/var/lib/timekpr/config/timekpr.<user>.conf` over `timekpra --getuserinfo` for
  PlayTime booleans (old#2). `--settimeleft X` gives min(X, allowed hours left).
- Ansible: `usetty = False` in `ansible.cfg` (systemd 258 writes a marker to the sudo pty, old#13). An
  apostrophe in a shell comment inside a task breaks argument parsing.
- KDE app cache (sycoca) sees changes by folder time only: touch the folder after rewriting a file in
  it. `kbuildsycoca6` through runuser exits 255 silently.
- `ydotool type` drops Shift on these PCs. Use `admin/kidpc-input.py` (sends explicit Shift).
- A shell heredoc ends an `&&` chain: commands after it run even if an earlier step failed.
- Never start a text console (`systemd-run TTYPath=`) on a PC: kmscon kept DRM master and Cleo's screen
  showed text until a reboot (Dec 16).
- Firefox reads its policy only at start. A Firefox left open for days runs the old policy.
- DPMS blanks idle screens: wake (move the mouse) before a visual check.
- `qdbus6` is not installed on the PCs: use `gdbus` or `busctl`.
- A git tag runs the workflows of the tagged commit. Tag only commits whose `build.yml` limits push
  builds to `main` (6c955a5 and later); a build from an old commit could publish an old image (Dec 19).
- KDE re-registers app shortcuts at every login from the system desktop files: remove a shortcut in the
  image, not per user (old#155). Test shortcuts with a real key press after a reboot.
- CI runs the tests in Fedora 45 as uid 1001 and on UTC runners: no test may assume uid 1000 or a time zone
  (`tests/run.sh` sets house time).

## 11. Starter prompt for the IT-team project

Paste this into the new session. Adjust paths if the new project lives elsewhere.

```text
You are the IT department for the Hawkins home: the homelab server, the NAS, the network, the services on
them (Immich, Authentik, Jellyfin, AdGuard, ntfy, Caddy, TidyQuest and the rest) and the three kid PCs of
the kidfleet project. Jesse is the owner. Your job: keep everything secure, current, backed up,
working and used, with as little of Jesse's time as possible, and leave a written record of everything.

Start by reading, in this order and nothing more until you need it:
1. docs/handover.md in the kidfleet clone on homelab (the kid PC
   system: what runs, health checks, rules, known risks). Its rules of engagement (section 8) bind you.
2. The homelab's own docs and configs (find them; do not guess). Inventory before you change anything.

What Jesse wants (his words, Dec 18): look at the whole infrastructure top to bottom on a regular
interval; make sure it is tight, secure, updated, backed up and working; no intrusions; people actually
use the services; no stale accounts; no disks filling up; every endpoint's OS updated. Do the work, and
note what you found: a knowledge base of "this broke because of this, here is what was done, here is how
the patch went in, here is how it was tested". Some checks nightly, some near real time.

Your first deliverable is a design for Jesse to approve, not changes. It must cover:
- Inventory: every host, service, account store, disk, backup job and update path, from the systems.
- Check tiers: near real time (service down, intrusion signs, disk full), nightly (updates, backups
  restorable, certificates, drift, accounts), weekly (usage, stale accounts, restore test, trends).
- Where each check runs (systemd timers, scheduled Claude Code runs, existing tools such as Uptime Kuma
  or Prometheus if present). Prefer off-the-shelf tools; pin versions.
- Tickets and knowledge base: where they live. This repo's issues are public, so security findings need a
  private tracker. Each fix gets a record: symptom, cause, change, test, rollback.
- An autonomy policy by risk: what you fix alone (with a record), what you fix in a maintenance window,
  what needs Jesse's yes. Default to report-only until Jesse approves a tier.
- Alerts: a separate ntfy topic for IT; the kid-PC topic `kidpcs` belongs to the parents.
- Your own safety: least privilege, no secrets in output or git, how a runaway job is stopped.

Hard limits until Jesse says otherwise: never reboot, suspend or power off homelab; never delete or change
data on the NAS; never print secrets; no force pushes; ask before anything that could lock out an
account, break the network, or interrupt the kids' PCs during kid hours (07:30 to 20:00).
```
