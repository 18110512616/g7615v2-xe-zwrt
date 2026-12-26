# G7615V2-XE ZWRT 固件

面向 **ZTE ZXHN G7615V2-XE（电信版）** 的 OpenWrt/ZWRT 固件云编译仓库。

上游只提供通用板型 `zte_g7615v2`（注释写的是联通版），电信 XE 虽然 `vid`、分区表、U-Boot 都对得上，但**首刷时缺一个可写内存版**——原版 initramfs 的 DTB 把 u-boot 分区标成 `read-only`，在里面写不进 `env_B`。本仓库就是把「编译 + 可写内存版 + 校验」串成一条自动化流水线。

- 版本：**v1.0.19**（test 分支试用 NaiLink）
- 上游：`fxfall/ZWRT` 的 `next` 分支（每次构建实时拉取并记录 commit SHA）

## 产物

| 文件 | 用途 |
|---|---|
| `*-squashfs-sysupgrade.bin` | 正式固件，内存版里 `sysupgrade -n` 写入 |
| `*-initramfs.itb` | 原版内存引导（只读保护保持原样） |
| `*-initramfs-mod.itb` | **电信版首刷必用**：放开内存版分区只读，能写 `env_B` |
| `*-initramfs-mod.dtb` | 补丁后的 DTB，供核对 |
| `SHA256SUMS.txt` | 全产物校验和 |

固件内置：**NaiLink / daed-router（自有 fork，eBPF 透明代理，LuCI 面板「服务 → NaiLink」）+ `v2ray-geoip`/`v2ray-geosite` 规则库**、**maofan 主题 + 主页仪表盘（自有 fork，唯一内置主题、首启默认主题）**、fwupdate（更新源已指向本仓库，见下）、ttyd、DiskMan、openssh-sftp-server。
不内置：`PassWall`/`xray-core`、上游 `dae`、`sing-box` 等其他代理内核、网络唤醒 WOL、UPnP、动态 DNS DDNS — 见下方「内置 NaiLink」与版本记录。

## 用法

1. 仓库 Actions → **Build G7615V2-XE ZWRT** → Run workflow（手动触发会强制编译，不管上游有没有变化）
2. 只有一个开关 `publish_release`：是否发 GitHub Release（默认 true）
3. 首次约 60~90 分钟，后续靠 ccache 约 15~25 分钟
4. 产物在 Release 与 Actions Artifacts（保留 30 天）

命令行同等操作：

```bash
gh workflow run build.yml -f publish_release=true
```

### 自动跟随上游

workflow 已开启 GitHub Actions 定时任务，每 **1 小时**检查一次 `fxfall/ZWRT@next` HEAD：

- 把上游最新 commit 与**最新 Release tag 里的上游短 SHA** 对比；
- 上游有新提交：自动跑完整构建并发布 Release；
- 没有新提交：只跑 `check` job（几秒钟），跳过编译，不产生新 Release；
- `concurrency` 设为 `cancel-in-progress: false`：同一时间只跑一个构建，新调度排队，不会把正在进行的首刷/增量构建杀掉；
- 手动 `Run workflow` 不受对比逻辑限制，始终强制编译；
- GitHub 的 `schedule` 可能有几分钟到几十分钟的调度延迟，属平台正常行为。

## 刷机

面向玩家的完整图文级步骤（准备清单、三服务、备份、生成 env、写 env_A/env_B、验收、回退、排障、FAQ）见 **[docs/FLASH-XE.md](docs/FLASH-XE.md)**。三条不能省的：

1. **先备份整片 256 MiB**，没备份完不动手
2. 首刷必须用 `-mod.itb` 引导内存版，否则写不进 env
3. `flash_erase` 只碰 `0x280000` 一个块，且它吃的是**字节偏移**不是块号

电信版真机实测记录与 `env_A`/`env_B` 生成工具：<https://github.com/mrhan2011/G7615v2>

## 内置 maofan 主题 + 仪表盘（自有 fork）

