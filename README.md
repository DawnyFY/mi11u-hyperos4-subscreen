# 小米 11 Ultra（star）HyperOS 4 背屏移植与全链路修复方案

适用于 **Xiaomi Mi 11 Ultra（M2102K1C / star）** 移植 **HyperOS 4.0.2.0（Android 17）** 时的副屏（背屏）完整打通与管理方案。

本仓库**仅包含源码、脚本与技术文档**，不包含小米闭源 APK、`libmmkv.so`、主题资源图片或系统镜像；提取与构建方式见下文 §6。

---

## 1. 已验证功能链路

- **显示方向**：背屏稳定竖屏 `126×294`（`rotation lock 3` / 270°）。
- **触摸方向**：修复 `cyttsp5_mt.idc` 后触摸坐标与显示一致。
- **息屏常亮不闪**：停用冲突的 `rearscreen` 守护与 `LightDaemon`，消除周期写背光 `0` 与注入 `key 224` 导致的闪烁。
- **双击点亮 / 手动双击熄灭**：保留系统 `MiuiSubscreenDoubleTapGesture` 手势路径。
- **10 秒自动熄屏 + 触摸重置**：主屏非 `Awake` 且背屏亮时，检测到 `displayId=1` 触摸自动重置计时，连续 10 秒无触摸调用 `cmd power sleep --display-id 1`（主屏亮屏时保持不灭）。
- **MIUI14 背屏息屏主题切换**：通过 `ThemeApply` 直接读写 `com.xiaomi.misubscreenui` 的 MMKV 偏好（含 `sync()` 落盘）切换 7 种内置样式。
- **WebUI 唤醒背屏主界面 + SDM 延迟清零背光竞争修复**：使用 `WakeSub 1` 真正点亮背屏背光，并自动检测恢复 SDM 延迟应用 `SetPanelBrightness(0)` 导致的 `actual_brightness=0` 黑屏竞争态。

---

## 2. 仓库目录结构

```text
.
├── README.md                          # 总览、原理、构建与排坑指南（本文件）
├── LICENSE                            # MIT License
├── daemon/
│   └── aimod_subscreen.sh             # /data/adb/service.d 常驻守护脚本（LF）
├── docs/
│   └── PORT_NOTES.md                  # 完整移植过程技术笔记（§1–§14）
├── helper/
│   ├── AndroidManifest.xml            # com.aimod.subscreenlauncher（priv-app）
│   └── src/com/aimod/subscreenlauncher/BootReceiver.java
├── proxy/
│   ├── AndroidManifest.xml            # com.xiaomi.subscreencenter 占位代理
│   └── src/com/xiaomi/subscreencenter/SubScreenLauncher.java
├── modules/
│   └── mi11u_subscreen_app/           # KernelSU / ReSukiSU 背屏应用管理模块
│       ├── module.prop
│       ├── post-fs-data.sh            # chcon system_file + bind mount
│       ├── manage.sh                  # status/list/select/on/off/restart/settings/aod/main/wake
│       ├── theme.sh                   # MMKV 主题切换入口
│       ├── selected.conf
│       ├── README.md
│       ├── webroot/index.html         # 模块 WebUI（ksu.exec 桥）
│       ├── apks/.gitkeep              # 放入 MiuiSubScreenUi-1.4.16.apk
│       ├── tools/.gitkeep             # 放入编译出的 wake.jar/themeapply.jar 与 libmmkv.so
│       └── webroot/themes/.gitkeep    # 放入从 MIUI14 APK 解出的 7 张主题预览图
└── tools/
    ├── wakesub/src/WakeSub.java       # 向 display 1 注入 KEYCODE_WAKEUP
    ├── themeapply/src/ThemeApply.java # 反射调用 MMKV 切换背屏息屏样式
    ├── aodtoken/src/AodToken.java     # 调试用：acquire/releaseRearAodSleepToken
    ├── pack_module.py                 # LF 校验 + ZIP_STORED 模块打包脚本
    └── *.py                           # lp_pack / lp_tool / sparse_unpack / dex_classes 等移植工具
```

