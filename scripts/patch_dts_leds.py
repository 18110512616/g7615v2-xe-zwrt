#!/usr/bin/env python3
"""修正 G7615V2-XE 面板指示灯的 dts 定义（逐盏真机点亮核对后的结果）。

真机实测（G7615V2-XE，ZWRT 25.12-SNAPSHOT，面板共 13 盏，按丝印从左到右）：

    位置  面板丝印    对应的 sysfs       GPIO 线号     上游写法
     1    电源        green:power       gpio1 6        gpio1 13    ❌ 接反
     2    光纤接入    green:fiber       PWM 通道 3    未声明      ➕ 补声明
     3    光信号      red:los           gpio1 11       los         ✅
     4    宽带        green:internet    gpio1 12       叫 pon      ⚠ 改名
     5    光下联      green:fttr     &zx279201 1    ✅（上游已声明）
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

4) 第 2 盏「光纤接入」不在 gpio-leds 管辖内：实测它由 PWM 控制器
   pwm@14f10000 的通道 3 调光驱动（duty 0% 灭、100% 亮，1 kHz 稳定不闪）。
   上游 dts 完全没声明这盏灯，这里补一个 pwm-leds 节点接管它。
   注意 pwm 通道 1 被 cpu_regulator 占用（CPU 调压），通道 3 空闲可用；
   内核需 CONFIG_LEDS_PWM=y（上游 config-7.3 里是 not set，构建时打开）。

最后一盏（第 5 盏「光下联」）在真机上是 FTTR 硬件直连：把全部 green:*/red:*/mt76-*
的 brightness 写 0 后它仍常亮，且 gpiochip0/2/3/4/5 所有可导出空闲脚、4 路 PWM
逐路试过都点不亮它。上游 fxfall/ZWRT@next 后来（2026-12）补了 led-fttr 节点
（function = "fttr"，gpios = <&zx279201 1 ...>，走 FTTR 控制器自己的 GPIO），
属于新增能力，脚本只做「保留 + 与已修正灯脚不冲突」的检查，不再断言它不存在。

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


FIBER_NODE = """
/*
 * 第 2 盏「光纤接入」不挂 GPIO，由 pwm@14f10000 的通道 3 调光驱动：
 * 占空比 0% 灭、100% 亮（1 kHz，肉眼不闪）。上游 dts 未声明，这里补上。
 * pwms = <&pwm 通道号 周期ns 标志>；max-brightness=1 让 brightness 直接当开关。
 */
&{/} {
\tpwm_leds: pwm-leds {
\t\tcompatible = "pwm-leds";

\t\tled_fiber: led-fiber {
\t\t\tcolor = <LED_COLOR_ID_GREEN>;
\t\t\tfunction = "fiber";
\t\t\tpwms = <&pwm 3 1000000 0>;
\t\t\tmax-brightness = <1>;
\t\t\tdefault-state = "on";
\t\t};
\t};
};
"""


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

    # ---- 4. 补声明第 2 盏「光纤接入」：PWM 通道 3 ----
    if "led_fiber: led-fiber {" in text:
        print("fiber：pwm-leds 节点已存在，跳过")
    else:
        text = text.rstrip("\n") + "\n" + FIBER_NODE
        print("fiber：新增 pwm-leds 节点（&pwm 通道 3，1 kHz，占空比 0=灭/1=亮）")

    # ---- 5. 断言 ----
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
    assert 'compatible = "pwm-leds";' in text, "缺少 pwm-leds 节点（光纤接入灯）"
    assert "led_fiber: led-fiber {" in text, "缺少 led-fiber 节点（光纤接入灯）"
    assert re.search(r'function = "fiber";', text), "光纤接入灯 function 缺失"
    assert "pwms = <&pwm 3 1000000 0>;" in text, "光纤接入灯未指向 &pwm 通道 3"
    # 第 5 盏「光下联」：上游 2026-12 起声明了 led-fttr（&zx279201），保留上游定义；
    # 只要求它不占用我们改过的三盏灯的脚（gpio1 6 / gpio1 13 / gpio0 6）。
    if 'function = "fttr";' in text:
        m = re.search(r'function = "fttr";\s*\n\s*gpios = <([^>]+)>;', text)
        pins = m.group(1).strip() if m else "未取到 gpios"
        for ours in (POWER_PIN, WLAN_PIN, WPS_PIN_NEW):
            assert ours.replace("&", "") not in pins, f"fttr 灯与已修正灯脚冲突：{pins}"
        print(f"fttr：上游已声明光下联灯（{pins}），不冲突，保留")
    else:
        print("fttr：上游未声明光下联灯（旧版行为，硬件直连常亮），跳过")

    if text == orig:
        print("全部已是修正后状态，文件未改动")
        return 0

    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print("dts 修正完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
