# G7615V2-XE（电信版）刷 ZWRT 完整步骤

面向 **ZTE ZXHN G7615V2-XE 电信版**（HW V2.0 / 原厂 V3.0.0P1T1 / ZX279133 + MT7916AN / 256 MiB SPI-NAND）。
免拆机、免 TTL，三段式：**原厂 telnet 写 env_A → U-Boot 走 TFTP 引导内存版 → 内存版写 env_B + sysupgrade 落盘**。

实测来源（电信版真机 2026-01 批次，2026-12-19 通过，ZWRT 25.12-SNAPSHOT r0-15f21c4 / Linux 7.3.9）：
<https://github.com/mrhan2011/G7615v2>

> 本机替另一台机器刷机时，**env_A/env_B 必须用自己机器备份的 env 块重新生成**，不能照抄别人的 md5。

---

## 0. 开工前必抄清单（现网网关尤其重要）

`zteOnu` 的 `step [0] reset factory` 会**恢复出厂**，原厂后台里保存的宽带配置会被清空。刷之前把下面这些抄到手机备忘录/纸上：

| 项 | 从哪抄 | 丢了会怎样 |
|---|---|---|
| **LOID / 宽带识别码**（及密码） | 原厂后台「网络 → PON 设置」，或装维工单 | 光猫注册不上 OLT，**彻底断网**，得找电信重新报装 |
| VLAN（上网 / IPTV / VoIP 各自的 VLAN ID） | 后台「网络 → 宽带设置」 | 刷完 PPPoE 拨不出来 |
| PPPoE 宽带账号密码 | 你的 x86 主路由拨号配置里（不是光猫） | 桥接模式下不影响，但一并确认 |
| 超管账号 | `telecomadmin / nE7jA%5m`（电信公开默认） | 进不去后台 |
| 原厂 Wi-Fi 名称/密码 | 后台无线设置 | 无所谓，刷完重设 |

**断网预案**：刷机全程 30~60 分钟没网。提前准备好手机热点，或者确认家里有第二条链路。你是拿光猫当现网网关用的，这一步跳不过去。

---

## 1. 核对机器（不一致就停手）

原厂后台 `http://192.168.1.1:8080/start.ghtml`，「设备信息」里对上：

| 项 | 必须是 |
|---|---|
| 型号 | ZXHN **G7615V2-XE**（电信版） |
| 硬件版本 | **V2.0** |
| 软件版本 | **V3.0.0P1T1** |
| U-Boot | **V3.0.0P1N7** |
| 闪存 | 256 MiB SPI-NAND |
| env 里 `vid` | **77** |

联通版也是 `vid=77`，但**软件版本/U-Boot 版本不同就不要套用本流程**，分区可能错位。

---

## 2. PC 准备（Windows 10/11，管理员权限）

### 2.1 网线

PC 网口直连光猫 **LAN3**（LAN1~4 都行，教程实测用 LAN3）。**光猫不要插光纤**（要拔掉 PON 线，避免刷机期间反复注册）。

### 2.2 改网卡 MAC + 静态 IP（改前先记原值）

```powershell
# 记原值
Get-NetAdapter -Name "以太网" | Select-Object Name, MacAddress

# 中兴 webFac 要求客户端 MAC 必须是这个
Set-NetAdapterAdvancedProperty -Name "以太网" -RegistryKeyword "NetworkAddress" -RegistryValue "000729553557"
Restart-NetAdapter -Name "以太网"

# 必须是 .169：env_A 里的 serverip 写死了它
netsh interface ip set address "以太网" static 192.168.1.169 255.255.255.0
```

不要给以太网设网关；刷机期间别同时用 WLAN 访问 192.168.1.1（ARP/路由会打架）。

刷完恢复：

```powershell
Set-NetAdapterAdvancedProperty -Name "以太网" -RegistryKeyword "NetworkAddress" -RegistryValue ""
Restart-NetAdapter -Name "以太网"
netsh interface ip set address "以太网" dhcp
```