---

## 3. 系统镜像层改动速查

### 3.1 `system_ext/framework/miui-services.jar`（DEX 补丁）

> 每次修改 DEX 后**必须重算 `adler32`（offset `0x08`）与 `SHA-1`（offset `0x0c`）**。
> 替换方法体务必**整个方法 NOP**（`0e 00` + 补 `0x0000`），只改部分字节留下非法指令会导致 `VerifyError` 卡第一屏。

| 方法 | 偏移（参考包） | 补丁 | 说明 |
|---|---|---|---|
| `isSubScreenFeatureOn` | `0x57d858` | `12 10` | 返回 `true` |
| `shouldNotStartSubscreen` | `0x57de18` | `12 11` | 放行背屏启动 |
| `startSubScreenUi` | `0x581192` | `12 13` | 目标 display id `2` → `1` |
| `isShouldShowOnRearDisplay` | `0x576fe0` | `12 10 28 02 00 00` | 返回 `true` |
| `isAllowedToStartOnRearDisplay` | `0x576b4c` | `12 11 0f 01 00 00` | 返回 `true` |
| `shouldSubScreenGoToSleepGroup` | `0x4ce3c0` | `12 01 0f 01 00 00` | 恒返回 `false` |
| `DualScreenCoverManager.handleSleepEvent` | `0x4ca95c` | `70 10 cc 9f 0b 00` | 恢复原始调用 |
| `PowerManagerServiceImpl.goToSleepSecondaryDisplay(ZJLjava/lang/String;I)` | `0x4cfa20` | 整方法 NOP | 防止主屏息屏拖垮背屏 |

### 3.2 `product` 与 `system_ext`

- `product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk`：使用 **MIUI14 原厂 11U 包 v1.4.16**（SHA-256 前缀 `f6b6887b0f20`）。
- `product/app/subscreencenter/subscreencenter.apk`：本仓库 `proxy/` 编译的轻量代理（声明 `SECONDARY_HOME`、`miui.rear.policy=1`），在 `onCreate` / `onResume` / `onNewIntent` 中以 `1500ms` 节流把 display 1 交接给 `com.xiaomi.misubscreenui/.SubScreenMainActivity`。
- `system_ext/priv-app`：`helper/` 编译的 `com.aimod.subscreenlauncher`（`BootReceiver` 开机补偿与重试）。
- `/system/usr/idc/cyttsp5_mt.idc`：`touch.orientationAware = 0`（修复背屏触摸方向）。

更多分区解包、重打包与刷写细节见 [docs/PORT_NOTES.md](docs/PORT_NOTES.md)。

---

## 4. 守护脚本 `daemon/aimod_subscreen.sh`

部署到设备 `/data/adb/service.d/aimod_subscreen.sh`（**必须 LF 换行 + `chmod 755`**）：

1. 每秒清理冲突进程（`rearscreen/{bridge_watcher,flip_light_watcher,tap_watcher}.sh` 与 `com.mi11u.rearscreen.LightDaemon`）并执行 `stop rearscreen_bridge`。
2. 主屏 `mWakefulness != Awake` 且 `panel1-backlight/brightness > 0` 时开始计时；通过 `dumpsys input` 检查 `displayId=1` 的 `MotionEvent` `age < 2000ms`，有触摸即清零，连续 10 秒无触摸调用 `cmd power sleep --display-id 1`。
3. 每 5 秒维持关键配置：`subscreen_display_time=10000`、`subscreen_gesture_wakeup=1`、`sub_screen_face_up=0`、`rear_doze_always_on=1`、`sub_display_screen_brightness=255`、`easy_wakeup_gesture=1`、`user-rotation -d 1 lock 3`。

---

## 5. KernelSU 模块 `modules/mi11u_subscreen_app`

### 5.1 为什么用 bind-mount + MMKV 而不是改 APK / RRO？

