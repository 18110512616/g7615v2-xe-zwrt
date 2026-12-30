#!/usr/bin/env python3
"""从 LuCI 菜单定义里摘掉指定条目。

有些菜单项和系统核心包在同一个 menu.d JSON 里（例如「LED 配置」和「挂载点」都在
luci-mod-system 里），删包会毁掉整个「系统」菜单，只能改菜单定义本身。

本脚本按文本块精确删除顶层 key，其余键的顺序与缩进原样保留（不走 json 反序列化再
回写，避免整个文件重排）；删完用 json 解析校验一次，保证改出来的还是合法 JSON。

用法：
    python3 scripts/patch_luci_menu.py <zwrt 源码根目录>

幂等：key 已不存在时静默跳过。
"""

import json
import re
import sys
from pathlib import Path

# 相对 zwrt 源码根目录的 menu.d 文件 → 要删的顶层 key
TARGETS = {
    "feeds/luci/modules/luci-mod-system/root/usr/share/luci/menu.d/luci-mod-system.json": [
        "admin/system/leds",    # LED 配置
        "admin/system/mounts",  # 挂载点
    ],
}


def find_block(lines, key):
    """按花括号深度配对定位顶层 key 块，返回 (起行, 止行)（含）；找不到返回 None。"""
    pat = re.compile(r'^\s*"' + re.escape(key) + r'"\s*:\s*\{')
    for i, line in enumerate(lines):
        if not pat.match(line):
            continue
        depth = 0
        opened = False
        for j in range(i, len(lines)):
            depth += lines[j].count("{") - lines[j].count("}")
            if "{" in lines[j]:
                opened = True
            if opened and depth == 0:
                return i, j
    return None


def drop_key(lines, key):
    """就地删除一个 key 块，返回是否删掉了东西。"""
    span = find_block(lines, key)
    if span is None:
        return False

    start, end = span
    trailing_comma = lines[end].rstrip().endswith(",")
    del lines[start : end + 1]

    # 删除后可能留下连续空行，收一行
    if 0 < start < len(lines) and not lines[start].strip() and not lines[start - 1].strip():
        del lines[start]

    # 被删的是最后一块（原本不带逗号）时，新的末块要去掉多余逗号
    if not trailing_comma:
        for j in range(len(lines) - 1, -1, -1):
            if lines[j].strip() in ("}", "},"):
                if lines[j].rstrip().endswith(","):
                    lines[j] = lines[j].rstrip().rstrip(",") + "\n"
                break
    return True


def main():
    if len(sys.argv) != 2:
        print("用法: patch_luci_menu.py <zwrt 源码根目录>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1])

    rc = 0
    for rel, keys in TARGETS.items():
        f = root / rel
        if not f.is_file():
            print(f"::error::找不到 {rel}", file=sys.stderr)
            rc = 1
            continue

        lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
        for key in keys:
            if drop_key(lines, key):
                print(f"  {key}: 已移除")
            else:
                print(f"  {key}: 已不存在，跳过")

        text = "".join(lines)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            print(f"::error::{rel} 改完后不是合法 JSON: {exc}", file=sys.stderr)
            rc = 1
            continue

        for key in keys:
            if key in data:
                print(f"::error::{rel} 里 {key} 仍在", file=sys.stderr)
                rc = 1
            else:
                print(f"::ok::{rel} 已无 {key}")
        f.write_text(text, encoding="utf-8")
    return rc


if __name__ == "__main__":
    sys.exit(main())
