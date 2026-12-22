#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从本机原厂 U-Boot env 备份生成两份可写入的 env 块（各 128 KiB）：

  env_A_tftp_initramfs.bin   首刷用：U-Boot 上电从 TFTP 拉 zwrt.itb（-mod.itb 改名）进内存版
  env_B_flash_boot.bin       终态用：U-Boot 从 flash 的 kernel(mtd6) + ubi(mtd7) 启动

env 块格式（G7615V2 原厂 U-Boot）：
  offset 0x0..0x3   uint32 小端 CRC32，覆盖块内 [4 : 0x20000]
  offset 0x4..      NUL 分隔的 "key=value" 文本，末尾 \0\0，其余补 0

只改动这几个键，其余键原样保留、原顺序保留：
  env_A: bootcmd / initrd_high / serverip / ipaddr
  env_B: bootcmd / initrd_high / mtdparts / serverip / ipaddr

用法：
  # 自动识别：整片备份（>= 0x2a0000 字节）自动截 0x280000 起的 128 KiB；或直接给 env 块（131072 字节）
  python3 make_env.py --src mtd0_whole_flash.bin --out ./env
  python3 make_env.py --src env_cur_from_device.bin --out ./env --serverip 192.168.1.169
  python3 make_env.py --src mtd0_whole_flash.bin --out ./env --offset 0x280000
  python3 make_env.py --src env_A_tftp_initramfs.bin --show     # 只解析/校验，不写盘

