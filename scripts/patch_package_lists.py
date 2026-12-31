#!/usr/bin/env python3
"""从上游硬编码的默认包清单里剥离指定包。

上游把一批包写死在四处，config 里关不掉（DEVICE_PACKAGES / DEFAULT_PACKAGES 会强制 =y）：

    target/linux/zte/image/pon-onus.mk                     ZTE_ONU_COMMON_PACKAGES
    target/linux/zte/Makefile                              DEFAULT_PACKAGES（board 级）
    target/linux/zte/image/boards/community/zte_g7615v2.mk DEVICE_PACKAGES

还有一类藏在 Kconfig 的 select 里，优先级比 config 的 =n 和 .mk 的剥离都高：

    target/linux/zte/image/Config.in  ZTE_ZX279133_ROUTER_SQM_DEPS
        select PACKAGE_luci-app-zte-sqm if PACKAGE_luci-mod-admin-full
        → 只要 luci-mod-admin-full 在，SQM 面板必然被拉回来，只能摘掉这行 select

本脚本在构建期按「包名 token」精确删除，其余 token、缩进、续行符原样保留；
删空的行整行去掉，并把块尾续行符重新收拾干净（最后一行不能带 `\\`）。

用法：
    python3 scripts/patch_package_lists.py <zwrt 源码根目录>

幂等：重复执行不会产生额外改动，也不报错。
"""

import re
import sys
from pathlib import Path

# 文件 → 变量名 → 要剥离的包
TARGETS = {
    "target/linux/zte/image/pon-onus.mk": (
        ["ZTE_ONU_COMMON_PACKAGES"],
        [
            "luci-theme-design",          # 主题只留 Vantage + Bootstrap
            "luci-app-zte-sqm",           # ZTE 智能 SQM 面板（npu-qos / sqm-npu-policy 数据面保留）
            "luci-i18n-zte-sqm-zh-cn",
        ],
    ),
    # 上游重构后 CPUFreq 面板两件在 board 级 Makefile 的 DEFAULT_PACKAGES（旧 subtarget
    # target.mk 已不再有 DEFAULT_PACKAGES 块），从这里剥；调频守护保留，只是没 UI。
    "target/linux/zte/Makefile": (
        ["DEFAULT_PACKAGES"],
        [
            "luci-app-cpufreq",           # CPU 性能优化调节面板（cpufreq 调频守护保留，只是没 UI）
            "luci-i18n-cpufreq-zh-cn",
        ],
    ),
    # 机型 mk 里引用的是变量 $(ZTE_WIFI_MESH_PACKAGES)（定义在 zte/image/Makefile，
    # 值为 prplmesh + prplmesh-helper）。只剥本机型的这处引用，变量定义保留，
    # 其它机型的构建不受影响；mesh 控制器只留 in-tree 的 zmeshd。
    "target/linux/zte/image/boards/community/zte_g7615v2.mk": (
        ["DEVICE_PACKAGES"],
        [
            "$(ZTE_WIFI_MESH_PACKAGES)",  # prplmesh + prplmesh-helper，已由 zmeshd 替代
        ],
    ),
}

VAR_RE = re.compile(r"^\s*(?P<var>[A-Z0-9_]+)\s*(?::|\+)?=\s*(?P<rest>.*)$")

# 文件 → [(正则, 说明)]：整行删除。
# 有些包不是写在包清单里，而是靠 Kconfig 的 select 从 luci-mod-admin-full 那边强行拉进来，
# 优先级高于 config 的 =n 与 .mk 的剥离，只能把 select 这行摘掉。
LINE_DROP = {
    "target/linux/zte/image/Config.in": [
        (
            r"^\s*select\s+PACKAGE_luci-app-zte-sqm\b.*$",
            "luci-app-zte-sqm（ZTE_ZX279133_ROUTER_SQM_DEPS 的 select）",
        ),
    ],
}


