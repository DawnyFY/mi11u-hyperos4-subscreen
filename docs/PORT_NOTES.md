# 小米 11 Ultra（star）澎湃 OS 4 移植包 — 构建与验证记录

工作目录：`<workdir>/mi11u_port`
参考包：`<base_rom>/26.10.15_11U_ota_17PM_OS4.0.2.0.XPBCNXM_17.0_2in1.zip`（6,744,072,789 B，只读引用，未修改）
产出：`out/mi11u_hyperos4_port_star_v20261213.zip`
　　　6,894,072,314 B（6.42 GiB）/ 38 条目 / zip CRC 全通过
　　　sha256 = `6ca2c8eb5341f3d0e6d53662321d3fb10f9e36ce7a7d1d482b90363206bbd284`

---

## 1. 结论（先说结果）

| 项目 | 状态 |
|---|---|
| 参考移植包（澎湃 4）定位 | ✅ 已找到并完整解构（就是上面那个 zip，`OS4.0.2.0.XPBCNXM`，Android 17） |
| 底层固件 + 内核 | ✅ 沿用参考包（star 官方底层 + 作者定制 5.4.302 内核），逐字节一致 |
| 用户空间镜像 | ✅ 6 个逻辑分区从参考 super 抽出，完整性校验通过 |
| super 重新打包 | ✅ 自己实现 liblp 打包器，元数据与数据双重校验通过（见 §4） |
| 可刷写 zip | ✅ 已生成（结构、脚本、zstd 流校验通过） |
| 背屏（副屏）链路 | ⚠️ 静态链路完整（硬件层 + 软件层都在包里），**真机点亮未验证**（需要刷机） |
| 真机刷写验证 | ❌ 未做——没有刷你的机器，刷机动作留给操作者确认 |

---

## 2. 设备与环境事实（ADB 实测）

```
ro.product.device            star                 // 小米 11 Ultra
ro.product.model             M2102K1C
ro.board.platform            lahaina              // SM8350
ro.build.version.release     13                   // 当前系统 MIUI 14
ro.build.version.incremental V14.0.11.0.TKACNXM
kernel                       5.4.210-qgki-g71d7658432ee
ro.boot.slot_suffix          _a
super 分区                   9,126,805,504 B (8.5 GiB)
boot_a 分区                  201,326,592 B / vendor_boot_a 100,663,296 B / dtbo_a 25,165,824 B
```

**BL 解锁状态（重要）**：`getprop ro.boot.flash.locked=1`、`ro.boot.verifiedbootstate=green` 是**被 ROM/模块伪装过的值**，
真实状态看内核命令行与 devinfo：

```
/proc/cmdline  → androidboot.verifiedbootstate=orange     // 已解锁
/devinfo       → 首字节 0x01 = is_unlocked                 // 已解锁
```

同时 `adb shell su -c id` → `uid=0(root) context=u:r:magisk:s0`，即当前系统已有 root，可用于我做的分区挂载检查。

---

## 3. 参考包解构（它到底是什么组合）

zip 内 37 条目：`images/`（25 个分区镜像，super 与 modem 为 zstd）、`bin/`（zstd / fastboot / adb dll）、
`META-INF/com/google/android/update-binary`（TWRP 刷写脚本，**无 updater-script**，二进制式安装）、`OSTOOL.exe`、`ReSukiSU`。

各层归属（从镜像里读出的 fingerprint / kernel 字符串）：

