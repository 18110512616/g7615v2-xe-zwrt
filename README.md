# G7615V2-XE ZWRT 固件

面向 **ZTE ZXHN G7615V2-XE（电信版）** 的 OpenWrt/ZWRT 固件云编译仓库：跟随上游 `fxfall/ZWRT@master` 实时编译，补上电信版首刷必需的可写内存版、面板灯修正，以及自己维护的 Mdns / WireGuard 服务端包。

| 项 | 值 |
|---|---|
| 版本 | **v1.0.29** |
| 上游 | `fxfall/ZWRT@master`，每次构建实时拉 HEAD，不锁 commit；Release tag 与说明里记录上游短 SHA |
| 板型 | 复用上游 `zte_g7615v2`（`vid=77`、256 MiB SPI-NAND、kernel `16m@0x1700000` + ubi `216m@0x2700000`） |
| 固件版本 | `DISTRIB_REVISION` = `r<构建号>-<本仓库短SHA>`，例如 `r43-f725476` |
| 实测 | 电信 XE 真机：引导、13 盏面板灯逐盏核对、MT7916 无线、PON、2.5G 口、SFP+ |

**为什么需要这个仓库**：上游只提供通用板型（dts 注释写的是联通版）。电信 XE 的 `vid`、分区表、U-Boot 都对得上，但**首刷缺一个可写内存版**——原版 initramfs 的 DTB 把 u-boot 分区标成 `read-only`，在里面写不进 `env_B`。本仓库把「编译 + 可写内存版 + 出包校验」串成一条自动化流水线。

## 产物

| 文件 | 用途 |
|---|---|
| `*-squashfs-sysupgrade.bin` | 正式固件，内存版里 `sysupgrade` 写入 |
| `*-initramfs.itb` | 原版内存引导，只读保护保持原样 |
| `*-initramfs-mod.itb` | **电信版首刷必用**：放开内存版分区只读，才能写 `env_B` |
| `*-initramfs-mod.dtb` | 补丁后的 DTB，供核对 |
| `zwrt-zte-zx279133-zte_g7615v2-r<构建号>-<短SHA>.bin` | 与 sysupgrade 同内容，专供内置 `fwupdate` 识别 |
| `SHA256SUMS.txt` | 覆盖上面全部镜像 + manifest / buildinfo / json |
| `*.manifest` / `*.buildinfo` / `*.json` | 上游产物清单与构建信息 |

固件只发布到 Release（长期保留），不再上传 Actions Artifacts，避免每次构建的镜像挤占仓库 Actions 存储配额。

## 内置组件

| 组件 | 入口 | 默认状态 | 说明 |
|---|---|---|---|
| **PassWall** + `xray-core` | 服务 → PassWall | `enabled=0` | 只编 Xray（reality/vless/vmess/trojan/ss 都能跑），`v2ray-geoip`/`v2ray-geosite` 规则库已带；其余 `INCLUDE_*` 全 `=n` |
| **Mdns** 0.1.19 | 服务 → Mdns，或 `:8888` | `enabled=1` | DDNS / 域名反向代理（默认 `:9999`）/ ACME 证书；反代端口自动写 fw4 放行 |
| **WireGuard 服务端** | 网络 → 接口（`wg0`） | 首启自动建 | `192.168.9.1/24`、UDP `51820`，`wg-client` 一键出客户端配置 |
| **fwupdate** | 状态 → 固件更新 | 检查源已指向本仓库 | 只认 `r<构建号>-<短SHA>.bin` + sha256 资产 |
| **ZMesh** 1.1.0 | 网络 → ZMesh | 装好**未启用** | 硬件无关 Wi-Fi Mesh 控制端：`zmeshd` + `zmeshd-ir` + `zmesh-ctl`，7 个协议模块（EasyMesh / TPDS / ZTE OEM / ZML2 / ZMesh-Ext / owrt_ubus / AiMesh）全编进 `libzmeshd_ir.so`；`ZMESH_ZTE_ROOMPON=y` 可纳管原厂 ZTE FTTR 从猫（TCP 23003/23002）。**机型自带的 `prplmesh` 已剔除**，mesh 控制器只留一套。上游包不自带 `rc.d` 链接，默认不随系统启动——免得一刷完就自动去接管现网 FTTR 从猫，要用时在面板里启用 |
| **Vantage 主题** 1.4.1 | 系统 → 语言和界面 | 首装自动选中 | 上游四个 feed 里没有，构建期临时追加 `anothaDev/luci-theme-vantage`（pin `f5bcbb4`，v1.4.1），带 `luci-app-vantage` 仪表盘；OpenWrt 默认 Bootstrap 作兜底 |
| **ZTE NPU SQM** | — | — | **面板已剔除**（`luci-app-zte-sqm`）；`npu-qos` / `sqm-npu-policy` 数据面仍随机型保留，限速照走 NPU 硬件流控 |
| **ZTE PON** | 网络 → PON | — | LOID / 光功率 / BOSA 校准 |
| **ttyd** | 服务 → 终端 | 未启动 | 默认端口 7681，救砖时不用另开 ssh |
| `openssh-sftp-server` | — | — | scp / sftp 可用 |
| 中文语言包 | — | — | base / firewall / passwall / zmesh / vantage |
| `zte-fttrd` + `luci-app-zte-fttr` | 网络 → FTTR | — | 由机型 `DEVICE_PACKAGES` 自带，管理下联从猫 |

**不内置**（CI 有反向断言，被依赖倒灌回来会直接编译失败）：

`dae` / `luci-app-dae` / `dae-geoip` / `dae-geosite`、`sing-box`、`luci-app-wol`（+`etherwake`）、`luci-app-upnp`（+`miniupnpd`）、独立 `luci-app-ddns`（+`ddns-scripts-cloudflare`，DDNS 交给 Mdns）、`lucky` / `luci-app-lucky`、`prplmesh` / `prplmesh-helper`（mesh 控制器只留 `zmeshd`）、iStore、NaiLink/daed。

主题与系统菜单也做了精简（同样有反向断言）：

- 主题只留 **Vantage + OpenWrt 默认 Bootstrap**，`luci-theme-design`（连同「Design 主题设置」菜单）剔除
- 三个面板包不再内置：`luci-app-cpufreq`（CPU 性能优化调节）、`luci-app-zte-sqm`（ZTE 智能 SQM）、`luci-app-diskman`（磁盘管理）
- 前两类里 `luci-theme-design` / `luci-app-cpufreq` / `luci-app-zte-sqm` 是上游写死在 `DEVICE_PACKAGES` / `DEFAULT_PACKAGES` 里的，config 设 `=n` 会被 `defconfig` 直接拉回 `=y`，必须由构建期 `scripts/patch_package_lists.py` 从上游 Makefile 里剥掉
- 「LED 配置」「挂载点」与 `luci-mod-system` 同包，删包会连整个系统菜单一起毁掉，改由 `scripts/patch_luci_menu.py` 从 `luci-mod-system.json` 里摘掉这两个条目（同一个 JSON 里 system / admin / crontab / flash / reboot 等保持不动）

## 端口

| 端口 | 协议 | 服务 | 状态 |
|---|---|---|---|
| 22 | TCP | dropbear | 开 |
| 80 | TCP | uhttpd（LuCI） | 开 |
| 7681 | TCP | ttyd | 默认未启动 |
| 8888 | TCP | Mdns 管理面板（Vue3 内嵌前端） | 开 |
| 9999 | TCP | Mdns 反向代理 | 建规则后监听，自动放行 fw4 |
| 51820 | UDP | WireGuard | 首启放行 WAN |

## 怎么出包

1. 仓库 Actions → **Build G7615V2-XE ZWRT** → Run workflow
2. 唯一开关 `publish_release`：是否发 GitHub Release（默认 `true`）
3. 首次 60~90 分钟（建 ccache），之后靠缓存约 15~25 分钟

命令行等价操作：

```bash
gh workflow run build.yml -f publish_release=true
```

### 自动跟随上游

`schedule` 每小时整点跑一次 `check` job：

