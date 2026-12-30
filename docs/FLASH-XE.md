# ZXHN G7615V2-XE（电信版）免拆免 TTL 刷机指南

适用于 **ZTE ZXHN G7615V2-XE 电信版**（硬件版本 V2.0，ZX279133 + MT7916AN，512 MiB RAM + 256 MiB SPI-NAND）。
全程**不用拆机、不用 USB-TTL 串口**，只靠网线和原厂自带的 telnet：

```
原厂系统（telnet）
   │  ① 全分区备份 → ② 只改 mtd0 @0x280000 的 U-Boot env 为 env_A
   ▼
U-Boot（上电读 env_A）
   │  ③ 从 PC 的 TFTP 拉 `zwrt.itb`（即 -mod.itb 内存版）进内存系统
   ▼
ZWRT 内存版（initramfs，分区可写）
   │  ④ 写 env_B（改成从 flash 启动）→ ⑤ sysupgrade -n 刷正式固件
   ▼
ZWRT 正式系统（从 flash 的 kernel + ubi 独立启动，不再依赖 PC）
```

> 本文所有命令与判据来自 G7615V2-XE 电信版真机实测（原厂 `V3.0.0P1T1` / U-Boot `V3.0.0P1N7`，电信 2024/01 批次）。
> **刷机有风险，红线写错就是不可逆的砖。** 仅限自有设备，照着做完每一步的「核对」再往下走。

---

## 目录