| 层 | 内容 | 证据 |
|---|---|---|
| 底层固件 | star 官方底层（abl/xbl/tz/hyp/devcfg/keymaster/dsp/aop/bluetooth/cpucp/qupfw/shrm/imagefv/featenabler/uefisecapp）+ modem | 由 update-binary 顺序刷入，镜像与 star 分区尺寸匹配 |
| 内核 | `Linux version 5.4.302-ikun-NekoMake-star-260929-qgqi+`（作者定制，clang 23） | boot.img 内核串 |
| vendor | `Xiaomi/star/star:13/.../V816.0.13.0.UKACNXM`，含 `mars`/`star` 双变体 props | vendor_a/build.prop、vdr 里 `ro.product.vendor.device=mars` 与 `=star` 并存 |
| odm | 同上（star V816.0.13.0，2025-02-11 构建），`cit_param_config_star/mars` | odm_a/etc/build.prop |
| system | `Xiaomi/missi/missi:17/CP2A.260605.016/...`，`ro.build.version.release=17`、`sdk=37` | system_a/system/build.prop |
| product | `Xiaomi/popsicle/miproduct:17/.../OS4.0.2.0.XPBCNXM`，`ro.product.product.device=miproduct` | product_a/etc/build.prop |
| system_ext | 澎湃 OS4（含 subscreen / miui 设置相关） | 关键字扫描 |

即：**star 硬件层（vendor/odm/mi_ext + boot/vendor_boot/dtbo + 全部固件）+ Android 17 澎湃 OS4 用户空间**。
所谓 `2in1` = 同一底层同时带 `star`（11 Ultra）与 `mars`（11 Pro/11 Pro+ 变体）两套 odm props 与 dtbo 支持。

---

## 4. 我做的构建

### 4.1 工具（本机原本没有任何 liblp 工具，自己写）

| 文件 | 作用 |
|---|---|
| `tools/lp_tool.py` | 解析/列出/抽取 super 动态分区（liblp v10.2，含校验和验证） |
| `tools/lp_pack.py` | 从分区镜像重新打包 super（几何区 + 3 份元数据槽 + 数据区，checksum 按 AOSP 规则） |
| `tools/mount_parts.sh` | 把分区镜像推到手机，用手机内核 loop 挂 EROFS（本机没有 ext4/erofs 读取工具，借手机当 Linux 用） |
| `tools/build_package.sh` | 组装可刷写 zip |
| `tools/post_flash_check.sh` | 刷机后验证脚本（props / 显示 / 副屏 / HAL） |

关键格式验证（对着参考 super 逆向核对，全部字节级吻合）：

```
geometry magic 0x616C4467 / metadata magic 0x414C5030 / header v10.2 / header_size 256
tables 起始 = metadata_base + header_size（这版 liblp 的 descriptor.offset 是相对 tables 区）
tables_checksum = sha256(tables)          ✓ 与参考包一致
header_checksum = sha256(header[12:44]=0) ✓
geometry csum   = sha256(geo[8:40]=0)     ✓
block device    : first_logical_sector 2048, alignment 1MiB, name "super"
```

### 4.2 分区清单（抽取自参考包 super，重建后一致）

| 分区 | 大小 | 组 |
|---|---|---|
| product_a | 4,375,265,280 | qti_dynamic_partitions_a |
| vendor_a | 1,658,679,296 | qti_dynamic_partitions_a |
| system_a | 1,009,250,304 | qti_dynamic_partitions_a |
| system_ext_a | 910,360,576 | qti_dynamic_partitions_a |
| mi_ext_a | 169,037,824 | qti_dynamic_partitions_a |
| odm_a | 667,648 | qti_dynamic_partitions_a |
| `*_b`（6 个） | 0（空槽，与原包一致） | qti_dynamic_partitions_b |

全部是 **EROFS**（magic `0xE0F5E1E2`），已在手机上 `mount -t erofs -o loop,ro` 挂载成功并逐个读取。

### 4.3 重建 super 的校验结果

```
out/super.img = 9,126,805,504 B（= 设备 super 分区尺寸）
元数据：12 个分区 / 6 个 extent / 3 组 / 1 block device，v10.2
数据区偏移与参考包完全一致（mi_ext 1,048,576 / odm 170,917,888 / product 171,966,464 /
system 4,547,674,112 / system_ext 5,557,452,800 / vendor 6,468,665,344）
6 个分区 sha256 与原镜像逐段比对：全部 MATCH
zstd(-12 -T0) → 6,366,605,856 B（压缩比 0.698，优于参考包 0.715），`zstd -t` 通过，解压后 8.50 GiB
```