### 2.3 三个临时服务（各开一个 PowerShell 窗口，别关）

| 服务 | 端口 | 作用 |
|---|---|---|
| `backup_server.py` | TCP 9000 | 接设备 `curl -T -` 推上来的分区备份 |
| `tftp_srv.py` | **UDP 69** | 给 U-Boot 供 `zwrt.itb` → 映射到 `-mod.itb` |
| `filesrv.py` | TCP 9001 | 给设备下发 env_A/env_B/sysupgrade/nand_p |

首次启动防火墙弹窗要**允许 Python**（专用+公用）。

---

## 3. 阶段一：开永久 Telnet

```bat
cd /d <工具包>\02-工具
zteOnu.exe -i 192.168.1.1 -m 00:07:29:55:35:57 --telnet
```

成功输出关键行：

```
step [0] reset factory: ok            ← 注意：这里已经恢复出厂了
step [4] enter factory mode: ok
Permanent Telnet saved
user: root, pass: Zte521
telnetd restarted, verifying permanent telnet..
permanent telnet verified after in-place restart
```

`--telnet` 是**原地重启 telnetd，不重启设备**。之后 telnet `root / Zte521`，端口 23。

验证（`tz.py` 能处理 telnet IAC 协商）：

```powershell
python tz.py --host 192.168.1.1 --user root --pass Zte521 --timeout 20 "cat /proc/mtd | head -5"
```

---

## 4. 阶段二：全分区备份（唯一回退底牌）

### 4.1 先看分区表

telnet 里 `cat /proc/mtd`，本机原厂是 mtd0 = **整片 256 MiB**，mtd1~mtd13 是子分区：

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

### 4.2 备份命令（设备 telnet 里，PC 侧 9000 服务必须在跑）

原厂自带 curl 7.59.0，用 `-T -` 把 `cat /dev/mtdX` 的流推过去：

```sh
# 先用小文件验证通道
cat /proc/mtd | curl -s -T - http://192.168.1.169:9000/test_upload.txt

for x in "1 u-boot" "2 others" "3 parameter_tags" "4 wlan" "5 usercfg" "6 framework" "7 framework1" "8 dbus"; do
  set -- $x; n=$1; nm=$2
  cat /dev/mtd$n | curl -s --max-time 200 -T - "http://192.168.1.169:9000/mtd${n}_${nm}.bin"
done

# 整片（最重要，900 秒超时）
cat /dev/mtd0 | curl -s --max-time 900 -T - http://192.168.1.169:9000/mtd0_whole_flash.bin

# mtd9~mtd13、mtd11 同理，加大 --max-time
```

PC 侧每个文件落盘会打印字节数（`OK mtd11_plugin_data.bin 109051904`）。

### 4.3 核对（任一条不符就停）

1. 设备上 `md5sum /dev/mtd3 /dev/mtd4`，与 PC 上 `Get-FileHash .\03-备份\mtd3_parameter_tags.bin -Algorithm MD5` 对账；
2. 大小与 SHA256 逐项核对；
3. 在整片镜像里搜 `bootcmd=`，应**只在 `0x2800b9` 附近命中**，且 `0x280000` 块前 4 字节 CRC32 成立：
   ```
   stored crc=0x… calc crc(data[4:])=0x… match=True
   ```
   **CRC 不成立 / 命中位置不同 / mtd 数量与上表不符 → 版本不同，停止。**

同时把 `0x280000` 处那 128 KiB env 块单独存一份 `env_cur_from_device.bin`（后面生成 env_A/env_B 直接吃它）。

**没备份完，不要往下走任何一步。**

---

## 5. 阶段三：原厂系统里写 env_A

### 5.1 上传工具与 env

PC 侧 9001 服务在跑，设备 telnet 里：

```sh
cd /tmp
curl -s -o /tmp/nand_p.bin http://192.168.1.169:9001/nand_p.bin
curl -s -o /tmp/env_A.bin  http://192.168.1.169:9001/env_A.bin
chmod +x /tmp/nand_p.bin
md5sum /tmp/nand_p.bin /tmp/env_A.bin
```