仓库 `packages/` 下 vendored 了自有 fork `18110512616/luci-theme-maofan` 的三个纯文件包（arch all，不在本机做 C 编译），由 workflow 的 **Vendor in-tree packages** 步骤复制进上游源码树参与编译：

| 包 | 内容 |
|---|---|
| `luci-theme-maofan` | maofan 主题；首启由 `97-maofan-theme-default` 把 `luci.main.mediaurlbase` 切到 `/luci-static/maofan`，作为默认主题 |
| `luci-app-maofan` | 主页仪表盘（菜单：**主页**），依赖 `maofan-data` |
| `maofan-data` | ucode 采集后端 + rpcd 接口：WAN / Wi-Fi / 连接数 / 速率 / NAT 等面板数据 |

| 项 | 值 |
|---|---|
| 版本 | 1.3.16（与 fork Release 对齐） |
| 依赖 | `ucode` + `ucode-mod-fs/ubus/uci` + `rpcd`（`luci-base` 已自动带入） |
| 配置 | `/etc/config/maofan`：品牌名、布局、采集间隔、壁纸、更新检查（默认关闭，更新源指向本 fork） |
| 采集服务 | `/etc/init.d/maofan-collector`（procd 托管，`collector=1` 开机自启） |

要点：

- 上游 ONU 公共包清单默认带的 `luci-theme-bootstrap` / `luci-theme-design` 已由 `scripts/patch_theme_packages.py` 从设备 `DEVICE_PACKAGES` 剔除，固件**只保留 maofan** 这一个主题；这两个上游主题均无独立中文语言包
- fork 自带的 `30-luci-theme-maofan` 只把主题注册进 `luci.themes`、不改当前选中项；本固件额外加了 `97-maofan-theme-default`，排在所有 `30_*` 主题注册脚本之后把默认主题切到 maofan
- 只打包 fork 的三个 arch-all 包；NAT 探测用的原生 `maofan-stun` 二进制未随固件内置，采集端缺失时回退到 ucode 实现，面板 NAT 探测不可用不影响其余仪表盘数据
- 更新检查默认关闭（`update_check=0`）；开启后检查源为 fork 自己的 `latest.json`

## 内置 NaiLink（透明代理，test 分支试用）

test 分支上代理由自有 fork **NaiLink**（`daed-router`，eBPF 透明代理）承担，`PassWall` / `xray-core` 整套移除。主包不在本固件树交叉编译 Go 后端，而是从 `18110512616/NaiLink` 的 Release 下载对应 aarch64 预编译 ipk，解出根文件系统随固件打包；面板（arch all）的脚本 / 视图 / ACL 较小，内置在 `packages/daed-router/luci-rootfs/`。

| 包 | 作用 |
|---|---|
| `daed-router` | 静态链接 Go 后端 `daed` + `btf-probe` + `luci-proxy` + 维护脚本，预编译资产取自 NaiLink Release `openwrt-v0.6.100` |
| `luci-app-daed-router` | LuCI 面板（服务 → NaiLink）、rpcd 接口、cgi 与前端视图 |
| `ca-bundle` / `jshn` / `jsonfilter` / `uclient-fetch` | TLS 根证书与 JSON / 取数基础依赖 |
| `kmod-sched-core` / `kmod-sched-bpf` / `kmod-veth` | eBPF 调度与虚拟网卡依赖 |
| `v2ray-geoip` / `v2ray-geosite` | `geoip.dat` / `geosite.dat`，daed 符号链接到 `/usr/share/daed/` |

### 内核侧：打开 BTF

NaiLink 的 eBPF 是 CO-RE，运行时需要 `/sys/kernel/btf/vmlinux`。本机型不在上游 BTF 白名单，`DEBUG_INFO_REDUCED` 默认 `y` 会挡住 BTF；config 里显式 `CONFIG_KERNEL_DEBUG_INFO_BTF=y` + `CONFIG_KERNEL_DEBUG_INFO_REDUCED=n` + `CONFIG_KERNEL_DEBUG_INFO=y`，由 pahole（`DWARVES`）随内核构建生成匹配本 7.3 内核的 vmlinux BTF；`CONFIG_BPF_EVENTS` 上游已是 `y`。