- [0. 刷机前必读](#0-刷机前必读)
- [1. 准备清单](#1-准备清单)
- [2. 核对机器](#2-核对机器)
- [3. PC 网络准备](#3-pc-网络准备)
- [4. PC 侧三个临时服务](#4-pc-侧三个临时服务)
- [5. 阶段一：开永久 Telnet](#5-阶段一开永久-telnet)
- [6. 阶段二：全分区备份](#6-阶段二全分区备份)
- [7. 阶段三：生成 env_A / env_B 与可写内存版](#7-阶段三生成-env_a--env_b-与可写内存版)
- [8. 阶段四：原厂系统里写 env_A](#8-阶段四原厂系统里写-env_a)
- [9. 阶段五：断电重启 → TFTP 进内存版](#9-阶段五断电重启--tftp-进内存版)
- [10. 阶段六：内存版写 env_B + sysupgrade 落盘](#10-阶段六内存版写-env_b--sysupgrade-落盘)
- [11. 刷后验收与初始设置](#11-刷后验收与初始设置)
- [12. 上线：PON、VLAN 与 Wi-Fi](#12-上线ponvlan-与-wi-fi)
- [13. 日常升级与配置备份](#13-日常升级与配置备份)
- [14. 回退原厂](#14-回退原厂)
- [15. 红线清单](#15-红线清单)
- [16. 故障排查（按阶段）](#16-故障排查按阶段)
- [17. FAQ](#17-faq)
- [18. 速查表（端口 / 文件 / env 键）](#18-速查表端口--文件--env-键)
- [19. 致谢与工具来源](#19-致谢与工具来源)

---

## 0. 刷机前必读

### 0.1 会丢什么

- `zteOnu` 开 telnet 的流程里包含 **`reset factory`（恢复出厂）**：原厂后台保存的 **LOID、VLAN、宽带账号、Wi-Fi 配置会被清空**。刷完要在 ZWRT 里重新填。
- 原厂系统会被 ZWRT 覆盖（kernel + rootfs 区）。**唯一回退底牌是第 6 节的全分区备份**，特别是整片 `mtd0_whole_flash.bin`。
- 前 23 MiB 里的 `parameter tags` / `wlan` / `usercfg` 存着 PON 与 Wi-Fi 的校准数据，**本流程全程不碰它们**，所以刷完不需要重新标定。

### 0.2 开工前先抄下来的东西

| 项 | 从哪抄 | 丢了会怎样 |
|---|---|---|
| **LOID / 宽带识别码**（含密码） | 原厂后台「网络 → PON 设置」或装维工单 | 光猫注册不上 OLT → **彻底断网**，得找电信 |
| **VLAN ID**（上网 / IPTV / VoIP） | 原厂后台「网络 → 宽带设置」 | 刷完 PPPoE 拨不出 / IPTV 黑屏 |
| PPPoE 宽带账号密码 | 你的主路由拨号配置 | 桥接模式不影响，顺手确认一下 |
| 超管账号 | 电信公开默认 `telecomadmin / nE7jA%5m` | 进不去原厂后台 |
| 原厂 Wi-Fi 名称/密码 | 原厂后台无线设置 | 无所谓，刷完重设 |

### 0.3 断网与风险预期

- 刷机全程约 **30~60 分钟没网**（备份大文件 + 刷写 + 配网）。主网关请提前准备手机热点。
- 只要不违反第 15 节红线，前置阶段（备份、env_A）可无限重试；真正有砖风险的是 `sysupgrade` 中途断电 / 写错 env。

---

## 1. 准备清单

### 1.1 本仓库产物（Release）

到 [Releases](../../releases) 下载最新一版（`publish_release=true` 构建），至少需要：

| 文件 | 用途 | 必选 |
|---|---|---|
| `*-squashfs-sysupgrade.bin` | **正式固件**，第 10 节 `sysupgrade -n` 写入 | ✅ |
| `*-initramfs-mod.itb` | **可写内存版**：DTB 里 `u-boot` 分区不再是 `read-only`，能写 env_B | ✅ |
| `*-initramfs.itb` | 原版内存版（只读保护保持原样，仅作对照/重现补丁用） | 可选 |
| `*-initramfs-mod.dtb` | 补丁后的 DTB，供核对 | 可选 |
| `SHA256SUMS.txt` | 全产物校验和 | ✅ |

本仓库 `scripts/` 里还有两个 PC 端脚本（Windows / Linux / macOS 都能跑，纯 Python 标准库）：

| 脚本 | 用途 |
|---|---|
| `scripts/make_env.py` | 从**你自己机器**备份的原厂 env 块生成 `env_A_tftp_initramfs.bin` 和 `env_B_flash_boot.bin` |
| `scripts/fit_patch.py` | 从原版 initramfs 重现/校验 `-mod.itb`（Release 里已带成品，可只校验） |

### 1.2 第三方 PC 端工具（来自 `mrhan2011/G7615v2`）

本仓库不打包闭源/第三方二进制，以下工具请从实测仓库获取：<https://github.com/mrhan2011/G7615v2>（下称「工具包」），只用它的 `02-工具/` 和 `05-传输/www/nand_p.bin`，**不要用它自带的旧固件镜像**，固件请用本仓库 Release。

| 工具 | 用途 | 替代方案 |
|---|---|---|
| `zteOnu.exe` | 原厂 webFac 漏洞开永久 telnet（含恢复出厂） | 无，必须用 |
| `02-工具/启动-1_备份接收服务.ps1` | TCP 9000：收设备推上来的分区备份 | 任意能接 HTTP PUT 的服务 |
| `02-工具/启动-2_TFTP服务.ps1` | UDP 69：给 U-Boot 供 `zwrt.itb`（映射到 `-mod.itb`） | 任意 TFTP 服务（根目录放 `zwrt.itb`） |
| `02-工具/启动-3_HTTP文件服务.ps1` | TCP 9001：给设备下发 env_A/env_B/sysupgrade/nand_p | `python -m http.server`（不能上传，只下发够用） |
| `05-传输/www/nand_p.bin` | 原厂 `nand` 小工具的补丁版（绕过 `issafemode`），只在原厂 telnet 里用来擦写 env 块 | 无（没有它原厂写不了 env） |
| `02-工具/tz.py`、`putty/` | telnet 客户端（可选） | Windows 自带 `telnet`、PuTTY、SSH 等 |

> `nand_p.bin` 是改写过的中兴闭源程序（md5 `55bad538f3bc82cec56dc67a494095ee`），工具包里有，用前请核对 md5。它只用于原厂阶段写 `0x280000` 那一个块。

### 1.3 硬件与软件

- 一台 **Windows 10/11** 电脑，**有线网口**（USB 网卡也可），管理员权限；
- 一根网线，直连光猫 **LAN3**（LAN1~4 都能用，教程以 LAN3 为准）；
- 提前记下电脑原网卡 MAC 和当前 IP（见 3.2，刷完要改回去）；
- **别把光猫光纤插着刷**：第 5 节开 telnet 前先拔掉 PON 光纤，避免刷机期间反复注册；
- Python 3（PC 端运行 `make_env.py` / `fit_patch.py`；工具包里的服务也需要 Python 3）；
- 刷机前把整片备份和后续关键文件放两份（本机 + 网盘），**不要上传公开仓库**（含 SN/MAC/校准/宽带配置）。

---

## 2. 核对机器

原厂后台 `http://192.168.1.1:8080/start.ghtml` →「设备信息」逐项对上：

| 项 | 必须是 |
|---|---|
| 型号 | ZXHN **G7615V2-XE**（电信版） |
| 硬件版本 | **V2.0** |
| 软件版本 | **V3.0.0P1T1** |
| U-Boot | **V3.0.0P1N7** |
| 闪存 | 256 MiB SPI-NAND |
| 内存 | 512 MiB |

联通版 / 移动版 / 其他软件版本的分区表与 env 可能不同，**版本对不上就停手**。

---

## 3. PC 网络准备

### 3.1 接线

1. 拔掉光猫的 **PON 光纤**（或断开上联）；
2. 网线一头接光猫 **LAN3**，一头接 PC 网口；
3. **关闭 PC 的 Wi-Fi**（或断开其他网络），避免访问 `192.168.1.1` 时路由/ARP 打架。

### 3.2 改网卡 MAC 与静态 IP

先记下原值，刷完恢复：

```powershell
# 以管理员身份打开 PowerShell；网卡名按 Get-NetAdapter 的实际名称改（如「以太网」「Ethernet」）
Get-NetAdapter -Name "以太网" | Select-Object Name, MacAddress, Status
```

把网卡 MAC 临时改成 `00:07:29:55:35:57`（中兴 webFac 接口校验客户端 MAC 必须是它）：

```powershell
Set-NetAdapterAdvancedProperty -Name "以太网" -RegistryKeyword "NetworkAddress" -RegistryValue "000729553557"
Restart-NetAdapter -Name "以太网"
# 校验
(Get-NetAdapter -Name "以太网").MacAddress
```

静态 IP 必须是 **`192.168.1.169`**（`env_A` 里的 U-Boot `serverip` 写的就是它，后面可以改但默认用它）：

```powershell
netsh interface ip set address "以太网" static 192.168.1.169 255.255.255.0
```

> **不要**给该网卡设默认网关；这台 PC 就是刷机专用直连。

### 3.3 防火墙

首次启动 Python 服务时 Windows 会弹防火墙提示，**勾选「专用 + 公用」并允许**。若没弹，手动放行 Python 的 TCP 9000/9001 与 UDP 69。

### 3.4 刷完恢复 PC 网络

```powershell
Set-NetAdapterAdvancedProperty -Name "以太网" -RegistryKeyword "NetworkAddress" -RegistryValue ""
Restart-NetAdapter -Name "以太网"
netsh interface ip set address "以太网" dhcp
```

---

## 4. PC 侧三个临时服务

把 `mrhan2011/G7615v2` 工具包解压到**无空格、无中文**路径（例如 `E:\flash\G7615v2\`），然后按下面两步接上本仓库的固件。

### 4.1 把本仓库 Release 放进工具包

| 本仓库 Release 文件 | 放到工具包的位置（同名覆盖） |
|---|---|
| `zwrt-zte-zx279133-zte_g7615v2-mt76-initramfs-mod.itb` | `01-固件\zwrt-zte-zx279133-zte_g7615v2-mt76-initramfs-mod.itb`（`启动-2` 会把它当 `zwrt.itb` 发给 U-Boot） |
| `zwrt-zte-zx279133-zte_g7615v2-mt76-initramfs.itb` | `01-固件\zwrt-zte-zx279133-zte_g7615v2-mt76-initramfs.itb`（可选，对照用） |
| `zwrt-zte-zx279133-zte_g7615v2-mt76-squashfs-sysupgrade.bin` | `01-固件\zwrt-zte-zx279133-zte_g7615v2-mt76-squashfs-sysupgrade.bin`（`启动-3` 会复制成 `05-传输\www\sysupgrade.bin`） |
| 第 7 节生成的 `env_A_tftp_initramfs.bin` / `env_B_flash_boot.bin` | `01-固件\env\` 目录（`启动-3` 会复制成 `env_A.bin` / `env_B.bin`） |

文件名以你 Release 里的实际名称为准；核心只有一条：**`启动-2` 要发给 U-Boot 的 `zwrt.itb` 必须是我们这次的 `-mod.itb`**。

### 4.2 起三个服务（各开一个 PowerShell 窗口，保持运行）

```powershell
cd E:\flash\G7615v2\02-工具          # 换成你的实际路径
powershell -ExecutionPolicy Bypass -File .\0-自检.ps1        # 可选：核对工具包文件完整性
powershell -ExecutionPolicy Bypass -File .\启动-1_备份接收服务.ps1   # TCP 9000，备份上传
powershell -ExecutionPolicy Bypass -File .\启动-2_TFTP服务.ps1      # UDP 69，TFTP
powershell -ExecutionPolicy Bypass -File .\启动-3_HTTP文件服务.ps1   # TCP 9001，文件下发
```

| 服务 | 端口 | 方向 | 日志（看它判断成功） |
|---|---|---|---|
| `backup_server.py` | TCP 9000 | 光猫 → PC | 窗口打印 `OK <name> <bytes>` |
| `tftp_srv.py` | UDP **69** | PC → U-Boot | `05-传输\tftp\tftp.log` |
| `filesrv.py` | TCP 9001 | PC → 光猫 | `05-传输\www\filesrv.log` |

不用工具包也可以自己搭：TFTP 根目录放一个把 `-mod.itb` 改名成 `zwrt.itb` 的文件，HTTP 用 `python -m http.server 9001 --directory <目录>`，备份接收用能收 HTTP PUT 的任意服务。但工具包的三个脚本与下面的命令完全配套，建议直接用。

---

## 5. 阶段一：开永久 Telnet

> `zteOnu` 的运行会 **恢复出厂设置**（`step [0] reset factory`），第 0.2 节抄的东西先确认都在手里。

```powershell
cd E:\flash\G7615v2\02-工具
.\zteOnu.exe -i 192.168.1.1 -m 00:07:29:55:35:57 --telnet
```

成功输出关键行：

```
step [0] reset factory: ok
step [4] enter factory mode: ok
Permanent Telnet saved
user: root, pass: Zte521
telnetd restarted, verifying permanent telnet..
permanent telnet verified after in-place restart
```

说明：

- `--telnet` 是**原地重启 telnetd，不重启设备**；永久 telnet 已写入原厂配置。
- telnet 账号 `root` / 密码 `Zte521`，端口 23。
- 验证连通：

```powershell
# 用工具包里的 tz.py（处理 telnet IAC 协商），或 PuTTY 选 Telnet 手动连
python .\tz.py --host 192.168.1.1 --user root --pass Zte521 --timeout 20 "cat /proc/mtd | head -5"
```

如果 `zteOnu` 失败：确认 PC 静态 IP 是 `192.168.1.169`、MAC 已是 `00:07:29:55:35:57`、网线在 LAN3、能 `ping 192.168.1.1`、防火墙允许 `zteOnu.exe`。**此阶段没动 flash，重试或断电重启设备即回原厂。**

---

## 6. 阶段二：全分区备份

**这是唯一的回退底牌，备份没做完、没核对完，绝对不要往下走。**

### 6.1 看原厂分区表

在设备 telnet 里：

```sh
cat /proc/mtd
```

本机原厂布局（mtd0 = 整片 256 MiB，mtd1~mtd13 是子分区）：

| 节点 | 名称 | 大小 | 备份文件名 |
|---|---|---|---|
| mtd0 | whole flash | 268,435,456 | `mtd0_whole_flash.bin` |
| mtd1 | u-boot | 3 MiB | `mtd1_u-boot.bin` |
| mtd2 | others | 2 MiB | `mtd2_others.bin` |
| mtd3 | parameter tags | 2 MiB | `mtd3_parameter_tags.bin` |
| mtd4 | wlan | 2 MiB | `mtd4_wlan.bin` |
| mtd5 | usercfg | 8 MiB | `mtd5_usercfg.bin` |
| mtd6 | framework | 16 MiB | `mtd6_framework.bin` |
| mtd7 | framework1 | 16 MiB | `mtd7_framework1.bin` |
| mtd8 | dbus | 6 MiB | `mtd8_dbus.bin` |
| mtd9 | kernel1 | 48 MiB | `mtd9_kernel1.bin` |
| mtd10 | kernel2 | 48 MiB | `mtd10_kernel2.bin` |
| mtd11 | plugin_data | 104 MiB | `mtd11_plugin_data.bin` |
| mtd12 | rootfs1 | 44,433,408 B | `mtd12_rootfs1.bin` |
| mtd13 | rootfs2 | 40 MiB | `mtd13_rootfs2.bin` |

> 你机器的 `/proc/mtd` 行数、大小与上表不一致 → 版本不同，**立即停手**，不要套用本教程。

### 6.2 备份命令（设备 telnet 里执行，PC 9000 服务必须在跑）

原厂自带 `curl 7.59.0`，用 `-T -` 把 `cat /dev/mtdX` 的流 POST 到 PC：

```sh
# 先验证通道：应能看到 PC 9000 窗口打印 OK test_upload.txt ...
cat /proc/mtd | curl -s -T - http://192.168.1.169:9000/test_upload.txt

# 小分区（mtd1 ~ mtd8）
for x in "1 u-boot" "2 others" "3 parameter_tags" "4 wlan" "5 usercfg" "6 framework" "7 framework1" "8 dbus"; do
  set -- $x; n=$1; nm=$2
  cat /dev/mtd$n | curl -s --max-time 300 -T - "http://192.168.1.169:9000/mtd${n}_${nm}.bin"
done

# 大分区（逐个跑，超时放宽；mtd11 最大 104 MiB）
cat /dev/mtd9  | curl -s --max-time 300 -T - http://192.168.1.169:9000/mtd9_kernel1.bin
cat /dev/mtd10 | curl -s --max-time 300 -T - http://192.168.1.169:9000/mtd10_kernel2.bin
cat /dev/mtd11 | curl -s --max-time 600 -T - http://192.168.1.169:9000/mtd11_plugin_data.bin
cat /dev/mtd12 | curl -s --max-time 300 -T - http://192.168.1.169:9000/mtd12_rootfs1.bin
cat /dev/mtd13 | curl -s --max-time 300 -T - http://192.168.1.169:9000/mtd13_rootfs2.bin

# 整片 256 MiB（最重要，900 秒超时）
cat /dev/mtd0 | curl -s --max-time 900 -T - http://192.168.1.169:9000/mtd0_whole_flash.bin
```

备份落在工具包 `03-备份\` 目录。

### 6.3 核对（任一条不符就停）

1. **大小**：`mtd0_whole_flash.bin` 必须是 **268,435,456 字节**；各分卷大小与 6.1 表一致；
2. **MD5 对账**：设备上随机挑分区算（如 `md5sum /dev/mtd3 /dev/mtd4`），与 PC 上 `Get-FileHash .\03-备份\mtd3_parameter_tags.bin -Algorithm MD5` 一致；
3. **整片自检**：PC 上用本仓库脚本只读解析整片里的 env 块（应打印 `CRC32 ... OK` 和 16 个键）：

```powershell
python <本仓库>\scripts\make_env.py --src E:\flash\G7615v2\03-备份\mtd0_whole_flash.bin --show
```

4. 把整片里 `0x280000` 起这 128 KiB 的 env 块单独存一份，命名 `env_cur_from_device.bin`（第 7、14 节都要用）：

```powershell
python -c "d=open(r'E:\flash\G7615v2\03-备份\mtd0_whole_flash.bin','rb').read()[0x280000:0x2a0000]; open(r'E:\flash\G7615v2\03-备份\env_cur_from_device.bin','wb').write(d); print(len(d))"
```

5. 把 `mtd0_whole_flash.bin`、`env_cur_from_device.bin` 与分卷复制到**网盘/移动硬盘再存一份**。

---

## 7. 阶段三：生成 env_A / env_B 与可写内存版

### 7.1 生成 env_A / env_B（用你自己机器的备份）

**不要照抄别人现成的 env 文件**（里面的 `ethaddr`、`fdtcontroladdr`、`versioninfo` 等来自各自机器）。用本仓库 `scripts/make_env.py` 从第 6 节自己的备份重新生成：

```powershell
# 直接吃整片备份（自动截 0x280000 起的 128 KiB），serverip 默认 192.168.1.169
python <本仓库>\scripts\make_env.py --src E:\flash\G7615v2\03-备份\mtd0_whole_flash.bin --out E:\flash\G7615v2\01-固件\env
```

参数说明：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--src` | 必填 | 原厂 env 块（131072 字节）或整片/分区备份（自动/手动 `--offset` 截取） |
| `--out` | `./env` | 输出目录；工具包配套用 `01-固件\env`（`启动-3` 会复制成 `www\env_A.bin`、`www\env_B.bin`） |
| `--serverip` | `192.168.1.169` | **刷机 PC 的静态 IP**；如果你改了 PC 静态 IP，这里必须一致 |
| `--ipaddr` | `192.168.1.1` | U-Boot 自身的 IP，保持默认即可 |
| `--show` | — | 只解析打印，不写文件 |

脚本会做：校验源 env 的 CRC32 → 保留原键序 → 只改下表几个键 → 重新计算 CRC32 → 自检（CRC、尾部零填充、能解析回来）→ 打印每个文件的 md5/sha256。

| 键 | 原厂 | env_A（TFTP 引导内存版） | env_B（终态，flash 启动） |
|---|---|---|---|
| `bootcmd` | `zxboot` | `tftpboot 0x88000000 zwrt.itb; bootm 0x88000000#config-1` | `mtd read kernel 0x88000000; bootm 0x88000000#config-1` |
| `initrd_high` | 无 | `0x8f800000` | `0x8f800000` |
| `serverip` | `192.168.1.100` | `192.168.1.169`（PC 实际 IP） | 同左（终态用不到） |
| `ipaddr` | `192.168.1.1` | `192.168.1.1` | `192.168.1.1` |
| `mtdparts` | 原厂 14 个子分区 | 保持原厂（U-Boot 引导时不解析它） | ZWRT 布局（见文末分区对照） |

> 参考：用实测机电厂备份 + 默认 `serverip=192.168.1.169` 生成，env_A md5 = `ca23f03606dafd46a623694733e2ab42`，env_B md5 = `b0d1feb291a4594d2ef3edb06386e3fb`。**你的机器若不同，以脚本输出为准**；一致性判据只有一个——写进 flash 后读回 md5 与生成的 env 文件相同。

### 7.2 确认 `-mod.itb` 可用（可选重现）

Release 里的 `*-initramfs-mod.itb` 已由 `.github/workflows/build.yml` 自动用 `scripts/fit_patch.py` 产出并自检。想自己复核：

```powershell
# 校验 FIT 内所有子镜像（kernel/initrd/fdt）hash 全部通过
python <本仓库>\scripts\fit_patch.py --check <Release>\zwrt-zte-zx279133-zte_g7615v2-mt76-initramfs-mod.itb
```

原理一句话：把 initramfs 的 DTB 里唯一的 `read-only\0` **等长**替换成 `read-onlX\0`，按原算法重算 `fdt-1` 的 `hash-1`（crc32）与 `hash-2`（sha1）。只改内存版，flash 正式系统仍保持只读保护。上游 DTB 结构变化（`read-only` 不再是 1 处）时脚本会直接失败，不会静默产出坏包。

### 7.3 把文件摆到工具包位置

确认以下四处已就位（同名替换即可）：

- `01-固件\zwrt-zte-zx279133-zte_g7615v2-mt76-initramfs-mod.itb` ← 本仓库 Release 的 `-mod.itb`
- `01-固件\zwrt-zte-zx279133-zte_g7615v2-mt76-squashfs-sysupgrade.bin` ← 本仓库 Release 的 sysupgrade
- `01-固件\env\env_A_tftp_initramfs.bin`、`env_B_flash_boot.bin` ← 7.1 生成
- `05-传输\www\nand_p.bin` ← 工具包自带（md5 `55bad538f3bc82cec56dc67a494095ee`）

`启动-3_HTTP文件服务.ps1` 会把 env 和 sysupgrade 复制成 `05-传输\www\env_A.bin`、`env_B.bin`、`sysupgrade.bin`（如已启动过服务，重启一下该窗口让其重新归集）。

---

## 8. 阶段四：原厂系统里写 env_A

以下命令在**设备 telnet** 里执行，PC 侧 9001 服务必须在跑。

### 8.1 上传 `nand_p.bin` 与 `env_A.bin`

```sh
cd /tmp
curl -s -o /tmp/nand_p.bin http://192.168.1.169:9001/nand_p.bin
curl -s -o /tmp/env_A.bin  http://192.168.1.169:9001/env_A.bin
chmod +x /tmp/nand_p.bin
md5sum /tmp/nand_p.bin /tmp/env_A.bin
```

核对：

- `/tmp/nand_p.bin` md5 必须是 `55bad538f3bc82cec56dc67a494095ee`；
- `/tmp/env_A.bin` md5 必须等于 7.1 脚本打印的 `env_A_tftp_initramfs.bin` md5，且文件大小 `131072`。

### 8.2 写前三块留档

```sh
# 每块 128 KiB。skip=0 是 u-boot 块首，skip=20 是 env 块，skip=19/21 是 env 的两个邻块
dd if=/dev/mtd0 bs=131072 skip=0  count=1 2>/dev/null | md5sum
dd if=/dev/mtd0 bs=131072 skip=19 count=1 2>/dev/null | md5sum
dd if=/dev/mtd0 bs=131072 skip=20 count=1 2>/dev/null | md5sum
dd if=/dev/mtd0 bs=131072 skip=21 count=1 2>/dev/null | md5sum
```

把四个 md5 抄下来/截屏：`skip=0` 与 `skip=19/21` 后面要用来证明「没动到别的块」；`skip=20` 应等于 `env_cur_from_device.bin` 的 md5。

### 8.3 擦 + 写 + 读回（只碰 `0x280000` 这 128 KiB）

```sh
/tmp/nand_p.bin kerase /dev/mtd0 0x280000 0x20000
/tmp/nand_p.bin kwrite /dev/mtd0 0x280000 0x20000 /tmp/env_A.bin
/tmp/nand_p.bin kread  /dev/mtd0 0x280000 0x20000 /tmp/env_check.bin

md5sum /tmp/env_check.bin /tmp/env_A.bin      # 两者必须相同
dd if=/dev/mtd0 bs=131072 skip=0  count=1 2>/dev/null | md5sum   # 必须与 8.2 的 skip=0 相同
dd if=/dev/mtd0 bs=131072 skip=19 count=1 2>/dev/null | md5sum   # 必须与 8.2 相同
dd if=/dev/mtd0 bs=131072 skip=21 count=1 2>/dev/null | md5sum   # 必须与 8.2 相同
```

判据：`kwrite` 返回 0；读回 md5 == env_A md5；块 0、19、21 的 md5 完全没变。

> 注意：
> - `nand_p.bin` 的偏移/长度参数是**十六进制字节数**：`0x280000`、`0x20000`；
> - **不要**用 `mtd_debug`（只有 info/read，没有擦写）；**不要**用原厂 `nand`（被 `issafemode` 拦截，直接失败/空操作）；
> - 原厂 `saveenv` 不要执行（写 env_A 就是唯一一次 env 改动）。

---

## 9. 阶段五：断电重启 → TFTP 进内存版

1. 确认 PC 侧 TFTP 服务在跑（窗口有 `TFTP server listening on 0.0.0.0:69 ... state=initramfs`）；
2. **手动拔掉光猫电源，等 5 秒再插上**（上电期间不要按复位键）；
3. 看 TFTP 日志 `05-传输\tftp\tftp.log`，应出现：

```
RRQ from 192.168.1.1:1399 file=zwrt.itb mode=octet state=initramfs -> ...initramfs-mod.itb
  size=19751592 opts=[('timeout','5'),('blksize','1468')]
  transfer OK in 6.8s (2847 KB/s)
```

4. 等 30~60 秒，内存版起来后 22/80 端口通，root 免密：

```powershell
ssh -o StrictHostKeyChecking=no root@192.168.1.1 "uname -a; uptime"
```

5. **PC 的 IP 可能会变**：内存版自带 dnsmasq，原先的静态 `192.168.1.169` 可能被 DHCP 换成 `192.168.1.188` 之类。后面下发文件用 `ipconfig` 查到的**当前 IP**（或在设备上 `ip neigh show dev br-lan` 看 PC 的地址）。

### 9.1 进内存版后先核对（都在设备 SSH 里执行）

```sh
uname -a                                  # Linux ZWRT ... aarch64 GNU/Linux
cat /tmp/sysinfo/board_name               # zte,g7615v2
cat /tmp/sysinfo/model                    # ZTE ZXHN G7615V2（或类似）
cat /proc/mtd                             # 9 个分区：u-boot / others / parameter tags / wlan / usercfg / preplugin / kernel / ubi / bbt_reserved
cat /proc/mtd | head -3                   # 所有分区 flags=0x400（可写）
# 补丁生效证据：DTB 里 u-boot 分区节点属性是 read-onlX 而不是 read-only
find /sys/firmware/devicetree/base -name "read-onlX" 2>/dev/null

for t in flash_erase nandwrite nanddump ubidetach ubiformat sysupgrade wget curl md5sum; do command -v $t || echo MISSING $t; done
df -h /tmp                                # tmpfs 足够放 ~21 MB 的 sysupgrade
```

没进内存版：先看 TFTP 日志有没有 RRQ；没有 → 网线/端口/防火墙 UDP 69；有 RRQ 但传失败 → 拔电重试。
**此阶段只改了 `mtd0 @ 0x280000` 的 env，kernel/rootfs/校准区全部原样，每次断电都会再走 TFTP，可无限重试。**

---

## 10. 阶段六：内存版写 env_B + sysupgrade 落盘

命令在 `root@192.168.1.1` 的 SSH 里执行。`<PC_IP>` 换成第 9 步查到的 PC 当前 IP（例如 `192.168.1.188`）。

### 10.1 下文件并校验

```sh
cd /tmp
wget -O /tmp/env_B.bin http://<PC_IP>:9001/env_B.bin ; echo rc=$?
wget -O /tmp/sysupgrade.bin http://<PC_IP>:9001/sysupgrade.bin ; echo rc=$?
ls -l /tmp/env_B.bin /tmp/sysupgrade.bin
md5sum /tmp/env_B.bin /tmp/sysupgrade.bin
```

核对：

- `/tmp/env_B.bin`：131072 字节，md5 等于 7.1 脚本打印的 `env_B_flash_boot.bin` md5；
- `/tmp/sysupgrade.bin`：md5/sha256 等于 Release `SHA256SUMS.txt` 里对应 `*-squashfs-sysupgrade.bin` 的值；
- 固件 tar 完整性自检：

```sh
sysupgrade -T /tmp/sysupgrade.bin ; echo test_rc=$?      # rc=0
```

### 10.2 写 env_B（终态：从 flash 启动）

```sh
# 写前：当前 env 块应该还是 env_A
dd if=/dev/mtd0 bs=131072 skip=20 count=1 2>/dev/null | md5sum   # 应 == env_A 的 md5

flash_erase /dev/mtd0 0x280000 1        # 第二参数是【字节偏移 0x280000】，不是块号 20！
dd if=/dev/mtd0 bs=131072 skip=20 count=1 2>/dev/null | md5sum   # 擦后应全 FF：41d2e2c0c0edfccf76fa1c3e38bc1cf2

nandwrite -s 0x280000 -p /dev/mtd0 /tmp/env_B.bin ; echo nandwrite_rc=$?   # rc=0
dd if=/dev/mtd0 bs=131072 skip=20 count=1 2>/dev/null | md5sum   # 应 == env_B 的 md5

nanddump -s 0x280000 -l 0x20000 -f /tmp/env_chk.bin /dev/mtd0
md5sum /tmp/env_chk.bin                                          # 同 env_B 的 md5

# 邻块与 u-boot 必须没动（与第 8.2 步记录对比）
dd if=/dev/mtd0 bs=131072 skip=19 count=1 2>/dev/null | md5sum   # 全 FF
dd if=/dev/mtd0 bs=131072 skip=21 count=1 2>/dev/null | md5sum   # 全 FF
dd if=/dev/mtd0 bs=131072 skip=0  count=1 2>/dev/null | md5sum   # 与 8.2 的 skip=0 一致
```

> 若 `flash_erase --help` 在你这个版本里显示的不是 offset 语义，**立即停手**，先小范围验证参数含义再继续。

### 10.3 sysupgrade（写入 kernel + ubi）

```sh
sysupgrade -n -v /tmp/sysupgrade.bin
```

- `-n`：不保留旧配置，**首次刷必须带**；
- 输出类似：

```
verifying sysupgrade tar file integrity
… upgrade: Commencing upgrade. Closing all shell sessions.
Command failed: ubus call system sysupgrade { … } (Connection failed)
```

**`Connection failed` 是正常现象**：stage2 已接管、开始写 flash 并关服务，SSH 断连而已，不是刷写失败；
- 之后设备约 1 分钟内写完并**自己重启**（实测断连到恢复约 28 秒）。等 60~120 秒，PC 上 `ping 192.168.1.1`、22/80 端口通、`ssh root@192.168.1.1` 能进。

---

## 11. 刷后验收与初始设置

### 11.1 系统验收

| 检查 | 命令 | 期望 |
|---|---|---|
| 内核/主机 | `uname -a` | `Linux ZWRT 7.3.x … aarch64 GNU/Linux`（随构建版本） |
| cmdline | `cat /proc/cmdline` | `rootfstype=squashfs ro rootwait`，**不应再有** `root=/dev/mtdblock12` / `jffs2` |
| 板型 | `cat /tmp/sysinfo/board_name` | `zte,g7615v2` |
| 分区 | `cat /proc/mtd` | `kernel` 16m@0x1700000、`ubi` 216m@0x2700000 等 9 个分区 |
| 根文件系统 | `mount \| grep overlay`、`df -h /overlay` | `/rom` squashfs + `/overlay` ubifs，可用约 80 MB |
| 无线 | `iw dev` / LuCI 无线页 | `phy0-ap0`(2.4G) 与 `phy1-ap0`(5G) 都 UP；日志里 `zte-wlan-caldata` 提取校准成功 |
| 重启行为 | 拔电重启 2~3 次 | 每次直接进 ZWRT，不碰 TFTP、不回原厂 |
| PassWall | `ls /etc/init.d/passwall /etc/config/passwall`、`apk list --installed 2>/dev/null \| grep -E 'passwall\|xray-core'` | 都在（内置 PassWall + xray-core） |
| 面板灯 | `ls /sys/class/leds/`；`echo 0 > /sys/class/leds/green:power/brightness`、`echo 0 > /sys/class/leds/green:wlan/brightness` | 依次是 `green:power`(电源) `green:fiber`(光纤接入，PWM 通道 3) `green:wlan`(无线) `green:internet`(宽带) `green:phone`(电话) `red:los`(光信号) `green:wps`(WPS) `green:storage`(存储) `green:lan1`(2.5G) `green:lan2~4`(iTV/千兆口3/千兆口4)；灭 `green:power` 应灭「电源」位，灭 `green:wlan` 应灭「无线」位，灭 `green:fiber` 应灭「光纤接入」位（v1.0.11 修正了上游接反的两路 GPIO、`green:wps` 的线号以及两处名称，v1.0.12 补上 PWM 驱动的「光纤接入」灯）。13 盏里只有第 5 盏「光下联」由 FTTR 芯片硬件直连、不受软件控制 |

### 11.2 第一次进系统必做

```sh
# 1. 设 root 密码（默认空密码，务必改）
passwd

# 2. 看固件版本/内置组件
cat /etc/openwrt_release
# 代理与反代服务：
ls /etc/init.d/passwall /etc/config/passwall /etc/init.d/mdns /usr/bin/mdns /usr/sbin/wg-client
wg show wg0
```

- **LuCI**：浏览器 `http://192.168.1.1`（用户 root + 你刚设的密码）；
- **Mdns**（v1.0.19 起替代 Lucky）：LuCI 菜单 **服务 → Mdns** 是轻量面板（服务开关、后台端口、运行状态、一键打开面板）；业务配置（DDNS 记录 / 反向代理规则 / ACME 证书）都在 Mdns 自己的后台里做，默认监听 `:8888`，账号 `666`/`666`（首次务必改）。服务由 procd 托管（`/etc/init.d/mdns`），配置文件 `/etc/mdns/mdns.json`（目录 0700、文件 0600），开关在 `/etc/config/mdns`；反代规则默认监听 `:9999`，启用后会自动写 fw4 放行（UCI 规则名 `mdns-auto-<端口>`），不需要手工开端口。注意 v1.0.19 起固件里**不再有 Lucky**，升级前导出的 Lucky 配置不能直接迁移，DDNS/反代/证书要在 Mdns 里重建；
- **WireGuard 服务端**（v1.0.18 起）：首启自动建 `wg0`（`192.168.9.1/24`、UDP `51820`、`auto=1`），密钥在 `/etc/wireguard/`，防火墙已加 `wg` zone 与 WAN UDP 放行。加设备用 `wg-client <名称> 你的域名`（缺 `qrencode` 时打印纯文本配置），生成的 `.conf` 在 `/etc/wireguard/clients/`。验收：`wg show wg0` 有 `listening port: 51820`、`uci show network | grep wireguard` 有 `wg0` + peer。本机若是二级路由，还要在**上游路由器**上把 UDP 51820 映射到本机 WAN IP；出口 IP 会变就用 Mdns 的 DDNS 把域名解析到自己身上。
- **PassWall**：v1.0.10 起代理换成 PassWall（LuCI「服务 → PassWall」，内置 xray-core 核心 + v2ray-geoip/geosite 规则库）。`/etc/config/passwall` 默认 `enabled=0` 不随系统自启，面板里配好节点后再启用（或 `uci set passwall.@global[0].enabled=1 && uci commit passwall && /etc/init.d/passwall restart`）。本固件只内置 PassWall，**没有 dae / sing-box / WOL / UPnP / DDNS**；需要 DDNS/反代交给 Mdns，端口映射交给主路由。
- 查看 PassWall 状态：`logread | grep -i passwall`、`/etc/init.d/passwall status`（启用后）。

---

## 12. 上线：PON、VLAN 与 Wi-Fi

1. 把 **PON 光纤**插回光猫；
2. LuCI 里配 **LOID + 密码**（0.2 节抄的），等 PON 注册成功（`pon` 状态/光功率页面）；
3. 按原 VLAN 配 WAN：
   - 桥接模式：保持桥接，让 x86 主路由继续 PPPoE 拨号；
   - 路由模式：填 PPPoE 账号密码；
4. 核对光功率：接收光功率大约 `-8 ~ -27 dBm` 为正常；
5. 设置 Wi-Fi 名称/密码、信道与频宽。

> PON 与无线校准数据来自原机的 `parameter tags` / `wlan` / `usercfg`，本流程没有擦写它们（前 23 MiB 在原厂与 ZWRT 布局里位置相同），**不需要重新标定光电/射频**。

---

## 13. 日常升级与配置备份

- **日常升级只刷 `*-squashfs-sysupgrade.bin`**（LuCI「系统 → 备份/升级」上传，或 SSH `sysupgrade`）。不要拿 `initramfs` 当正式固件刷。
- **保留配置**升级：`sysupgrade /tmp/sysupgrade.bin`（不带 `-n`）；跨大版本/首次换本仓库固件用 `-n` 更稳，刷前先 LuCI 导出配置备份或手工备份 `/etc/mdns/`、`/etc/config/mdns`、`/etc/config/passwall`、`/etc/wireguard/`。
- 本仓库每次 Release 都带 `SHA256SUMS.txt`；校验后再刷。

---

## 14. 回退原厂

如实说：**没有一键回原厂**。终态固件的 DTB 把 `mtd0` 标成只读，系统内写不了 env；回退靠第 6 节的整片备份：

1. 整片 `mtd0_whole_flash.bin`（256 MiB，含原厂 u-boot / env / 全部分区）原样来自你的机器，写回即回原厂；
2. 手段：TTL 进 U-Boot 把 env 改回原厂 `bootcmd=zxboot` 与原厂 `mtdparts`，再用内存版/恢复环境写回原厂分区；或拆下 SPI-NAND 用编程器直写 `mtd0_whole_flash.bin`；
3. 所以第 6 节的整片备份 + `env_cur_from_device.bin` **必须存两份以上**（本机 + 网盘），且不要上传公开 GitHub（含本机 SN/MAC/校准/宽带配置）。

---

## 15. 红线清单

| 操作 | 后果 |
|---|---|
| 擦/写 `mtd0` 中除 `0x280000` 这一块以外的任何块（`0x0–0x280000` 代码区、`0x2A0000` 以后） | U-Boot/SecBoot 验签失败 → **上电无响应，只能拆焊编程器救** |
| 擦写前 23 MiB 里的 `parameter tags` / `wlan` / `usercfg` | 光与无线校准丢失：PON 不上线、Wi-Fi 异常 |
| 擦写 `0xff00000` 起 1 MiB 的 `bbt_reserved` | 坏块表丢失，NAND 报废 |
| `flash_erase` 把起始参数当块号传（写 `20`） | 这台机器参数是**字节偏移**，必须 `0x280000`；执行前 `flash_erase --help` 核对 |
| 用原厂 `nand` / `mtd_debug` 去擦写 env | 被 `issafemode` 拦或没有写功能；原厂阶段只用 `nand_p.bin` |
| env_A/env_B 用别人的文件不重新生成 | 键值来自别的机器，且 `serverip` 对不上 TFTP 拉不下来 |
| 没备份完就写 flash | 失去唯一回退底牌 |
| 联通版/移动版/其他软件版本直接套用本指南 | 分区错位，可能刷坏 |
| 不进第 9 节内存版核对就直接写 env_B | 没确认 `flags=0x400`、`read-onlX` 就动手，失败无从回退 |

---

## 16. 故障排查（按阶段）

失败能不能救，取决于 flash 被动到了哪一步。**越靠前越安全，前 4 个阶段都没动 kernel/rootfs，可反复重试。**

### 16.1 阶段一之前：进不去原厂后台 / zteOnu 失败

- 没动任何 flash，重启设备即回原厂。
- 排查：PC 静态 IP 是否 `.169`；网卡 MAC 是否已改 `00:07:29:55:35:57`；网线是否 LAN3；`ping 192.168.1.1`；防火墙放行 `zteOnu.exe`；关闭 Wi-Fi。

### 16.2 阶段二：备份没做完 / 校验对不上

- 备份失败不损伤设备：检查 9000 服务窗口、`curl -T -` 通道、防火墙；重新跑。
- 大小不符/`/proc/mtd` 与 6.1 表对不上 → 停手（版本不同）。

### 16.3 阶段三/四：env_A 已写入但没进内存版

- 改动范围只有 `mtd0 @ 0x280000` 这 128 KiB，kernel/rootfs/校准区全部原样。
- 断电重启后 U-Boot 按 env_A 每次上电都会请求 TFTP，**可无限重试**。
- 想退回原厂：TTL 进 U-Boot 把 env 块写回 `env_cur_from_device.bin`，或编程器写回整片备份。

### 16.4 阶段五：TFTP 进不了内存版

| 现象 | 排查 |
|---|---|
| TFTP 日志无 RRQ | PC 网线/端口/防火墙 UDP 69；PC 是否还在 `192.168.x.x`；`env_A` 的 `serverip` 是否与 PC 实际 IP 一致（改了 PC IP 就要用 `--serverip` 重生成 env_A 重写） |
| 有 RRQ 但传输失败/超时 | 防火墙 UDP 69；换网线/网口；拔电重试 |
| 传完仍起不来 | 确认发出去的是 `-mod.itb`（`zwrt.itb` 映射）；等 60 秒；`ssh root@192.168.1.1` 看 22 端口 |
| 进去了但 `read-onlX` 不存在 | 发错文件（发成原版 initramfs）；确认 TFTP 根里的 `zwrt.itb` 是 Release 的 `-mod.itb` |

### 16.5 阶段六：env_B 已写 / sysupgrade 中断

- **env_B 写错或要重来**：只要 TFTP 引导链路还在（env_A 还在 flash），断电重进内存版，重新 `flash_erase + nandwrite` 写正确 env_B。
- **sysupgrade 中途断电/报错**：`kernel`/`ubi` 被部分覆盖，正式系统起不来：
  - env_A 还在 → 可重新走阶段五 TFTP 进内存版，再跑一次 `sysupgrade -n`；
  - env_B 已写、env_A 被覆盖 → TFTP 引导链断了，**必须 TTL 接串口**，在 U-Boot 命令行手动 `tftpboot 0x88000000 zwrt.itb; bootm 0x88000000#config-1` 引导内存版，再修复或重刷。
- `sysupgrade` 报 `Connection failed` **不是失败**（见 10.3），等 1~2 分钟看是否自动重启。

### 16.6 起不来：软砖 / 硬砖判定

| 类型 | 特征 | 抢救方式 |
|---|---|---|
| **软砖** | 上电 U-Boot 有响应（串口有日志），只是 kernel 起不来、网口不通 | TTL 接 `ttyAMA0,115200n8`，U-Boot 命令行改 `bootcmd` 走 TFTP 引导内存版，进系统后重刷或回写备份 |
| **硬砖（验签失败）** | 上电无串口日志、网口完全无响应 | U-Boot 代码区已坏，**只能拆焊 SPI-NAND 用编程器写回 `mtd0_whole_flash.bin`** |

触发硬砖的唯一情形：擦/写了 `mtd0` 里 `0x280000` 以外的块（代码区 `0x0–0x280000`）。

### 16.7 抢救物资（强烈建议提前备）

- **3.3V USB-TTL 串口线**（CH340/CP2102 均可，**3.3V 电平，不要接 VCC**，只接 TX↔RX、GND↔GND）：串口参数 `115200 8N1`，控制台 `ttyAMA0`。板子上是测试点，公开资料未标注 V2 丝印位置，需拆机在 SoC/复位键附近找 `TX/RX/GND` 焊盘；部分批次 U-Boot 锁了串口输入，接上也未必能打断。
  - `bootdelay=1`，上电瞬间要连续敲回车/空格/Ctrl+C 才能进 U-Boot 命令行。
- **SPI-NAND 编程器**及对应座/夹：硬砖最后手段；先确认支持板上那颗 256 MiB NAND 的丝印型号（GD/华邦/美光等），NAND 不像 NOR 随便夹。
- 完整备份双份 + 另一台能上网设备/手机热点。

---

## 17. FAQ

**Q1：刷完重启/断电/按复位键，会不会退回原厂？**
不会。env_B 已改成 `mtd read kernel` 从 flash 启动，复位键/断电都还是 ZWRT；回原厂只能按第 14 节手工恢复。

**Q2：为什么 PC 要设成 `192.168.1.169` 并改 MAC？**
`00:07:29:55:35:57` 是中兴 webFac 接口校验用的客户端 MAC；`192.168.1.169` 是 env_A 里 U-Boot 的 `serverip`（TFTP 去这里拉镜像）。改了 PC 静态 IP 就要用 `--serverip` 重新生成 env_A 并重写。

**Q3：为什么进了内存版 PC IP 变成 192.168.1.188？**
内存版自带 dnsmasq，会给直连 PC 发 DHCP 租约，覆盖你原来的静态 IP；后续命令用 `ipconfig` 查到的当前 IP 即可。

**Q4：`flash_erase` 的 `0x280000` 是块号吗？**
不是。这台机器上它是**字节偏移**（第二参数），第三参数 `1` 才是块数（1 块 = 128 KiB）。执行前 `flash_erase --help` 确认语义。

**Q5：为什么不能用原厂 `nand` 或 `mtd_debug` 写 env？**
原厂 `nand` 的 `kerase/kwrite` 会检查 `issafemode`（要求 `/userconfig/nanddebug` 存在且 `/proc/zteinfo/factory/factorymode` 为 2），不满足直接失败/空操作；`mtd_debug` 只有 info/read。所以要用补丁版 `nand_p.bin`，且只在原厂 telnet 阶段使用。

**Q6：只备份 env 块行不行？**
不行。回退需要整片 `mtd0_whole_flash.bin`（原厂 uboot/rootfs/校准全在里面）。

**Q7：联通版/其他版本能刷吗？**
不要套用。本文针对电信版 `G7615V2-XE` 原厂 `V3.0.0P1T1` / U-Boot `V3.0.0P1N7` / `vid=77`。其他版本分区表可能不同。

**Q8：刷完 Wi-Fi 会不会没信号 / 要重新校准？**
不会，校准在 `wlan` 分区（mtd4），流程未动它。ZWRT 启动时 `mt7915e` 先打印 `eeprom load fail`，随后 `zte-wlan-caldata` 从 mtd3(wlan) 的 JFFS2 caldata 提取 4K EEPROM 即正常；这是正常日志顺序。

**Q9：这个固件里有什么？**
内置 PassWall（LuCI 面板 + xray-core 核心 + v2ray-geoip/geosite 规则库）、Mdns 0.1.19（DDNS/反代/ACME）、WireGuard 服务端（`wg0` + `wg-client`，手机笔记本连回家）、ZMesh 无线组网（`zmeshd` + LuCI 面板，可纳管 ZTE FTTR 从猫；机型自带的 prplmesh 已剔除）、Vantage 主题 + LuCI 仪表盘（OpenWrt 默认 Bootstrap 兜底）、fwupdate（更新源已指向 `18110512616/g7615v2-xe-zwrt`，不再查上游默认的 `cnjn/immortalwrt`）、ttyd、openssh-sftp-server、中文 LuCI；不内置 dae / sing-box / WOL / UPnP / DDNS / Lucky，也不带 Design 主题、CPU 性能调节、ZTE SQM 面板、磁盘管理、prplmesh。详见仓库 README。

**Q10：系统默认密码是什么？**
ZWRT 默认 root 空密码（SSH 免密）；**刷完第一件事 `passwd` 设置密码**，别把管理口暴露到公网。

---

## 18. 速查表（端口 / 文件 / env 键）

### 端口

| 端口 | 协议 | 谁开 | 用途 |
|---|---|---|---|
| 69 | UDP | PC | TFTP：U-Boot 拉 `zwrt.itb` |
| 9000 | TCP | PC | 备份接收（设备 `curl -T -` 上传） |
| 9001 | TCP | PC | 文件下发（设备下载 nand_p / env / sysupgrade） |
| 23 | TCP | 光猫原厂 | telnet（`root / Zte521`） |
| 22 / 80 | TCP | 内存版 / 正式系统 | SSH / LuCI |
| 8888 | TCP | 正式系统 | Mdns 管理面板（Vue3 内嵌前端） |
| 9999 | TCP | 正式系统 | Mdns 反向代理默认监听（启用规则后自动放行 fw4） |
| 51820 | UDP | 正式系统 | WireGuard 服务端（首启自动放行 WAN） |

### 关键文件

| 文件 | 来自 | 校验 |
|---|---|---|
| `zwrt-zte-zx279133-zte_g7615v2-mt76-initramfs-mod.itb` | 本仓库 Release | `SHA256SUMS.txt`；`fit_patch.py --check` |
| `zwrt-zte-zx279133-zte_g7615v2-mt76-squashfs-sysupgrade.bin` | 本仓库 Release | `SHA256SUMS.txt` |
| `env_A_tftp_initramfs.bin` / `env_B_flash_boot.bin` | `scripts/make_env.py` 生成 | 脚本打印 md5/sha256；写后读回对账 |
| `nand_p.bin` | mrhan 工具包 | md5 `55bad538f3bc82cec56dc67a494095ee` |
| `mtd0_whole_flash.bin` | 你机器备份 | 268,435,456 字节 + 分卷 MD5 对账 |
| `env_cur_from_device.bin` | 你机器备份 | 128 KiB；`make_env.py --show` CRC OK |

### 分区对照

原厂（256 MiB）：

```
256m@0x0 (whole flash)   3m@0x0 (u-boot)        2m@0x300000 (others)
2m@0x500000 (parameter tags)  2m@0x700000 (wlan)   8m@0x900000 (usercfg)
6m@0x1100000 (preplugin)  48m@0x1700000 (kernel1) 48m@0x4700000 (kernel2)
16m@0x7700000 (framework) 16m@0x8700000 (framework1) 104m@0x9700000 (plugin_data)
```

ZWRT（刷入后）：

```
3m@0x0 (u-boot)  2m@0x300000 (others)  2m@0x500000 (parameter tags)
2m@0x700000 (wlan)  8m@0x900000 (usercfg)  6m@0x1100000 (preplugin)
16m@0x1700000 (kernel)  216m@0x2700000 (ubi)  1m@0xff00000 (bbt_reserved)
```

> 两者前 23 MiB（到 `0x1700000` 之前）完全一致，这是校准/参数区安全的原因，也是修改 env（`mtd0 @0x280000`）能同时被两边识别的根本原因。

---

## 19. 致谢与工具来源

- **上游固件**：`fxfall/ZWRT`（G7615V2 板型与内核、GPL 系开源）。
- **免 TTL 刷机流程与实测数据**：`mrhan2011/G7615v2`（电信版真机实测、`nand_p.bin` 补丁方法、`zteOnu` 用法、三个 PC 端 Python 服务脚本与教程）。本指南在其实测基础上按本仓库固件与脚本重写，原教程的详细图文步骤见该仓库。
- **`zteOnu.exe`**：`Septrum101/zteOnu`（AGPL-3.0，再分发请附源码链接）。
- **`nand_p.bin`**：由原厂闭源 `nand` 改写而来，仅用于自有设备刷机；请从 mrhan 工具包获取，本仓库不收录。
- 本仓库原创部分：云编译工作流、`scripts/fit_patch.py`（校验加强版）、`scripts/make_env.py`（跨平台 env 生成）与本文档。

> 免责：刷机涉及引导层写入，红线操作失败可能导致设备变砖且无法远程恢复。请确认设备为自有、已完整备份，并自行承担风险。