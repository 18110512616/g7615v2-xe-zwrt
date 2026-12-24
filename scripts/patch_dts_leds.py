#!/usr/bin/env python3
"""修正 G7615V2-XE 面板指示灯的 dts 定义（逐盏真机点亮核对后的结果）。

真机实测（G7615V2-XE，ZWRT 25.12-SNAPSHOT，面板共 13 盏，按丝印从左到右）：

    位置  面板丝印    对应的 sysfs       GPIO 线号     上游写法
     1    电源        green:power       gpio1 6        gpio1 13    ❌ 接反
     2    光纤接入    —— 硬件直连，软件不可控 ——
     3    光信号      red:los           gpio1 11       los         ✅
     4    宽带        green:internet    gpio1 12       叫 pon      ⚠ 改名
     5    光下联      —— 硬件直连，软件不可控 ——
     6    2.5G口      green:lan1        gpio4 2        lan1        ✅
     7    iTV         green:lan2        gpio4 3        lan2        ✅
     8    千兆口3     green:lan3        gpio4 4        lan3        ✅
     9    千兆口4     green:lan4        gpio4 5        lan4        ✅
    10    电话        green:phone       gpio1 10       phone       ✅
    11    无线        green:wlan        gpio1 13       gpio1 6     ❌ 接反
    12    WPS         green:wps         gpio0 6        gpio0 5     ❌ 线号差一
    13    存储        green:storage     gpio0 13       叫 usb      ⚠ 改名

三个真问题：

1) power / wlan 接线错位。上游把「电源」接到了无线吞吐触发器（phy0tpt）上，
   于是电源灯不亮、「无线」位反而常亮乱闪。兄弟机型 zx279133-zte-g7611v2.dts
   写的是 power=gpio1 6 / wlan=gpio1 13，和真机一致。

2) WPS 灯线号差一位。上游写 gpio0 5（GPIO 517），实测该脚点不亮任何灯；
   真正的 WPS 灯是 gpio0 6（GPIO 518，即 pinctrl 的 p0-5）。
   成因是 gpio-ranges 里引脚号与 line 号整体偏移一位（line 0 → p0-14、
   line 1..13 → p0-0..p0-12），上游按 pinctrl 的 p0-5 直接写成了 line 5。

3) pon / usb 只是名字与丝印不符，GPIO 不动，改成 internet / storage，
   让 /sys/class/leds 与 LuCI「系统 → LED 配置」显示的名字和面板对得上。
   lan1 保持原名：它同时是 netdev 名（patch 730 把 2.5G 口暴露成 lan1），
   改名会让上游 01_leds / 99-zte-leds-sync 的自动绑定找不到它。

剩下两盏（第 2 盏「光纤接入」、第 5 盏「光下联」）不归 gpio-leds 管：
把全部 green:*/red:*/mt76-* 的 brightness 写 0 后「光下联」仍常亮；
再把 gpiochip0/2/3/4/5 上所有可导出的空闲脚逐组拉低（GPIO 均低电平点亮），
除 WPS（GPIO 518）外没有一盏能被点亮，说明这两盏由光模块 / FTTR 芯片
硬件直接驱动，固件既不声明也无法声明。

脚本幂等：已改过的文件再跑一遍会直接跳过。
"""

import re
import sys

POWER_PIN = "&gpio1 13"
WLAN_PIN = "&gpio1 6"
WPS_PIN_OLD = "&gpio0 5"
WPS_PIN_NEW = "&gpio0 6"

# 节点头 -> (旧 function 行, 新 function 行)
RENAMES = [
    ("led-pon {", 'function = "pon";', 'function = "internet";'),
    ("led-usb {", "function = LED_FUNCTION_USB;", 'function = "storage";'),
]


def block_span(text, header):
    start = text.find(header)
    if start < 0:
        raise SystemExit(f"::error::dts 中找不到节点: {header}")
    end = text.find("};", start)
    if end < 0:
        raise SystemExit(f"::error::节点未闭合: {header}")
    return start, end + 2


