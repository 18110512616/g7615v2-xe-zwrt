#!/usr/bin/env python3
"""校验编译产物 DTB（FDT）里 G7615V2-XE 面板灯的 GPIO / function 是否符合真机实测结果。

原先在 CI 里用 `dtc -I dtb -O dts` 反编译成文本再 awk/grep 匹配，但 FDT 里不保留
源码 label（如 `led_power:`），反编译后节点只剩名字 `led-power`，导致按 label 匹配的
规则永远命中空文本而误判。这里直接解析 FDT 结构块，按节点名读 `gpios` 单元格与
`function` 字符串，不再依赖 dtc 的文本输出格式。

真机实测基准（与上游 master `zx279133-zte-g7615v2.dts` 一致，出包后核验 DTB 落地）：
    电源  led-power  gpio1 6   function power
    无线  led-wlan   gpio1 13  function wlan
    WPS   led-wps    gpio0 6   function wps
    宽带  led-net    function internet（GPIO gpio1 12 不变）
    存储  led-usb    function storage（GPIO gpio0 13 不变）
    光纤  led-pon    pwm-leds 通道 3，function fiber
    光下联  led-fttr   &zx279201 1  function fttr（上游 2026-12 起声明，保留；
            只要求不抢占 power/wlan/wps 的控制器与线号）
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

    # 第 5 盏「光下联」：上游自 2026-12 起声明 led-fttr（&zx279201 1，FTTR 控制器自己的
    # GPIO），保留上游定义；只要求它不抢占已修正的三盏灯的控制器 + 线号。
    fttr_nodes = by_name.get("led-fttr", [])
    taken = {"10d10040": {6: "led-power", 13: "led-wlan"}, "10d10000": {6: "led-wps"}}
    for node in fttr_nodes:
        cells = gpio_cells(node)
        if cells is None:
            continue
        phandle, line, _flags = cells
        ctrl = phandle_map.get(phandle)
        ctrl_name = ctrl.name if ctrl else f"phandle={phandle}"
        print(f"  {'led-fttr':12} gpios=({phandle}, {line}) controller={ctrl_name} function=fttr")
        for addr, lines in taken.items():
            if addr in ctrl_name and line in lines:
                failures.append(
                    f"led-fttr 抢用了 {lines[line]} 的灯脚（{ctrl_name} line {line}）")
    if "fttr" in functions and not fttr_nodes:
        failures.append("DTB 声明了 function=fttr 但找不到 led-fttr 节点")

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