> 试用注意：本仓库此前结论是 daed/dae 对 BTF 与内核 ABI 敏感，NaiLink 现成的外部 `.btf` 只对应 rockchip-armv8 / x86_64 的 25.12.6 内核，对不上这颗 zte 7.3 内核。这里改为在固件构建期生成匹配 BTF；真机上 eBPF 探针能否加载仍需上电后用 `btf-probe` / 面板「检查」验证。

workflow 的 `Apply .config` 做正/反向断言：`daed-router`、`luci-app-daed-router` 及其上述依赖、`v2ray-geoip`/`v2ray-geosite` 必须 `=y`；`luci-app-passwall`、`xray-core`、`kmod-nft-tproxy`、`kmod-nft-socket`、上游 `dae`、`sing-box` 等必须不是 `=y`。manifest 阶段再核一遍。

自检（刷完固件后）：

```sh
apk list --installed 2>/dev/null | grep -E 'daed-router|nailink'
ls /etc/init.d/daed /etc/config/daed
ls /sys/kernel/btf/vmlinux
logread | grep -i daed
```

`/etc/config/daed` 默认 `enabled=0`，刷完不会自动拉起空配置：进 LuCI「服务 → NaiLink」配好节点再启用。代理核心（mihomo / sing-box）随 NaiLink 维护流程在线拉取，固件内不打包。

网络唤醒 wol、UPnP、动态 DNS 依旧不在固件内：唤醒不靠固件，端口映射与 DDNS 交给主路由承担。

## 固件更新（LuCI「状态 → 固件更新」）

上游 ZWRT 的 `fwupdate` 默认去查 **`cnjn/immortalwrt`** 的 Release——那是别人的仓库，挂的镜像是 SR1010 等别的机型，点「安装」会刷错固件。本仓库改成查自己：

- 首启由 `board/96-fwupdate-repo`（装到 `/etc/uci-defaults/96-fwupdate-repo`）把 `fwupdate.main.repo` 从 `cnjn/immortalwrt` 改写成 `18110512616/g7615v2-xe-zwrt`；用户自己改过就不动
- 版本号格式对齐 `fwupdate` 的正则 `r<数字>-<短SHA>`：构建时把 `r<构建号>-<本仓库短SHA>` 写进 `zwrt/version`（`scripts/getver.sh` 优先读它），于是 `DISTRIB_REVISION` 就是自己的版本号
- Release 里额外放一份同内容镜像 `zwrt-zte-zx279133-zte_g7615v2-r<构建号>-<短SHA>.bin`：`fwupdate` 只认这种命名 + 带 `sha256` 摘要的资产，普通 `*-squashfs-sysupgrade.bin` 它看不见
- 判断逻辑：镜像构建号大于当前 → 提示有新版本；相等且 SHA 相同 → 显示当前；相等但 SHA 不同 → 显示「不同版本」

```sh
uci show fwupdate                       # 确认 repo 已指向本仓库
/usr/sbin/fwupdate check; /usr/sbin/fwupdate status
```

## 面板指示灯

面板共 **13 盏**（按丝印从左到右：电源、光纤接入、光信号、宽带、光下联、2.5G口、iTV、千兆口3、千兆口4、电话、无线、WPS、存储）。我逐盏点亮核对过一遍（真机 G7615V2-XE，把灯全灭后一次只点一盏，看物理丝印亮哪个）。上游 `zx279133-zte-g7615v2.dts` 有四类问题：**两盏接反**、**一盏线号差一位**、**两盏名字和丝印不符**、**一盏（光纤接入）由 PWM 驱动却没声明**。构建期由 `scripts/patch_dts_leds.py` 原地修掉：