- 取 `fxfall/ZWRT@master` HEAD，与**最新 Release tag 里的上游短 SHA** 比对
- 有新提交 → 跑完整构建并发 Release；没有 → 只跑 `check`（几秒）就结束
- `concurrency: build-<ref>` 且 `cancel-in-progress: false`：同时只跑一个构建，新调度排队，不会把正在进行的首刷杀掉
- 手动 Run workflow 不看比对结果，始终强制编译
- GitHub `schedule` 本身有几到几十分钟调度延迟，属平台行为

## 构建流水线实际做了什么

按 `build.yml` 里的步骤顺序：

| 步骤 | 关键动作 |
|---|---|
| `check` | `git ls-remote` 取上游 HEAD，与最新 Release tag 比对 |
| `Clone fxfall/ZWRT (master)` | `--depth=1` 克隆；算出 `sha` / `full` / `date` / `tag=g7615v2xe-<日期>-<短SHA>-r<构建号>` |
| `Set firmware revision & fwupdate source` | 写 `zwrt/version` = `r<构建号>-<本仓库短SHA>`，用 `getver.sh` 回读校验；装 `board/96-fwupdate-repo` 进 `base-files` |
| `Restore ccache & dl` | `actions/cache` 恢复 `zwrt/.ccache` 与 `zwrt/dl`，key 跟 `configs/**`、`scripts/**` 的 hash 走 |
| `Purge Go module cache` | 删 `zwrt/dl/go-mod-cache`（半截缓存会让 Go 生态包报子包缺失） |
| `Update & install feeds` | 先往 `feeds.conf.default` 追加 Vantage 主题 feed（`^f5bcbb4` 锁 v1.4.1），再 `feeds update -a` + `install -a`，断言 `feeds/luci`、`feeds/vantage/luci-theme-vantage` 存在（不装 feed 直接 defconfig 会把所有 `luci-app-*` 静默裁成 n） |
| `Strip hardcoded upstream packages & LuCI menus` | `scripts/patch_package_lists.py` 从 `pon-onus.mk` 的 `ZTE_ONU_COMMON_PACKAGES` 剥掉 design、zte-sqm 面板、从 board 级 `zte/Makefile` 的 `DEFAULT_PACKAGES` 剥掉 cpufreq 面板两件；`scripts/patch_luci_menu.py` 从 `luci-mod-system.json` 摘掉 leds / mounts 两个菜单项；两个脚本都幂等，改完立即回读断言 |
| `Vendor in-tree packages` | `packages/*/` 逐个 `cp -a` 到 `zwrt/package/`，然后 `rm -rf zwrt/tmp` 强制重扫 |
| `Apply .config` | 拷 `configs/g7615v2-xe.config`，追加 `CONFIG_DEVEL/CCACHE` 兜底，`make defconfig` 后跑 **30 项正向断言 + 17 项反向断言** |
| `Download sources` | `make download -j$(nproc)`，失败降 `-j1`，最后删掉 `<1 KB` 的残片 |
| `Build firmware` | `ccache -z` → `make -j$(nproc)`（失败自动 `make -j1 V=s`）→ `ccache -s` |
| `Collect artifacts` | 拷 `bin/targets/zte/zx279133/*`；断言 initramfs 与 sysupgrade 存在；生成并校验 fwupdate 镜像名；manifest 正向 14 项 + 反向 12 项 |
| `Patch initramfs into writable memory build` | `fit_patch.py` 出 `-mod.itb`，`--check` 校验全部子镜像 hash，再用 `check_dtb_leds.py` 解析 DTB 结构块核对灯位 |
| `Write SHA256SUMS` | 覆盖 `*.itb` / `*.bin` / `*.dtb` 与 `*.manifest` / `*.json` / `*.buildinfo` |
| `Publish Release` | 直接把本地 `release/` 产物发到 Release，受 `publish_release` 控制，正式发布（非 draft/prerelease）；不再额外上传 Actions Artifacts |

正向断言（少一项即失败）：目标平台 3 项、`INITRAMFS`/`SQUASHFS`、`CCACHE`、`luci-app-fwupdate`、`luci-app-ttyd`、`mdns`、`luci-app-mdns`、`luci-app-passwall` + 中文包 + `_INCLUDE_Xray`、`xray-core`、`kmod-nft-tproxy`、`kmod-nft-socket`、`v2ray-geoip`、`v2ray-geosite`、`kmod-wireguard`、`wireguard-tools`、`luci-proto-wireguard`、`wg-server`、`zmeshd`、`zmesh-ctl`、`luci-app-zmesh` + 中文包、`luci-theme-bootstrap`、`luci-theme-vantage` + 主题中文包、`luci-app-vantage` + 中文包、`openssh-sftp-server`。

反向断言（出现即失败）：`dae` 四件、PassWall 的 SingBox/Hysteria 开关、`sing-box`、`luci-app-wol`、`luci-app-upnp`、`luci-app-ddns`、`ddns-scripts-cloudflare`、`lucky` / `luci-app-lucky`、`luci-theme-design`、`luci-app-cpufreq`、`luci-app-zte-sqm` + 中文包、`luci-app-diskman`、`prplmesh` / `prplmesh-helper`。

## 仓库结构

```
.github/workflows/build.yml   编译流水线（check + build 两个 job）
configs/g7615v2-xe.config     固件配置（10 节，每节有注释说明取舍）
packages/mdns/                Mdns 二进制包（Release 取 ELF + init/config + 首启播种）
packages/luci-app-mdns/       Mdns 的 LuCI 面板（JS 视图 + 菜单 + ACL）
packages/wg-server/           WireGuard 服务端播种包（90-wg-server + wg-client）
board/96-fwupdate-repo        首启把「固件更新」检查源改成本仓库
scripts/patch_package_lists.py 构建期剥离上游写死的默认包（design 主题 / cpufreq 面板 / ZTE SQM 面板）
scripts/patch_luci_menu.py    构建期摘掉 luci-mod-system 里的「LED 配置」「挂载点」菜单
scripts/check_dtb_leds.py     出包后按 FDT 结构块校验灯位（不依赖 dtc 文本）
scripts/fit_patch.py          产出可写内存版 -mod.itb
scripts/make_env.py           从原厂 env 备份生成 env_A / env_B
docs/FLASH-XE.md              完整刷机指南（18 章：准备、备份、写 env、验收、回退、排障、FAQ）
```

## 刷机

完整步骤见 **[docs/FLASH-XE.md](docs/FLASH-XE.md)**。三条不能省：

1. **先备份整片 256 MiB**，没备份完不动手
2. 首刷必须用 `-mod.itb` 引导内存版，否则写不进 `env_B`
3. `flash_erase` 只碰 `0x280000` 一个块，且它吃的是**字节偏移**不是块号

刷完自查：

```sh
cat /etc/openwrt_release                 # DISTRIB_REVISION 应为 r<构建号>-<短SHA>
ls /etc/init.d/mdns /usr/bin/mdns        # Mdns 已装
/etc/init.d/mdns status                  # 面板 8888
wg show wg0                              # 监听 51820、已有对端握手
uci show fwupdate | grep repo            # 指向 18110512616/g7615v2-xe-zwrt
apk list --installed | grep -E 'mdns|passwall|xray|wireguard'
```

电信版真机实测记录与 `env_A`/`env_B` 生成工具：<https://github.com/mrhan2011/G7615v2>

## 面板指示灯（13 盏，真机逐盏核对）

面板共 13 盏，按丝印从左到右：电源、光纤接入、光信号、宽带、光下联、2.5G口、iTV、千兆口3、千兆口4、电话、无线、WPS、存储。做法是把灯全灭后一次只点一盏，看物理丝印亮哪个。最初核对时上游 dts 与真机有四处不符（两盏接反、一盏线号差一位、三盏 function 名不符），现已通过上游 PR #841 全部合入 `master`；蓝本**不再在构建期改 DTS**，仅在出包后由 `scripts/check_dtb_leds.py` 解析 DTB 核验灯位落地。下表为逐盏实测对照：