### 5.2 写前三块留档

```sh
dd if=/dev/mtd0 bs=131072 skip=0  count=1 2>/dev/null | md5sum   # u-boot 块首
dd if=/dev/mtd0 bs=131072 skip=19 count=1 2>/dev/null | md5sum   # env 邻块（应全 FF）
dd if=/dev/mtd0 bs=131072 skip=21 count=1 2>/dev/null | md5sum   # 另一邻块（应全 FF）
```

### 5.3 擦+写+读回（只碰 0x280000 这 128 KiB）

```sh
/tmp/nand_p.bin kerase /dev/mtd0 0x280000 0x20000
/tmp/nand_p.bin kwrite /dev/mtd0 0x280000 0x20000 /tmp/env_A.bin
/tmp/nand_p.bin kread  /dev/mtd0 0x280000 0x20000 /tmp/env_check.bin
md5sum /tmp/env_check.bin /tmp/env_A.bin     # 两者必须相同
```

判据：`kwrite rc=0`；读回 md5 == env_A md5；块 0 与 19/21 的 md5 **完全没变**。

> 用 `nand_p.bin` 的 `kerase/kwrite`，**不要**用 `mtd_debug`（无 erase/write）、也**不要**用原厂 `nand`（被 safemode 拦）。偏移是十六进制 `0x280000`，长度 `0x20000`。

---

## 6. 阶段四：拔电重启 → TFTP 进内存版

1. 确认 PC 侧 **UDP 69 TFTP 服务在跑**，日志应出现 `TFTP server listening … state=initramfs`；
2. **手动拔光猫电源，等 5 秒再插上**（上电瞬间别按复位键）；
3. TFTP 日志应看到：
   ```
   RRQ from 192.168.1.1:1399 file=zwrt.itb mode=octet state=initramfs -> …initramfs-mod.itb
     size=19751592 opts=[('timeout','5'),('blksize','1468')]
     transfer OK in 6.8s (2847 KB/s)
   ```
4. 30~60 秒后起来，22/80 通，root 免密：
   ```powershell
   ssh -o StrictHostKeyChecking=no root@192.168.1.1 "uname -a; uptime"
   ```
5. **PC 的 IP 会变**：内存版自带 dnsmasq，静态 `.169` 会被 DHCP 换掉（实测变 `192.168.1.188`）。后面下发文件要用**当前 IP**（`ipconfig` 查，或设备上 `ip neigh show dev br-lan`）。

进内存版后核对：

```sh
uname -a                                    # Linux ZWRT 7.3.9 … aarch64
cat /proc/mtd                               # 9 个分区：u-boot/others/parameter tags/wlan/usercfg/preplugin/kernel/ubi/bbt_reserved
ls /sys/firmware/devicetree/base/.../partition@0/   # 必须有 read-onlX ← 补丁生效证据
for t in flash_erase nandwrite nanddump ubidetach ubiformat sysupgrade wget curl md5sum; do command -v $t || echo MISSING $t; done
df -h /tmp                                  # tmpfs 约 186.9 MB，够放 20.8 MB 的 sysupgrade
```

没进内存版：先看 TFTP 日志有没有 RRQ。没有 → 网线/端口/防火墙(UDP 69)；有 RRQ 但传失败 → 重插电源重试。**env_A 已在 flash，每次断电都会再走 TFTP，可无限重试，此阶段没动任何其他 flash 内容。**

---

## 7. 阶段五：写 env_B + sysupgrade 落盘

命令都在对 `root@192.168.1.1` 的 SSH 里执行（内存版 root 免密）。`<PC_IP>` 换成第 6 步查到的实际 IP。

### 7.1 下文件并校验