### 4.4 包结构（与参考包同构，做了安全加固）

```
README.txt
flash_fastboot.ps1                         ← 新增：无 TWRP 时的一键 fastboot 刷写
extras/MiuiSubScreenUi_star_orig.apk       ← 新增：star 官方副屏应用（备用/对照，不自动安装）
extras/说明.txt
META-INF/com/google/android/update-binary   ← 重写（见下）
bin/zstd, bin/zstd.exe, bin/fastboot.exe, bin/AdbWin*.dll, bin/right_device
images/ …25 个镜像（super.img.zst 为我重建，其余与参考包逐字节一致）
```

刷写脚本相对原包的改动：

1. **写 super 后校验分区尺寸**（`blockdev --getsize64`），异常给出明确提示而不是静默成功；
2. **ROOT 选项按包内容自适应**——原包引用 `images/magisk.img`，但 zip 里根本没有该文件，等于无声跳过；新脚本先检测存在性；
3. **背屏兜底**：`/data/property/persist.sys.subscreen_function`、`persist.miui.subscreen.density_v2` 缺失时写入（清 data 后同色）；
4. 固件刷写顺序调整为先 xbl/xbl_config/abl，再 rest，最后 boot（与原包一致但显式分段、逐步 ui_print 便于排障）；
5. 设备判断保留 star/mars，不符时需音量键二次确认；
6. 不擦 userdata，只清 dalvik-cache / package_cache（与原包一致）。

---

## 5. 背屏（11 Ultra 副屏）链路与保留方式

> **用户补充的关键约束（已按此调整方案）**：原参考包是把 17/18 系那套副屏软件**原样照搬**过来的，
> 而 17/18 系背屏比 11 Ultra 的 126x294 大得多，于是出现**触控热区对不上**。
> 因此本工程不再沿用 donor 的副屏应用做最终方案，改为**用 11 Ultra 自己的副屏软件适配**（见 5.3）。

### 5.1 官方机器上的真实形态（我在你机器上抓的基线）

```
HWC display 1                          port=131
DisplayDeviceInfo "内置屏幕" 126 x 294 @60Hz
flags: FLAG_PRESENTATION | FLAG_OWN_CONTENT_ONLY | FLAG_SECURE ...
uniqueId local:4630946457913958275
包名 com.xiaomi.misubscreenui（/product/app/MiuiSubScreenUi/MiuiSubScreenUi.apk）
props persist.sys.subscreen_function=1 / persist.miui.subscreen.density_v2=240
```

基线完整输出：`notes/baseline_pre_port_miui14.txt`（刷完用同一脚本再抓一次做对比）。

### 5.2 三层归属（这是能不能保住背屏的关键）

| 层 | 由谁提供 | 本包是否保留 |
|---|---|---|
| 副屏面板 / DSI / 上电时序 | star 的 dtbo + 内核（boot/vendor_boot） | ✅ star 原样 |
| 副屏作为第二块 display 输出 | star 的 vendor 显示 HAL（display-service / composer） | ✅ vendor_a 是 star V816.0.13.0 |
| 副屏“画什么”（UI + 触控映射） | **改为 11 Ultra 自带的 `com.xiaomi.misubscreenui`** | ✅ 以 systemless 模块提供（见 5.3） |
| 开关属性 | star vendor + donor product 都设 `persist.sys.subscreen_function=1` | ✅ 双份 + 刷写脚本兜底 |

### 5.3 副屏方案：把 11 Ultra 原生应用直接烧进 product（已实做并验证）

参考包里 product 的副屏应用是 donor 的 `com.xiaomi.subscreencenter`（17/18 系，18.8 MB，
含自己的 `IMiuiSubScreen` AIDL 桩）。它按 17/18 系更大的背屏排版，放到 126x294 面板上
**画面能出、触控热区错位**——这就是你指出问题的原因。

