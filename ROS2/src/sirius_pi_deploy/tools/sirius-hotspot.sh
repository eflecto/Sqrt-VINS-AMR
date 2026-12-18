#!/usr/bin/env bash
# Pi 5 / Ubuntu 24.04. Only this NetworkManager AP profile is managed.
# No DHCP, DNS resolver, routing, forwarding, firewall edits or Internet sharing.
set +x
set -Eeuo pipefail
export LC_ALL=C
PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
staged=''
trap 'if [[ -n $staged ]]; then rm -f -- "$staged"; fi' EXIT
readonly ID='Sirius-Local'
readonly UUID='ce162c31-9a2d-46f2-a100-fd0cb1c07ca3'
readonly CIDR='10.42.71.1/24'
readonly PROFILE='/etc/NetworkManager/system-connections/Sirius-Local.nmconnection'
readonly LOCK='/run/lock/sirius-hotspot.lock'
readonly SYS4='/proc/sys/net/ipv4'

die() { printf 'sirius-hotspot: %s\n' "$*" >&2; exit 1; }
usage() {
  cat <<'HELP'
Usage:
  sudo ./sirius-hotspot.sh provision wlan0 [SSID]
  sudo ./sirius-hotspot.sh start
       ./sirius-hotspot.sh status
  sudo ./sirius-hotspot.sh stop

Start/stop are local-console operations, not over SSH. Provision does not start.
Phone: static IPv4 10.42.71.2/24, then http://10.42.71.1:8765/.
No DHCP or Internet sharing. Existing network profiles are not modified.
HELP
}

require_local_root() {
  (( EUID == 0 )) || die 'run this command with sudo on the Pi console'
  [[ -t 0 && -t 1 ]] || die 'requires an interactive local Pi console'
  [[ $(tty) =~ ^/dev/tty([1-9]|[1-5][0-9]|6[0-3])$ ]] || die 'use a local Linux virtual console (Ctrl+Alt+F3), not a pseudoterminal'
  [[ -z ${SSH_CONNECTION-}${SSH_CLIENT-}${SSH_TTY-} ]] || die 'refusing over SSH'
  # sudo can clear the SSH environment. Check ancestors as well.
  local pid=$PPID parent comm n
  for ((n=0; n<96 && pid>1; n++)); do
    [[ -r /proc/$pid/comm && -r /proc/$pid/status ]] || die 'cannot verify local console'
    IFS= read -r comm <"/proc/$pid/comm" || die 'cannot read process ancestry'
    case "$comm" in sshd*|dropbear*) die 'refusing from an SSH session' ;; esac
    parent=$(awk '$1=="PPid:" { print $2 }' "/proc/$pid/status")
    [[ $parent =~ ^[0-9]+$ ]] || die 'cannot verify local console'
    pid=$parent
  done
  (( pid <= 1 )) || die 'cannot verify local console ancestry'
}
lock() { exec 9>"$LOCK"; flock -n 9 || die 'another Sirius hotspot operation is active'; }
valid_device() { [[ $1 =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}$ ]] || die 'invalid Wi-Fi interface name'; }
field() { nmcli -w 3 -g "$1" connection show uuid "$UUID"; }
device_field() { nmcli -w 3 -g "$1" device show "$2"; }
reported() { nmcli -w 3 -t -f UUID,DEVICE connection show --active; }
configured() { nmcli -w 3 -t -f UUID,NAME connection show; }

require_profile() {
  # Do not adopt an unrelated connection bearing the same display name or UUID.
  [[ -f $PROFILE && ! -L $PROFILE ]] || die 'no managed profile; provision first'
  [[ $(stat -c %u:%a -- "$PROFILE") == 0:600 ]] || die 'unexpected keyfile owner or mode'
  # Other full configuration fields are checked via NM before starting.
  grep -Fxq "uuid=$UUID" "$PROFILE" || die 'keyfile UUID mismatch'
  [[ $(field connection.id) == "$ID" ]] || die 'loaded profile is not Sirius-Local'
}

configured_device() {
  local dev
  dev=$(field connection.interface-name)
  valid_device "$dev"
  printf '%s\n' "$dev"
}

