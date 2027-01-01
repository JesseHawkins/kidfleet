# Changelog

All notable changes, newest first. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions follow [Semantic Versioning](https://semver.org/) for the system as a whole: the image,
the Ansible playbooks and the homelab tools ship together from `main`.

Every entry links its pull request. Before 2.0.0 that is an `old#N` number of the private repository
([`docs/history.md`](docs/history.md)). The reasons and the proof for each change are in the dated
sections of [`docs/plan.md`](docs/plan.md).

## [Unreleased]

### Added
- Daily check of the nightly image build, with an alert to the homelab `infra` topic. ([#59](https://github.com/JesseHawkins/kidfleet/issues/59))
- Runbook for a failed image build in [`docs/handover.md`](docs/handover.md), with a log of failures. ([#57](https://github.com/JesseHawkins/kidfleet/issues/57))
- [`docs/controls.md`](docs/controls.md): each control, its evidence and its known gap. ([#52](https://github.com/JesseHawkins/kidfleet/issues/52))

### Security
- Homelab tools check who they talk to: the AdGuard certificate is checked for `network.adguard_tls_name` in
  `local/site.yml`, and `admin/unifi-kid-dns.py` accepts only the certificate saved in `local/unifi.pem`.
- The nightly usage collector reads only plain files in a kid's home. One bad file is reported; the rest of the day is kept.
- Test keyboard: no key shows in a command line or process list. `kidfleet-setup.py apply` closes `local/` to other accounts.
- The scripts and playbooks that run as root on the PCs treat every file in a kid's home as untrusted input:
  a shared module (`hawkins_safe.py`) reads such files, and per-user tasks work with the kid's own rights.
- The credit engine and the guard keep running for every user when one user's data is damaged or odd. Data
  that a watcher would not write counts as "watcher down". The guard and the display helper have time limits.
- `admin/privacy-check.py` finds more forms of a private value, and also checks file names, staged
  content, branches, tags and binary files. The pre-push hook takes its settings from the main clone, so it
  works from every worktree, and it stops the push when it cannot check. Run
  `python3 admin/kidfleet-setup.py apply` once to install the new hook.

### Fixed
- Without `local/site.yml` every live tool and playbook stops with a plain message. They used the example kids and
  PCs before. Tests and CI name the example file with `KIDFLEET_SITE`. ([#53](https://github.com/JesseHawkins/kidfleet/issues/53))
- `admin/unifi-kid-dns.py` works with the UniFi server's own certificate. The certificate check listed under
  "Security" refused it.
- Phone commands and chores: a curly apostrophe or an emoji no longer stops the reply or the chore messages.
- The credits ledger: two tools that write at the same time no longer lose a change. A broken ledger file stops
  the command with a message; before, the next command replaced it with an empty one.
- `kidpc-credits.py sale` refuses a pattern, date or kid name that the PCs cannot use.
- The push to the PCs tells "not reachable" from a real failure, and a real failure makes the unit fail.
- Blocked-site alerts: when one AdGuard server does not answer, the next run reads what it missed.
- Weekly report: a report that failed or was missed on Sunday goes out with the next run.
- `kidpc-sync.sh` no longer reports PASS when it cannot read a PC's status after the upgrade.
- The phone listener waits before it connects again when the ntfy server closes the stream.
- Credit engine: a damaged state file is kept as `.bad` and rebuilt from the day file. Before, it gave a new day
  or paid old awards again. A clock that was wrong for a while no longer resets the day.
- Credit engine: a sale with a bad pattern is skipped, and an empty Timekpr answer is an error, not "0 left".
- Guard: an alert for a closed game waits until Timekpr has logged all its processes, so it names the game.
- Playbooks: a crash of the desktop helper fails the task. Every playbook works on a new PC in any order.

### Changed
- Docs match the code: setup guide with services, secret files and playbook order; what a fork must change in the
  image; no backups yet, said at the recovery steps; planned parts marked as planned; old issue numbers written as
  `old#N`; the parents' sheet is no longer a draft. The LMMS guide on the PCs names issue #22.
- `admin/kidlib.py` holds the helpers that the homelab tools share: env files, private files, ntfy, ssh.
- Image: only an admin can use the setup actions that Bazzite allows for every user. `tailscaled` is masked.
- Image: the login script leaves a Konsole menu entry that Ansible wrote, so a second playbook run changes nothing.
- `gen_menu.py --check` also compares the catalog with the Flatpak list in the recipe.
- The image build stops when Konsole's desktop file is not where the shortcut fix expects it.

### Changed
- CI: the build checks the signature of the BlueBuild tool before it runs. Dependabot and fork PRs build the image
  without the signing key. Only a change to the image starts a build on `main`.
- CI: shell and Python scripts without a file suffix are checked, `ruff` finds unused code, the wall calendar test
  runs, and a secret scan that read no commits fails.
- Dependabot also covers the wall display. It offers a release after 7 days. The wall libraries are pinned by hash.

### Removed
- `renovate.json`, a leftover of the BlueBuild template.
- `admin/drafts/`: `ansible/files/hawkins-kid-desktop.py` does that job.
- The playbook task and settings for the Timekpr client's warning levels. That client has not started for the
  kids since Dec 17; the credit engine sends the warnings.
- Image: the default settings file of the Timekpr client, and leftover files of the BlueBuild template.

## [2.0.0] - 2026-12-20

The repository is now public as **kidfleet**, anonymized for that purpose. The history from
Dec 1, 2026 is kept: every commit keeps its date, and every release keeps its tag. In all of it,
the kids' names, the PC host names, the LAN addresses, the home domain and the notes about what
each kid did were replaced (example names Ada, Ben and Cleo). Files that only made sense for this
family (the printed house schedule, the school calendar) were removed from the history. Old issue
and PR numbers appear as `old#N`; [`docs/history.md`](docs/history.md) lists them.

### Changed
- Breaking: new repository and image name. PCs follow `ghcr.io/jessehawkins/kidfleet`, signed with a
  new cosign key. Move a PC with `admin/kidpc-rebase.sh`.
- Breaking: the kids, PCs, addresses and secret paths come from `local/site.yml` (gitignored).
  `ansible/inventory.ini` is replaced by `ansible/inventory.py`, which reads the same file.
  The homelab units are installed with the clone's path (`@REPO@` in `admin/systemd/`).
- The wall server's client address comes from `local/wall.env`.
- The house schedule sheet is written to `local/`, not `docs/`.

### Added
- `admin/kidfleet-setup.py`: `init`, `apply` and `show` for a home's own settings.
- `admin/privacy-check.py`: fails when a value from `local/site.yml` is in a tracked file, an old
  file version or a commit message. `apply` installs it as the git pre-push hook.
- [`site.example.yml`](site.example.yml): documentation addresses (RFC 5737) and MACs (RFC 7042).
- [`docs/history.md`](docs/history.md): the old issues and PRs by number and title.

### Changed (docs)
- README "How it works" is a new diagram: every component (GitHub, Bazzite, ActivityWatch, Timekpr-nExT,
  AdGuard, UniFi, ntfy, TidyQuest, the TRMNL Kindle wall) and the data between them, in 9 numbered steps.
  It follows the viewer's light or dark theme. A script draws it; CI checks the two match.
  Jesse chose the design in 5 A/B rounds. ([old#181](docs/history.md))
- A full-screen version of the diagram that fits any browser window without scrolling; the README
  diagram links to it. ([old#183](docs/history.md))

## [1.0.1] - 2026-12-19

### Fixed
- Ctrl+Alt+T no longer opens a terminal for the kids. KDE re-registered the shortcut at every login
  from Konsole's system desktop files, so the image now removes it there. Proven with a real key
  press after a reboot on all 3 PCs. ([old#177](docs/history.md))
- `bootloader-update.service` no longer fails at every boot. It is skipped while bootupd has
  nothing to install, and fails loudly again when an update waits on the missing UEFI CA 2023
  certificate. ([old#178](docs/history.md), [old#133](docs/history.md))
- Five Ansible task names were cut off at ` #` (YAML reads it as a comment); now quoted.
- Two tests passed only on homelab: one depended on the time zone, one on uid 1000. CI found both.

### Added
- CI checks on every pull request: offline tests (in Fedora 45, as uid 1001), shellcheck, yamllint,
  Ansible syntax, generated menu check, and a gitleaks secret scan of the full history.
- Project docs: README, architecture, AI workflow, dependencies with a review calendar, security
  model, changelog, issue and PR templates.
- Test that runs every Ansible shell task through Ansible's argument splitter.

### Changed
- Image builds run only for `main`, never for tags.

## [1.0.0] - 2026-12-18: go-live

The system went to enforce mode for all three kids at 07:41.

### Added
- Enforce mode for all three kids. ([old#159](docs/history.md))
- Chores earn FUN: TidyQuest ticks go to a parent approval on ntfy, then become an award. ([old#168](docs/history.md), [old#169](docs/history.md), [old#170](docs/history.md))
- Firefox tab addresses in ActivityWatch (aw-watcher-web), and minutes per website in the weekly report. ([old#165](docs/history.md), [old#166](docs/history.md))
- Nightly maintenance window: updates staged at 22:00, reboot at 22:50 unless someone is using the PC. ([old#151](docs/history.md))
- Warnings the kids can read: one voice, centered over full-screen games at 5 and 1 minute and at "save now". ([old#149](docs/history.md), [old#153](docs/history.md), [old#156](docs/history.md))
- A game that Timekpr closes says why. ([old#161](docs/history.md))
- Dummy display plugs: remote desktop works with the monitor off; the plug turns off whenever a real monitor is connected. ([old#176](docs/history.md))
- `kidpc-input.py`: drive a kid's real screen (keys, mouse, screenshots) for tests. ([old#163](docs/history.md))
- Operator handover for an automated IT operator. ([old#173](docs/history.md))

### Changed
- Kid desktop: Bazzite Portal, Bazaar and Konsole pins removed; the lock and login screens use the kid's wallpaper. ([old#160](docs/history.md))
- Kid menu search offers no app installs and no commands. ([old#162](docs/history.md))
- The per-minute screen-time timer steps aside in enforce mode; the credit engine owns game time. ([old#157](docs/history.md))

### Fixed
- KDE donation pop-up for kids: the setting belongs in `kded5rc`, not `kded6rc`. ([old#174](docs/history.md))
- Konsole hidden from kid search. ([old#164](docs/history.md))

## [0.4.0] - 2026-12-17: fun credits

Two meters per kid (FUN for games and videos, PC TIME for everything), a bank, parent awards,
sales and a weekly report. Design: [`docs/credits-design.md`](docs/credits-design.md).

### Added
- Credit engine on each PC (every 30 s, root), first in observe mode, then enforcing for test accounts. ([old#102](docs/history.md), [old#104](docs/history.md), [old#108](docs/history.md))
- Parent commands from the phone over ntfy: awards, sick day, free day, notes. ([old#105](docs/history.md), [old#107](docs/history.md), [old#119](docs/history.md))
- FUN used up stops YouTube and web games in DNS. ([old#109](docs/history.md))
- "My Screen Time" page for the kids, with asks for more FUN. ([old#112](docs/history.md), [old#114](docs/history.md), [old#144](docs/history.md))
- One school calendar per school; parent-set days drive the Timekpr schedule and DNS windows. ([old#103](docs/history.md), [old#106](docs/history.md))
- Weekly report with sale proposals and Apply buttons. ([old#117](docs/history.md), [old#118](docs/history.md), [old#129](docs/history.md))
- Kindle wall display: meters, weather, family calendar. ([old#116](docs/history.md), [old#120](docs/history.md), [old#121](docs/history.md), [old#122](docs/history.md), [old#124](docs/history.md), [old#126](docs/history.md), [old#127](docs/history.md), [old#143](docs/history.md))
- Evidence: one screenshot when a rule is broken. ([old#125](docs/history.md))
- Guard alerts when the credit engine or the watcher stops, and restarts the watcher. ([old#110](docs/history.md), [old#111](docs/history.md))
- Family Screen Plan and parent cheat sheet. ([old#115](docs/history.md))

### Changed
- Wednesday FUN window starts at 14:15. ([old#141](docs/history.md), [old#147](docs/history.md))
- CI: the BlueBuild action is pinned by commit SHA. ([old#130](docs/history.md))

### Fixed
- Steam game ids always show as the game title. ([old#146](docs/history.md))
- Ansible "junk after the JSON data" warning: no pty for module runs (systemd 258+ writes a marker to the sudo pty). ([old#131](docs/history.md))

## [0.3.0] - 2026-12-14: web filtering and visibility

### Added
- Web games blocked in AdGuard outside the game window, per kid IP. ([old#81](docs/history.md))
- Full web block list; YouTube Shorts blocked; YouTube Restricted Mode. ([old#83](docs/history.md), [old#87](docs/history.md))
- Firefox VPN off; VPN and proxy domains blocked in DNS. ([old#85](docs/history.md), [old#87](docs/history.md))
- Alerts to the parents' phones (ntfy) and a Firefox guard timer. ([old#88](docs/history.md))
- Daily usage history per kid: data before any change in access. ([old#91](docs/history.md))
- Credit system design, from the usage data and the research. ([old#92](docs/history.md))

### Changed
- Kid PCs use AdGuard DNS only. ([old#92](docs/history.md))

### Fixed
- Minecraft counts as a game in Timekpr; a 1-minute lock bug; Melon Sandbox blocked. ([old#79](docs/history.md))

## [0.2.0] - 2026-12-06: screen time live

### Added
- Warnings at 15, 10, 5, 2 and 1 minutes; no more nightly notification flood. ([old#63](docs/history.md))
- School calendar picks the day's schedule; a homelab timer applies it daily. ([old#64](docs/history.md), [old#69](docs/history.md))
- Exact game windows with a per-minute timer. ([old#68](docs/history.md))
- 1Password forced in Firefox. ([old#71](docs/history.md))
- Printable wall schedule. ([old#72](docs/history.md))
- LMMS starter projects for the MIDI keyboard. ([old#74](docs/history.md))
- Web report from both AdGuard servers and Firefox history. ([old#75](docs/history.md))
- Tooling guide and menu list tool. ([old#77](docs/history.md))

## [0.1.0] - 2026-12-03: hand-off to Claude Code

### Added
- `CLAUDE.md` (working contract, autonomy and hard limits), `docs/plan.md` in the repo, Ansible tests. ([old#41](docs/history.md), [old#55](docs/history.md))
- Kid software catalog (48 Flatpak apps) and a generated kid start menu. ([old#47](docs/history.md), [old#50](docs/history.md), [old#51](docs/history.md), [old#61](docs/history.md))
- Principia and Gaia Sky. ([old#52](docs/history.md), [old#54](docs/history.md))
- In-school and out-of-school schedules; guest limits. ([old#62](docs/history.md))
- Removable build-phase sudo. ([old#48](docs/history.md), [old#49](docs/history.md))

### Security
- Only `wheel` can install or reconfigure Flatpaks (polkit). ([old#59](docs/history.md))
- Firefox DNS-over-HTTPS off and locked. ([old#60](docs/history.md))

### Fixed
- PlayTime override off, so games are limited. ([old#56](docs/history.md))
- Root cause of the `timekpra --userinfo` PLAYTIME mismatch documented. ([old#42](docs/history.md))

## [0.0.1] - 2026-12-02: bootstrap (by hand)

### Added
- BlueBuild image on Bazzite KDE, signed with cosign.
- Admin-only, key-only SSH; no sleep; screen lock defaults.
- `kidpc-sync.sh`, `kidpc-rebase.sh`, `kidpc-wake.sh`.
- Timekpr-nExT 0.5.11 in the image, with ostree fixes (factory copy of `/var/lib/timekpr`, group via sysusers).
- First Ansible playbook for Timekpr limits.

[Unreleased]: https://github.com/JesseHawkins/kidfleet/compare/v2.0.0...HEAD
[2.0.0]: https://github.com/JesseHawkins/kidfleet/compare/v1.0.1...v2.0.0
[1.0.1]: https://github.com/JesseHawkins/kidfleet/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/JesseHawkins/kidfleet/compare/v0.4.0...v1.0.0
[0.4.0]: https://github.com/JesseHawkins/kidfleet/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/JesseHawkins/kidfleet/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/JesseHawkins/kidfleet/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/JesseHawkins/kidfleet/compare/v0.0.1...v0.1.0
[0.0.1]: https://github.com/JesseHawkins/kidfleet/releases/tag/v0.0.1