| 位置 | 丝印 | sysfs | 实际驱动 | 上游写法 | 处理 |
|---|---|---|---|---|---|
| 1 | 电源 | `green:power` | `gpio1 6` | `gpio1 13` ❌ | 换 GPIO，`default-state=on` 常亮 |
| 2 | 光纤接入 | `green:fiber` | PWM 通道 3（`pwm@14f10000`） | `led-pon` / `pon` ⚠ | 复用上游已有 pwm 节点，只改 function `pon`→`fiber` |
| 3 | 光信号 | `red:los` | `gpio1 11` | `los` ✅ | — |
| 4 | 宽带 | `green:internet` | `gpio1 12` | `led-net` / `net` ⚠ | 只改名 `net`→`internet` |
| 5 | 光下联 | `green:fttr` | `&zx279201` 线 1 | 已声明 ✅ | 保留，只校验它不抢占 1/11/12 三盏 |
| 6 | 2.5G口 | `green:lan1` | `gpio4 2` | `lan1` ✅ | 名字不能改（同时是 netdev 名，改名后灯不跟链路） |
| 7/8/9 | iTV / 千兆口3 / 千兆口4 | `green:lan2` / `lan3` / `lan4` | `gpio4 3/4/5` | ✅ | — |
| 10 | 电话 | `green:phone` | `gpio1 10` | `phone` ✅ | — |
| 11 | 无线 | `green:wlan` | `gpio1 13` | `gpio1 6` ❌ | 换 GPIO，`phy0tpt` 随无线收发闪 |
| 12 | WPS | `green:wps` | `gpio0 6`（GPIO 518） | `gpio0 5` ❌ | 线号 +1 |
| 13 | 存储 | `green:storage` | `gpio0 13` | 叫 `usb` | 只改名，保留 `usbport` 触发 |

依据与坑：

- 「电源 ↔ 无线」接反的交叉印证：兄弟机型 `zx279133-zte-g7611v2.dts` 本来就是 `power=gpio1 6 / wlan=gpio1 13`
- WPS 差一位的成因：`gpio-ranges` 里引脚号与 line 号整体偏移一位（line 0 → `p0-14`，line 1..13 → `p0-0..p0-12`），上游按 pinctrl 的 `p0-5` 直接写成 line 5（GPIO 517），实测 517 点不亮任何灯
- 「光纤接入」挂在 PWM 上而不是 `gpio-leds`：4 路 PWM 逐个试，只有 `pwmchip0/pwm3` 能点亮；PWM 通道 1 是 CPU 调压（`cpu_regulator`），不能碰
- CI 两头都断言：改完 dts 立即检查关键节点；出包后再解析 `-mod.dtb` 的 FDT 结构块校验 GPIO / function。不 `dtc` 反编译成文本再 grep——FDT 不保留源码 label（`led_power:`），反编译后只剩节点名，按 label 匹配永远落空

现场核对（不用重刷）：

```sh
echo none > /sys/class/leds/green:power/trigger; echo 0 > /sys/class/leds/green:power/brightness   # 灭的是「无线」位
echo none > /sys/class/leds/green:wlan/trigger;  echo 0 > /sys/class/leds/green:wlan/brightness    # 灭的是「电源」位
echo 0 > /sys/class/leds/green:fiber/brightness                                                  # 灭的是「光纤接入」位
```

## 关于 `-mod.itb`

`scripts/fit_patch.py` 做的事：

1. 解析 FIT 结构块，定位 `/images/fdt-1` 及其 `data`
2. 在 DTB 字符串块里把唯一的 `read-only\0` **等长**替换成 `read-onlX\0`（长度不变，FIT 结构不用重排）
3. 按原算法重算 `fdt-1` 的 `hash-1`（crc32）与 `hash-2`（sha1），原地写回
4. `kernel-1` / `initrd-1` / `fdt-1` 全部 hash 通过才落盘

约束：

- 只改**内存版**，flash 里正式系统的 DTB 保持只读
- `read-only` 出现次数必须恰好 1，否则直接失败（上游改结构时不会静默产出坏包）
- `--check <file.itb>` 可单独校验任意 FIT 的全部子镜像 hash

## 与上游、其他项目的关系

| 项目 | 定位 | 与本仓库差异 |
|---|---|---|
| `fxfall/ZWRT` | 上游源码（ZX279133 / ZX279132） | 提供板型与内核，本仓库只做编译 + 灯位补丁 + 自有包 |
| `zlr1/zwrt-g7615v2` | 同类云编译 | 集成 iStore 与 FTTR V2 SerDes 测试补丁；本项目不集成，保持纯上游基线 |
| `XL89757/ZWRT-AutoBuild` | 每 24h 自动构建 | 内置 OpenClash + PassWall2 + 主题，也不产出 `-mod.itb` |
| `Heroicus/ZWRT-G100S-17N3`（FerroOS） | G100 系列纯 Rust 固件 | 板型不同，**不能**用于 G7615V2 |

## 不做什么

- 不集成 iStore（feed vendor 阶段容易被 defconfig 静默裁掉，换稳定性）
- 不集成 NaiLink / daed / dae：代理统一 PassWall + xray-core，不下载外部 apk，也不需要 BTF/eBPF 内核项
- 不打 FTTR V2 SerDes 测试补丁（上游 `#275`/`#323` 是下联从猫的实验性改动，未稳定前不进基线）
- 除面板灯外不改 DTS、不改内核、不动 PON 校准路径；灯位补丁只改 GPIO/function 与补一个 `pwm-leds` 节点，`lan1` 等 netdev 名与触发器语义保持原样
- 不碰原厂 `parameter tags` / `wlan` / `usercfg`（光与无线校准在这三块里）

## 已知限制

- 上游 `master` 是滚动分支，编译跟着走，**同一天两次构建可能是两个上游 commit**
- `qrencode` 在上游 feed 缺失时只提示不阻断，`wg-client` 会退化成打印纯文本配置
- WireGuard 要公网可达：本机若是二级路由，必须在上游路由器做 UDP 51820 → 本机 WAN IP 的映射
- 从旧版升级：Lucky 的 `.lkcf` 私有配置**无法迁移**到 Mdns，DDNS / 反代 / 证书要在 Mdns 面板重建
- 内置的 `mdns` 是预编译二进制，改代码要在 `18110512616/mdns` 出 Release，再回本仓库改 `PKG_VERSION` / `PKG_HASH`

## 版本记录

### v1.0.29

- **停止上传 Actions Artifacts，只保留 Release 出包**。原 `Upload artifacts` 步骤把整个 `release/`（约 175 MiB 镜像）作为 Actions 临时产物保留 30 天，正式固件已同时发到 Release，这份冗余副本会反复挤占仓库 Actions 存储配额、容易触发存储满报错。
  - 删除 `build.yml` 的 `actions/upload-artifact@v4` 步骤；`Publish Release` 直接读取本地 `release/` 目录打包发布，不依赖 Artifacts，产物清单与校验和不变。

### v1.0.28

- **精简蓝本：撤掉已被上游全量覆盖的 LED DTS 补丁**。上游 PR #841 合入 `master` 后，电源/无线 GPIO 交换、WPS 线号 5→6、`internet`/`storage`/`fiber` function、pwm 光纤灯（`led-pon` 通道 3、INVERTED）全部已在上游 DTS 落地，原 `scripts/patch_dts_leds.py` 对 `master` 已是纯幂等空转（全跳过、不写文件）。
  - 删除 `scripts/patch_dts_leds.py`；撤掉 `build.yml` 里「Patch board DTS」步骤及其 DTS 文本断言（`led-power/wlan/wps/led-pon`、`internet/storage/fiber`、pwm 通道 3 的 grep）。
  - **保留**出包后 DTB 核验 `scripts/check_dtb_leds.py`：只读编译产物 FDT 结构块核对灯位/线号/function，不依赖蓝本补丁，作为上游灯位跑偏的出包护栏。
  - 蓝本已无「上游仍缺、需自己补」的独有 LED 改动；`kmod-leds-pwm` 继续由机型 mk 选取，蓝本不碰内核 config。