**做法（已执行）**：直接用本机镜像站拉回的 erofs-utils v1.9.4 重建 product 镜像，
把 donor 的 subscreencenter 拿掉、把 star 原生 `com.xiaomi.misubscreenui` 放进去。

工具来源（走镜像站，符合要求）：
```
ghproxy.net → github.com/sekaiacg/erofs-tools  release v1.9.4-261112
  erofs-tools…-Android_arm64-v8a.zip   → 手机侧静态工具（mkfs/dump/fsck/extract.erofs）
  erofs-tools…-Cygwin_x86_64.zip       → PC 侧（本机直接跑 mkfs.erofs -V 通过）
```

执行链（全部在设备上完成，元数据无损）：

1. `extract.erofs -i product_a.img -x -o /data/local/tmp/prodx` → 自动产出
   `product_a_fs_config`（2498 行 uid/gid/mode）、`product_a_file_contexts`（2497 行 SELinux）、
   `product_a_mkfs_options`（原始重打包参数：`-zlz4hc -T 1230768000 -U 8426a2e1-…`）
   ※ 该工具解大镜像会卡住（odm 那种小镜像正常），所以文件内容改用内核挂载 + `cp -a` 取
2. `mount -t erofs -o loop,ro product_a.img /data/local/tmp/pmnt` → `cp -a` 出整树（5.2 GB，2497 项）
3. 改树：`rm -rf app/subscreencenter`（含 oat/odex/vdex）、放入
   `app/MiuiSubScreenUi/MiuiSubScreenUi.apk`（20,145,856 B，root:root 0644）
4. 同步 `fs_config` / `file_contexts`：删掉 subscreencenter 的 6 行，追加新路径 2 行
   （`/app/MiuiSubScreenUi` 0755、`…/MiuiSubScreenUi.apk` 0644、`u:object_r:system_file:s0`）
5. `mkfs.erofs -zlz4hc -T 1230768000 -U 8426a2e1-… --fs-config-file=… --file-contexts=…` →
   `product_new.img` = **4,229,238,784 B**（原 4,375,265,280，缩小 146 MB）

**验证结果（真跑出来的，不是推断）**：

| 检查 | 结果 |
|---|---|
| 平台签名是否一致（决定 `android.uid.system` 能否成立） | ✅ 三者同证书 `c9009d01ebf9f5d0…2149025`（star 副屏应用 / star MISettings / 移植包 MISettings） |
| 新镜像能否被 star 内核挂载 | ✅ `mount -t erofs -o loop,ro` 成功 |
| 副屏应用的权限与 SELinux | ✅ `-rw-r--r-- root root u:object_r:system_file:s0` |
| donor 应用是否清除 | ✅ `/app/subscreencenter` 不存在 |
| 目录树差异 | ✅ 仅 8 行：+`/app/MiuiSubScreenUi`（2 项）、−`/app/subscreencenter`（6 项），2497→2493 |
| 内容保真（抽样 md5） | ✅ MiuixEditor.apk / MiuiPasswords.apk / system.apk / talkback.apk / bootanimation.zip 全 SAME |
| 重新打包 super | ✅ 6 分区 sha256 与源镜像逐段 MATCH，product 换成新镜像 |

（`module/` 目录里的 Magisk 模块仍保留在工程里，作为“万一应用没被 PackageManager 接受”时的
systemless 兜底方案，但**不再打进交付包**——应用已经烧进镜像，双份反而冲突。）



---

## 6. 未验证项与风险（如实说明）

1. **未真机刷写**：以上是镜像级/静态级验证，开机能否成功、背屏能否点亮必须刷机才知道。
2. **内核是作者的定制 5.4.302**（`ikun-NekoMake-star-260929`），本工程沿用，未从源码重建；
   Android 17 用户空间跑在 5.4 内核上属于跨界组合，个别依赖新内核特性的 HAL 可能退化。