| 位置 | 面板丝印 | sysfs（修正后） | GPIO | 上游写法 | 修正内容 |
|---|---|---|---|---|---|
| 1 | 电源 | `green:power` | `gpio1 6` | `gpio1 13` ❌ | 换 GPIO，`default-state=on` 常亮 |
| 2 | 光纤接入 | `green:fiber` | PWM 通道 3（`pwm@14f10000`） | 未声明 | 补 `pwm-leds` 节点，1 kHz 调光，`brightness` 0/1 = 灭/亮，需内核 `CONFIG_LEDS_PWM` |
| 3 | 光信号（红） | `red:los` | `gpio1 11` | `los` ✅ | — |
| 4 | 宽带 | `green:internet` | `gpio1 12` | 叫 `pon` | 只改名（GPIO 不动） |
| 5 | 光下联 | —（硬件直连） | — | 未声明 | FTTR 芯片硬件驱动，软件不可控 |
| 6 | 2.5G口 | `green:lan1` | `gpio4 2` | `lan1` ✅ | 名字保留：它同时是 netdev 名（2.5G 口就是 `lan1`） |
| 7 / 8 / 9 | iTV / 千兆口3 / 千兆口4 | `green:lan2` / `lan3` / `lan4` | `gpio4 3/4/5` | ✅ | — |
| 10 | 电话 | `green:phone` | `gpio1 10` | `phone` ✅ | — |
| 11 | 无线 | `green:wlan` | `gpio1 13` | `gpio1 6` ❌ | 换 GPIO，`phy0tpt` 随无线收发闪 |
| 12 | WPS | `green:wps` | `gpio0 6` | `gpio0 5` ❌ | 线号 +1（真机 WPS = GPIO 518） |
| 13 | 存储 | `green:storage` | `gpio0 13` | 叫 `usb` | 只改名，保留 `usbport` 触发 |

几点依据与后果：

- 「电源 ↔ `green:wlan`」这条线索和实测一致：只点 `green:power` 亮的是**无线**位，只点 `green:wlan` 亮的才是**电源**位；兄弟机型 `zx279133-zte-g7611v2.dts` 本来就是 `power=gpio1 6 / wlan=gpio1 13`，可交叉印证
- WPS 灯差一位有明确的成因：`gpio-ranges` 里引脚号与 line 号整体偏移一位（line 0 → `p0-14`、line 1..13 → `p0-0..p0-12`），上游按 pinctrl 的 `p0-5` 直接写成了 line 5（GPIO 517）。实测 517 点不亮任何灯，518 才是 WPS
- 不修的后果：电源灯不亮／跟着无线吞吐乱闪，「无线」位反而常亮，WPS 灯永远不亮
- 第 2 盏「光纤接入」不归 `gpio-leds` 管，而是挂在 **PWM** 上：把 4 路 PWM 逐个打开，只有 `pwmchip0/pwm3` 能点亮它（占空比 0% 灭、100% 亮，1 kHz 肉眼不闪）。上游 dts 完全没声明这盏，所以补一个 `pwm-leds` 节点接管；PWM 通道 1 是 CPU 调压（`cpu_regulator`），不能碰
- 第 5 盏「光下联」软件确实点不亮：全部 `green:*` / `red:*` / `mt76-*` 的 `brightness` 写 0 时它仍常亮；再把 `gpiochip0/2/3/4/5` 上所有可导出的空闲脚逐组拉低、4 路 PWM 也逐个试过，都不亮 → 由 FTTR 芯片硬件直连驱动，固件无法声明
- `lan1` 不能改名：上游 `01_leds` 和 `99-zte-leds-sync` 靠 `*:lan1` 找设备做 netdev 绑定，改了名 2.5G 口的灯就不跟链路走了
- CI 两头都断言：打补丁后检查 dts 里的 `function = "internet"/"storage"`、`led-wps` 的 `gpio0 6`、`pwm-leds` 与 `pwms = <&pwm 3 1000000 0>`，并确认内核 `config-7.3` 已打开 `CONFIG_LEDS_PWM=y`；出包后由 `scripts/check_dtb_leds.py` 直接解析 `-mod.dtb` 的 FDT 结构块（复用 `fit_patch` 解析器），校验 `led-power=gpio1 6`、`led-wlan=gpio1 13`、`led-wps=gpio0 6`、六个 function 名（含 `fiber`）与 `pwm-leds` 节点，`fttr` 灯（第 5 盏「光下联」）若上游声明则原样保留、只校验它没抢占 `led-power`/`led-wlan`/`led-wps` 的控制器与线号，任何一条不符直接编译失败。之所以不 `dtc` 反编译成文本再 grep：FDT 不保留源码 label（如 `led_power:`），反编译后节点只剩 `led-power`，按 label 文本匹配会永远落空误判