### v1.0.27

- **对齐上游已合入的 LED DTS，修复「Patch board DTS」步骤节点映射挂错导致的构建失败（#57）**：上游 PR #841 已被 maintainer 本地验收后手工合入 `master`（DTS 全部 GPIO/LED 修正采纳，`g7615v2` / `g7615v2-nowifi` DTB 均编译通过）。蓝本脚本此前把 PWM 光纤灯节点 `led-pon` 误当成宽带灯去改名 `internet`，而上游宽带灯节点实为 `led-net`（旧 function `net`）；合入后 `led-pon` 已是 `fiber`，脚本两头匹配不上即退出。
  - `scripts/patch_dts_leds.py` 改名映射拆成三组正确对应：`led-net` net→internet、`led-usb` USB→storage、`led-pon` pon→fiber；删除"上游未声明、需新增 `led-fiber` pwm 节点"的旧逻辑——上游旧态已带 `led-pon` pwm 节点（通道 3、`PWM_POLARITY_INVERTED`），只改 function，不新增节点。
  - **移除构建期手动强开 `CONFIG_LEDS_PWM=y`**（`build.yml` 的 sed + 断言）：上游口径 `CONFIG_PWM=y` 已自动启用 PWM_SUPPORT、机型 mk 已选 `kmod-leds-pwm`；强把内核 `LEDS_PWM` 拉成 `=y` 反而会让 `kmod-leds-pwm` 打包缺失 `leds-pwm.ko`。DTS 侧 pwm-leds / fiber / 通道 3 断言保留。
  - CI 与 DTB 核验脚本断言、节点名同步对齐（`led-pon`、function fiber、pwm 通道 3）；本地对上游 `master` 目标态幂等 rc=0，对旧 parent DTS 改写后与目标态逐节点一致，二次复跑幂等。

### v1.0.26

- **修复上游包清单重构导致 CPUFreq 面板倒灌、构建断言失败（#55 / #56）**：`Apply .config` 阶段反向断言 `CONFIG_PACKAGE_luci-app-cpufreq 不应存在` 失败。上游把 `luci-app-cpufreq` + 中文包从 subtarget 的 `target/linux/zte/zx279133/target.mk` 挪到了 board 级 `target/linux/zte/Makefile` 的 `DEFAULT_PACKAGES`，蓝本剥包脚本仍盯旧 `target.mk` 路径，落空后面板被 defconfig 拉回 `=y`。
  - `scripts/patch_package_lists.py` 把 CPUFreq 两件的剥离目标改指 `target/linux/zte/Makefile`（board 级 DEFAULT_PACKAGES）；旧 `target.mk` 已无 DEFAULT_PACKAGES 块，条目移除。
  - 本地浅克隆上游 `master` 套脚本实跑 rc=0：`zte/Makefile` 剥掉 cpufreq 两件、`autocore` 保留，块尾续行符收尾合法、无残留；复跑幂等不报错。

### v1.0.25

- **修复上游 master 包清单调整导致的构建失败（#54）**：上游 `master` 近期把 `autocore` 从 `target/linux/zte/zx279133/target.mk` 的 `DEFAULT_PACKAGES` 整段移除、`luci-theme-bootstrap` 也不再硬编码进 `pon-onus.mk`。蓝本 `build.yml` 里两处诊断性 `grep` 在无匹配时于 `bash -e` 下提前退出（后续断言全被跳过），bootstrap 保留断言又去查已不含该主题的上游 mk 源码，造成误判。
  - 诊断性 `grep` 末尾补 `|| true`，无匹配不再中断脚本；bootstrap 保留断言改为核对蓝本 `configs/g7615v2-xe.config` 中 `CONFIG_PACKAGE_luci-theme-bootstrap=y`（主题由 defconfig 选入，最终 `.config` 层另有正向断言兜底）。
  - 本地浅克隆上游 `master` 套剥离脚本实跑 rc=0：`pon-onus.mk` 剥 sqm 两包与 design 主题、`g7615v2.mk` 剥 mesh 变量引用、`Config.in` 摘掉 sqm select，块结构收尾合法、无残留包。

### v1.0.24

- **CI 上游分支 `next` 改为 `master`**：上游已把 `next` 并入 `master` 并删除该分支，蓝本 `build.yml` 里 `git ls-remote refs/heads/next` 与 `git clone -b next` 会在 check / clone 阶段直接报错退出；两处拉取引用及相关文案一并改指 `master`，定时与手动编译才能正常取到上游 HEAD。

### v1.0.23

- **CI manifest 硬校验补 ZMesh 四包**：收集产物阶段的镜像清单断言原先只覆盖 PassWall / Mdns / WireGuard 等，`zmeshd` / `zmesh-ctl` / `luci-app-zmesh` / `luci-i18n-zmesh-zh-cn` 未纳入兜底核对；现补进同一份 manifest 校验清单，防止后续 defconfig 把 zmesh 控制端或中文包悄悄裁掉而不报错。
  - 背景：r49 实测 zmesh 面板整页英文，拆镜像核实 `zmesh.zh-cn.lmo`（1055 条译文）完整编入，根因是刷机后浏览器/LuCI 缓存旧 translations 脚本，清缓存强刷即恢复，非固件缺陷。

### v1.0.22

- **修复 v1.0.20 精简被 Kconfig `select` 倒灌的问题**（v1.0.21 构建在 Apply .config 断言处失败）：
  - 现象：`strip` 已从 `pon-onus.mk` 剥掉 `luci-app-zte-sqm`，`defconfig` 后
    `CONFIG_PACKAGE_luci-app-zte-sqm=y` 又回来了，反向断言直接失败
  - 根因：`target/linux/zte/image/Config.in` 的 `ZTE_ZX279133_ROUTER_SQM_DEPS` 里有
    `select PACKAGE_luci-app-zte-sqm if PACKAGE_luci-mod-admin-full`——
    Kconfig 的 `select` 优先级高于 config 的 `=n`，也高于 `.mk` 里的剥离
  - 修法：`scripts/patch_package_lists.py` 新增「整行删除」能力（`LINE_DROP`），
    摘掉这一行 select；`npu-qos` / `sqm-npu-policy` 的数据面 select 保留不动
  - CI：Strip 步骤增加「Config.in 剩余 select」打印与「不得残留 SQM 面板 select」硬断言；
    反向断言新增 `luci-i18n-zte-sqm-zh-cn`
  - 本地已用上游稀疏克隆的原始 `Config.in` 验证：只删 1 行，重复执行输出「已无」

### v1.0.21

- **剔除 `prplmesh`，mesh 控制器只留 `zmeshd`**：
  - `prplmesh` / `prplmesh-helper` 是机型 `DEVICE_PACKAGES` 经 `$(ZTE_WIFI_MESH_PACKAGES)` 强制带进来的，
    config 写 `=n` 会被 `defconfig` 拉回，所以在源码层剥
  - `scripts/patch_package_lists.py` 新增 targets/linux/zte/image/boards/community/zte_g7615v2.mk
    （`DEVICE_PACKAGES` 块里剥 `$(ZTE_WIFI_MESH_PACKAGES)`）；`ZTE_WIFI_MESH_PACKAGES` 变量定义保留在
    `zte/image/Makefile`，其它机型不受影响
  - 理由：两套 EasyMesh 控制器（`prplmesh` 与 `zmeshd`）会在 `br-lan` 上抢 1905.1 拓扑；
    本机选 `zmeshd`（RoomPON 能纳管原厂从猫、`owrt_ubus` 零注入纳管可刷机从设备、漫游策略更细）
  - config 里补 `# CONFIG_PACKAGE_prplmesh is not set` / `# CONFIG_PACKAGE_prplmesh-helper is not set` 表达意图
  - CI：Strip 步骤增加机型包清单打印与「不得残留 prplmesh 引用」硬断言；反向断言新增 `prplmesh` / `prplmesh-helper`
  - 本地已用上游原件跑脚本比对 diff 并验幂等（第二次执行为「已无」）

