#!/usr/bin/env python3
"""从上游源码与已安装 feed 里剔除内置主题，只保留本固件自带的 maofan。

两条倒灌路径，分别在构建期摘掉：

1. **设备公共清单（mk）**：上游 ``target/linux/zte/image/pon-onus.mk`` 与
   ``routers.mk`` 的公共包清单（``ZTE_ONU_COMMON_PACKAGES`` /
   ``ZTE_SR1010_COMMON_PACKAGES``）默认同时带 ``luci-theme-bootstrap`` 与
   ``luci-theme-design``，被写进设备 ``DEVICE_PACKAGES``，由 kconfig 强制选中，
   单靠 .config 里 ``not set`` 裁不掉。这里在构建期把两个主题从清单里摘掉。

2. **luci-light 集合依赖（feed）**：即使 mk 清单摘掉，``default-settings-chn``
   仍会带入 ``luci`` 元集合 → ``luci-light``，而 ``luci-light`` 的
   ``LUCI_DEPENDS`` 硬依赖 ``+luci-theme-bootstrap``，把 bootstrap 再次倒灌
   进固件。``feeds install -a`` 之后再把这条依赖从已安装的集合 Makefile 里去掉。

本固件只编译 zte_g7615v2（ONU），改公共清单只影响自己这次出包，不影响上游其他
机型。bootstrap / design 两个主题都不提供独立中文语言包，因此无需再剔 i18n。

maofan 主题由仓库 ``packages/luci-theme-maofan`` vendored 进来，首启
uci-defaults ``97-maofan-theme-default`` 会把 ``luci.main.mediaurlbase`` 切到
``/luci-static/maofan``，是唯一可用主题。
"""

import re
import sys
from pathlib import Path

STRIP_THEMES = ("luci-theme-bootstrap", "luci-theme-design")
MK_FILES = (
    "target/linux/zte/image/pon-onus.mk",
    "target/linux/zte/image/routers.mk",
)
# 仅剥离 luci-light 集合对 bootstrap 的硬依赖（design 只出现在 mk 清单里）。
FEED_BOOTSTRAP_DEP = "+luci-theme-bootstrap"


def strip_mk_themes(root: Path) -> list[str]:
    """从 mk 公共清单删掉主题 token，返回被改动的相对路径。"""
    changed = []
    for rel in MK_FILES:
        mk = root / rel
        if not mk.is_file():
            continue
        lines = mk.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines = []
        for line in lines:
            m = re.match(r"^(\s*)(.*?)(\\?)\s*$", line)
            if not m:
                new_lines.append(line)
                continue
            indent, body, cont = m.group(1), m.group(2), m.group(3)
            tokens = [t for t in body.split() if t not in STRIP_THEMES]
            if not tokens:
                continue
            new_lines.append(f"{indent}{' '.join(tokens)} {cont}".rstrip() + "\n")
        mk.write_text("".join(new_lines), encoding="utf-8")
        changed.append(rel)
    return changed


def strip_feed_bootstrap_dep(root: Path) -> list[str]:
    """从已安装的 luci 集合 Makefile 里去掉 ``+luci-theme-bootstrap`` 依赖。

    ``feeds install -a`` 后包在 ``package/feeds/<feed>/<pkg>``（指向 feed 源的
    软链），feed 源在 ``feeds/luci/collections``；两处都扫一遍，按解析后路径去重。
    """
    candidates: list[Path] = []
    for base in ("package/feeds", "feeds/luci/collections"):
        b = root / base
        if b.is_dir():
            for mk in b.rglob("Makefile"):
                try:
                    if mk.resolve() not in [c.resolve() for c in candidates]:
                        candidates.append(mk)
                except OSError:
                    candidates.append(mk)

    changed: list[str] = []
    for mk in candidates:
        text = mk.read_text(encoding="utf-8")
        if FEED_BOOTSTRAP_DEP not in text:
            continue
        # 删掉整行依赖 token 连同换行（只用空格/制表符匹配，避免吃掉下一行缩进）
        new = re.sub(rf"^[ \t]*{re.escape(FEED_BOOTSTRAP_DEP)}[ \t]*\\?[ \t]*\n",
                     "", text, flags=re.M)
        if new != text:
            mk.write_text(new, encoding="utf-8")
            changed.append(str(mk))
    return changed


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    mode = sys.argv[2] if len(sys.argv) > 2 else "mk"

    if mode in ("mk", "all"):
        missing = [rel for rel in MK_FILES if not (root / rel).is_file()]
        strip_mk_themes(root)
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
        print("OK      已从上游设备公共清单剔除 bootstrap / design 主题")

    if mode in ("feed", "all"):
        changed = strip_feed_bootstrap_dep(root)
        if changed:
            print(f"OK      已从 luci 集合依赖剥离 bootstrap：{', '.join(changed)}")
        else:
            print("::warning::未在已安装 feed 里找到 luci-light 的 bootstrap 依赖")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
