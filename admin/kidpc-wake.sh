#!/usr/bin/env bash
# Wake the kid PCs with Wake-on-LAN (needs the wol command on homelab).
# MAC addresses come from local/site.yml (kids.<name>.mac).
# Usage: bash admin/kidpc-wake.sh
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
for mac in $(python3 -I "$HERE/site_config.py" macs); do
  wol "$mac"
done
