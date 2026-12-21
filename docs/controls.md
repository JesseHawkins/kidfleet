# Controls and evidence

For a reader who reviews controls. Each row says what the control is, where to see the proof, and where it falls short.
The details are in the linked pages. Last checked against GitHub and the three PCs: **December 21, 2026**.

One person (the owner, Jesse) and one AI (Claude Code) run this system. The owner sets policy and holds the accounts. The AI
writes, tests, merges and deploys ([`ai-workflow.md`](ai-workflow.md)). The three kids who use the PCs are
the threat model ([`SECURITY.md`](../SECURITY.md)).

| ID | Control | Evidence | Known gap |
| --- | --- | --- | --- |
| C1 | **Change management.** A change reaches `main` by pull request with three passing checks. Force pushes and deletion of `main` are off. | [Merged PRs](https://github.com/JesseHawkins/kidfleet/pulls?q=is%3Apr+is%3Amerged), [`CLAUDE.md`](../CLAUDE.md) "Git workflow" | No second human reviewer: the AI merges its own PRs. Admins can bypass the checks. The image build is not a required check. |
| C2 | **Automated tests.** Offline tests, lint and a secret scan run on every PR. | [`checks.yml`](../.github/workflows/checks.yml), [`ansible/tests/`](../ansible/tests), [Actions runs](https://github.com/JesseHawkins/kidfleet/actions/workflows/checks.yml) | Three homelab tools have no test yet ([#45](https://github.com/JesseHawkins/kidfleet/issues/45)). |
| C3 | **Staged rollout.** One test PC first, then the others. A second Ansible run must report `changed=0`. | [`plan.md`](plan.md), dated sections with the proof | By rule, not by a tool. The PCs also install a new image each night, all at the same time. |
| C4 | **Secrets and private data stay out of git.** Real values live in `local/`, which git ignores. A pre-push hook looks for them in the full history. gitleaks, GitHub secret scanning and push protection are on. | [`privacy-check.py`](../admin/privacy-check.py), [`checks.yml`](../.github/workflows/checks.yml), [`SECURITY.md`](../SECURITY.md) "Secrets handling" | The hook runs only on homelab. Secrets there are plain files, mode 0600 ([#9](https://github.com/JesseHawkins/kidfleet/issues/9)). |
| C5 | **Supply chain.** The PCs accept only images signed with this repo's key. CI actions are pinned by commit. Dependabot waits 7 days after a release. | `rpm-ostree status` shows `ostree-image-signed` on all three PCs; [`dependencies.md`](dependencies.md) | The base image, Flatpaks and Firefox extensions follow upstream and are not pinned. |
| C6 | **Least privilege on the PCs.** Kids have no admin group. SSH takes keys only, for one account; root login is off. Secure Boot is on. | `sshd -T`, `id` and `mokutil --sb-state` on each PC; [`SECURITY.md`](../SECURITY.md) threat model | The admin account has passwordless sudo ([#42](https://github.com/JesseHawkins/kidfleet/issues/42)). Disks are not encrypted (a decision). |
| C7 | **Limits on the AI.** It may change the PCs. It may not decide kid policy, change NAS data, restart the homelab server or rewrite `main`. | [`CLAUDE.md`](../CLAUDE.md) "Autonomy" and "Never" | Written instructions. Apart from the checks on `main`, no technical barrier enforces them. |
| C8 | **Monitoring.** A guard on each PC restores the browser policy every minute and alerts the parents. | [`handover.md`](handover.md) sections 6 and 7 | A failed homelab job alerts nobody ([#46](https://github.com/JesseHawkins/kidfleet/issues/46)). No central monitoring ([#7](https://github.com/JesseHawkins/kidfleet/issues/7)). |
| C9 | **Recovery.** Each PC keeps its previous image. `rpm-ostree rollback` returns to it. | [`architecture.md`](architecture.md) section 5 | No backups of the kids' files, and the backup of `local/` is not verified ([#6](https://github.com/JesseHawkins/kidfleet/issues/6), [#13](https://github.com/JesseHawkins/kidfleet/issues/13)). |
| C10 | **Reporting a weakness.** Private security advisories are on. | [`SECURITY.md`](../SECURITY.md) "Reporting" | None known. |

## The gaps that matter most

1. **C9, backups.** A failed disk would lose the kids' work, or the settings and usage history on homelab.
2. **C6, passwordless sudo.** Whoever gets the admin key has root on all three PCs.
3. **C1, review.** Tests and checks on the real PCs reduce the risk. They do not replace a second reader.

## Check it yourself

```bash
R=JesseHawkins/kidfleet
gh api "repos/$R/branches/main/protection"     # C1 (repo admin only)
bash ansible/tests/run.sh                      # C2
python3 admin/privacy-check.py --history       # C4 (needs local/site.yml)
ssh jesse@kidpc-ben 'rpm-ostree status --booted; mokutil --sb-state; sudo -n /usr/sbin/sshd -T | grep -iE "^(permitrootlogin|passwordauth|allowusers)"'   # C5, C6
```

Review this page when a listed issue closes, and at least once per quarter.
