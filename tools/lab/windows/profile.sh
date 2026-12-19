# Selects which Windows lab VM the scripts in this folder work on (LLNG-419). Sourced by
# vm.sh, build-base.sh and deploy.sh. LLNG_LAB_WINDOWS=win11 (default) or win10.
# Each profile has its own folder, libvirt domain, MAC and DHCP address; both can exist side
# by side, but they share one lab bridge and must not run at the same time unless wanted.
STORAGE="${LLNG_LAB_STORAGE:-$HOME/llng-lab}"
LLNG_LAB_WINDOWS="${LLNG_LAB_WINDOWS:-win11}"
case "$LLNG_LAB_WINDOWS" in
win11)
    DIR="$STORAGE/windows"
    DOMAIN=llng-lab-win
    MAC=52:54:00:77:00:50
    ADDRESS=10.77.0.50
    ;;
win10)
    DIR="$STORAGE/windows/win10"
    DOMAIN=llng-lab-win10
    MAC=52:54:00:77:00:51
    ADDRESS=10.77.0.51
    ;;
*)
    echo "Unknown LLNG_LAB_WINDOWS='$LLNG_LAB_WINDOWS' (use win11 or win10)" >&2
    exit 2
    ;;
esac
# LLNG_LAB_BASE=webview2 resets from base-webview2.qcow2 (made by "vm.sh webview2-image"), the
# base image plus the Evergreen WebView2 runtime; the plain base image stays untouched.
case "${LLNG_LAB_BASE:-plain}" in
plain) BASE="$DIR/base.qcow2" ;;
webview2) BASE="$DIR/base-webview2.qcow2" ;;
*) echo "Unknown LLNG_LAB_BASE='$LLNG_LAB_BASE' (use plain or webview2)" >&2; exit 2 ;;
esac
RUN="$DIR/run.qcow2"
KEY="$HOME/.ssh/llng_lab_ed25519"