```sh
cd /tmp
wget -O /tmp/env_B.bin http://<PC_IP>:9001/env_B.bin
wget -O /tmp/sysupgrade.bin http://<PC_IP>:9001/sysupgrade.bin
md5sum /tmp/env_B.bin /tmp/sysupgrade.bin
cat /tmp/sysinfo/board_name        # zte,g7615v2
sysupgrade -T /tmp/sysupgrade.bin  # tar 完整性自检，rc=0
```

### 7.2 写 env_B（终态：从 flash 起 kernel + ubi）

```sh
dd if=/dev/mtd0 bs=131072 skip=20 count=1 2>/dev/null | md5sum   # 写前应 == env_A 的 md5

flash_erase /dev/mtd0 0x280000 1        # 第二参数是字节偏移 0x280000，不是块号 20
dd if=/dev/mtd0 bs=131072 skip=20 count=1 2>/dev/null | md5sum   # 擦后应全 FF（41d2e2c0…）

nandwrite -s 0x280000 -p /dev/mtd0 /tmp/env_B.bin ; echo rc=$?   # rc=0
dd if=/dev/mtd0 bs=131072 skip=20 count=1 2>/dev/null | md5sum   # 应 == env_B 的 md5
nanddump -s 0x280000 -l 0x20000 -f /tmp/env_chk.bin /dev/mtd0 && md5sum /tmp/env_chk.bin  # 同 env_B

# 邻块与 u-boot 必须没动
dd if=/dev/mtd0 bs=131072 skip=19 count=1 2>/dev/null | md5sum   # 全 FF
dd if=/dev/mtd0 bs=131072 skip=21 count=1 2>/dev/null | md5sum   # 全 FF
dd if=/dev/mtd0 bs=131072 skip=0  count=1 2>/dev/null | md5sum   # 与 5.2 记录一致
```

### 7.3 sysupgrade

```sh
sysupgrade -n -v /tmp/sysupgrade.bin
```

- `-n`：不保留旧配置，首次刷必须带；
- 输出里出现 `Command failed: ubus call system sysupgrade … (Connection failed)` 是**正常现象**：stage2 已经接管、开始写 flash 并关服务，SSH 断连而已；
- 之后设备约 1 分钟内写完自己重启（实测 14:57:54 断 → 14:58:22 恢复）。

等 60~120 秒，PC 侧 `ping 192.168.1.1` + 22/80 端口 + `ssh root@192.168.1.1` 验证。

---

## 8. 验收

| 检查 | 命令 | 期望 |
|---|---|---|
| 内核 | `uname -a` | `Linux ZWRT 7.3.9 … aarch64 GNU/Linux` |
| cmdline | `cat /proc/cmdline` | `rootfstype=squashfs ro rootwait` 等，无 `root=/dev/mtdblock12` |
| 分区 | `cat /proc/mtd` | kernel 在 `16m@0x1700000`、ubi 在 `216m@0x2700000` |
| 板型 | `cat /tmp/sysinfo/board_name` | `zte,g7615v2` |
| 重启行为 | 拔电重启 3 次 | 每次直接进 ZWRT，不碰 TFTP、不回原厂 |

---

## 9. 上线：配 PON 与 Wi-Fi

1. 插回光纤，LuCI 里配 **LOID + 密码**（第 0 步抄下来的那个），等注册成功（`pon` 状态）。
2. 按原来的 VLAN 配 WAN：桥接模式就保持桥接，让 x86 主路由继续 PPPoE 拨号；路由模式就填 PPPoE 账密。
3. 核对光功率（正常范围大约接收 `-8 ~ -27 dBm`）。
4. 开 Wi-Fi，信道/频宽按需。

**PON 与无线校准数据来自原机的 `parameter tags` / `wlan` / `usercfg`，本流程没擦它们**（前 23 MiB 在原厂和 ZWRT 布局里位置完全相同），所以**不需要重新标定光/射频**。

---

## 10. 回退

