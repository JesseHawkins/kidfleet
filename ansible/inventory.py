#!/usr/bin/env python3
"""Ansible inventory from the site settings (local/site.yml, or the file in KIDFLEET_SITE).

Group kidpcs: one host per kid PC, with host var kid (the account Timekpr-nExT limits on that PC).
Group var admin_user (and ansible_user): the account Ansible logs in as, never limited.
Check: ansible-inventory --graph --vars
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "admin"))
import site_config as sc  # noqa: E402

if "--host" in sys.argv:
    print("{}")
else:
    print(json.dumps({
        "kidpcs": {"hosts": list(sc.PCS.values()), "vars": {"admin_user": sc.ADMIN, "ansible_user": sc.ADMIN}},
        "_meta": {"hostvars": {host: {"kid": kid} for kid, host in sc.PCS.items()}},
    }, indent=1))