`MiuiSubScreenUi.apk` 为小米 platform 签名且声明 `sharedUserId=android.uid.system`：
- 修改包内资源重签会丢失系统 UID，无法运行；
- RRO overlay 会被系统拒绝（签名不一致且目标未声明 overlayable）。

因此模块采用：
- `post-fs-data.sh` 为 `apks/<selected>` 设置 `u:object_r:system_file:s0` 上下文和 `0644` 权限，再整文件 `mount --bind` 到 `/product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk`；
- `theme.sh` 调用 `ThemeApply` 反射加载从 APK 抽出的 `libmmkv.so`，改写 `/data/user/0/com.xiaomi.misubscreenui/files/mmkv/category` 里的 `oneline` JSON，调用 **`sync()` + `close()`** 落盘后重启背屏应用。

支持切换的 7 种 `bg`：`cactus` / `ghost` / `spaceman` / `spirit` / `succulent` / `tree` / `imagebutterfly`。

### 5.2 背屏唤醒与 SDM 延迟清零背光竞争修复（`manage.sh main` / WebUI）

在实测中踩到两层坑：

1. **原 `am start --display 0` 会被弹回**：`SubScreenMainActivity` 是 display 1 专用界面；而在此 ROM 上直接执行 `cmd power wakeup --display-id 1` 或 `input -d 1 keyevent 224` 只会把 display 1 状态切到 `ON`，`panel1-backlight/actual_brightness` 仍为 `0`（黑屏）。只有通过 `WakeSub 1`（`InputManagerGlobal.injectInputEvent` 向 display 1 注入 `KEYCODE_WAKEUP`）才能正常点亮背光。
2. **SDM 延迟清零背光竞争**：当主屏处于 `Awake` 且把背屏熄灭（`cmd power sleep --display-id 1`）时，背屏偶发跳过 `LP1` 直接进 `OFF`（表现为 `actual_brightness=0, brightness=128, bl_power=4`），导致 HWC/SDM（`pid 1392`）里挂起一条 `SetPanelBrightness: Set brightness to 0`。随后 `WakeSub 1` 唤醒约 `230ms` 后，SDM 会应用该挂起操作把背光重新清零；此时 `DPC[1]` 缓存亮度仍是 `0.4998779`（`128`），不会重发亮度，画面停留在 `mCommittedState=ON, bl_power=0, actual_brightness=0`。

`manage.sh` 中 `wake_sub()` 的修复流程：

```sh
1. 运行 tools/wake.jar (WakeSub 1) 注入 display 1 WAKEUP，等待 1s
2. 读取 /sys/class/backlight/panel1-backlight/actual_brightness
3. 若 <= 0：轻推 DisplayManagerService 亮度
   cmd display set-brightness 0.9 --id 1 -> sleep 0.3 -> cmd display set-brightness 1.0 --id 1
   （该机型 display 1 上 1.0 对应 sys=255 / get=0.4998779 / actual=128）
4. 若仍 <= 0：兜底执行 cmd power sleep --display-id 1 -> sleep 1 -> WakeSub 1
5. 执行 am start --display 1 -n com.xiaomi.misubscreenui/.SubScreenMainActivity
```

> 实测验证：主屏 `Awake` 连续 3 轮熄屏→唤醒（含前 2 轮精准命中 `actual=0, bl=128, bl_power=4` 竞争态）、主屏 `Dozing` 熄屏→唤醒均稳定恢复为 `actual=128, bl_power=0, mCommittedState=ON`，`Display #1` 聚焦 `SubScreenMainActivity` 且不打断主屏前台任务。

### 5.3 常用命令行

```sh
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh status'
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh list'
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh off'
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh on'
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh restart'
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh settings'   # 主屏打开背屏设置
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh aod'        # 主屏打开背屏息屏样式
su -c 'sh /data/adb/modules/mi11u_subscreen_app/manage.sh main'       # 唤醒背屏并拉起主界面（别名 wake）
su -c 'sh /data/adb/modules/mi11u_subscreen_app/theme.sh current'
su -c 'sh /data/adb/modules/mi11u_subscreen_app/theme.sh ghost'
```

