# G7615V2-XE ZWRT 固件

面向 **ZTE ZXHN G7615V2-XE（电信版）** 的 OpenWrt/ZWRT 固件云编译仓库。

上游只提供通用板型 `zte_g7615v2`（注释写的是联通版），电信 XE 虽然 `vid`、分区表、U-Boot 都对得上，但**首刷时缺一个可写内存版**——原版 initramfs 的 DTB 把 u-boot 分区标成 `read-only`，在里面写不进 `env_B`。本仓库就是把「编译 + 可写内存版 + 校验」串成一条自动化流水线。

- 版本：**v1.0.2**
- 上游：`fxfall/ZWRT` 的 `next` 分支（每次构建实时拉取并记录 commit SHA）

## 产物

| 文件 | 用途 |
|---|---|
| `*-squashfs-sysupgrade.bin` | 正式固件，内存版里 `sysupgrade -n` 写入 |
| `*-initramfs.itb` | 原版内存引导（只读保护保持原样） |
| `*-initramfs-mod.itb` | **电信版首刷必用**：放开内存版分区只读，能写 `env_B` |
| `*-initramfs-mod.dtb` | 补丁后的 DTB，供核对 |
| `SHA256SUMS.txt` | 全产物校验和 |

固件内置：PassWall + Hysteria2、**Lucky 3.5.0**、fwupdate、ttyd、UPnP、WOL、DDNS-Cloudflare、DiskMan、openssh-sftp-server。

## 用法

1. 仓库 Actions → **Build G7615V2-XE ZWRT** → Run workflow
2. 两个开关：
   - `publish_release`：是否发 GitHub Release（默认 true）
   - `with_passwall`：是否集成 PassWall + Hysteria2（默认 true）
3. 首次约 60~90 分钟，后续靠 ccache 约 15~25 分钟
4. 产物在 Release 与 Actions Artifacts（保留 30 天）

命令行同等操作：

```bash
gh workflow run build.yml -f publish_release=true -f with_passwall=true
```

## 刷机

完整顺序、判据与红线见 **[docs/FLASH-XE.md](docs/FLASH-XE.md)**。三条不能省的：

1. **先备份整片 256 MiB**，没备份完不动手
2. 首刷必须用 `-mod.itb` 引导内存版，否则写不进 env
3. `flash_erase` 只碰 `0x280000` 一个块，且它吃的是**字节偏移**不是块号

电信版真机实测记录与 `env_A`/`env_B` 生成工具：<https://github.com/mrhan2011/G7615v2>

## 内置插件：Lucky

自建包在 `packages/lucky/`，由 workflow 的 **Vendor in-tree packages** 步骤复制进上游源码树参与编译。

| 项 | 值 |
|---|---|
| 版本 | **3.5.0**（上游 `gdy666/lucky` 最新正式版，按 `PKG_HASH` 锁定） |
| 二进制 | 官方 release 的 `lucky_3.5.0_Linux_arm64.tar.gz` 内的 aarch64 **静态**文件，不做本地交叉编译 |
| 安装位置 | `/usr/share/lucky/lucky` |
| 面板 | 默认监听 `:16601`，浏览器直接访问 `http://<光猫IP>:16601` |
| 服务 | procd 托管，`/etc/init.d/lucky`；开关与配置目录走 `/etc/config/lucky` |
| 配置 | Lucky 自身在 `/etc/lucky/` 维护，本包不覆盖已有配置 |

常用命令：

```sh
/etc/init.d/lucky status
uci set lucky.main.enabled=0 && uci commit lucky && /etc/init.d/lucky stop   # 关掉
```

要点：`ulimit -n` 在启动时抬到 999999（官方 systemd 用 `LimitNOFILE=999999`，反代场景句柄需求大），异常退出由 procd 自动拉起。

> 说明：上游 `gdy666/lucky` 的 tag 只到 **v3.5.0**，没有 3.8.x。若你记得的是别的项目版本号，告诉我具体来源，我按那个锁。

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
- 暂不集成 NaiLink/daed：它的 eBPF 分流强依赖内核 BTF，而 ZWRT 目标内核 `CONFIG_DEBUG_INFO_BTF` 未开、NaiLink 现成的 `.btf` 也只针对 rockchip/x86 的 6.12 内核，强塞会让内核编译变重且大概率匹配不上。等要上的时候单独开 `DEBUG_INFO_REDUCED=n` + `DEBUG_INFO_BTF=y` 并跑一轮验证
- 不打 FTTR V2 SerDes 测试补丁（`#275`/`#323` 是下联从猫的实验性改动，未稳定前不进基线）
- 不改 DTS、不改内核、不动 PON 校准路径——电信 XE 与联通版共用同一板型定义，实测可引导
- 不碰原厂 `parameter tags` / `wlan` / `usercfg`（光与无线校准在这三块里）

## 版本记录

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