def main():
    if len(sys.argv) != 2:
        raise SystemExit("用法: patch_dts_leds.py <zx279133-zte-g7615v2.dts>")

    path = sys.argv[1]
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    orig = text

    # ---- 1. power / wlan 交换 GPIO ----
    p_start, p_end = block_span(text, "led_power: led-power {")
    w_start, w_end = block_span(text, "led-wlan {")
    p_block, w_block = text[p_start:p_end], text[w_start:w_end]

    if POWER_PIN in p_block and WLAN_PIN in w_block:
        new_p = p_block.replace(POWER_PIN, WLAN_PIN)
        new_w = w_block.replace(WLAN_PIN, POWER_PIN)
        if p_start < w_start:
            text = text[:p_start] + new_p + text[p_end:w_start] + new_w + text[w_end:]
        else:
            text = text[:w_start] + new_w + text[w_end:p_start] + new_p + text[p_end:]
        print("power/wlan：已交换 GPIO（电源=gpio1 6 / 无线=gpio1 13）")
    elif WLAN_PIN in p_block and POWER_PIN in w_block:
        print("power/wlan：GPIO 已是修正后的映射，跳过")
    else:
        raise SystemExit(
            "::error::LED 节点结构超出预期，拒绝打补丁\n"
            f"led-power:\n{p_block}\nled-wlan:\n{w_block}"
        )

    # ---- 2. WPS 灯线号 5 -> 6 ----
    s, e = block_span(text, "led-wps {")
    blk = text[s:e]
    if "gpios = <&gpio0 6 GPIO_ACTIVE_LOW>;" in blk:
        print("wps：线号已是 gpio0 6，跳过")
    elif WPS_PIN_OLD in blk:
        text = text[:s] + blk.replace(WPS_PIN_OLD, WPS_PIN_NEW) + text[e:]
        print("wps：gpio0 5 -> gpio0 6（真机 WPS 灯 = GPIO 518）")
    else:
        raise SystemExit(f"::error::led-wps 里既不是 gpio0 5 也不是 gpio0 6，无法判定\n{blk}")

    # ---- 3. pon / usb 改名，与面板丝印对齐 ----
    for header, old, new in RENAMES:
        s, e = block_span(text, header)
        blk = text[s:e]
        if old in blk:
            text = text[:s] + blk.replace(old, new) + text[e:]
            print(f"{header[:-2]}：{old} -> {new}")
        elif new in blk:
            print(f"{header[:-2]}：已是 {new}，跳过")
        else:
            raise SystemExit(f"::error::{header} 里既没有 {old} 也没有 {new}，无法判定")

    # ---- 4. 断言 ----
    _, p_end2 = block_span(text, "led_power: led-power {")
    p2 = text[text.find("led_power: led-power {"):p_end2]
    w_s2, w_e2 = block_span(text, "led-wlan {")
    w2 = text[w_s2:w_e2]
    s3, e3 = block_span(text, "led-wps {")
    wps = text[s3:e3]
    assert WLAN_PIN in p2 and 'default-state = "on"' in p2, "电源灯定义不符合预期"
    assert "LED_FUNCTION_POWER" in p2, "电源灯 function 丢失"
    assert POWER_PIN in w2 and "phy0tpt" in w2, "无线灯定义不符合预期"
    assert "LED_FUNCTION_WLAN" in w2, "无线灯 function 丢失"
    assert WPS_PIN_NEW in wps and "LED_FUNCTION_WPS" in wps, "WPS 灯定义不符合预期"
    assert re.search(r'function = "internet";', text), "宽带灯未改名"
    assert re.search(r'function = "storage";', text), "存储灯未改名"
    assert 'function = "fttr";' not in text, "不应声明 fttr 灯（硬件直连，不受控）"

    if text == orig:
        print("全部已是修正后状态，文件未改动")
        return 0

    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("dts 修正完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