---

## 6. 从源码构建与补齐闭源资源

### 6.1 编译 `wake.jar` / `themeapply.jar` / `aod.jar`

需要 JDK + Android SDK `android.jar` + `d8`（或 `r8.jar`）：

```bash
# 以 WakeSub 为例（ThemeApply / AodToken 同理）
mkdir -p build/wakesub
javac -cp "$ANDROID_JAR" -source 8 -target 8 -d build/wakesub tools/wakesub/src/WakeSub.java
d8 --min-api 29 --output build/wakesub build/wakesub/WakeSub.class
(cd build/wakesub && jar cf wake.jar classes.dex)
cp build/wakesub/wake.jar modules/mi11u_subscreen_app/tools/wake.jar
```

将 `themeapply.jar` 同样复制到 `modules/mi11u_subscreen_app/tools/themeapply.jar`。

### 6.2 提取小米闭源资源（从 MIUI14 原厂 11U ROM）

1. 将原厂 `MiuiSubScreenUi.apk`（v1.4.16，SHA-256 前缀 `f6b6887b0f20`）放入：
   `modules/mi11u_subscreen_app/apks/MiuiSubScreenUi-1.4.16.apk`
2. 从该 APK 解压 `lib/arm64-v8a/libmmkv.so` 放入：
   `modules/mi11u_subscreen_app/tools/libmmkv.so`
3. 从该 APK 资源目录解压 7 张主题预览图（`aod_bg_cactus.webp`、`aod_bg_ghost.webp`、`aod_bg_spaceman.webp`、`aod_bg_spirit.webp`、`aod_bg_succulent.webp`、`aod_bg_tree.webp`、`butterfly.gif`）放入：
   `modules/mi11u_subscreen_app/webroot/themes/`

### 6.3 打包 KernelSU 模块 ZIP

```bash
python tools/pack_module.py
# 默认输出 out/mi11u_subscreen_app.zip（自动校验所有 .sh 为 LF，使用 ZIP_STORED）
```

然后在 ReSukiSU / KernelSU 管理器中安装该 ZIP 并重启即可。

---

## 7. 踩坑记录

1. **DEX 补丁留非法指令** → `VerifyError` 卡第一屏；替换方法务必整方法 NOP，改完重算 `adler32` 与 `SHA-1`。
2. **Windows CRLF 换行** → Android `mksh` 执行 `.sh` 报语法错误直接退出；所有脚本务必 LF。
3. **不要 `echo 0 > panel1-backlight/brightness` 熄屏** → 框架状态不同步，之后双击无法点亮；一律用 `cmd power sleep --display-id 1`。
4. **判断背屏真实亮灭请读 `actual_brightness` 和 `bl_power`** → `brightness` 节点在熄屏后可能残留旧值 `128`。
5. **`display 1` 的 `set-brightness` 比例映射**：在此机型上 `0.5` 对应 `sys=128`（约半亮 `actual=65`），`1.0` 才对应 `sys=255`（`get=0.4998779`，正常最大 `actual=128`）。
6. **`logcat -d | grep ...` 假阳性** → 会匹配 `adbd` 自己的命令回显，请使用 `-s Tag` 或过滤 `adbd`。
7. **MMKV 写完不调用 `sync()`** → 重启应用后配置回退。
8. **bind-mount APK 缺少 SELinux 标签** → 必须 `chcon u:object_r:system_file:s0`，否则应用进程读自身 APK 报 `Permission denied` 崩溃。
9. **`mksh` 不支持 `<(...)` 进程替换** → 脚本内遍历文件统一用 `for`。
10. **判断 bind-mount 状态** → `/proc/mounts` 里源路径显示的是块设备，应匹配 ` on /product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk type `。

---

## 8. 免责声明

本仓库仅用于技术研究与个人设备折腾，涉及系统镜像修改与 Root 权限操作，请自行做好数据备份并承担相应风险。Xiaomi / MIUI / HyperOS 相关名称与闭源组件版权归小米科技所有。