现场临时核对（不用重刷也行）：

```sh
echo none > /sys/class/leds/green:power/trigger; echo 0 > /sys/class/leds/green:power/brightness   # 灭的是「无线」位
echo none > /sys/class/leds/green:wlan/trigger;  echo 0 > /sys/class/leds/green:wlan/brightness    # 灭的是「电源」位
echo 0 > /sys/class/leds/green:fiber/brightness                                                  # 灭的是「光纤接入」位（PWM 通道 3）
```

## 关于 `-mod.itb`

`scripts/fit_patch.py` 做的事：

1. 解析 FIT 结构块，定位 `/images/fdt-1` 及其 `data`
2. 在 DTB 字符串块里把唯一的 `read-only\0` **等长**替换成 `read-onlX\0`（长度不变，FIT 结构不用重排）
3. 按原算法重算 `fdt-1` 的 `hash-1`（crc32）与 `hash-2`（sha1），原地写回
4. 校验 `kernel-1` / `initrd-1` / `fdt-1` 全部 hash 通过后才落盘

约束与自检：

- 只改**内存版**；flash 里正式系统的 DTB 保持只读，更安全
- `read-only` 出现次数必须恰好 1，否则直接失败退出（上游 DTB 改结构时不会静默产出坏包）
- `--check <file.itb>` 可单独校验任意 FIT 的所有子镜像 hash
- `scripts/check_dtb_leds.py <xxx.dtb>`：直接解析 FDT 校验面板灯 GPIO/function，CI 出包后用它代替 `dtc` 反编译文本匹配

本脚本产出与上述实测仓库的 `-mod.itb` **逐字节一致**（同一原版镜像，md5 均为 `1d72d1d78712921dd7709f7314fad510`）。

## 与上游、其他项目的关系

| 项目 | 定位 | 与本仓库差异 |
|---|---|---|
| `fxfall/ZWRT` | 上游源码（★700+，ZX279133/ZX279132） | 提供板型与内核，本仓库只做编译与补丁 |
| `zlr1/zwrt-g7615v2` | 同类云编译 | 集成 iStore 与 FTTR V2 SerDes 测试补丁；本项目不集成，保持纯上游基线 |
| `XL89757/ZWRT-AutoBuild` | 每 24h 自动构建（含 G7615V2） | 内置 OpenClash + PassWall2 + 主题，也不产出 `-mod.itb` |
| `Heroicus/ZWRT-G100S-17N3`（FerroOS） | G100 系列纯 Rust 固件 | 板型完全不同，**不能**用于 G7615V2 |

## 不做什么

- 不集成 iStore（feed vendor 步骤容易在 defconfig 阶段被静默裁掉，换稳定性）
- main 基线不集成代理面板内核；`test` 分支试用自有 fork **NaiLink**（daed-router，eBPF），PassWall / xray-core / 上游 dae 均不进固件
- 不打 FTTR V2 SerDes 测试补丁（`#275`/`#323` 是下联从猫的实验性改动，未稳定前不进基线）
- 不改 DTS、不改内核、不动 PON 校准路径——电信 XE 与联通版共用同一板型定义，实测可引导
  （唯一例外见 v1.0.11 / v1.0.12：面板灯的上游定义与真机不符——「电源 / 无线」两盏 GPIO 接反、WPS 线号差一位、宽带与存储两处名称不对、「光纤接入」由 PWM 通道 3 驱动却未声明。构建期由 `scripts/patch_dts_leds.py` 修正 dts，并在内核 `config-7.3` 里打开 `CONFIG_LEDS_PWM`；其余节点名、别名、触发器语义都不变）
- 不碰原厂 `parameter tags` / `wlan` / `usercfg`（光与无线校准在这三块里）