### v1.0.20

- **包清单精简：主题只留 Vantage + Bootstrap，剔掉 6 个 LuCI 菜单**：
  - 主题：上游 `ZTE_ONU_COMMON_PACKAGES` 硬编码了 `luci-theme-bootstrap luci-theme-design`，
    `luci-theme-design` 连带「Design 主题设置」菜单一起不再内置，Bootstrap 保留作兜底
  - 新增 `scripts/patch_package_lists.py`：构建期按包名 token 从上游
    `target/linux/zte/image/pon-onus.mk`（`ZTE_ONU_COMMON_PACKAGES`）与
    `target/linux/zte/zx279133/target.mk`（`DEFAULT_PACKAGES`）里剥掉
    `luci-theme-design`、`luci-app-zte-sqm` + 中文包、`luci-app-cpufreq` + 中文包（`cpufreq` 调频守护保留，只是没 UI）；
    逐行拆 token、删空行整行去掉、块尾续行符重新收拾，幂等（重复跑无变化），本地已用上游原件比对 diff 验证
  - 这三个包是 `DEVICE_PACKAGES` / `DEFAULT_PACKAGES` 强制的，config 里写 `=n` 会被 `defconfig` 拉回 `=y`，
    所以必须在源码层剥
  - 「LED 配置」「挂载点」与 `luci-mod-system` 同包，不能删包；新增 `scripts/patch_luci_menu.py`
    从 `feeds/luci/modules/luci-mod-system/root/usr/share/luci/menu.d/luci-mod-system.json`
    摘掉 `admin/system/leds`、`admin/system/mounts` 两个 key，其余键顺序与缩进原样保留，
    改完 `json.loads` 校验一遍；同样幂等
  - 「磁盘管理」是蓝本 config 里显式开的，直接删 `luci-app-diskman` +
    `_INCLUDE_lsblk` / `_INCLUDE_btrfs_progs` / 中文包四行
  - 保留的数据面：`npu-qos` / `sqm-npu-policy` 仍随机型装配（ZTE SQM 只是没面板），`block-mount` 等不碰
- **新增 Vantage 主题（含仪表盘）**：
  - 上游 `feeds.conf.default` 只有 packages / luci / routing / telephony 四个 feed，没有 Vantage；
    workflow 在 `feeds update` 前追加一条
    `src-git vantage https://github.com/anothaDev/luci-theme-vantage.git^f5bcbb4d0c480df3d6ea86628474cf3699f1ae2b`
    （pin 到 v1.4.1，与现网设备同版本），并断言 `feeds/vantage/luci-theme-vantage` 存在
  - config 打开 `luci-theme-vantage` + `luci-i18n-vantage-theme-zh-cn` + `luci-app-vantage` +
    `luci-i18n-vantage-zh-cn`；主题包自带 `/etc/uci-defaults/30_luci-theme-vantage`，
    新装时自动把 `luci.main.mediaurlbase` 切到 `/luci-static/vantage`，不用另写首启脚本
- **新增 ZMesh 无线组网**（上游 `package/fxfall/zmesh` 自带 in-tree，无需 feed）：
  - config 打开 `zmeshd` + `zmesh-ctl` + `luci-app-zmesh` + `luci-i18n-zmesh-zh-cn`，
    `CONFIG_ZMESH_BUILD_FULL=y` 把 7 个协议模块（EasyMesh / TPDS / ZTE OEM / ZML2 /
    ZMesh-Ext / owrt_ubus / AiMesh）全编进 `libzmeshd_ir.so`，不依赖 `zmesh-mod-*` 动态包
  - `CONFIG_ZMESH_ZTE_ROOMPON=y`（`TARGET_zte` 本来就默认 y）：可直接纳管原厂 ZTE FTTR 从猫
    （G1615 系，RoomPON TCP 23003/23002），当时与机型已带的 `prplmesh` 并存（v1.0.21 起已剔除）
  - 不装 `zmesh-agent`：那是给封闭从路由用的受控端微代理，主路由做控制端不需要
  - 默认**不随系统启动**：上游 `zmesh` 包没有 `rc.d` 链接、`postinst` 里也不 `enable`，
    固件里是「装好待启用」。这是有意保留的——`zmesh.config` 默认 `enabled=1` 且
    `fttr_auto_enroll=1`，一旦自己跑起来就会去纳管同 L2 的原厂 FTTR 从猫，
    所以在面板里手动启用更安全
- workflow：`Apply .config` 断言由 **21 正向 + 11 反向** 增到 **30 正向 + 17 反向**；
  反向新增 `luci-theme-design`、`luci-app-cpufreq`、`luci-app-zte-sqm`、`luci-app-diskman`
  与 `lucky` / `luci-app-lucky`（补上此前 manifest 层才有、config 层漏掉的 Lucky 断言）
- README / 内置组件表 / 不内置清单 / 仓库结构 / 断言清单同步

### v1.0.19

- **Lucky 整套换成自研 Mdns**（`packages/lucky`、`packages/luci-app-lucky` 共 26 个文件删除）：
  - 新增 `packages/mdns`（`PKG_VERSION:=0.1.19`）：从 `18110512616/mdns` 的 Release 取裸 ELF，
    `PKG_HASH` 对齐 `SHA256SUMS.txt`（arm64 `f7c2572…`、amd64 `899b111…`、mipsle `1e3cf33…`），
    `Build/Prepare` 直接 `$(CP)` 到 build 目录（没有压缩包、不联网构建 Go），装 `/usr/bin/mdns` +
    `/etc/init.d/mdns` + `/etc/config/mdns`（conffile）+ `/etc/uci-defaults/90-mdns`
    （首启 `enable` + `restart`——固件预装的包不会跑 postinst，靠 uci-defaults 兜底）
  - 新增 `packages/luci-app-mdns`（`LUCI_PKGARCH:=all`）：`htdocs/.../view/mdns/overview.js` +
    `menu.d`（服务 → Mdns）+ `rpcd/acl.d`，依赖 `+mdns +luci-base +rpcd-mod-file`；
    `include $(TOPDIR)/feeds/luci/luci.mk`，并在其后**显式定义 install**（不依赖 fxfall/luci 旧分支的默认 root/htdocs 行为），
    落盘路径与权限（JS 0644、menu/acl 0644、init/播种脚本 0755）已用 buildroot 存根实测
  - 默认端口：管理面板 `:8888`（原 Lucky `:16601`），反向代理 `:9999`；反代端口由 Mdns 自己写入 fw4
    放行（v0.1.19 的「自动放行端口」），不再手工维护防火墙规则
  - 内存：首启 `VmRSS` ≈ 14.7 MB，init 带 `GOGC=50` + `GOMEMLIMIT=48MiB`
- `configs/g7615v2-xe.config` 第 7 节由 `lucky` / `luci-app-lucky` / `luci-i18n-lucky-zh-cn` 换成
  `CONFIG_PACKAGE_mdns=y` / `CONFIG_PACKAGE_luci-app-mdns=y`
- workflow 同步：正向断言三项 Lucky 换成 `mdns` / `luci-app-mdns` 两项；manifest 正向把 `luci-app-lucky`
  换成 `mdns` + `luci-app-mdns`；**反向断言新增 `lucky` / `luci-app-lucky`**（残留即报错）；
  Release 说明改为「反代 / DDNS / ACME：内置 Mdns 0.1.19（面板 `:8888`，反代默认 `:9999`，端口自动放行 fw4）」
- `docs/FLASH-XE.md`：验收命令、内置组件说明、备份路径（`/etc/mdns/`、`/etc/config/mdns`）、
  端口表（删 `16601`，加 `8888` / `9999`）同步更新
- 注意：Lucky 的 `.lkcf` 私有配置无法迁移，DDNS / 反代 / 证书需在 Mdns 面板重建

### v1.0.18