forwarding_off() {
  local dev=$1 f v
  for f in "$SYS4/ip_forward" "$SYS4/conf/all/forwarding" "$SYS4/conf/$dev/forwarding"; do
    [[ -r $f ]] || return 1
    IFS= read -r v <"$f" || return 1
    [[ $v == 0 ]] || return 1
  done
}

provision() {
  local dev=$1 ssid=${2:-Sirius-Local} before password confirmation psk
  valid_device "$dev"
  [[ $ssid =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,31}$ ]] || die 'SSID: 1-32 letters/digits/dot/hyphen/underscore'
  [[ $(device_field GENERAL.TYPE "$dev") == wifi ]] || die "$dev is not managed as Wi-Fi"
  [[ $(device_field WIFI-PROPERTIES.AP "$dev") == yes ]] || die "$dev does not advertise AP mode"
  [[ ! -e $PROFILE && ! -L $PROFILE ]] || die 'managed filename already exists; no overwrite'
  before=$(configured) || die 'cannot list NetworkManager profiles'
  if grep -Eq "(^$UUID:|:$ID$)" <<<"$before"; then die 'profile name or UUID already exists; no overwrite'; fi

  printf '%s' 'Choose a unique Wi-Fi passphrase (12–63 printable ASCII characters): ' >&2
  IFS= read -rs password || die 'no passphrase read'
  printf '\n%s' 'Repeat passphrase: ' >&2
  IFS= read -rs confirmation || die 'no confirmation read'
  printf '\n' >&2
  [[ $password == "$confirmation" ]] || die 'passphrases differ'
  [[ ${#password} -ge 12 && ${#password} -le 63 && $password =~ ^[[:print:]]+$ ]] || die 'invalid passphrase'
  # Bash printf is a builtin. The original passphrase travels through stdin,
  # not argv, the environment or logs; only the equivalent derived PSK is stored.
  psk=$(printf '%s' "$password" | python3 -c 'import hashlib,sys; print(hashlib.pbkdf2_hmac("sha1",sys.stdin.buffer.read(),sys.argv[1].encode("ascii"),4096,32).hex())' "$ssid")
  unset password confirmation
  [[ $psk =~ ^[a-f0-9]{64}$ ]] || die 'could not derive WPA2 PSK'
  staged=$(mktemp "${PROFILE%/*}/.sirius-ap.XXXXXX")
  cat >"$staged" <<END
[connection]
id=$ID
uuid=$UUID
type=wifi
interface-name=$dev
autoconnect=false

[wifi]
mode=ap
ssid=$ssid
band=bg
ap-isolation=1

[wifi-security]
key-mgmt=wpa-psk
proto=rsn;
psk=$psk

[ipv4]
address1=$CIDR
method=manual
never-default=true

[ipv6]
method=disabled
never-default=true
END
  unset psk
  chmod 600 -- "$staged"
  if ! ln -- "$staged" "$PROFILE"; then die 'profile filename appeared; no overwrite'; fi
  # On error the named profile is retained for inspection, but never started.
  if ! nmcli -w 8 connection load "$PROFILE"; then
    die 'NetworkManager rejected the inactive keyfile; inspect the named file locally'
  fi
  rm -f -- "$staged"
  staged=''
  printf '%s\n' "Provisioned $ID on $dev; inactive. Run 'sudo $0 start' on the Pi console."
}

validate_start() {
  local dev=$1 routes state active profile
  [[ $(device_field GENERAL.TYPE "$dev") == wifi ]] || die "$dev is not managed as Wi-Fi"
  [[ $(device_field WIFI-PROPERTIES.AP "$dev") == yes ]] || die "$dev does not advertise AP mode"
  profile=$(nmcli -w 3 -g 'connection.autoconnect,802-11-wireless.mode,802-11-wireless-security.key-mgmt,ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.never-default,ipv6.method' connection show uuid "$UUID") ||
    die 'cannot verify profile safety'
  [[ $profile == $'no\nap\nwpa-psk\nmanual\n'"${CIDR}"$'\n\nyes\ndisabled' ]] ||
    die 'profile is not the inactive WPA-PSK/manual-address configuration'
  forwarding_off "$dev" || die 'IPv4 forwarding enabled or unknown; will not edit sysctl'
  routes=$(ip -j -4 route show table all) || die 'cannot inspect IPv4 routes'
  if ! python3 -c 'import ipaddress,json,sys
subnet = ipaddress.ip_network(sys.argv[1], strict=False)
for row in json.load(sys.stdin):
    dst = row.get("dst")
    if dst is not None and dst != "default":
        other = ipaddress.ip_network(dst, strict=False)
        if other.prefixlen and other.overlaps(subnet):
            sys.exit(2)
' "$CIDR" <<<"$routes"; then die 'existing IPv4 route overlaps 10.42.71.0/24 or route inspection failed'; fi
  active=$(reported) || die 'cannot verify active connections'
  if awk -F: -v dev="$dev" '$2==dev {found=1} END{exit !found}' <<<"$active"; then die "$dev already has an active profile; refusing to replace it"; fi
  state=$(device_field GENERAL.STATE "$dev") || die 'cannot verify Wi-Fi state'
  [[ $state == 30' '* || $state == 30 ]] || die "$dev is not disconnected; refusing to replace its connection"
}

start_ap() {
  local dev active
  require_profile
  dev=$(configured_device)
  active=$(reported) || die 'cannot verify active connections'
  if grep -Fxq "$UUID:$dev" <<<"$active"; then die 'already active; use status or stop'; fi
  validate_start "$dev"
  if ! nmcli -w 20 connection up uuid "$UUID" ifname "$dev"; then
    nmcli -w 6 connection down uuid "$UUID" >/dev/null 2>&1 || :
    die 'activation failed; only the Sirius profile was stopped'
  fi
  if ! forwarding_off "$dev" ||
     ! ip -j -4 addr show dev "$dev" | python3 -c 'import json,sys
addresses=[a for i in json.load(sys.stdin) for a in i.get("addr_info",[])]
sys.exit(0 if len(addresses)==1 and addresses[0].get("local")=="10.42.71.1" and addresses[0].get("prefixlen")==24 else 1)
'; then
    nmcli -w 6 connection down uuid "$UUID" >/dev/null 2>&1 || :
    die 'local-only post-activation check failed; only the Sirius profile was stopped'
  fi
  printf '%s\n' 'Sirius AP active. Phone IP 10.42.71.2/24; http://10.42.71.1:8765/'
}

stop_ap() {
  local active dev
  require_profile
  dev=$(configured_device)
  active=$(reported) || die 'cannot verify active connections'
  if ! grep -Fxq "$UUID:$dev" <<<"$active"; then printf '%s\n' 'Sirius AP is not active.'; return; fi
  nmcli -w 12 connection down uuid "$UUID"
  printf '%s\n' 'Stopped only the Sirius AP. Saved Wi-Fi and Ethernet profiles were left intact.'
}

status_ap() {
  local all active owned rows
  all=$(configured) || die 'cannot read NetworkManager profiles'
  owned=$(grep -Fx "$UUID:$ID" <<<"$all" || :)
  if [[ -z $owned ]]; then printf '%s\n' 'Sirius AP not provisioned.'; return; fi
  active=$(reported) || die 'cannot verify active connections'
  rows=$(grep -F "$UUID:" <<<"$active" || :)
  if [[ -n $rows ]]; then
    printf '%s\n' "Sirius AP active on ${rows#*:}; expected URL http://10.42.71.1:8765/"
  else
    printf '%s\n' 'Sirius AP provisioned, inactive.'
  fi
}

case "${1:-help}" in
  help|-h|--help) usage ;;
  status) (( $# == 1 )) || die 'usage: status'; status_ap ;;
  provision) (( $# >= 2 && $# <= 3 )) || die 'usage: provision wlan0 [SSID]'; require_local_root; lock; provision "$2" "${3:-Sirius-Local}" ;;
  start) (( $# == 1 )) || die 'usage: start'; require_local_root; lock; start_ap ;;
  stop) (( $# == 1 )) || die 'usage: stop'; require_local_root; lock; stop_ap ;;
  *) usage >&2; exit 2 ;;
esac