## 版本记录

### v1.0.19（test 分支试用）

- **daed-router 升到 NaiLink 0.6.100**：`packages/daed-router/Makefile` 的 `PKG_VERSION` 由 `0.6.98` 提到 `0.6.100`（资产名 `daed-router-0.6.100-aarch64_cortex-a53.ipk`，21.4MB，Release `openwrt-v0.6.100` 已正式发布）
- **cores 权限修复上移到上游**：0.6.100 的 `daed.init` 第 48-49 行已原生把 `/etc/daed/cores` 并进 `mkdir` / `chmod 700` 清单（首启 `unsafe_core_state` 从根上修掉）。固件打包层的 sed 补丁保留作旧包兜底 —— 对新 init 不再命中（sed 未命中不报错），随后的 `grep -q /etc/daed/cores` 断言对两种形态都成立，仍能在上游改结构时让构建失败
- **修上游 DTS 新增 `led-fttr` 导致的构建中断**：`fxfall/ZWRT@next` 给第 5 盏「光下联」补了节点（`led-fttr` / `function = "fttr"` / `gpios = <&zx279201 1>`，走 FTTR 控制器自己的 GPIO）。`scripts/patch_dts_leds.py` 原先硬断言「不得声明 fttr 灯」、`scripts/check_dtb_leds.py` 出包后又反向断言没有 fttr，于是 `Patch board DTS` 步骤直接 AssertionError —— main 分支每小时定时构建从 12-26 00:06 起连续 4 次都挂在这一步。现在两个脚本改为「保留上游声明 + 校验不抢占已修正灯脚（power=gpio1 6 / wlan=gpio1 13 / wps=gpio0 6）」，本地用上游 next 的 dts 实跑通过且幂等
- 同步：`.config` 注释里的资产来源标签改为 `openwrt-v0.6.100`

### v1.0.18（test 分支试用）

- **移除 Lucky（含官方 LuCI 面板）**：`packages/lucky`、`packages/luci-app-lucky` 整目录删除，`config` 三项改 `not set` 兜底，CI 正向断言删三项、反向断言与 manifest「应已裁掉」清单加 `lucky` / `luci-app-lucky` / `luci-i18n-lucky-zh-cn`。原因：Lucky 常驻约 59MB RSS，本机 408MB 内存无 swap，daed 加载 eBPF 需约 120MB 空闲峰值 —— 真机上出现过 Lucky 占着内存把 NaiLink 挤到起不来；反代 / 端口转发 / DDNS 交给主路由
- **修 daed 起不来的真因（`unsafe_core_state`）**：上游 `openwrt/files/daed.init` 的顺序是 `mkdir /etc/daed` → `chmod 700 /etc/daed` → `daed prepare-luci`，而 `/etc/daed/cores` 是 `prepare-luci` 现建的（Go `MkdirAll`，默认 0755；ipk 内并不带 `/etc/daed` 目录），于是 cores 永远不是 0700。daed core manager 要求 core state 目录必须 0700，构造阶段直接 `fatal: Core state unavailable: unsafe_core_state` → procd crash loop 10 次、`:2023` 不监听、面板打不开。`packages/daed-router/Makefile` 解包后把 `cores` 挪进 init 的 `mkdir`/`chmod 700` 清单，并带 `grep -q /etc/daed/cores` 断言：上游改结构时构建直接失败，而不是静默出个起不来的固件
- 同步：README 删 Lucky 章节；`docs/FLASH-XE.md` 验收步骤、备份清单、Q9、端口表去掉 16601

### v1.0.17（test 分支试用）

- **补掉 bootstrap 的第二条倒灌路径**：v1.0.16 只从 mk 公共清单摘除了 bootstrap，但 `default-settings-chn` 仍带入 `luci` 元集合 → `luci-light`，而 `luci-light` 硬依赖 `+luci-theme-bootstrap`，把 bootstrap 再次拉进固件（Apply .config 反向断言失败）。`scripts/patch_theme_packages.py` 新增 `feed` 模式，在 `feeds install -a` 之后剥离 `luci-light` 对 bootstrap 的集合依赖；mk 清单摘除仍保留
- 同步：workflow 在 feed 安装后新增「Strip bootstrap dep from luci-light feed」步骤

