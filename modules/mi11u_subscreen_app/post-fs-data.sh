#!/system/bin/sh
# mi11u_subscreen_app: replace the system MiuiSubScreenUi.apk with the
# selected copy from apks/ (MIUI14 1.4.16 by default). Whole-file bind mount:
# the APK stays platform-signed, so sharedUserId=android.uid.system keeps working.
# The module copy must carry the system_file label or the app process gets
# "Permission denied" reading its own APK after the mount.
MODDIR=${0%/*}
TGT=/product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk
[ -f "$MODDIR/disable" ] && exit 0
sel=$(tr -d '\r\n' < "$MODDIR/selected.conf" 2>/dev/null)
[ -z "$sel" ] && sel=$(ls "$MODDIR/apks" 2>/dev/null | head -n 1)
[ -f "$MODDIR/apks/$sel" ] || exit 0
chcon u:object_r:system_file:s0 "$MODDIR/apks/$sel" 2>/dev/null
chmod 644 "$MODDIR/apks/$sel" 2>/dev/null
mount --bind "$MODDIR/apks/$sel" "$TGT"
exit 0