- **新增 WireGuard 服务端**（`packages/wg-server/`，v1.0.0，`PKGARCH:=all` 纯脚本包）：
  - `/etc/uci-defaults/90-wg-server`：首启生成 `server.key`/`server.pub`（0600/0644），建 `network.wg0`
    （proto `wireguard`、`listen_port=51820`、`addresses=192.168.9.1/24`、`mtu=1420`、`auto=1`），
    建 `firewall.wg` zone（input/output/forward ACCEPT + `masq` + `mtu_fix`）、`wg→wan`、`lan→wg` 双向转发，
    以及 `firewall.wg_listen`（`src=wan proto=udp dest_port=51820 ACCEPT family=any`）。
    幂等：`.seeded` 标记 + 见到任何既有 `proto='wireguard'` 接口就整段跳过
  - `/usr/sbin/wg-client`：`wg-client <名称> [endpoint]` 从 `192.168.9.2` 起找空位、生成客户端密钥与 PSK、
    写 peer 到 `network.@wireguard_wg0[]`、`ifup wg0`（只重配 wg0，不碰上联）、
    出 `/etc/wireguard/clients/<名称>.conf`（0600），装了 `qrencode` 就打印终端二维码；`wg-client -l` 列客户端
- `configs/g7615v2-xe.config` 新增第 9 节：`kmod-wireguard`、`wireguard-tools`、`luci-proto-wireguard`、
  `qrencode`（可选，feed 缺失时构建继续、脚本降级为纯文本）、`wg-server` 全部 `=y`
- workflow 同步：正向断言加 `CONFIG_PACKAGE_kmod-wireguard` / `wireguard-tools` / `luci-proto-wireguard` / `wg-server`；
  manifest 正向加同名四项，`qrencode` 只提示不阻断；Release 说明加「VPN 回家：内置 WireGuard 服务端」
- 文档：README 新增「内置 WireGuard 服务端（连回家）」章节；`docs/FLASH-XE.md` 加验收命令、备份路径、UDP 51820 端口行
- 真机验证（现网 G7615V2，ZWRT 25.12-SNAPSHOT r31-f01b1b4）：`wg0` up、`listening port: 51820`、
  fw4 生成 `udp dport 51820 accept "!fw4: Allow-WireGuard"`；用本机 WireGuard 客户端导测试隧道，
  握手 3 秒内完成、`ping 192.168.9.1` 3/3 通（平均 3 ms），测后已清理 peer。同一脚本已部署到 `/etc/uci-defaults/` 与 `/usr/sbin/`

### v1.0.17

- **补首启时序缺口：核心落地配置后二次收拢 Lucky 权限**：v1.0.16 的收拢在核心启动前执行，而首次启动时 `lucky_base.lkcf` 还不存在，核心随后按宽权限（0666）新建，启动前 `chmod 600` 跳过了这个文件，LuCI 后端仍按 root 独占判 unsafe 拒读。`lucky.init` 在 `procd` 拉起实例后，后台等待基础配置落盘（最多 10 秒），再 `chown -R root:root`、目录 0700、`lucky_base.lkcf`/`admin.toml` 0600；覆盖首启新建这一段，重启已有文件的收拢仍由启动前段完成。

### v1.0.16

- **启动前收拢 Lucky 配置目录权限，修 LuCI 面板 `Cannot safely read base configuration`**：现场升级/残留的旧配置目录是 0755、基础配置 0644，而 luci-app-lucky 后端按 root 独占（目录 0700、`lucky_base.lkcf`/`admin.toml` 0600）做安全校验，不达标就拒读，面板卡在「运行中」但加载报错。`packages/lucky/files/lucky.init` 在启动实例前 `chown -R root:root`、目录 `chmod 700`、基础配置 `chmod 600`；umask 077 只管新建项，已有目录不会被它改权限，所以必须显式收拢。迁移锁 `.admin.*` 的兼容核心校验逻辑保持不变，未在 init 里自动删除。

### v1.0.15

- **容忍上游新增 `led-fttr`，修 `Patch board DTS` 断言中断**：`fxfall/ZWRT@next` 给第 5 盏「光下联」补了节点（`led-fttr` / `function = "fttr"` / `gpios = <&zx279201 1>`，走 FTTR 控制器自己的 GPIO）。`scripts/patch_dts_leds.py` 原先硬断言「不得声明 fttr 灯」、`scripts/check_dtb_leds.py` 出包后又反向断言没有 fttr，于是打补丁步骤直接 `AssertionError: 不应声明 fttr 灯（硬件直连，不受控）`，main 每小时定时构建从 12-26 00:06 起连续 4 次（4~5 分钟）都挂在这一步
- 现在两个脚本都改为「保留上游声明 + 校验不抢占已修正灯脚」：power=`gpio@10d10040` line 6、wlan=`gpio@10d10040` line 13、wps=`gpio@10d10000` line 6；若上游以后把 `fttr` 挪到这三盏的脚上、或只给 `function` 不给节点，构建/出包校验都会失败
- 验证：用上游 `next` 的 dts 实跑 `patch_dts_leds.py`（首次全部命中、二次幂等）；用 v1.0.14 产物 `-initramfs-mod.dtb` 跑 `check_dtb_leds.py` 回归通过，并注入 4 种 fttr 形态（不冲突 / 抢 power / 抢 wlan / 抢 wps）与「有 function 无节点」逐一核对判定

### v1.0.14

- **修复 CI DTB 灯位断言误判**：出包后原先用 `dtc` 把 `-mod.dtb` 反编译成文本、再按 `led_power: led-power` 这类源码 label 做 awk/grep 匹配；但编译进 FDT 后**不保留源码 label**，节点只剩 `led-power`，导致规则永远命中空文本、把本已正确的灯位误判成失败而中断编译。改为 `scripts/check_dtb_leds.py` 直接解析 FDT 结构块（复用 `fit_patch` 解析器），按节点名读 `gpios` 单元格与 `function` 字符串校验；本次只改 CI 校验逻辑，固件内容不变

### v1.0.13

- **「固件更新」检查源从上游默认的 `cnjn/immortalwrt` 改成本仓库**
  现象：LuCI 提示「新固件已发布 r38045-5996412461」，更新说明是 lxc 抢 wan 口 LED、rtp2httpd、flowproxy、dae udp 这些内容；
  查 `/etc/config/fwupdate` 发现 `repo='cnjn/immortalwrt'`，它对 `releases/latest` 取的镜像是 `sr1010-owrt-r38045-5996412461.bin`
  —— 别的机型的固件，点「查看并安装」会刷错
- 新增 `board/96-fwupdate-repo`：首启把 `fwupdate.main.repo` 改成 `18110512616/g7615v2-xe-zwrt`（只在还是上游默认值时改）
- **版本号改成自己的 `r<构建号>-<短SHA>`**：构建时写 `zwrt/version`（`scripts/getver.sh` 优先读该文件），
  于是 `/etc/openwrt_release` 的 `DISTRIB_REVISION` 不再是上游的 `r0-a73ee05`；CI 里跑一遍 `getver.sh` 断言一致
- **Release 增加一份可被 fwupdate 识别的镜像**：`zwrt-zte-zx279133-zte_g7615v2-r<构建号>-<短SHA>.bin`
  （`fwupdate` 只认 `…-r<数字>-<十六进制>.bin` 且资产要带 `sha256:` 摘要），CI 里用正则断言命名合规
- README 新增「固件更新」章节，发布说明里写明版本号与这个重命名镜像

### v1.0.12

- **找到第 2 盏「光纤接入」的驱动方式：PWM 通道 3**（此前 v1.0.11 误判为「硬件直连、软件不可控」纠正）
  现象：13 盏全点亮、只留 WPS 灭时，实际灭的是「WPS」和「光纤接入」两盏 → 说明这盏没有被任何 `gpio-leds` 节点驱动
  定位：把 `pwmchip0` 的三路空闲通道（0 / 2 / 3，通道 1 是 `cpu_regulator` 不能碰）逐个打开二分，只有 **通道 3** 能点亮它；
  `pwm@14f10000` 通道 3 占空比 0% → 灭、100% → 亮（1 kHz 稳定不闪）