### v1.0.16（test 分支试用）

- **剔除上游内置主题，只保留 maofan**：上游 ONU 公共包清单 `ZTE_ONU_COMMON_PACKAGES` 默认带 `luci-theme-bootstrap` / `luci-theme-design`，被写进 `DEVICE_PACKAGES` 强制选中；新增 `scripts/patch_theme_packages.py` 在构建期从 mk 公共清单摘除这两个主题，`.config` 显式 `not set` 兜底。bootstrap / design 均无独立中文语言包，无需再剔 i18n
- 同步：CI 反向断言与 manifest 「应已裁掉」清单加入 `luci-theme-bootstrap` / `luci-theme-design`，若被依赖倒灌回来 CI 报错

### v1.0.15（test 分支试用）

- **接入 maofan 主题并设为默认主题**：vendored 自有 fork `18110512616/luci-theme-maofan` 的 `luci-theme-maofan` / `luci-app-maofan` / `maofan-data` 三个 arch-all 包；`config` 打开对应三项；新增首启 uci-defaults `97-maofan-theme-default` 把 `luci.main.mediaurlbase` 切到 `/luci-static/maofan`
- **补 Lucky 中文包进 manifest 断言**：workflow manifest 正向清单原先只校 `luci-app-lucky`，补上 `luci-i18n-lucky-zh-cn`，中文包若被静默裁掉 CI 直接告警
- 同步：`.config` 断言与 manifest 检查加入 maofan 三项；README 增加 maofan 章节

### v1.0.14（test 分支试用）

- **PassWall / xray-core 整套移除**，改接入自有 fork **NaiLink**（`daed-router` 0.6.98）
  - 新增 `packages/daed-router/`：主包构建期从 NaiLink Release 下载 `aarch64_cortex-a53` 预编译 ipk 解包随固件打包；面板脚本 / 视图 / ACL 内置在 `luci-rootfs/`
  - 依赖对齐 NaiLink `openwrt/Makefile`：`ca-bundle jshn jsonfilter uclient-fetch kmod-sched-core kmod-sched-bpf kmod-veth v2ray-geoip v2ray-geosite`
  - 内核打开 BTF：`CONFIG_KERNEL_DEBUG_INFO_BTF=y` + `CONFIG_KERNEL_DEBUG_INFO_REDUCED=n`（非白名单机型 REDUCED 默认 y，必须显式关掉）
- workflow 断言同步：正向查 `daed-router` / `luci-app-daed-router` / sched-core / sched-bpf / veth / BTF；反向查 `luci-app-passwall` / `xray-core` / `kmod-nft-tproxy` / `kmod-nft-socket` / 上游 `dae` / `sing-box`；manifest 阶段复核
- 试用风险：本 7.3 内核的匹配 BTF 为构建期生成，真机 eBPF 探针能否加载需上电后用 `btf-probe` / 面板检查验证；代理核心（mihomo / sing-box）在线拉取，固件内不打包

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
- **内核打开 `CONFIG_LEDS_PWM`**：上游 `target/linux/zte/zx279133/config-7.3` 里是 `not set`，构建期 sed 打开并断言，
  否则 dts 里的 `pwm-leds` 节点没有驱动接管、这盏灯依旧不亮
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
  `git ls-remote` 读取 `fxfall/ZWRT@next` HEAD，并与最新 Release tag 中的上游短 SHA 比对，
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
- `.github/workflows/build.yml`：上游 `next` 拉取 → ccache → config 断言 → 编译 → 三种产物 + `SHA256SUMS` → Release
- `docs/FLASH-XE.md`：电信版刷机顺序、生效判据、红线表、原厂/ZWRT 分区对照

## 免责

仅限自有设备。刷机涉及引导层写入，一条红线写错就是不可逆事故。本仓库不含任何厂商闭源组件，与中兴通讯、中兴微电子及运营商无关联。
