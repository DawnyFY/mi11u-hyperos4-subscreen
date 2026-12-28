#!/system/bin/sh
# MiuiSubScreenUi.apk manager (root). The module is bind-mounted over
# /product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk at boot.
#   status                 current state
#   list                   apks available in apks/
#   select <apk-name|prefix>  choose version, re-mount, restart the app
#   on / off               enable / disable the replacement (runtime + boot)
#   restart                restart com.xiaomi.misubscreenui on display 1
#   settings / aod         open management UI on display 0
#   main / wake            wake display 1 and show SubScreenMainActivity
MODDIR=$(cd "$(dirname "$0")" && pwd)
TGT=/product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk
PKG=com.xiaomi.misubscreenui
ACT=com.xiaomi.misubscreenui/.SubScreenMainActivity

sel_name() { tr -d '\r\n' < "$MODDIR/selected.conf" 2>/dev/null; }
shaf() { sha256sum "$1" 2>/dev/null | cut -c1-12; }

mounted() {
    mount 2>/dev/null | grep -F " on $TGT type " >/dev/null
}

restart_app() {
    pid=$(pidof $PKG 2>/dev/null)
    [ -n "$pid" ] && kill $pid 2>/dev/null
    sleep 1
    am start --display 1 -n "$ACT" >/dev/null 2>&1
}

wake_main() {
    input keyevent 224 >/dev/null 2>&1
    wm dismiss-keyguard >/dev/null 2>&1
}

wake_sub() {
    if [ -f "$MODDIR/tools/wake.jar" ]; then
        CLASSPATH="$MODDIR/tools/wake.jar" app_process /system/bin WakeSub 1 >/dev/null 2>&1
    else
        cmd power wakeup --display-id 1 >/dev/null 2>&1
    fi
    sleep 1
    ab=$(cat /sys/class/backlight/panel1-backlight/actual_brightness 2>/dev/null | tr -d ' \r\n')
    if [ -z "$ab" ] || [ "$ab" -le 0 ] 2>/dev/null; then
        # SDM may apply a deferred SetPanelBrightness(0) ~230ms after wake;
        # nudge DisplayManagerService so DPC[1] re-sends brightness.
        cmd display set-brightness 0.9 --id 1 >/dev/null 2>&1
        sleep 0.3
        cmd display set-brightness 1.0 --id 1 >/dev/null 2>&1
        sleep 1
        ab=$(cat /sys/class/backlight/panel1-backlight/actual_brightness 2>/dev/null | tr -d ' \r\n')
        if [ -z "$ab" ] || [ "$ab" -le 0 ] 2>/dev/null; then
            cmd power sleep --display-id 1 >/dev/null 2>&1
            sleep 1
            if [ -f "$MODDIR/tools/wake.jar" ]; then
                CLASSPATH="$MODDIR/tools/wake.jar" app_process /system/bin WakeSub 1 >/dev/null 2>&1
            else
                cmd power wakeup --display-id 1 >/dev/null 2>&1
            fi
            sleep 1
        fi
    fi
    am start --display 1 -n "$ACT" >/dev/null 2>&1
}

open_ui() {
    wake_main
    am start --display 0 -n "$1" >/dev/null 2>&1
    echo "opened $1"
}

case "$1" in
    status)
        sel=$(sel_name)
        echo "selected: ${sel:-none}"
        if mounted; then echo "mounted: yes"; else echo "mounted: no"; fi
        [ -f "$MODDIR/disable" ] && echo "module: disabled" || echo "module: enabled"
        echo "target-sha: $(shaf "$TGT")"
        [ -n "$sel" ] && [ -f "$MODDIR/apks/$sel" ] && echo "apks-sha: $(shaf "$MODDIR/apks/$sel")"
        echo "pkg-pid: $(pidof $PKG 2>/dev/null | head -n 1)"
        ;;
    list)
        for f in $(ls "$MODDIR/apks" 2>/dev/null); do
            [ -f "$MODDIR/apks/$f" ] || continue
            if [ "$f" = "$(sel_name)" ]; then mark="*"; else mark=" "; fi
            echo "$mark $f  $(shaf "$MODDIR/apks/$f")  $(( $(wc -c < "$MODDIR/apks/$f") / 1048576 ))MB"
        done
        ;;
    select)
        q="$2"; hit=""
        for f in $(ls "$MODDIR/apks" 2>/dev/null); do
            [ "$f" = "$q" ] && { hit="$f"; break; }
            case "$f" in "$q"*) hit="$f"; break;; esac
        done
        [ -z "$hit" ] && { echo "not found: $q"; exit 1; }
        echo "$hit" > "$MODDIR/selected.conf"
        umount "$TGT" 2>/dev/null
        chcon u:object_r:system_file:s0 "$MODDIR/apks/$hit" 2>/dev/null
        chmod 644 "$MODDIR/apks/$hit" 2>/dev/null
        mount --bind "$MODDIR/apks/$hit" "$TGT" || { echo "mount failed"; exit 1; }
        restart_app
        echo "selected: $hit"
        ;;
    on)
        rm -f "$MODDIR/disable"
        sel=$(sel_name)
        if [ -n "$sel" ] && [ -f "$MODDIR/apks/$sel" ]; then
            chcon u:object_r:system_file:s0 "$MODDIR/apks/$sel" 2>/dev/null
            mount --bind "$MODDIR/apks/$sel" "$TGT" 2>/dev/null
        fi
        echo "enabled"
        ;;
    off)
        umount "$TGT" 2>/dev/null
        touch "$MODDIR/disable"
        echo "disabled"
        ;;
    restart)
        restart_app
        echo "restarted"
        ;;
    settings)
        open_ui com.xiaomi.misubscreenui/.SubscreenSettingsActivity
        ;;
    aod)
        open_ui com.xiaomi.misubscreenui/.light.aod.AodSettingsActivity
        ;;
    main|wake)
        wake_sub
        echo "woke subscreen ($ACT)"
        ;;
    ui)
        wake_main
        am start --display 0 -n com.xiaomi.misubscreenui/.SubscreenSettingsActivity >/dev/null 2>&1
        echo "opened ui"
        ;;
    *)
        echo "usage: sh manage.sh <status|list|select <name>|on|off|restart|settings|aod|main|wake>"
        ;;
esac
exit 0
