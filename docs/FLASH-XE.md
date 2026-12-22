# G7615V2-XE（电信版）刷 ZWRT 流程

本文只保留**顺序、判据和红线**，完整的分区备份脚本、`env_A`/`env_B` 生成器、`nand_p` 安全模式绕过等实操细节，请对照下面的实测记录执行，不要凭本文臆测命令：

- 实测教程（电信版真机，2026-12-19 通过）：<https://github.com/mrhan2011/G7615v2>
- 上游 TTL 刷机文档：<https://github.com/fxfall/ZWRT/blob/next/docs/ttl-flash-g7615v2.md>

## 0. 先核对自己的机器

| 项 | 必须一致 |
|---|---|
| 型号 | ZTE ZXHN **G7615V2-XE**（电信版） |
| 硬件版本 | V2.0 |
| 原厂软件 | V3.0.0P1T1 |
| U-Boot | V3.0.0P1N7 |
| 闪存 | 256 MiB SPI-NAND |
| env 里的 `vid` | **77** |

不一致就停手。联通版、移动版、其他软件版本的 env 基线可能不同，照抄会分区错位。

原厂 telnet 里 `cat /proc/mtd` 与 `fw_printenv` 的完整输出先存一份，后面所有判断都靠它。

## 1. 备份（唯一回退底牌）

进原厂 telnet 后按分区把整个 256 MiB dump 下来，至少覆盖：

- `u-boot`（`3m@0x0`）— 代码区，只读不写
- `others`、`parameter tags`、`wlan`、`usercfg`、`preplugin`
- `kernel1`/`kernel2`、`framework`、`framework1`、`plugin_da*` 等全部原厂子分区
- 备份结果做 sha256 清单

**没备份完，不要执行后面任何一步。**

## 2. 引导内存版

原厂 U-Boot 可以直接引导 ZWRT 的 FIT 镜像。把 `*-initramfs-mod.itb` 放到 TFTP/HTTP 服务，通过改写 `env_A`（把 `bootcmd` 指向 TFTP 引导）进入内存系统。

为什么要用 `-mod` 版本：内存版的 DTB 把 u-boot 分区标了 `read-only`，原版镜像里 mtd0 全只读，写不进 env。`-mod` 是把 DTB 里那一个 `read-only` 字符串等长改成 `read-onlX` 并重算 FIT hash 的版本（本仓库 CI 自动生成，逻辑见 `scripts/fit_patch.py`）。

生效判据：

```
/sys/firmware/devicetree/base/.../partition@0/read-onlX   存在
/proc/mtd 里所有分区 flags=0x400（可写）
```

## 3. 写 env_B

在内存版里把 `env_B`（`bootcmd` 改为从 flash 的 `kernel` + `ubi` 启动，`mtdparts` 换成 ZWRT 布局）写进 mtd0 的环境区。

**这一步是整个流程唯一的高危操作**，前提是内存版的分区已可写、且 `flash_erase` 只碰 `0x280000` 这一个块。

## 4. sysupgrade

内存版里把 `*-squashfs-sysupgrade.bin` 上传到 `/tmp`，执行 `sysupgrade -n`（不保留原厂配置）。完成后从 flash 独立启动，断电/重启不回原厂。

## 5. 上线

进 LuCI 配 LOID/密码走 PON 认证，核对光功率，再开 Wi-Fi。PON 校准数据来自原机的 `parameter tags`/`wlan`/`usercfg`，刷机没有擦它们，所以不需要重新标定。

---

## 红线（写错一条就是不可逆事故）

| 操作 | 后果 |
|---|---|
| 擦/写 `mtd0` 里除 `0x280000` 外的任何块（`0x0–0x280000` 代码区、`0x2A0000` 以后） | 133s 验签失败，上电死砖，只能拆焊用编程器 |
| 擦写 `0x0–0x1700000` 内的 `parameter tags` / `wlan` / `usercfg` | 光与无线校准丢失，PON 不上线、Wi-Fi 异常 |
| 擦写 `0xff00000` 起 1 MiB 的 `bbt_reserved` | 坏块表丢失，NAND 报废 |
| `flash_erase` 起始参数当「块号」传（例如传 `20` 想擦第 20 块） | 这台机器的 `flash_erase` 吃**字节偏移**，必须传 `0x280000`；执行前先 `flash_erase --help` 核对 |
| 拿到 `env_A`/`env_B` 之前就执行 `saveenv` 类操作 | 内存版出问题时回不了原厂 |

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

前 23 MiB 的校准区在原厂和 ZWRT 布局里位置完全相同 —— 这正是刷机后 PON 与 Wi-Fi 还能工作的原因。
