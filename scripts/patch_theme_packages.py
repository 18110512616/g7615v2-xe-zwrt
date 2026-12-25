#!/usr/bin/env python3
"""从上游 ZTE 设备公共包清单里剔除内置主题，只保留本固件自带的 maofan。

上游 ``target/linux/zte/image/pon-onus.mk`` 的 ``ZTE_ONU_COMMON_PACKAGES``
（以及 routers.mk 的 SR1010 公共清单）默认同时带
``luci-theme-bootstrap`` 与 ``luci-theme-design``，它们被写进设备
``DEVICE_PACKAGES``，会被 kconfig 强制选中，单靠 .config 里 ``not set``
裁不掉。这里在构建期把这两个主题从公共清单里摘掉。

本固件只编译 zte_g7615v2（ONU），改公共清单只影响自己这次出包，不影响
上游其他机型。bootstrap / design 两个主题都不提供独立中文语言包，因此无需
再剔 i18n。

maofan 主题由仓库 ``packages/luci-theme-maofan`` vendored 进来，首启
uci-defaults ``97-maofan-theme-default`` 会把 ``luci.main.mediaurlbase``
切到 ``/luci-static/maofan``，是唯一可用主题。
"""

import re
import sys
from pathlib import Path

STRIP_THEMES = ("luci-theme-bootstrap", "luci-theme-design")
MK_FILES = (
    "target/linux/zte/image/pon-onus.mk",
    "target/linux/zte/image/routers.mk",
)


def strip_themes(line: str) -> str:
    """从一行空格分隔的包清单里删掉主题 token，保留续行反斜杠与缩进。"""
    m = re.match(r"^(\s*)(.*?)(\\?)\s*$", line)
    if not m:
        return line
    indent, body, cont = m.group(1), m.group(2), m.group(3)
    tokens = [t for t in body.split() if t not in STRIP_THEMES]
    if not tokens:
        return ""
    return f"{indent}{' '.join(tokens)} {cont}".rstrip() + "\n"


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    missing = []
    for rel in MK_FILES:
        mk = root / rel
        if not mk.is_file():
            missing.append(rel)
            continue
        lines = mk.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines = [strip_themes(ln) for ln in lines]
        mk.write_text("".join(new_lines), encoding="utf-8")

    # 复核：两个 mk 里不应再出现被剔除的主题
    leftovers = []
    for rel in MK_FILES:
        mk = root / rel
        if not mk.is_file():
            continue
        text = mk.read_text(encoding="utf-8")
        for theme in STRIP_THEMES:
            if re.search(rf"\b{re.escape(theme)}\b", text):
                leftovers.append(f"{rel}: {theme}")

    if missing:
        print(f"::warning::未找到上游 mk：{', '.join(missing)}")
    if leftovers:
        print("::error::主题未从公共清单剔除：" + "; ".join(leftovers))
        return 1
    print("OK      已从上游设备公共清单剔除 bootstrap / design 主题，仅保留 maofan")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