如实说：本流程**没有一键回原厂**。回退靠第 4 步的整片备份，需要在能写 flash 的环境里把原厂分区写回（内存版 initramfs 是最方便的载体），再恢复 `env_A` 前的原厂 env 块。所以第 4 步的 `mtd0_whole_flash.bin` + `env_cur_from_device.bin` 必须存两份以上（本机 + 网盘）。

---

## 11. 红线（写错一条就是不可逆）

| 操作 | 后果 |
|---|---|
| 擦/写 `mtd0` 里除 `0x280000` 外的任何块（`0x0–0x280000` 代码区、`0x2A0000` 以后） | **133s 验签失败 → 上电死砖，只能拆焊上编程器** |
| 擦写前 23 MiB 里的 `parameter tags` / `wlan` / `usercfg` | 光与无线校准丢失，PON 不上线、Wi-Fi 异常 |
| 擦写 `0xff00000` 起 1 MiB 的 `bbt_reserved` | 坏块表丢失，NAND 报废 |
| `flash_erase` 把起始参数当块号传（传 `20`） | 这台机器的参数是**字节偏移**，必须传 `0x280000`；执行前先 `flash_erase --help` 核对 |
| 没备份完就写 flash | 失去唯一回退底牌 |
| 联通/移动/其他软件版本直接套用本文 env_A/env_B | 分区错位 |
| 拿到 env_A/env_B 之前先 `saveenv` | 内存版有问题时回不了原厂 |

---

## 12. 刷机失败处置（按阶段分层）

失败能不能救，取决于 flash 被动到哪一步。**越靠后越难，前 4 步都没动 kernel/rootfs，可反复重试。**

### 12.1 阶段一之前：进不去后台 / zteOnu 失败

- 没动任何 flash，重启设备即回原厂。
- 排查：PC 静态 IP 是否 `.169`、网卡 MAC 是否改成 `00:07:29:55:35:57`、网线插 LAN3、`ping 192.168.1.1` 通不通、防火墙放行 Python。

### 12.2 阶段二：备份没做完

- 备份是**唯一回退底牌**，没备份完就不要进阶段三。
- 备份失败不损伤设备，检查 9000 端口服务、`curl -T -` 通道，重新跑。

### 12.3 阶段三：env_A 已写入

- 改动范围只有 `mtd0 @ 0x280000` 这 128 KiB，kernel/rootfs/校准区全部原样。
- 断电重启后 U-Boot 按 env_A 再走 TFTP，**可无限重试**，此阶段没有不可逆损伤。
- 若要退回原厂：需要 TTL 进 U-Boot 把 env 块写回原厂备份（`env_cur_from_device.bin`），或编程器写回。

### 12.4 阶段四：进不了内存版

| 现象 | 排查 |
|---|---|
| TFTP 日志无 RRQ | 网线/端口/防火墙 UDP 69；PC 是否仍在 `192.168.1.x`；env_A 的 serverip 是否与 PC IP 一致 |
| 有 RRQ 但传失败/超时 | 防火墙 UDP 69；换网线；拔电重试（env_A 在 flash，每次上电都会再请求 TFTP） |
| 传完仍起不来 | 看是否拿到 22/80；等 60 秒；重试一次 |

此阶段 flash 其他内容仍未动，反复拔电重试即可。

### 12.5 阶段五：env_B 已写 / sysupgrade 中断

- **env_B 写错或要重来**：只要内存版还能进（TFTP 引导链路还在），在内存版里重新 `flash_erase + nandwrite` 再写一遍正确的 env_B。
- **sysupgrade 中途断电/报错**：`kernel`/`ubi` 被部分覆盖，正式系统起不来。
  - env_A 还在：可重新走阶段四 TFTP 进内存版，再跑一次 `sysupgrade -n`。
  - env_B 已写、env_A 已覆盖：TFTP 引导链断了，**必须 TTL 接串口**，在 U-Boot 命令行手动 `tftpboot` 引导内存版，再修复或重刷。
- `sysupgrade` 报 `Connection failed` **不是失败**（见 §7.3），等 1~2 分钟看是否自己重启。

