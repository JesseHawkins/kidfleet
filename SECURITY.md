# Security

This repo is public and drives three family PCs. Security here has two sides: the usual one
(supply chain, secrets, updates) and a less usual one: **the kids are the main adversary**.
They are curious, patient and share tricks.

The controls below raise the effort and tell the parents. They are not proof against a determined person who
sits at the PC. The family rules and the talk after an alert are part of the design.

## Reporting

Found a way around a limit, a leaked secret, or a weak spot in the image? Open a
[private security advisory](https://github.com/JesseHawkins/kidfleet/security/advisories/new)
or a GitHub issue if it is not sensitive.

## Threat model

| Threat | Control | Where |
| --- | --- | --- |
| Kid installs an app or game | No user Flatpak remote; user Flatpak folder root-owned; polkit: only `wheel` installs for the system | `recipes/recipe.yml`, `ansible/lockdown.yml` |
| Kid opens a terminal | Konsole hidden from the menu and search; no Ctrl+Alt+T in the image; kids are not in `wheel` | `files/scripts/konsole-no-shortcut.sh`, `ansible/tasks/kid-desktop.yml` |
| Kid plays past the limit | Timekpr-nExT enforces (locks, closes games); the credit engine runs as root, kids cannot edit its state | `ansible/timekpr.yml`, `ansible/credits.yml` |
| Web games or videos outside the window | DNS rules per kid IP in AdGuard; YouTube Restricted Mode; Shorts blocked by Firefox policy | `admin/kidpc-webgames-dns.py`, `ansible/firefox-policy.yml` |
| DNS bypass (DoH, VPN, proxy sites) | DoH off and locked by Firefox policy; VPN and proxy domains blocked; the gateway drops DNS from the kid PCs to other servers | `ansible/firefox-policy.yml`, `admin/webgames-blocklist.txt`, `admin/unifi-kid-dns.py` |
| Kid changes the Firefox policy or adds extensions | Policy restored every minute; extension installs blocked; alert to parents | `ansible/guard.yml` |
| ActivityWatch stopped to dodge counting | Guard restarts it and alerts; a running game counts even when idle | `ansible/files/hawkins-guard.py` |
| Malicious or broken image | Images signed with cosign; PCs accept only the signed image; previous image kept for rollback | `cosign.pub`, `admin/kidpc-rebase.sh` |
| Bootloader tampering | Secure Boot on (verified: `mokutil --sb-state`). BIOS policy (password, USB and network boot off) is set by hand, not verified from the OS | BIOS; see old#133 for the certificate limit |
| Supply chain in CI | Actions pinned by commit SHA; lint tools by version; the installer of the build tool is checked by signature; PR builds from forks and Dependabot do not push. The base image and the test container follow upstream on purpose | `.github/workflows/` |
| Secrets in a public repo | None in git; `local/` is gitignored; gitleaks scans the file changes of the full history on every PR (not commit messages or binary files); a pre-push hook checks for private values | `.gitignore`, `checks.yml` |
| Remote admin abuse | SSH key only, root login off, admin user only | `files/system/etc/ssh/` |

## Secrets handling

- Secrets (ntfy tokens, kid passwords, API keys) live on homelab in `local/secrets/`, mode 0600,
  never in git. Playbooks read them at run time.
- Tokens are scoped. Each PC holds two write-only ntfy tokens, readable by root only: one for the alert topic, one
  for the parent command topic (the answer buttons under a kid's ask use it).
- AI sessions working on this repo are bound by [`CLAUDE.md`](CLAUDE.md): never put secrets in the repo;
  use prompts or Ansible Vault.

## Known limitations

- The HP firmware lacks the Microsoft UEFI CA 2023 certificate. The newest BIOS for this model (02.51)
  does not mention it, and fwupd offers no db update for HP.
  The PCs cannot take a shim signed only with the 2023 CA. Tracked in
  [old#133](docs/history.md) and in the review calendar
  in [`docs/dependencies.md`](docs/dependencies.md).
- No disk encryption (decision: family PCs, physical access is not in the threat model).
- Guest web activity can land in a kid's ActivityWatch bucket while both are logged in, until
  aw-watcher-web supports a port setting (accepted).
