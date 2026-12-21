# kidfleet

[![checks](https://github.com/JesseHawkins/kidfleet/actions/workflows/checks.yml/badge.svg)](https://github.com/JesseHawkins/kidfleet/actions/workflows/checks.yml)
[![image build](https://github.com/JesseHawkins/kidfleet/actions/workflows/build.yml/badge.svg)](https://github.com/JesseHawkins/kidfleet/actions/workflows/build.yml)
[![release](https://img.shields.io/github/v/release/JesseHawkins/kidfleet)](CHANGELOG.md)
[![license](https://img.shields.io/github/license/JesseHawkins/kidfleet)](LICENSE)

**Three kids' Linux desktops, run like production infrastructure.** A custom immutable OS image,
per-PC configuration as code, and a home-grown screen-time economy that the kids can see and earn
from. Built in 18 days by one person working with [Claude Code](https://claude.com/claude-code) as
the engineer, and in daily use by three kids since December 18, 2026.

> **History.** Work started on November 30, 2026 in a private repository. It went public as kidfleet
> v2.0.0 on December 20, 2026. Every commit, date and release since day one is kept, anonymized:
> the kids' names, addresses and the notes about what each kid did were replaced. Kid names in the
> docs (Ada, Ben, Cleo) are examples. See [`docs/history.md`](docs/history.md).

<p align="center"><img src="docs/images/kid-desktop.jpg" width="720" alt="A kid's desktop: KDE Plasma with a short taskbar of approved apps"></p>

## What it does

| For the kids | For the parents | For the admin |
| --- | --- | --- |
| 48 creative and learning apps in a menu named for what each app does ("Make Music", "Fly Through Space") | Alerts on the phone: games closed, blocked sites, bypass tries | One signed OS image for all PCs, updated nightly, rollback in one command |
| Two visible meters: **FUN** (games, YouTube) and **PC TIME** (everything) | Award FUN, approve asks, declare sick days and free days from the phone | Per-PC settings in Ansible, idempotent; the Timekpr playbook runs in CI against a mock |
| Warnings at 15, 5 and 1 minute, then "save now"; the last ones centered over full-screen games | Chores in TidyQuest earn FUN after a parent taps Approve | Health checks, a handover doc, a decision log with lessons |
| A "My Screen Time" page, and a way to ask for more | Weekly report with website minutes and suggested "sales" | CI: tests, lint, secret scan on every PR |

The rules come from a week of measured usage and the research literature (AAP, ABCD study); the
family set the numbers. See [`docs/credits-design.md`](docs/credits-design.md).

## How it works

[![How it works: GitHub builds a signed Bazzite image that each kid PC installs at night. Homelab sets up the PCs with Ansible and pushes parent inputs. On each PC, ActivityWatch feeds the credit engine, which drives Timekpr-nExT. AdGuard filters DNS and UniFi blocks other DNS. Kids tick chores in TidyQuest, parents approve them in ntfy, and a Kindle on the wall shows the day.](docs/images/how-it-works.svg)](https://raw.githubusercontent.com/JesseHawkins/kidfleet/main/docs/images/how-it-works-large.svg)

**[Open the diagram full screen](https://raw.githubusercontent.com/JesseHawkins/kidfleet/main/docs/images/how-it-works-large.svg)** (or click it).
<sub>Drawn by [`docs/images/how-it-works.py`](docs/images/how-it-works.py); CI fails if the images and the script differ.</sub>

- **Image layer** ([`recipes/`](recipes), [`files/`](files), [`catalog/`](catalog)): Bazzite KDE
  (Fedora Atomic) plus Timekpr-nExT, the app catalog and lock-downs. Built by BlueBuild in GitHub
  Actions, signed with cosign, pulled by the PCs at 22:00 and booted at 22:50.
- **Ansible layer** ([`ansible/`](ansible)): Timekpr limits, the credit engine, Firefox policy,
  the guard, the kid desktop. Every playbook is idempotent: a second run reports `changed=0`.
- **Homelab layer** ([`admin/`](admin)): DNS rules per kid in AdGuard Home, parent commands over
  ntfy, usage history, the weekly report, a Kindle wall display.

Details and diagrams: [`docs/architecture.md`](docs/architecture.md).

## Built with AI, engineered like production

This project is a working example of AI-assisted engineering with a human in charge.
[`docs/ai-workflow.md`](docs/ai-workflow.md) shows the full model. In short:

- **A written contract.** [`CLAUDE.md`](CLAUDE.md) gives the AI autonomy where mistakes are cheap
  (kid PCs, merges after green CI) and hard limits where they are not (secrets, the NAS, the
  homelab server, `main`'s history). Policy about the kids is always the parent's call.
- **Issue, branch, PR, CI, deploy to one PC, verify on the real screen, roll out.** 90+ merged PRs,
  most tied to an issue with a "Done when" list.
- **Evidence, not assertions.** Fixes are proven on the hardware: real key presses, screenshots,
  journal lines. When a fix passed every check but failed a real key press, the root cause was
  traced into KDE's source and fixed in the image ([old#155](docs/history.md)).
- **A decision log.** [`docs/plan.md`](docs/plan.md) records each decision, its reason and the
  lesson, by date.
- **Off-the-shelf first.** Timekpr-nExT enforces, ActivityWatch measures, AdGuard filters, ntfy
  notifies. The custom code is the glue and the rules.

## Quality gates

| Gate | What | Where |
| --- | --- | --- |
| Offline tests | `timekpr.yml` idempotence on a Timekpr mock; credit engine scenarios; reports; guard; desktop tasks | [`ansible/tests/`](ansible/tests) |
| Lint | shellcheck, yamllint (strict), ruff (Python errors), Ansible syntax for every playbook | [`checks.yml`](.github/workflows/checks.yml) |
| Generated files | Kid menu matches the catalog | `python3 catalog/gen_menu.py --check` |
| Secrets and privacy | gitleaks over the full git history; `admin/privacy-check.py` blocks a push that carries a value from your `local/site.yml` | [`checks.yml`](.github/workflows/checks.yml) |
| Supply chain | Actions pinned by commit SHA; downloads pinned by sha256; awatcher built from source at a pinned commit; signed images | [`docs/dependencies.md`](docs/dependencies.md) |
| Branch protection | PR plus green checks (tests, lint, secret scan) to merge to `main`. The image build runs on every PR too; it is checked before the merge, GitHub does not enforce it | GitHub settings |
| On the hardware | One test PC first, then the others; second Ansible run `changed=0` | [`CLAUDE.md`](CLAUDE.md) |

Run the tests locally:

```bash
# Fedora; the same packages as CI
sudo dnf install ansible-core python3-pyyaml python3-pillow dejavu-sans-fonts google-noto-emoji-fonts openssl
bash ansible/tests/run.sh            # touches no PC
python3 catalog/gen_menu.py --check
```

## Repository layout

| Path | What | Ships via |
| --- | --- | --- |
| [`recipes/recipe.yml`](recipes/recipe.yml) | BlueBuild recipe: base image, packages, Flatpaks | Image build |
| [`files/system/`](files/system) | Files copied into the image at `/` | Image build |
| [`files/scripts/`](files/scripts) | Build-time scripts | Image build |
| [`catalog/`](catalog) | Kid software list and the menu generator | Image build (generated files) |
| [`ansible/`](ansible) | Playbooks, engine and guard sources, tests | `ansible-playbook` from homelab |
| [`admin/`](admin) | Homelab tools and user timers | `git pull` on homelab |
| [`docs/`](docs) | Design, decisions, guides | Read |

## Documentation

| Doc | For |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | How the parts fit, with diagrams |
| [`docs/ai-workflow.md`](docs/ai-workflow.md) | How this was built with Claude Code |
| [`docs/handover.md`](docs/handover.md) | Operators: what runs, health checks, risks |
| [`docs/tooling-guide.md`](docs/tooling-guide.md) | Which command for which job |
| [`docs/plan.md`](docs/plan.md) | Decisions and lessons, by date |
| [`docs/credits-design.md`](docs/credits-design.md) | The FUN and PC TIME rules and why |
| [`docs/dependencies.md`](docs/dependencies.md) | The dependencies, their versions, and the review calendar |
| [`docs/parent-cheat-sheet.md`](docs/parent-cheat-sheet.md) | Phone commands for the parents |
| [`SECURITY.md`](SECURITY.md) | Threat model (the kids are the adversary) |
| [`docs/controls.md`](docs/controls.md) | Each control, its evidence and its known gap |
| [`CHANGELOG.md`](CHANGELOG.md) | Every release |

## Status and roadmap

Live since December 18, 2026. Open work is in
[issues, grouped by milestone](https://github.com/JesseHawkins/kidfleet/milestones):
M5 accounts and Steam, M6 reliability (backups, monitoring), M7 homelab side (Grafana, LanCache,
Minecraft server). Ideas without a date carry the `parking-lot` label.

Known limitation: the HP firmware lacks the Microsoft UEFI CA 2023 certificate, so the PCs cannot
take a future shim signed only with it ([old#133](docs/history.md)).

## Run it in your own home

This is one family's setup, not a product. It expects ntfy, AdGuard Home and a Linux server on the LAN.
[`docs/tooling-guide.md`, section 0](docs/tooling-guide.md#0-set-up-a-clone-for-your-home) lists the services, the
secret files and the order of the playbooks.

The code is generic. Your kids' names, PC host names, addresses and secret file paths live in one
file, `local/site.yml`, which git ignores. Everything but the image reads it: the admin scripts, the Ansible
inventory ([`ansible/inventory.py`](ansible/inventory.py)), the homelab timers and the wall server.
Without it, the tools stop. Only the tests use the example values in [`site.example.yml`](site.example.yml).

```bash
python3 admin/kidfleet-setup.py init     # copies site.example.yml to local/site.yml (0600)
$EDITOR local/site.yml                   # your kids, PCs, IPs, MACs, private_terms
python3 admin/kidfleet-setup.py apply    # local/wall.env, the pre-push privacy hook, a DNS check per PC
python3 admin/kidfleet-setup.py show     # what the tools will use
bash admin/kidpc-schedule-timer.sh install   # last: homelab user timers, pointed at this clone
```

The pre-push hook runs `python3 admin/privacy-check.py --history`. It fails if any kid name, host
name, address or `private_terms` word from your `local/site.yml` is in a tracked file, an old file
version or a commit message. Per-family policy (hours, FUN rules) is in
[`ansible/group_vars/kidpcs.yml`](ansible/group_vars/kidpcs.yml).

## Using the image

> **Do not put the published image on your own PC as it is.** It turns on SSH for one account name, `jesse`, and
> trusts the owner's public key for it. An account with that name on your PC would let the owner log in.

Build your own from a fork. Change these before the first build:

1. `recipes/recipe.yml`: the image name. `cosign.pub`: your key (the private half is the secret `SIGNING_SECRET`).
2. `files/system/etc/ssh/sshd_config.d/10-hawkins.conf`: `AllowUsers` with your admin account. Use the same name as
   `admin_user` in `local/site.yml`.
3. `files/system/usr/share/hawkins/ssh/jesse.pub`: replace it with `<your admin>.pub`, your public key.

Then rebase a Fedora Atomic PC onto your image (this project's address shown):

```bash
bootc switch ghcr.io/jessehawkins/kidfleet:latest      # first, unsigned, to get the keys
systemctl reboot
bootc switch --enforce-container-sigpolicy ghcr.io/jessehawkins/kidfleet:latest
systemctl reboot
cosign verify --key cosign.pub ghcr.io/jessehawkins/kidfleet   # check the signature
```

`admin/kidpc-rebase.sh` does the same for the family PCs. Built on the
[BlueBuild](https://blue-build.org/) template and [Bazzite](https://bazzite.gg/) by Universal Blue.

## License

[Apache License 2.0](LICENSE).