3. **相机/影像**：vendor 侧相机 HAL 是 star 的（保留），但 product 里的相机应用面向 17 系硬件，
   变焦/多摄/8K 等体验需实测；这是移植包常见短板。
4. **副屏软件适配**：本工程已把副屏软件换回 11 Ultra 自带的 `com.xiaomi.misubscreenui`
   （126x294 原生布局），但它 targetSdk=32 且要求 `android.uid.system`（平台签名）：
   若移植包 framework 的平台证书与它不匹配，开机后该应用不会出现（模块在但无应用），
   停用模块即回到 donor 应用。刷完请按 §7 验证 `pm path com.xiaomi.misubscreenui`。
5. **TWRP 形式**：包内无 `updater-script`（与参考包一致，属二进制式安装），
   需要支持这种包的 TWRP；若 TWRP 报“不支持的包格式”，改用 `flash_fastboot.ps1`。
6. **刷底层固件的固有风险**：本包会写 abl/xbl/tz/hyp 等，写坏需 EDL 救砖；已解锁 BL 才允许。

---

## 7. 刷写与验证

### TWRP
1. zip 拷进手机 → TWRP → 安装 → 选 zip；
2. 音量键回答：停用 ROOT 模块（建议是）、GPU 降压（可选）、内置 ROOT（无 magisk.img 自动跳过）；
3. 重启，首次开机 5-10 分钟；卡 logo 则 TWRP 格式化 data 后重刷。

### fastboot（推荐给没有 TWRP 的情况）
```powershell
# 手机进 fastboot（关机后 音量- + 电源）
powershell -ExecutionPolicy Bypass -File .\flash_fastboot.ps1            # 全量
powershell -ExecutionPolicy Bypass -File .\flash_fastboot.ps1 -SuperOnly # 只刷 super+vbmeta
```

### 刷完验证（电脑上执行，正好和你原来的基线对比）
```bash
bash tools/post_flash_check.sh notes/after_port.txt
diff <(grep -E "Display |subscreen|package:" notes/baseline_pre_port_miui14.txt) \
     <(grep -E "Display |subscreen|package:" notes/after_port.txt)
```
重点看三处：`getprop ro.build.version.release` 应为 17；`dumpsys display` 仍应有 `126 x 294` 的第二块内置屏；
`pm list packages | grep subscreen` 应出现 `com.xiaomi.subscreencenter`。

### 回滚
- fastboot 刷回 star 官方包（`V816.0.13.0.UKACNXM` 或原来的 `V14.0.11.0.TKACNXM`）；
- `fastboot flash super` + 各固件分区回到官方即可，data 未被本包擦除。

---

## 8. 复现构建

```bash
cd D:/aimod/mi11u_port
python tools/lp_tool.py info   _romcheck/super.img          # 或 work/super_from_zip.img
python tools/lp_tool.py extract _romcheck/super.img work/parts
python tools/lp_pack.py out/super.img 9126805504 \
  mi_ext_a=work/parts/mi_ext_a.img:qti_dynamic_partitions_a \
  odm_a=work/parts/odm_a.img:qti_dynamic_partitions_a \
  product_a=work/parts/product_a.img:qti_dynamic_partitions_a \
  system_a=work/parts/system_a.img:qti_dynamic_partitions_a \
  system_ext_a=work/parts/system_ext_a.img:qti_dynamic_partitions_a \
  vendor_a=work/parts/vendor_a.img:qti_dynamic_partitions_a \
  mi_ext_b=:qti_dynamic_partitions_b odm_b=:qti_dynamic_partitions_b \
  product_b=:qti_dynamic_partitions_b system_b=:qti_dynamic_partitions_b \
  system_ext_b=:qti_dynamic_partitions_b vendor_b=:qti_dynamic_partitions_b
./tools/zstd.exe -12 -T0 -f out/super.img -o out/super.img.zst
bash tools/build_package.sh
```