- **新增 `pwm-leds` 节点**：`led-fiber`（`green:fiber`，`pwms = <&pwm 3 1000000 0>`，`max-brightness=1`，`default-state=on`），
  由 `scripts/patch_dts_leds.py` 幂等追加，`/sys/class/leds/green:fiber/brightness` 即可开关这盏
  （注：该"新增节点"做法已在 v1.0.27 移除——上游 master 自带 `led-pon` pwm 节点，只改 function）
- **内核打开 `CONFIG_LEDS_PWM`**：上游 `target/linux/zte/zx279133/config-7.3` 里是 `not set`，构建期 sed 打开并断言，
  否则 dts 里的 `pwm-leds` 节点没有驱动接管、这盏灯依旧不亮
  （注：该手动强开已在 v1.0.27 移除，见对应条目）
- CI 断言扩充：dts 侧检查 `pwm-leds` / `pwms = <&pwm 3 1000000 0>` / `CONFIG_LEDS_PWM=y`；
  DTB 侧增加 `function = "fiber"` 与 `pwm-leds` 节点校验
- 版本锚点 `README` 面板表、`docs/FLASH-XE.md` 验收表同步：13 盏里 **12 盏软件可控**，只剩「光下联」由 FTTR 硬件直连

### v1.0.11

- **面板指示灯按真机逐盏核对后整体修正**（面板共 13 盏，全灭后一次只点一盏，看物理丝印）：
  `gpio1 6` = 电源、`gpio1 13` = 无线、`gpio1 12` = 宽带、`gpio1 10` = 电话、`gpio1 11` = 光信号、
  `gpio0 6` = WPS、`gpio0 13` = 存储、`gpio4 2` = 2.5G、`gpio4 3/4/5` = iTV/千兆口3/千兆口4
- **两盏接反**：上游 `zx279133-zte-g7615v2.dts` 把 `led-power` 写成 `gpio1 13`、`led-wlan` 写成 `gpio1 6`，
  与真机相反（兄弟机型 `g7611v2.dts` 的 `power=gpio1 6 / wlan=gpio1 13` 才和真机一致）。
  后果是电源灯不亮／跟着无线吞吐乱闪，「无线」位反而只会常亮
- **WPS 灯线号差一位**：上游写 `gpio0 5`（GPIO 517），实测该脚点不亮任何灯；真机 WPS = `gpio0 6`（GPIO 518 = pinctrl 的 `p0-5`）。
  成因是 `gpio-ranges` 里引脚号与 line 号整体偏移一位（line 0 → `p0-14`、line 1..13 → `p0-0..p0-12`），上游按 `p0-5` 写成了 line 5
- **两盏名字与丝印不符**：`pon`→`internet`（面板写「宽带」）、`usb`→`storage`（面板写「存储」，保留 `usbport` 触发）；
  GPIO 不动，`lan1` 保持原名因为它同时是 netdev 名（2.5G 口暴露为 `lan1`，改名会丢掉链路绑定）
- **两盏硬件直连、固件不可控**（注：第 2 盏的结论已被 v1.0.12 推翻——它其实由 PWM 通道 3 驱动）：第 2 盏「光纤接入」、第 5 盏「光下联」。
  全部 `green:*`/`red:*`/`mt76-*` 的 `brightness` 写 0 后「光下联」仍常亮；
  再把 `gpiochip0/2/3/4/5` 所有可导出空闲脚逐组拉低（低电平点亮），除 WPS 外无一能被点亮 → 由光模块 / FTTR 芯片硬件驱动，
  dts 因此**不声明**这两个节点（也反向断言不允许出现 `fttr` 灯）
- 新增 `scripts/patch_dts_leds.py`：clone 上游后原地修正上述各项（幂等、结构不符直接报错退出），
  节点名、别名（`led-boot`/`led-running`/`led-failsafe`/`led-upgrade` → `led_power`）、触发器语义都不动
- workflow 两头断言：打补丁后检查 dts 里 `function = "internet"/"storage"` 与 `led-wps` 的 `gpio0 6`；
  出包后把 `-mod.dtb` 反编译回来校验 `led-power=gpio1 6`、`led-wlan=gpio1 13`、`led-wps=gpio0 6`、五个 function 名，不符即失败
- README 增加 13 盏完整对照表与现场临时核对命令，`docs/FLASH-XE.md` 刷后验收表加面板灯一项

### v1.0.10

- **代理 dae → PassWall**：config 删掉 `dae`、`dae-geoip`、`dae-geosite`、`luci-app-dae`、
  `kmod-sched-core`/`-bpf`、`kmod-veth`、`kmod-xdp-sockets-diag` 和内核 BTF 三行（`DEBUG_INFO_BTF` 等）；
  换成 `luci-app-passwall` + `luci-i18n-passwall-zh-cn`，`_INCLUDE_Xray=y`、`_INCLUDE_V2ray_Geoview=y`，
  其余 `INCLUDE_*`（SingBox / Shadowsocks_Rust / Simple_Obfs / Haproxy / SmartDNS / V2ray_Plugin /
  V2ray_Geodata / Hysteria / NaiveProxy / Shadow_TLS / Xray_Plugin）全部显式 `=n`，避免默认 y 撑爆 rootfs；
  保留 `ca-bundle`、`v2ray-geoip`、`v2ray-geosite`
- workflow 断言同步：正向检查 `luci-app-passwall` / `luci-i18n-passwall-zh-cn` / `_INCLUDE_Xray` / `xray-core` /
  `kmod-nft-tproxy` / `kmod-nft-socket` / `v2ray-geoip` / `v2ray-geosite`；
  反向断言改为 `dae` 那套 + `_INCLUDE_SingBox` / `_INCLUDE_Hysteria` / `sing-box` + wol/upnp/ddns；
  manifest 正向改查 `luci-app-passwall`、`luci-i18n-passwall-zh-cn`、`xray-core`，反向改查 `dae`/`luci-app-dae`/`dae-geoip`/`dae-geosite`/`sing-box`；
  Release 说明改为「内置 PassWall（xray-core）+ Lucky 3.5.0，未集成 dae/sing-box/wol/upnp/ddns」
- 内核 `config-7.3` 本来就带 `CONFIG_NFT_TPROXY=m` / `NFT_SOCKET=m` / `NFT_NAT=m` / `NF_REJECT_IPV4/6=m`，
  PassWall 依赖会自动把 `kmod-nft-tproxy`、`kmod-nft-socket`、`kmod-nft-nat`、`kmod-nf-reject*` 编进固件，
  UDP TPROXY 在正式固件里可用
- **Lucky 换成官方整包 + 加官方 LuCI 面板**：`packages/lucky` 从自建（`/usr/share/lucky/lucky`、`-c /etc/lucky/lucky.conf`、
  误传 `-logLevel` 导致 procd 崩溃循环）整体换成 Lucky 官方仓库 `gdy666/luci-app-lucky` 的 `lucky` 包
  （`/usr/bin/lucky`、`-cd /etc/config/lucky.daji`、`lucky-call` / `lucky-watchdog` / 官方 `lucky.init`）；
  新增官方 `luci-app-lucky`（LuCI 菜单：**服务 → Lucky**，概览/访问规则/维护）+ `luci-i18n-lucky-zh-cn`；
  `config` 加 `CONFIG_PACKAGE_luci-app-lucky=y`、`CONFIG_PACKAGE_luci-i18n-lucky-zh-cn=y`，
  workflow 正向断言与 manifest 检查同步加上 `luci-app-lucky` / `luci-i18n-lucky-zh-cn`。
  旧自建包 `-logLevel` 崩溃循环问题随官方包消失（光猫已现场验证：去掉该参数后 16601 正常返回 200）
- `docs/FLASH-XE.md` 同步：刷后验收、首次设置、备份路径、FAQ 里的 dae 换成 PassWall

### v1.0.9

- 开启自动跟随上游：workflow 增加 `schedule`（每小时整点）；新增 `check` job，用
  `git ls-remote` 读取 `fxfall/ZWRT@master` HEAD，并与最新 Release tag 中的上游短 SHA 比对，
  有新提交才自动构建并发布 Release，无变化时只跑校验、跳过编译