### 12.6 起不来系统：软砖 / 硬砖判定

| 类型 | 特征 | 抢救方式 |
|---|---|---|
| **软砖** | 上电 U-Boot 有响应（串口有日志），只是 kernel 起不来、网口不通 | TTL 接 `ttyAMA0,115200n8`，U-Boot 命令行改 `bootcmd` 走 TFTP 引导内存版，进系统后重刷或回写备份 |
| **硬砖（验签失败）** | 上电无串口日志、网口完全无响应，133s SecBoot 验签失败 | U-Boot 代码区已坏，**只能拆焊 SPI-NAND，用编程器写回 `mtd0_whole_flash.bin`**，电脑上无法远程救 |

触发硬砖的唯一情形：擦/写了 `mtd0` 里 `0x280000` 以外的块（代码区 `0x0–0x280000`）。

### 12.7 回退原厂（终态 ZWRT）

终态固件的 DTB 把 `mtd0` 标成只读，系统内写不了 env。回原厂两条路：

1. **TTL 进 U-Boot**：改回 `bootcmd=zxboot` 与原厂 `mtdparts`，再用备份分卷写回原厂分区；
2. **编程器写回**：整片 `mtd0_whole_flash.bin`（256 MiB，含原厂 u-boot/env/全部分区）直写 NAND。

> 没备份就没有回退路径。整片备份 + env 块备份务必存两份（本机 + 网盘），且不要上传公开 GitHub（含本机 SN/MAC/校准/宽带配置）。

### 12.8 动手前必须备好的抢救物资

- **3.3V USB-TTL 串口线**（TX/RX/GND，注意电平 3.3V，别接 5V）：软砖抢救与看启动日志用，串口参数 `115200 8N1`，流控 None，控制台 `ttyAMA0`。板 TX 接 TTL RX、板 RX 接 TTL TX，**VCC 线不接**。
  - 物理形态：主板上是**测试点**，公开文档（上游 TTL 教程、电信版实测记录）均未标注 V2 的丝印与具体位置；拆机后需在 SoC/复位键附近找标 `TX/RX/GND` 的焊盘，必要时用万用表/示波器定位。一代 G7615（ZX279132）的"左上角四触点 VCC/TX/RX/GND"记录**不能套用到 V2**。
  - 部分批次 U-Boot 锁定了串口输入：接上也可能无法中断或提示口令，这种情况不要强行拆焊，回退原厂只能靠编程器。
  - `bootdelay=1`，上电瞬间要连续敲回车/空格/`Ctrl+C` 才能打断进 U-Boot 命令行。
- **SPI-NAND 编程器**及对应座/夹：硬砖最后手段；动手前确认它支持你板上那颗 256 MiB NAND 的型号（GD/华邦/美光等），NAND 不像 NOR 那样随便夹，兼容性先核实。
- **完整备份**：`mtd0_whole_flash.bin` + mtd1~13 分卷 + `env_cur_from_device.bin`，双份异地保存。
- 另一台能上网的设备/手机热点，刷机全程可能断网 30~60 分钟。

---

## 分区对照

原厂（256 MiB）：

```
256m@0x0 (whole flash)   3m@0x0 (u-boot)        2m@0x300000 (others)
2m@0x500000 (parameter tags)  2m@0x700000 (wlan)   8m@0x900000 (usercfg)
6m@0x1100000 (preplugin)  48m@0x1700000 (kernel1) 48m@0x4700000 (kernel2)
16m@0x7700000 (framework) 16m@0x8700000 (framework1) 104m@0x9700000 (plugin_da*)
```

ZWRT（刷入后）：

```
3m@0x0 (u-boot)  2m@0x300000 (others)  2m@0x500000 (parameter tags)
2m@0x700000 (wlan)  8m@0x900000 (usercfg)  6m@0x1100000 (preplugin)
16m@0x1700000 (kernel)  216m@0x2700000 (ubi)  1m@0xff00000 (bbt_reserved)
```