（`work/` 里的中间件：super 原镜像 9.1 GB、6 个分区镜像 7.6 GB、固件镜像 —— 确认没问题后可清理。）

---

## 9. 背屏链路打通记录（final session）

### 已解决
1. `miui.log` shim → 11U 应用可在 OS4 启动（uid=1000）
2. `miui-services.jar` 五处字节补丁（都重算 adler32+SHA1）：
   - `isSubScreenFeatureOn()` → true
   - `shouldNotStartSubscreen()` getDisplayContent(2)→1
   - `startSubScreenUi()` setLaunchDisplayId(2)→1
   - `isShouldShowOnRearDisplay(ActivityInfo)` → true
   - `isAllowedToStartOnRearDisplay(ActivityRecord)` → true（offset 0x576b4c: 12 11 0f 01 00 00）
3. 代理包 `com.xiaomi.subscreencenter`（SECONDARY_HOME + `miui.rear.policy=1`）负责占背屏 home 位并转手启动 11U 应用
4. 竖屏：`cmd window fixed-to-user-rotation -d 1 enabled` + `user-rotation -d 1 lock 3`（WMS 持久化）
5. 触控：`/system/usr/idc/cyttsp5_mt.idc` 里 `touch.orientationAware = 0` → RawToDisplay 由 ROT_0 变 ROT_270
6. Root：ReSukiSU 4.2.0-rc2 以**普通应用**安装（系统应用不释放 libksud.so），KSU 内核正常；`ro.debuggable=1` 已写入 product
7. 持久化脚本：`/data/adb/service.d/aimod_subscreen.sh`（settings + 旋转 + 关 easy_wakeup_gesture）

### 仍存在
- 背屏会自行进入 sleep（`panel1-backlight` brightness=0），随后被周期性唤醒（约 2 次/20s）→ 视觉上仍有轻微“呼吸”感
- `subscreen_display_time` / `subscreen_gesture_wakeup` 每次开机被 MIUI 重置（脚本已循环写 24 次×5s 缓解）
- 待查：谁把 display 1 置为 OFF（疑似 GreezeManager / 11U 应用自身 AOD 逻辑）

---

## 10. 背屏息屏显示 / 亮度 / 闪烁（后续）

### 关键更正
- 早先 `adb shell "logcat -d | grep 'subscreen wake up from key 224'"` 的计数是**假象**：adbd 会把自己的命令行写进 logcat，grep 把命令自身数进去了。
- 干净统计（`logcat -d -s DisplayTurnoverManager`）：30 秒内 0 次 `subscreen wake up`。当前不存在 key224 周期唤醒循环。

### 真正原因与修复
- 亮度"锁最低"= DPC 反复把背屏推进 DOZE → `/sys/class/backlight/panel1-backlight/brightness` 从 255 掉到 0。
- 元凶：`subscreen_display_time` 被 MIUI 周期性写回 **15000**（开机脚本只跑 3 分钟，之后失效）。
- 修复：`/data/adb/service.d/aimod_subscreen.sh` 改**常驻守护**（5s 一次，只在值不对时写）：
  subscreen_display_time=3600000、subscreen_gesture_wakeup=1、sub_screen_face_up=0、
  rear_doze_always_on=1(secure)、easy_wakeup_gesture=1、user-rotation -d1 lock 3。
- 用户打开主屏「息屏显示（AOD）」后：主屏 AOD 正常，背屏闪烁几次后稳定；
  实测主屏 Dozing 时：display1 policy=DOZE、backlight=255、11U 应用 topResumed，持续 36s 稳定。
- 之前的 ACQUIRE `acquireRearAodSleepToken(1)` 测试（binder 204 / release 205）未保留效果，已 release；工具在 tools/aodtoken。