- 手动 `workflow_dispatch` 保持原有强制编译行为
- `concurrency` 的 `cancel-in-progress` 由 `true` 改为 `false`：构建排队不打断，
  避免上游连续提交或首刷 60~90 分钟期间被新调度取消

### v1.0.8

- 新增 `scripts/make_env.py`：跨平台（Windows / Linux / macOS，纯标准库）从自己的原厂 env 备份生成
  `env_A_tftp_initramfs.bin`（TFTP 引导内存版）与 `env_B_flash_boot.bin`（flash 终态启动）；
  支持整片备份自动截 `0x280000` 处 128 KiB、`--offset`、`--serverip`、`--ipaddr`、`--show`，
  写前校验源 CRC32、保留键序、只改必要键、写后自检；实测输出与原实测仓库的同名 env 文件 md5 一致
- 重写 `docs/FLASH-XE.md` 为面向玩家的详细刷机指南：准备清单（本仓库 Release + 第三方工具来源）、
  PC 网络与三个临时服务、六阶段步骤与每步判据、刷后验收与 Lucky/dae 初始设置、日常升级、回退、
  红线清单、分层故障排查、抢救物资、FAQ、端口/文件/分区速查表

### v1.0.7

- 修复 `package/lucky` 构建失败（run #3 唯一报错点，`dae` 2.1.1 与 `luci-app-dae` 已在这一轮编译通过）：
  上游 `lucky_3.5.0_Linux_arm64.tar.gz` 根下直接是 `lucky` 二进制，没有 `lucky-3.5.0/` 顶层目录；
  OpenWrt 默认 `PKG_UNPACK` 解到 `$(PKG_BUILD_DIR)/..`，文件散落导致
  `install: cannot stat '.../lucky-3.5.0/lucky'`
- `packages/lucky/Makefile` 增加 `Build/Prepare`：`tar -xzf $(DL_DIR)/$(PKG_SOURCE) -C $(PKG_BUILD_DIR)`，
  `PKG_RELEASE` 1 → 2

### v1.0.6

- **移除 PassWall 整套**：config 删掉 `luci-app-passwall`、`_INCLUDE_Hysteria`、中文包与两条
  Shadowsocks-Rust 排除项；workflow 删掉 `with_passwall` 输入、feeds 里的 passwall 存在性探测、
  `Apply .config` 里的 sed 开关、passwall 正向断言、Release 说明里的 PassWall 行
- **移除网络唤醒、UPnP、动态 DNS**：`luci-app-wol` + `luci-i18n-wol-zh-cn`、`luci-app-upnp` +
  `luci-i18n-upnp-zh-cn`、`luci-app-ddns` + `ddns-scripts-cloudflare` + `luci-i18n-ddns-zh-cn`
- 新增**反向断言**：上述包若变回 `=y` 直接报错（`luci-app-passwall` / `_INCLUDE_Hysteria` /
  `luci-app-wol` / `luci-app-upnp` / `luci-app-ddns` / `ddns-scripts-cloudflare`）
- manifest 阶段再查一遍是否仍有残留：`luci-app-passwall` / `luci-app-wol` / `etherwake` /
  `luci-app-upnp` / `miniupnpd` / `luci-app-ddns` / `ddns-scripts-cloudflare`
  （`miniupnpd` 用 `^名([ -])` 匹配，兼容 manifest 里的 `miniupnpd-nftables` 后缀写法）
- manifest 正向检查换成 `luci-app-dae`、`luci-app-ttyd`（替下原来盯 passwall 的那条）
- 至此代理只有一套：dae（eBPF），省掉 xray ~30 MB + sing-box ~35 MB 的隐式内核

### v1.0.5

- 撤掉 v1.0.4 的 NaiLink 内置方案：删除 workflow 的 apk 下载步骤与 **Apply repository overlay**、
  删除 `files/etc/uci-defaults/99-nailink-preinstall`
- 改为内置 ZWRT 源码树自带的 **dae 2.1.1**：`CONFIG_PACKAGE_dae` / `dae-geoip` / `dae-geosite` / `luci-app-dae`
  （面板依赖自动带全前三个），构建期 Go + clang 编译，零外部下载
- 补齐 dae 的内核依赖：`ca-bundle`、`kmod-sched-core`、`kmod-sched-bpf`、`kmod-veth`、
  `kmod-xdp-sockets-diag`、`v2ray-geoip`、`v2ray-geosite`
- workflow 断言换成 `dae` / `dae-geoip` / `luci-app-dae` / `kmod-sched-bpf` / `v2ray-geoip`
- dae 默认 `enabled=0`，不随固件自启

### v1.0.4（已由 v1.0.5 撤销，记录保留）

- 内置 NaiLink 0.6.97：workflow 下载 `daed-router-0.6.97-aarch64_cortex-a53.apk` 与
  `luci-app-daed-router-0.6.97.apk`（固定 sha256 校验），放进 rootfs `files/usr/share/nailink/`
- 新增 `files/etc/uci-defaults/99-nailink-preinstall`：首启离线 `apk add`，apk 留在 squashfs 便于重装；
  失败写日志并返回非 0，下次开机自动重试
- 预装 daed 全部运行依赖（`kmod-sched-core`/`-bpf`/`kmod-veth`/`v2ray-geoip`/`v2ray-geosite` 等），
  保证首启安装不联网
- workflow 断言补 `kmod-sched-bpf`、`v2ray-geoip`、`v2ray-geosite`
- workflow 新增 **Apply repository overlay** 步骤，把仓库根 `files/` 并进上游源码树

### v1.0.3

- 内核打开 BTF：`CONFIG_KERNEL_DEBUG_INFO_BTF=y` + `CONFIG_KERNEL_DEBUG_INFO_REDUCED=n`
  （后者对非白名单 target 默认 `y`，不显式关掉会把 BTF 挡住），产物多出 `/sys/kernel/btf/vmlinux`，
  满足 daed / NaiLink 的 eBPF CO-RE 前置
- workflow 断言加 `CONFIG_KERNEL_DEBUG_INFO_BTF`，配置没生效时构建早期就失败
- 当时未内置 NaiLink，需单独装 `aarch64_cortex-a53` apk（v1.0.4 已改为内置）

### v1.0.2

- 新增 `packages/lucky/` 自建包：Lucky 3.5.0 aarch64 静态二进制 + procd 启动脚本 + UCI 默认配置
- workflow 新增 **Vendor in-tree packages** 步骤（复制 `packages/*` 进上游源码树并清 `tmp/` 强制重扫），断言加 `CONFIG_PACKAGE_lucky`
- config 增加 `CONFIG_PACKAGE_lucky=y`
- NaiLink/daed 按用户要求**暂不集成**，原因记入「不做什么」

### v1.0.1

- 修复 run #1 失败：缺 `scripts/feeds update -a` / `feeds install -a`，导致 defconfig 报
  `has a dependency on 'luci', which does not exist`，全部 `luci-app-*` 被静默裁成 `n`。
  现已在 clone 之后、config 之前补上 feeds 安装，并对 `feeds/luci` 与 `luci-app-passwall` 做存在性断言

### v1.0.0

- 建立仓库：`configs/g7615v2-xe.config`（PassWall + Hysteria2、fwupdate、ttyd、UPnP、WOL、DDNS-Cloudflare、DiskMan、openssh-sftp-server）
- `scripts/fit_patch.py`：FIT/DTB 只读中和 + hash 重算 + 双子镜像校验，输出与原实测 `-mod.itb` 逐字节一致
- `.github/workflows/build.yml`：上游 `master` 拉取 → ccache → config 断言 → 编译 → 三种产物 + `SHA256SUMS` → Release
- `docs/FLASH-XE.md`：电信版刷机顺序、生效判据、红线表、原厂/ZWRT 分区对照

## 免责

仅限自有设备。刷机涉及引导层写入，一条红线写错就是不可逆事故。本仓库不含任何厂商闭源组件，与中兴通讯、中兴微电子及运营商无关联。
