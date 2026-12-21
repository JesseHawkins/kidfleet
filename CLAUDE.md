# CLAUDE.md: kidfleet

Operators and new sessions: read `docs/handover.md` first (what runs, health checks, rules, risks).

Custom Bazzite KDE image and per-PC automation for three kids' desktops. **Start with
`docs/tooling-guide.md`**: which tool to run for which job (usage and web reports, hours and wall
chart, start menu review, image sync, playbooks). Then read
`docs/plan.md`: it is the source of truth for design, decisions and lessons. Open work is
in GitHub issues, grouped by milestone (M2 to M7); parked ideas carry the `parking-lot` label.

## Where you run

- Claude Code runs on **homelab** (Fedora 45), in this repo clone, as `jesse`.
- Kids, PCs and addresses come from `local/site.yml` (gitignored): `python3 admin/kidfleet-setup.py show`.
  The repo uses example names only (kids `ada`, `ben`, `cleo` on `kidpc-ada` and so on). Same hardware,
  same image. Accounts on each: `jesse` (admin, wheel), the kid, `guest`. The real names are in
  `CLAUDE.local.md` (gitignored).
- SSH: `ssh jesse@kidpc-<name>`, key only. Root login is off.
- **sudo on the PCs is passwordless for `jesse` during the build** (`ansible/build-sudo.yml`, #11).
  Run sudo over `ssh jesse@kidpc-<name> 'sudo -n ...'`. Remove it when the build ends:
  `ansible-playbook build-sudo.yml -e state=absent` (issue #42).

## Autonomy (Jesse, Dec 3, 2026). This project only, for now.

The kids use the PCs every day (live since Dec 18). Claude owns the build and the upkeep.

**When (every day):**
- Kid time, 08:30 to 20:00 (from 07:30 on school days): read-only checks and `--check` runs only.
- Maintenance window, 22:00 to 23:00: the same. The PCs update and reboot by themselves then.
- Any other time: changes are fine. Before a reboot or a session test, check that no kid session is active and unlocked.
- Merge an image change only when its build and the check on the test PC can finish before 21:30.

Do not wait for approval on: PRs and merges (including `recipes/` and `files/` once the PR build is
green), image syncs, reboots, kid-session tests, Timekpr changes, per-PC config, installs. Test on
the test PC first (the first kid in `local/site.yml`), then roll out to the others without asking. Prove it on the PC, not just in CI.

Ask Jesse only for things Claude cannot do or should not decide:
- Purchases, accounts and credentials (Steam, Google, Microsoft, Autodesk, NAS, DNS filter login).
- Physical work (BIOS, dummy plugs, hardware, cables).
- Policy on the kids themselves (screen-time numbers, guest rules, what content is allowed).
- Anything outside this project's folder on homelab, and anything on the NAS or homelab server.

Hard limits:
- Never delete or change data on the NAS or on homelab outside this project's folder and its files.
- Never reboot, suspend or power off homelab. PCs may be rebooted outside kid time and the maintenance window.
- Never put secrets in the repo (it is public). Never put a real value from `local/site.yml` (kid names, host
  names, addresses) in a tracked file or a commit message: use the example names. The pre-push hook runs
  `python3 admin/privacy-check.py --history`; never skip it.
- No force pushes, no rewriting `main`.

When something looks odd: stop, step back, research how others solve it (docs, upstream issues,
distro defaults), and pick the simple, maintainable, off-the-shelf fix. Do not build a clever hack
Jesse must support forever. Say what is proven and what is not.

## How Jesse works

- Terse, procedure-style replies. One step at a time. Numbered steps, one action each,
  imperative verb first. Exact commands in one code block.
- Don't guess. Read state from the system (command output), not from labels, memory or
  assumptions. Trust that Jesse ran what you asked; ask for output.
- Say when you don't know or are estimating. Don't call something a bug until you've shown it
  is one; say what is proven and what isn't.
- Test scripts before handing them over (see Testing).
- Prefer open-source, off-the-shelf tools. Pin versions.
- Never use em dashes in anything you write.

## Repo layout

| Path | What | Triggers image build |
| --- | --- | --- |
| `recipes/recipe.yml` | BlueBuild recipe | yes |
| `files/system/` | Copied into the image at `/` | yes |
| `files/scripts/` | Build-time scripts (`type: script` module) | yes |
| `catalog/` | Kid software list and menu generator. Edit `software.yml`, run `python3 catalog/gen_menu.py`, commit the generated `files/system/` output | yes (writes `files/system/`) |
| `admin/` | Scripts run from homelab (`kidpc-sync.sh`, `kidpc-rebase.sh`, `kidpc-wake.sh`, `kidpc-usage.sh`, `kidpc-web-report.py`, `make-schedule-sheet.py`, `make-lmms-projects.py`, `webgames-blocklist.txt`). `kidlib.py` holds the shared helpers. Guide: `docs/tooling-guide.md` | no |
| `ansible/` | Per-PC config. Run from `ansible/` (uses `ansible.cfg`; add `-K` when build sudo is off) | no |
| `docs/` | Plan and notes | no |

Every merge to `main` that touches the image paths builds a new image, and the PCs install it
on their next daily update even without `kidpc-sync.sh`. `build.yml` holds the exact path list; PRs always build, and
`main` also builds nightly. Treat `main` as production.

## Git workflow

1. One branch per issue: `<issue>-<short-slug>` (for example `2-getuserinfo-mismatch`).
2. Small commits; message says what and why. Reference the issue (`Refs #2`).
3. Push and open a PR with `Closes #N`. For image changes, the PR build must be green.
4. Claude merges its own PRs with `gh pr merge N --merge` once the PR build is green. `main` is
   protected (PR plus the three jobs of `checks.yml`; admins can bypass). GitHub does not require the image build: check it yourself. Never push to `main` directly.
5. After merge: wait for the build of the MERGE commit (match the run's head SHA), then
   `bash admin/kidpc-sync.sh <test PC>`, verify on it, then `bash admin/kidpc-sync.sh`.
6. Update `docs/plan.md` (Status, Decisions, Lessons) in the same PR when behavior or a decision changes.

Issue numbers: `#N` is this repo, `old#N` the private repo before v2.0.0 (`docs/history.md`). In `docs/plan.md` and in older
code comments a bare `#N` is an old number. Write `old#N` in new text.

Issues: new work gets an issue with a "Done when" checklist, a milestone, and labels
(`area:*`, `type:*`, `needs-jesse`, `blocked`, `in-progress`). Ideas that are not scheduled get
`parking-lot` and no milestone. Close issues through PRs or with a comment saying how it was verified.

## Testing

- Ansible: `bash ansible/tests/run.sh` runs `timekpr.yml` against `tests/timekpra-mock` (no PCs
  touched): syntax, check mode sends nothing, apply, second run `changed=0`. Run it after any
  change under `ansible/`. Also `ansible-lint --offline` if installed.
- Against a PC: always `--check -l <test PC>` first, then apply to it, then a second run must be `changed=0`.
- Image: shell scripts `bash -n`; YAML parses; for `tmpfiles.d`/`sysusers.d`, test with
  `systemd-tmpfiles --root=<tmp>` / `systemd-sysusers --root=<tmp>`.
- Never assume a build or deploy worked: check the Actions run, then check the PC.

## Known platform facts (see docs/plan.md for detail)

- Fedora 45, Python 3.15, Plasma Wayland. `rpm-ostree` image-based: `/usr` read-only.
- Package files under `/var` and `%post` groups do not reach installed PCs: use
  `/usr/share/factory` + `tmpfiles.d` (`C`) and `sysusers.d`.
- `/etc` files changed locally are not replaced by image updates; manage daemon-rewritten config with Ansible.
- Timekpr: trust `/var/lib/timekpr/config/timekpr.<user>.conf` over `timekpra --getuserinfo` for PLAYTIME booleans. Cause: client prints `str(dbus.Boolean)`, which is `"1"` (#2).
- Ansible `junk after the JSON data` warning: pam_systemd (systemd 258+) writes an OSC 3008 marker to the sudo pty. Fixed by `usetty = False` in `ansible/ansible.cfg` (#13).

## Never

- Secrets in the repo (it is public): passwords, keys, tokens, Wi-Fi keys. Use prompts or Ansible Vault.
- `provision-kidpcs.sh` in the repo (it holds passwords).
- Force pushes, rewriting `main`, or deleting branches you didn't create.

## Current focus (Dec 19, 2026)

Live in enforce mode for all three kids since Dec 18 (v1.0.0). Public since Dec 20 (v2.0.0). Phase: maintenance and polish.
Before a change, read `docs/handover.md`. Releases and their contents: `CHANGELOG.md` (add an entry
with each PR that changes behavior). Next milestones: M5 accounts and Steam, M6 reliability (backups,
monitoring), M7 homelab side. Open issues hold the "Done when" lists.