### 复现 / 状态检查
```
adb shell su -c 'settings get system subscreen_display_time'        # 期望 3600000
adb shell su -c 'cat /sys/class/backlight/panel1-backlight/brightness'  # 期望 255
adb shell "dumpsys display" | grep -A2 mDisplayId=1 | grep -E 'policy|mScreenState'
```

## 11. 背屏闪烁/亮度被清零的真正元凶：rearscreen 脚本服务

- `/system/etc/init/rearscreen.rc` 在 late_start 拉起 `bridge_watcher.sh`，
  再拉起 `flip_light_watcher.sh` / `tap_watcher.sh` / `LightDaemon`（com.mi11u.rearscreen.LightDaemon）。
- `flip_light_watcher.sh` 会周期写 `/sys/class/backlight/panel1-backlight/brightness = 0`，
  并注入 `input -d 1 keyevent 224`（这就是 logcat 里 "subscreen wake up from key 224" 的来源）。
- 实测：停掉这 4 个进程后，写 255 能保持；主屏 Dozing/Awake 切换时背光不再掉 0。
- 修复：`/data/adb/service.d/aimod_subscreen.sh` 常驻守护，每 5 秒 kill 这 4 个进程 + `stop rearscreen_bridge`，
  并维持 subscreen_display_time=3600000、sub_display_screen_brightness=255、sub_screen_face_up=0、
  rear_doze_always_on=1、easy_wakeup_gesture=1、user-rotation -d1 lock 3。
- 另外：misvc 的 `goToSleepSecondaryDisplay(ZJLjava/lang/String;I)` 整方法 NOP 掉
  （0x4cfa20 起填 0x0e00 + 全 0x0000）、Patch 后重算 dex checksum；
  之前卡第一屏的根因是补丁残留非法指令导致 VerifyError（PowerManagerServiceImpl 类校验失败）。
- 重启验证：progress 残留 0，守护在跑，设置保持，display1 top=misubscreenui，backlight 稳定。

### 12. 背屏自动熄屏时长
- `PowerManagerServiceImpl.updateSecondaryDisplayScreenOffTimeoutLocked()` 读 `Settings.System.subscreen_display_time`（默认 10000）→ `mSecondaryDisplayScreenOffTimeout`。
- 守护脚本改为写 **10000**（10 秒）；实测主屏 Dozing 下超时后 display1 DOZE + isSleeping=true + panel1-backlight=0（背屏自动熄灭）。
- 注意：编辑脚本时别用 Windows Python 默认换行（会写 CRLF，sh 会报 `'` 直接退出）；已改回 LF。

### 13. 背屏 10 秒自动熄屏 + 触摸重置
- 熄屏(主屏非 Awake)且 panel1 背光 > 0 时计时；每 1 秒用
  `dumpsys input | grep MotionEvent | grep displayId=1 | age<2000ms` 判断是否有背屏触摸：
  有触摸 → 计时清零；连续 10 次无触摸 → `cmd power sleep --display-id 1`（与双击熄屏同路径，只睡 group 1）。
- 不要用 `echo 0 > panel1-backlight` 做熄灭：框架不重置亮度，之后双击点不亮。
- 主屏 Awake 时不启用 10 秒规则（背屏保持）。

## 14. 背屏主题模块 mi11u_rearscreen_themes
- 从 /product/etc/precust_theme/theme/.data/{content,meta}/rearscreen 提取 27 套 OS4 自带背屏主题（~228MB）
- 模块：/data/adb/modules/mi11u_rearscreen_themes；post-fs-data.sh bind-mount 两个目录到系统路径
- manage.sh：list / off <uuid> / on <uuid> / off-all / on-all / status；index.tsv 为 uuid/名称索引
- webroot/index.html：模块 WebUI（ReSukiSU 支持），通过 ksu.exec 调 manage.sh，列表+开关+批量+刷新
- 打包：out/mi11u_rearscreen_themes_v1.zip

---

> 综合说明见仓库根目录 [README.md](../README.md)。
