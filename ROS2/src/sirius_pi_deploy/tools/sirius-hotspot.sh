#!/usr/bin/env bash
# Pi 5 / Ubuntu 24.04. Only this NetworkManager AP profile is managed.
# Optional DHCP is local-only; no DNS, forwarding, firewall edits or Internet sharing.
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
readonly DHCP_UNIT='sirius-hotspot-dhcp-ce162c31.service'
readonly DHCP_DESCRIPTION='Sirius-Local AP-only DHCP ce162c31'
readonly PROFILE='/etc/NetworkManager/system-connections/Sirius-Local.nmconnection'
readonly LOCK='/run/lock/sirius-hotspot.lock'
readonly SYS4='/proc/sys/net/ipv4'

die() { printf 'sirius-hotspot: %s\n' "$*" >&2; exit 1; }
usage() {
  cat <<'HELP'
Usage:
  sudo ./sirius-hotspot.sh provision wlan0 [SSID]
  sudo ./sirius-hotspot.sh start [--dhcp|--static]
       ./sirius-hotspot.sh status
  sudo ./sirius-hotspot.sh stop

Start/stop are local-console operations, not over SSH. Provision does not start.
Phone: automatic IPv4 if dnsmasq-base is installed; --static uses 10.42.71.2/24.
Open http://10.42.71.1:8765/. No DNS or Internet sharing. Existing network profiles are not modified.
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

address_ok() {
  ip -j -4 addr show dev "$1" | python3 -c 'import json,sys
addresses=[a for i in json.load(sys.stdin) for a in i.get("addr_info",[])]
sys.exit(0 if len(addresses)==1 and addresses[0].get("local")=="10.42.71.1" and addresses[0].get("prefixlen")==24 else 1)
'
}

dhcp_unit_owned() {
  local observed
  observed=$(systemctl show --property=Description --property=Transient "$DHCP_UNIT" 2>/dev/null) || return 1
  grep -Fxq "Description=$DHCP_DESCRIPTION" <<<"$observed" && grep -Fxq Transient=yes <<<"$observed"
}

dhcp_stop() {
  if dhcp_unit_owned; then systemctl stop "$DHCP_UNIT"; fi
}

dhcp_preflight() {
  local listeners loaded
  command -v systemd-run >/dev/null && command -v systemctl >/dev/null &&
    command -v systemd-notify >/dev/null && command -v ss >/dev/null ||
    die 'DHCP needs systemd and ss; use start --static instead'
  loaded=$(systemctl show -p LoadState --value "$DHCP_UNIT" 2>/dev/null || :)
  [[ $loaded == not-found ]] || die 'DHCP unit name already exists; refusing to replace it'
  listeners=$(ss -H -lun 'sport = :67') || die 'cannot check UDP port 67'
  [[ -z $listeners ]] || die 'another DHCP listener already exists; use start --static instead'
}

dhcp_supervise() {
  local dev=$1 expected=$2 child active
  (( EUID == 0 )) && [[ -n ${NOTIFY_SOCKET-} && $expected == "$DHCP_UNIT" ]] ||
    die 'DHCP supervisor is only for the Sirius systemd service'
  valid_device "$dev"
  active=$(reported) || return 1
  grep -Fxq "$UUID:$dev" <<<"$active" && forwarding_off "$dev" && address_ok "$dev" || return 1
  # Do not load system dnsmasq configuration, hosts or resolv.conf. The empty
  # router/DNS options suppress dnsmasq's usual default DHCP advertisements.
  dnsmasq --keep-in-foreground --conf-file=/dev/null --port=0 --no-hosts --no-resolv \
    "--interface=$dev" --except-interface=lo --listen-address=10.42.71.1 --bind-interfaces \
    --dhcp-range=10.42.71.20,10.42.71.80,255.255.255.0,2h --dhcp-option=3 --dhcp-option=6 \
    --leasefile-ro --pid-file= &
  child=$!
  sleep .45
  kill -0 "$child" 2>/dev/null || return 1
  systemd-notify --ready || return 1
  # Leaving the service causes systemd to clean up the entire cgroup. No
  # pidfile, no signals to arbitrary PIDs and no persistent service installed.
  while kill -0 "$child" 2>/dev/null; do
    active=$(reported) || return 1
    grep -Fxq "$UUID:$dev" <<<"$active" || return 0
    if ! forwarding_off "$dev" || ! address_ok "$dev"; then
      nmcli -w 6 connection down uuid "$UUID" >/dev/null 2>&1 || :
      return 1
    fi
    sleep 1
  done
  wait "$child"
}

dhcp_start() {
  local self
  self=$(realpath -- "$0")
  systemd-run --unit="$DHCP_UNIT" --collect --property="Description=$DHCP_DESCRIPTION" \
    --property=Type=notify --property=NotifyAccess=all --property=TimeoutStartSec=8s \
    --property=TimeoutStopSec=4s --property=KillMode=control-group --property=Restart=no \
    --property=NoNewPrivileges=yes --property=ProtectSystem=strict --property=ProtectHome=read-only \
    --property=PrivateTmp=yes /bin/bash "$self" _dhcp-supervise "$1" "$DHCP_UNIT" &&
    dhcp_unit_owned && systemctl is-active --quiet "$DHCP_UNIT"
}

start_ap() {
  local dev active mode=$1
  require_profile
  dev=$(configured_device)
  active=$(reported) || die 'cannot verify active connections'
  if grep -Fxq "$UUID:$dev" <<<"$active"; then die 'already active; use status or stop'; fi
  if [[ $mode == auto ]]; then
    if command -v dnsmasq >/dev/null; then mode=dhcp; else mode=static; fi
  fi
  if [[ $mode == dhcp ]]; then
    command -v dnsmasq >/dev/null || die 'install dnsmasq-base or use start --static'
    dhcp_preflight
  fi
  validate_start "$dev"
  if ! nmcli -w 20 connection up uuid "$UUID" ifname "$dev"; then
    nmcli -w 6 connection down uuid "$UUID" >/dev/null 2>&1 || :
    die 'activation failed; only the Sirius profile was stopped'
  fi
  if ! forwarding_off "$dev" || ! address_ok "$dev"; then
    nmcli -w 6 connection down uuid "$UUID" >/dev/null 2>&1 || :
    die 'local-only post-activation check failed; only the Sirius profile was stopped'
  fi
  if [[ $mode == dhcp ]]; then
    if ! dhcp_start "$dev"; then
      dhcp_stop || :
      nmcli -w 6 connection down uuid "$UUID" >/dev/null 2>&1 || :
      die 'isolated DHCP failed; only the Sirius AP was rolled back (retry with --static)'
    fi
    printf '%s\n' 'Sirius AP active; phone IPv4 automatically (DHCP), no Internet. http://10.42.71.1:8765/'
  else
    printf '%s\n' 'Sirius AP active without DHCP. Phone static IPv4 10.42.71.2/24; http://10.42.71.1:8765/'
  fi
}

stop_ap() {
  local active dev dhcp_failure=0
  require_profile
  dev=$(configured_device)
  active=$(reported) || die 'cannot verify active connections'
  dhcp_stop || dhcp_failure=1
  if grep -Fxq "$UUID:$dev" <<<"$active"; then nmcli -w 12 connection down uuid "$UUID"; fi
  (( dhcp_failure == 0 )) || die 'Sirius DHCP service could not be stopped; check only the named Sirius unit'
  printf '%s\n' 'Sirius AP stopped/inactive. Saved Wi-Fi and Ethernet profiles were left intact.'
}

status_ap() {
  local all active owned rows
  all=$(configured) || die 'cannot read NetworkManager profiles'
  owned=$(grep -Fx "$UUID:$ID" <<<"$all" || :)
  if [[ -z $owned ]]; then printf '%s\n' 'Sirius AP not provisioned.'; return; fi
  active=$(reported) || die 'cannot verify active connections'
  rows=$(grep -F "$UUID:" <<<"$active" || :)
  if [[ -n $rows ]]; then
    if dhcp_unit_owned && systemctl is-active --quiet "$DHCP_UNIT"; then
      printf '%s\n' "Sirius AP active on ${rows#*:}, isolated DHCP active; http://10.42.71.1:8765/"
    else
      printf '%s\n' "Sirius AP active on ${rows#*:}, DHCP inactive; use static IPv4 10.42.71.2/24; http://10.42.71.1:8765/"
    fi
  else
    printf '%s\n' 'Sirius AP provisioned, inactive.'
  fi
}

case "${1:-help}" in
  help|-h|--help) usage ;;
  status) (( $# == 1 )) || die 'usage: status'; status_ap ;;
  provision) (( $# >= 2 && $# <= 3 )) || die 'usage: provision wlan0 [SSID]'; require_local_root; lock; provision "$2" "${3:-Sirius-Local}" ;;
  start)
    (( $# <= 2 )) || die 'usage: start [--dhcp|--static]'
    case "${2:-auto}" in auto) mode=auto ;; --dhcp) mode=dhcp ;; --static) mode=static ;; *) die 'usage: start [--dhcp|--static]' ;; esac
    require_local_root; lock; start_ap "$mode" ;;
  _dhcp-supervise) (( $# == 3 )) || die 'invalid DHCP invocation'; dhcp_supervise "$2" "$3" ;;
  stop) (( $# == 1 )) || die 'usage: stop'; require_local_root; lock; stop_ap ;;
  *) usage >&2; exit 2 ;;
esac
