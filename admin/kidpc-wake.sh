#!/usr/bin/env bash
# Wake the kid PCs with Wake-on-LAN (needs the wol command on homelab).
# Usage: bash admin/kidpc-wake.sh
## LAN
# cleo
wol 00:00:5e:00:53:20
# ben
wol 00:00:5e:00:53:21
# ada
wol 00:00:5e:00:53:22

## WLAN
# cleo
# ben
# ada