默认 serverip=192.168.1.169（刷机 PC 的静态 IP，必须与 PC 实际 IP 一致），ipaddr=192.168.1.1。
"""
import argparse
import hashlib
import ipaddress
import os
import struct
import sys
import zlib

ENV_BLOCK_SIZE = 0x20000          # 128 KiB
DEFAULT_FLASH_ENV_OFFSET = 0x280000

# 刷入 ZWRT 后的 flash 分区布局（与 target DTS 一致；前 23 MiB 与原厂相同）
FINAL_MTDPARTS = (
    'mtdparts=spi-nand0:256m@0x0(whole flash),3m@0x0(u-boot),2m@0x300000(others),'
    '2m@0x500000(parameter tags),2m@0x700000(wlan),8m@0x900000(usercfg),'
    '6m@0x1100000(preplugin),16m@0x1700000(kernel),216m@0x2700000(ubi),'
    '1m@0xff00000(bbt_reserved)'
)

BOOTCMD_TFTP = 'tftpboot 0x88000000 zwrt.itb; bootm 0x88000000#config-1'
BOOTCMD_FLASH = 'mtd read kernel 0x88000000; bootm 0x88000000#config-1'
INITRD_HIGH = '0x8f800000'


def crc32_block(blk):
    """U-Boot env 的 CRC：小端 uint32，覆盖整块 [4:] 共 131068 字节。"""
    return zlib.crc32(blk[4:]) & 0xffffffff


def load_env_block(src, offset=None):
    """读入 env 块；整片备份按 offset（默认 0x280000）截取。"""
    raw = open(src, 'rb').read()
    if offset is None and len(raw) != ENV_BLOCK_SIZE:
        offset = DEFAULT_FLASH_ENV_OFFSET
    if offset is not None:
        if offset + ENV_BLOCK_SIZE > len(raw):
            raise SystemExit('源文件 %s 只有 %d 字节，切不出 0x%x 起的 128 KiB（是否不是整片/分区备份？）'
                             % (src, len(raw), offset))
        blk = raw[offset:offset + ENV_BLOCK_SIZE]
        print('源文件: %s (%d 字节) → 截取 0x%x 处 %d 字节' % (src, len(raw), offset, ENV_BLOCK_SIZE))
    else:
        blk = raw
        print('源文件: %s (%d 字节，按 env 块整块读入)' % (src, len(raw)))
    stored, = struct.unpack('<I', blk[:4])
    calc = crc32_block(blk)
    print('CRC32: stored=0x%08x calc=0x%08x %s' % (stored, calc, 'OK' if stored == calc else 'MISMATCH'))
    if stored != calc:
        raise SystemExit('CRC 不一致：这不是一份有效的原厂 env 块（偏移不对或文件损坏），拒绝继续。')
    return blk


def parse_env(blk):
    """按原顺序解析 key=value 列表。"""
    body = blk[4:]
    end = body.find(b'\x00\x00')
    if end < 0:
        raise SystemExit('env 数据区没有找到 \\0\\0 结束符，格式异常')
    if any(body[end + 1:]):
        raise SystemExit('env 结束符之后存在非零数据，格式异常')
    entries = {}
    order = []
    for part in body[:end + 1].split(b'\x00'):
        if not part:
            continue
        k, sep, v = part.partition(b'=')
        if not sep:
            raise SystemExit('env 中存在无等号的条目: %r' % part[:60])
        ks = k.decode('latin-1')
        if ks in entries:
            raise SystemExit('env 中存在重复键: %s' % ks)
        entries[ks] = v.decode('latin-1')
        order.append(ks)
    return entries, order


def build_env(entries, order):
    """按给定键序重新拼成 128 KiB env 块（含 CRC、零填充）。"""
    for k in order:
        if '=' in k or '\x00' in k or '\x00' in entries[k]:
            raise SystemExit('非法字符出现在键/值中: %r' % k)
    data = b''.join(('%s=%s' % (k, entries[k])).encode('latin-1') + b'\x00' for k in order) + b'\x00'
    if 4 + len(data) > ENV_BLOCK_SIZE:
        raise SystemExit('env 数据 %d 字节超出 128 KiB 块容量' % len(data))
    blk = bytearray(ENV_BLOCK_SIZE)
    blk[4:4 + len(data)] = data
    crc = crc32_block(blk)
    struct.pack_into('<I', blk, 0, crc)
    # 自检：CRC 成立、尾部全零、能被正常解析回来
    assert crc == crc32_block(blk)
    assert not any(blk[4 + len(data):])
    chk, chk_order = parse_env(bytes(blk))
    assert chk == entries and chk_order == order
    return bytes(blk), crc, len(data)


def make_variant(entries, order, changes):
    """在原 env 上只改 changes 里的键（新键追加到末尾），返回 (块, 改动明细)。"""
    new_entries = dict(entries)
    new_order = list(order)
    diff = []
    for k, v in changes.items():
        old = new_entries.get(k)
        if old == v:
            continue
        new_entries[k] = v
        if k not in new_order:
            new_order.append(k)
        diff.append((k, old, v))
    blk, crc, dlen = build_env(new_entries, new_order)
    return blk, crc, dlen, diff


def check_ip(name, value):
    try:
        ipaddress.IPv4Address(value)
    except ValueError:
        raise SystemExit('%s 不是合法的 IPv4 地址: %r' % (name, value))
    return value


def main():
    ap = argparse.ArgumentParser(
        description='从原厂 env 备份生成 env_A（TFTP 引导）与 env_B（flash 启动）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    ap.add_argument('--src', required=True, help='原厂 env 块（131072 字节）或整片/分区备份（含 0x280000 处 env）')
    ap.add_argument('--offset', default=None, help='从备份中截取 env 块的字节偏移（默认：文件不是 128 KiB 时用 0x280000）')
    ap.add_argument('--out', default='./env', help='输出目录（默认 ./env）')
    ap.add_argument('--serverip', default='192.168.1.169', help='刷机 PC 的静态 IP（写入 env_A/B 的 serverip，默认 192.168.1.169）')
    ap.add_argument('--ipaddr', default='192.168.1.1', help='U-Boot 自身 IP（默认 192.168.1.1）')
    ap.add_argument('--show', action='store_true', help='只解析并打印 env 内容，不生成文件')
    a = ap.parse_args()

    serverip = check_ip('--serverip', a.serverip)
    ipaddr = check_ip('--ipaddr', a.ipaddr)
    offset = None
    if a.offset is not None:
        offset = int(a.offset, 0)

    blk = load_env_block(a.src, offset)
    entries, order = parse_env(blk)
    print('共 %d 个键，顺序: %s' % (len(order), order))
    for k in order:
        val = entries[k]
        shown = val if len(val) <= 100 else val[:97] + '...'
        print('  %-16s = %s' % (k, shown))
    if a.show:
        return 0

    os.makedirs(a.out, exist_ok=True)
    outputs = []

    # ---------------- env_A：一次性 TFTP 引导内存版 ----------------
    A = {
        'bootcmd': BOOTCMD_TFTP,
        'initrd_high': INITRD_HIGH,
        'serverip': serverip,
        'ipaddr': ipaddr,
    }
    blkA, crcA, lenA, diffA = make_variant(entries, order, A)

    # ---------------- env_B：终态从 flash 启动 ----------------
    B = {
        'bootcmd': BOOTCMD_FLASH,
        'initrd_high': INITRD_HIGH,
        'mtdparts': FINAL_MTDPARTS,
        'serverip': serverip,
        'ipaddr': ipaddr,
    }
    blkB, crcB, lenB, diffB = make_variant(entries, order, B)

    for name, data, crc, dlen, diff, title in (
        ('env_A_tftp_initramfs.bin', blkA, crcA, lenA, diffA, 'env_A（TFTP 引导内存版）'),
        ('env_B_flash_boot.bin', blkB, crcB, lenB, diffB, 'env_B（终态，从 flash 启动）'),
    ):
        p = os.path.join(a.out, name)
        with open(p, 'wb') as f:
            f.write(data)
        print('\n== %s → %s' % (title, p))
        print('   size=%d crc=0x%08x data_len=%d' % (len(data), crc, dlen))
        print('   md5    %s' % hashlib.md5(data).hexdigest())
        print('   sha256 %s' % hashlib.sha256(data).hexdigest())
        print('   相对原厂改动:')
        for k, old, new in diff:
            print('     %-12s %r → %r' % (k, old, new))
        outputs.append(p)

    print('\n完成。把两份文件放进 PC 侧 HTTP 目录（设备通过 9001 下载为 env_A.bin / env_B.bin）即可。')
    return 0


if __name__ == '__main__':
    sys.exit(main())