def split_tokens(line: str):
    """拆出一行的包名 token，返回 (前缀缩进, token 列表, 是否以续行符结尾)。"""
    body = line.rstrip("\n")
    cont = body.rstrip().endswith("\\")
    if cont:
        body = body.rstrip()[:-1]
    indent = body[: len(body) - len(body.lstrip())] if body.strip() else ""
    tokens = body.split()
    return indent, tokens, cont


def clean_block(lines, start, var_names):
    """重写从 start 开始的续行块，返回 (新块行列表, 实际删掉的 token 集合)。"""
    end = start
    while end < len(lines) and lines[end].rstrip().endswith("\\"):
        end += 1
    if end >= len(lines):
        end = len(lines) - 1

    head = lines[start]
    removed = set()
    rebuilt = []

    for idx in range(start + 1, end + 1):
        indent, tokens, _ = split_tokens(lines[idx])
        keep = []
        for tok in tokens:
            if tok in var_names:
                removed.add(tok)
            else:
                keep.append(tok)
        if not keep:
            continue  # 整行删空
        rebuilt.append((indent, keep))

    if not rebuilt:
        return None, removed

    out = [head]
    for i, (indent, keep) in enumerate(rebuilt):
        sep = " \\" if i < len(rebuilt) - 1 else ""
        out.append(f"{indent}{' '.join(keep)}{sep}\n")
    return out, removed


def process(path: Path, var_names, strip_names):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)

    changed = False
    i = 0
    while i < len(lines):
        m = VAR_RE.match(lines[i])
        if m and m.group("var") in var_names:
            new_block, removed = clean_block(lines, i, set(strip_names))
            if new_block is not None:
                # 定位原块结束位置
                end = i
                while end + 1 < len(lines) and lines[end].rstrip().endswith("\\"):
                    end += 1
                lines[i : end + 1] = new_block
                if removed:
                    changed = True
                print(f"  {m.group('var')}: 剥离 {sorted(removed) or '（已无）'}")
                i += len(new_block)
                continue
        i += 1

    if changed:
        path.write_text("".join(lines), encoding="utf-8")
    return changed


def drop_lines(path: Path, rules):
    """按正则整行删除，返回删掉的说明列表。幂等：已删则没有匹配。"""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept, dropped = [], []
    for line in lines:
        hit = next((desc for pat, desc in rules if re.search(pat, line)), None)
        if hit:
            dropped.append(hit)
        else:
            kept.append(line)
    if dropped:
        path.write_text("".join(kept), encoding="utf-8")
    return dropped


def main():
    if len(sys.argv) != 2:
        print("用法: patch_package_lists.py <zwrt 源码根目录>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1])

    rc = 0
    for rel, (var_names, strip_names) in TARGETS.items():
        f = root / rel
        if not f.is_file():
            print(f"::error::找不到 {rel}", file=sys.stderr)
            rc = 1
            continue
        print(f"[patch] {rel}")
        process(f, var_names, strip_names)

        text = f.read_text(encoding="utf-8")
        leftover = [n for n in strip_names if re.search(r"(^|\s)" + re.escape(n) + r"(\s|\\|$)", text)]
        if leftover:
            print(f"::error::{rel} 里仍有残留包: {leftover}", file=sys.stderr)
            rc = 1

    for rel, rules in LINE_DROP.items():
        f = root / rel
        if not f.is_file():
            print(f"::error::找不到 {rel}", file=sys.stderr)
            rc = 1
            continue
        print(f"[patch] {rel}")
        dropped = drop_lines(f, rules)
        print(f"  select 行: 摘掉 {dropped or '（已无）'}")
        text = f.read_text(encoding="utf-8")
        leftover = [desc for pat, desc in rules if re.search(pat, text, re.MULTILINE)]
        if leftover:
            print(f"::error::{rel} 里仍有残留 select: {leftover}", file=sys.stderr)
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
