#!/usr/bin/env bash
# Fail-closed egress backstop for the active plane.
#   enable   - OUTPUT default-DROP except lo / established / DNS / recon_scope ipset
#   add X    - authorize egress to a CIDR or IP (adds to recon_scope)
#   del X    - revoke
#   disable  - OUTPUT ACCEPT (teardown / maintenance)
#   status   - show chain + scope set
# INPUT/FORWARD are NEVER touched -> inbound SSH always survives. Rules are in-memory
# (a reboot self-heals to a NON-armed state), so there is no console-lockout risk.
set -uo pipefail
SET=recon_scope
ensure_set(){ ipset list -n 2>/dev/null | grep -qx "$SET" || ipset create "$SET" hash:net family inet -exist; }
case "${1:-status}" in
  enable)
    ensure_set
    iptables -P OUTPUT ACCEPT                       # build rules with the door open
    iptables -F OUTPUT
    iptables -A OUTPUT -o lo -j ACCEPT                                       # loopback (postgres)
    iptables -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT  # SSH replies etc.
    iptables -A OUTPUT -p udp --dport 53 -j ACCEPT                           # DNS resolve of scope
    iptables -A OUTPUT -p tcp --dport 53 -j ACCEPT
    iptables -A OUTPUT -m set --match-set "$SET" dst -j ACCEPT               # authorized scope only
    iptables -P OUTPUT DROP                          # everything else: DENY
    echo "egress ARMED (default-DROP; scope set: $SET)"
    ;;
  disable)
    iptables -P OUTPUT ACCEPT
    iptables -F OUTPUT
    echo "egress DISABLED (OUTPUT ACCEPT)"
    ;;
  add)  ensure_set; ipset add "$SET" "${2:?need CIDR/IP}" -exist && echo "+ $2";;
  del)  ipset del "$SET" "${2:?need CIDR/IP}" 2>/dev/null && echo "- $2" || echo "not present: $2";;
  status)
    echo "--- OUTPUT policy ---"; iptables -S OUTPUT 2>/dev/null | head -20
    echo "--- recon_scope set ---"; ipset list "$SET" 2>/dev/null | sed -n '1,8p;/Members/,$p' || echo "(set not created yet)";;
  *) echo "usage: $0 {enable|disable|add X|del X|status}"; exit 2;;
esac
