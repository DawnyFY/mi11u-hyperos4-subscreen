#!/system/bin/sh
# Switch the built-in MIUI14 rear-screen AOD theme (the "背屏息屏样式" background).
#   sh theme.sh current            print current style JSON
#   sh theme.sh <bg>               apply bg and restart the rear-screen app
# bg: cactus ghost spaceman spirit succulent tree imagebutterfly
MODDIR=${0%/*}
APK=/product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk
JAR="$MODDIR/tools/themeapply.jar"
LIB="$MODDIR/tools/libmmkv.so"
[ -f "$APK" ] || APK=/product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk

out=$(CLASSPATH="$JAR:$APK" app_process /system/bin ThemeApply "$1" "$LIB" 2>&1)
echo "$out"
case "$1" in
    current) ;;
    "") echo "usage: sh theme.sh <current|cactus|ghost|spaceman|spirit|succulent|tree|imagebutterfly>";;
    *)
        case "$out" in
            OK*) sh "$MODDIR/manage.sh" restart >/dev/null 2>&1 ;;
        esac
        ;;
esac
exit 0
