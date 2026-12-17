#!/bin/bash
set -euo pipefail
[[ $(id -u) == 0 && $(hostname) == lima-pi-isolation && $(id -Gn demo) == demo ]]
[[ $# == 3 && $1 =~ ^[0-9a-f]{12}$ ]]
case "$2" in open|isolated) ;; *) exit 2 ;; esac
case "$3" in live|local|ftii) ;; *) exit 2 ;; esac
if findmnt -rn -t virtiofs,9p,fuse.sshfs || [[ -e /run/host-services/ssh-auth.sock ]]; then
    echo 'Unexpected host access' >&2
    exit 1
fi

app=$(dirname "$(readlink -f "$0")")
extra=()
webport=18501
modelport=14010
if [[ $2 == isolated ]]; then
    extra+=(-p InaccessiblePaths=/srv/order-lab/billing)
    webport=18502
    modelport=14011
fi
exec systemd-run --quiet --collect --wait --pipe --unit="order-web-$1" \
    --uid=demo --gid=demo --working-directory=/srv/order-lab/orders \
    -p NoNewPrivileges=yes -p PrivateDevices=yes -p PrivateTmp=yes \
    -p ProtectSystem=strict -p ProtectHome=yes -p ProtectKernelTunables=yes \
    -p ProtectControlGroups=yes -p ProtectProc=invisible -p RestrictNamespaces=yes \
    -p 'RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6' \
    -p IPAddressDeny=any -p IPAddressAllow=localhost \
    -p 'ReadWritePaths=/var/lib/order-lab' "${extra[@]}" \
    -p TasksMax=96 -p MemoryMax=1100M -p TimeoutStopSec=3s -p UMask=0077 \
    /usr/bin/env -i HOME=/tmp LANG=C.UTF-8 PATH=/usr/bin:/bin \
    ORDER_ACCESS="$2" ORDER_BACKEND="$3" OPENBLAS_NUM_THREADS=1 \
    ORDER_WEB_PORT="$webport" ORDER_MODEL_PORT="$modelport" \
    /usr/bin/python3 -IBu "$app/web.py"
