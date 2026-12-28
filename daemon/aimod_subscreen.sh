#!/system/bin/sh
# aimod: Mi 11 Ultra 背屏固化修复 (HyperOS4 port)
# 1) 停掉系统里的 rearscreen 守护脚本(会写 panel1 背光=0 / 注入 key224)
# 2) 常驻守护关键设置(MIUI 会周期性改回默认)
# 3) 息屏状态下背屏点亮后最长 10 秒自动熄灭(主屏亮着时不管)
D=/sys/devices/platform/soc/990000.i2c/i2c-0/0-0024
BL=/sys/class/backlight/panel1-backlight/brightness
until [ "$(getprop sys.boot_completed)" = "1" ]; do sleep 2; done
i=0
lit=0
while true; do
    ps -A -o PID,ARGS 2>/dev/null | grep -E '[r]earscreen/(bridge_watcher|flip_light_watcher|tap_watcher)\.sh|com\.mi11u\.rearscreen\.Light[D]aemon' | awk '{print $1}' | while read p; do kill -9 "$p" 2>/dev/null; done
    stop rearscreen_bridge 2>/dev/null

    b=$(cat $BL 2>/dev/null | tr -d ' ')
    w=$(dumpsys power 2>/dev/null | grep -m1 'mWakefulness=' | sed 's/.*=//')
    if [ "$w" != "Awake" ]; then
        if [ -n "$b" ] && [ "$b" -gt 0 ] 2>/dev/null; then
            age=$(dumpsys input 2>/dev/null | grep 'MotionEvent(' | grep 'displayId=1' | grep -o 'age=[0-9]*ms' | sed 's/age=//; s/ms//' | sort -n | head -1)
            if [ -n "$age" ] && [ "$age" -lt 2000 ] 2>/dev/null; then
                lit=0
            else
                lit=$((lit+1))
                if [ "$lit" -ge 10 ]; then
                    cmd power sleep --display-id 1 2>/dev/null
                    lit=0
                fi
            fi
        else
            lit=0
        fi
    else
        lit=0
    fi

    i=$((i+1))
    if [ $((i % 5)) -eq 0 ]; then
        v=$(settings get system subscreen_display_time)
        [ "$v" != "10000" ] && settings put system subscreen_display_time 10000
        v=$(settings get system subscreen_gesture_wakeup)
        [ "$v" != "1" ] && settings put system subscreen_gesture_wakeup 1
        v=$(settings get system sub_screen_face_up)
        [ "$v" != "0" ] && settings put system sub_screen_face_up 0
        v=$(settings get secure rear_doze_always_on)
        [ "$v" != "1" ] && settings put secure rear_doze_always_on 1
        v=$(settings get system sub_display_screen_brightness)
        [ "$v" != "255" ] && settings put system sub_display_screen_brightness 255
        [ -w "$D/easy_wakeup_gesture" ] && [ "$(cat $D/easy_wakeup_gesture)" != "0x01" ] && echo 1 > "$D/easy_wakeup_gesture"
        case "$(cmd window user-rotation -d 1 2>/dev/null | head -1)" in
            *lock\ 3*) ;;
            *) cmd window user-rotation -d 1 lock 3 ;;
        esac
    fi
    sleep 1
done
