#!/usr/bin/env python3
"""校验编译产物 DTB（FDT）里 G7615V2-XE 面板灯的 GPIO / function 是否符合真机实测结果。

原先在 CI 里用 `dtc -I dtb -O dts` 反编译成文本再 awk/grep 匹配，但 FDT 里不保留
源码 label（如 `led_power:`），反编译后节点只剩名字 `led-power`，导致按 label 匹配的
规则永远命中空文本而误判。这里直接解析 FDT 结构块，按节点名读 `gpios` 单元格与
`function` 字符串，不再依赖 dtc 的文本输出格式。

真机实测基准（见 patch_dts_leds.py 注释）：
    电源  led-power  gpio1 6   function power
    无线  led-wlan   gpio1 13  function wlan
    WPS   led-wps    gpio0 6   function wps
    宽带  led-pon    function internet（GPIO gpio1 12 不变）
    存储  led-usb    function storage（GPIO gpio0 13 不变）
    光纤  led-fiber  pwm-leds 通道 3，function fiber
    光下联 硬件直连，固件不得声明 function fttr。
"""

import struct
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fit_patch as fp  # noqa: E402


def prop_str(node, name):
    p = node.props.get(name)
    if not p:
        return None
    return p.val.split(b"\x00", 1)[0].decode("utf-8", "replace")


def gpio_cells(node):
    p = node.props.get("gpios")
    if not p:
        return None
    if len(p.val) < 12:
        return None
    return struct.unpack(">III", p.val[:12])


def main():
    if len(sys.argv) != 2:
        raise SystemExit("用法: check_dtb_leds.py <xxx.dtb>")
    blob = open(sys.argv[1], "rb").read()
    root = fp.parse(blob)

    by_name = {}
    functions = set()
    compatibles = set()
    phandle_map = {}

    for n in fp.walk(root):
        if n.name:
            by_name.setdefault(n.name, []).append(n)
        fn = prop_str(n, "function")
        if fn:
            functions.add(fn)
        comp = prop_str(n, "compatible")
        if comp:
            compatibles.add(comp)
        ph = n.props.get("phandle")
        if ph:
            phandle_map[struct.unpack(">I", ph.val[:4])[0]] = n

    failures = []

    def check(node_name, expect_line, expect_function, expect_ctrl):
        nodes = by_name.get(node_name)
        if not nodes:
            failures.append(f"缺少 LED 节点 {node_name}")
            return
        node = nodes[0]
        cells = gpio_cells(node)
        fn = prop_str(node, "function")
        if cells is None:
            failures.append(f"{node_name} 缺少 gpios 单元格")
        else:
            phandle, line, flags = cells
            ctrl = phandle_map.get(phandle)
            ctrl_name = ctrl.name if ctrl else f"phandle={phandle}"
            print(f"  {node_name:12} gpios=({phandle}, {line}, {flags}) "
                  f"controller={ctrl_name} function={fn}")
            if line != expect_line:
                failures.append(
                    f"{node_name} 线号应为 line={expect_line}，实际 line={line}")
            if expect_ctrl and ctrl is not None and expect_ctrl not in ctrl.name:
                failures.append(
                    f"{node_name} 控制器应为 {expect_ctrl}，实际 {ctrl_name}")
        if fn != expect_function:
            failures.append(f"{node_name} function 应为 {expect_function!r}，实际 {fn!r}")

    check("led-power", 6, "power", "10d10040")
    check("led-wlan", 13, "wlan", "10d10040")
    check("led-wps", 6, "wps", "10d10000")

    for expect in ("internet", "storage", "fiber"):
        if expect not in functions:
            failures.append(f"DTB 缺少 LED function={expect}")

    if "pwm-leds" not in compatibles:
        failures.append("DTB 缺少 pwm-leds 节点（光纤接入灯）")

    if "fttr" in functions:
        failures.append("DTB 不应声明 fttr 灯（硬件直连不可控）")

    print("  已声明 function: " + ", ".join(sorted(functions)))

    if failures:
        print("::error::DTB LED 校验未通过：")
        for f in failures:
            print("  ::error::" + f)
        return 1

    print("OK  DTB LED 全部符合真机实测映射")
    return 0


if __name__ == "__main__":
    sys.exit(main())
