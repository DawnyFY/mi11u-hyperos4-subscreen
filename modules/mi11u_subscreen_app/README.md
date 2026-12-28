# Mi 11 Ultra 背屏应用管理模块 (mi11u_subscreen_app)

管理 `/product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk`：模块自带 MIUI14 原厂 1.4.16
背屏应用（含 6 张内置背屏息屏样式：cactus / ghost / spaceman / spirit / succulent / tree），
开机 `post-fs-data.sh` 把选中的 APK 整文件 bind 挂载到系统路径。

## 结构

    module.prop
    post-fs-data.sh       开机：chcon system_file + bind mount 选中的 APK
    manage.sh             status / list / select <apk> / on / off / restart
    selected.conf         当前选中的 APK 文件名
    apks/MiuiSubScreenUi-1.4.16.apk   MIUI14 原厂包 sha=f6b6887b0f20
    tools/wake.jar        app_process 工具，向 display 1 注入 WAKEUP 真正点亮背屏背光
    webroot/index.html    WebUI：状态、APK 列表切换、启停、重启背屏应用、7 张主题预览
    webroot/themes/*.webp 6 张内置背屏息屏样式图（从 MIUI14 APK 解出）

## 注意

- APK 为小米 platform 签名且 `sharedUserId=android.uid.system`，**不能修改包内资源后重签**；
  模块只做整包替换 / 版本切换（apks/ 里放其它已签名版本即可切换）。
- 模块里的 APK 必须带 `u:object_r:system_file:s0` 上下文，否则挂载后应用进程读取自己
  APK 会 "Permission denied" 崩溃（脚本里已 chcon）。
- 切换后 manage.sh 会 kill 应用并在 display 1 重新启动；若背屏处于自动熄屏状态，
  双击点亮即可看到新 APK。

## 命令

    su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh status'
    su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh list'
    su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh off'
    su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh on'
    su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh restart'

## 切换主题（MIUI14 内置背屏息屏样式）

背屏息屏样式保存在 11U 背屏应用的 MMKV 偏好 `files/mmkv/category` 里：
- key `aod_category_name`（当前分类，这里用 `oneline`）
- key `oneline`：JSON `{"aod_current_fragment":2,"attribute_flag":0,"bg":"<主题>","color":"aod_pure_color_1","is_change_color_alongtime":false,"name":"oneline"}`

可选的 `bg`（从 `ImagePool.sBgMap` 读出的 7 个）：
| bg | 预览 | 说明 |
|---|---|---|
| cactus | aod_bg_cactus.webp | 仙人掌霓虹 |
| ghost | aod_bg_ghost.webp | 幽灵/荧光花 |
| spaceman | aod_bg_spaceman.webp | 太空人 |
| spirit | aod_bg_spirit.webp | 精灵 |
| succulent | aod_bg_succulent.webp | 多肉 |
| tree | aod_bg_tree.webp | 树 |
| imagebutterfly | butterfly.gif | 蝴蝶（动图） |

`tools/themeapply.jar`（app_process 小程序）+ `tools/libmmkv.so`（从 MIUI14 APK 里抽出来的 MMKV 库）通过反射打开同一把 MMKV
（`MMKV.initialize(.../files/mmkv)` + `mmkvWithID("category", 2)`）改写上面的 JSON，`sync()` 落盘，然后 `manage.sh restart` 重启背屏应用。

WebUI：点主题卡片即调用 `theme.sh <bg>`，当前主题带 ✓；也支持：
    su -c 'sh /data/adb/modules/mi11u_subscreen_app/theme.sh current'
    su -c 'sh /data/adb/modules/mi11u_subscreen_app/theme.sh ghost'

注意：这个“息屏样式”背景显示在背屏息屏(AOD)/双击点亮后的背屏上；主屏亮着时背屏走普通界面，不一定显示 AOD 背景。

## 打开 MIUI14 背屏管理界面

WebUI 顶部 3 个按钮（`settings`/`aod` 在主屏打开，会自动亮屏并解除锁屏；`main` 唤醒背屏并在 display 1 拉起主界面）：

    sh manage.sh settings   # 背屏设置（display 0）  com.xiaomi.misubscreenui/.SubscreenSettingsActivity
    sh manage.sh aod        # 背屏样式(息屏，display 0)  com.xiaomi.misubscreenui/.light.aod.AodSettingsActivity
    sh manage.sh main       # 唤醒背屏主界面（display 1，别名 wake）  com.xiaomi.misubscreenui/.SubScreenMainActivity

实测：`aod` 打开背屏样式页（时钟/个性签名/图片 + 应用按钮），`settings` 打开背屏设置页；`main` 通过 `tools/wake.jar`（`WakeSub 1`）向 display 1 注入 `KEYCODE_WAKEUP` 点亮背光，并在 display 1 切到 `SubScreenMainActivity`（不打扰主屏当前应用）。直接 `cmd power wakeup --display-id 1` 或 `input -d 1 keyevent 224` 在此 ROM 上只会把 display 1 状态切到 ON 但 `actual_brightness` 仍为 0。
