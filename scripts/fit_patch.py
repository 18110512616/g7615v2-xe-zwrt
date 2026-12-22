#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 ZWRT initramfs FIT 里 DTB 的 partition 只读属性中和掉，产出“可写内存版”。

为什么需要：
  G7615V2 电信版首刷必须先在内存版（initramfs）里把 env_B 写进 mtd0、再 sysupgrade。
  上游 initramfs 的 DTB 把 u-boot 分区标成 read-only，内存版里 mtd0 全只读，写不进去。
  把 DTB 内字符串块里唯一的 `read-only\0` 等长改成 `read-onlX\0`（长度不变，FIT 结构不动），
  再按原算法重算 fdt-1 节点下 hash-1（crc32）与 hash-2（sha1），U-Boot 校验即可通过。

只改内存版，不动 flash 里的正式系统 DTB —— 正式系统的只读保护保持原样，更安全。

用法:
    fit_patch.py <src.itb> <dst.itb>
    fit_patch.py --check <file.itb>        # 只校验各子镜像 hash，不写盘
"""
import hashlib
import os
import struct
import sys
import zlib

FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


def _u32(blob, off):
    return struct.unpack('>I', blob[off:off + 4])[0]


def _strz(blob, off):
    end = blob.index(b'\x00', off)
    return blob[off:end].decode('utf-8', 'replace')


class Prop(object):
    __slots__ = ('name', 'voff', 'vlen', 'val')

    def __init__(self, name, voff, vlen, val):
        self.name = name
        self.voff = voff      # 值在整块 blob 里的绝对偏移（用于原地改）
        self.vlen = vlen
        self.val = val


class Node(object):
    __slots__ = ('name', 'props', 'children', 'path')

    def __init__(self, name):
        self.name = name
        self.props = {}
        self.children = []
        self.path = ''

    def child(self, name):
        for c in self.children:
            if c.name == name:
                return c
        raise KeyError('no child %r under %s' % (name, self.path))


def parse(blob):
    """解析 FIT（FDT）结构块，返回根节点。节点 path 形如 /images/fdt-1。"""
    magic = _u32(blob, 0)
    if magic != 0xD00DFEED:
        raise ValueError('不是 FDT/FIT 格式: magic=0x%08x' % magic)
    totalsize = _u32(blob, 4)
    off_struct = _u32(blob, 8)
    off_strings = _u32(blob, 12)
    size_struct = _u32(blob, 36)
    size_strings = _u32(blob, 32)
    if totalsize > len(blob):
        raise ValueError('totalsize %d > 文件长度 %d' % (totalsize, len(blob)))
    if off_struct + size_struct > len(blob) or off_strings + size_strings > len(blob):
        raise ValueError('结构块/字符串块越界')

    root = Node('')
    root.path = '/'
    stack = [root]
    pos = off_struct
    while pos < off_struct + size_struct:
        tag = _u32(blob, pos)
        pos += 4
        if tag == FDT_BEGIN_NODE:
            end = blob.index(b'\x00', pos)
            name = blob[pos:end].decode('utf-8', 'replace')
            pos = (end + 1 + 3) & ~3
            node = Node(name)
            node.path = ('' if stack[-1].path == '/' else stack[-1].path) + '/' + name
            stack[-1].children.append(node)
            stack.append(node)
        elif tag == FDT_END_NODE:
            if len(stack) == 1:
                raise ValueError('END_NODE 时栈已空，结构块损坏')
            stack.pop()
        elif tag == FDT_PROP:
            vlen = _u32(blob, pos)
            nameoff = _u32(blob, pos + 4)
            pos += 8
            pname = _strz(blob, off_strings + nameoff)
            stack[-1].props[pname] = Prop(pname, pos, vlen, bytes(blob[pos:pos + vlen]))
            pos = (pos + vlen + 3) & ~3
        elif tag == FDT_NOP:
            continue
        elif tag == FDT_END:
            break
        else:
            raise ValueError('未知 tag 0x%x @0x%x' % (tag, pos - 4))
    return root


def walk(node):
    yield node
    for c in node.children:
        for x in walk(c):
            yield x


def find(root, path):
    for n in walk(root):
        if n.path == path:
            return n
    raise KeyError('找不到节点 %s' % path)


def hval(algo, data):
    if algo == 'crc32':
        return (zlib.crc32(data) & 0xffffffff).to_bytes(4, 'big')
    if algo == 'sha1':
        return hashlib.sha1(data).digest()
    raise ValueError('不支持的 hash 算法 %r' % algo)


def verify_image(blob, node, quiet=False):
    """校验某个子镜像（kernel-1 / initrd-1 / fdt-1…）的 hash-1/hash-2。"""
    data = bytes(blob[node.props['data'].voff:node.props['data'].voff + node.props['data'].vlen])
    ok = True
    for hn in ('hash-1', 'hash-2'):
        if hn not in node.props and 'hash' in node.props:
            hn = 'hash'
            if hn not in node.props:
                continue
        h = node.child(hn)
        algo = h.props['algo'].val.rstrip(b'\x00').decode()
        want = h.props['value'].val
        got = hval(algo, data)
        same = (got == want)
        ok = ok and same
        if not quiet:
            print('  %-40s %-8s %s' % (node.path, algo, 'OK' if same else 'MISMATCH %s != %s' % (got.hex(), want.hex())))
    return ok


def verify_all(blob, quiet=False):
    root = parse(blob)
    ok = True
    for n in walk(root):
        if n.path.startswith('/images/') and '/' not in n.path[8:] and 'data' in n.props:
            ok = verify_image(blob, n, quiet=quiet) and ok
    return ok


def patch(src, dst):
    blob = bytearray(open(src, 'rb').read())
    root = parse(bytes(blob))
    fdt = find(root, '/images/fdt-1')
    voff, vlen = fdt.props['data'].voff, fdt.props['data'].vlen
    dt = bytes(blob[voff:voff + vlen])
    print('源文件: %s (%d 字节)' % (src, len(blob)))
    print('fdt-1 : off=0x%x len=%d' % (voff, vlen))
    print('打补丁前校验:')
    if not verify_all(blob, quiet=True):
        raise SystemExit('原始镜像 hash 已不符，拒绝在损坏文件上打补丁')
    print('  全部子镜像 hash OK')

    cnt = dt.count(b'read-only\x00')
    print('DTB 内 "read-only\\0" 出现次数: %d' % cnt)
    if cnt != 1:
        raise SystemExit('期望恰好 1 处，实际 %d 处 —— 上游 DTB 结构变了，请人工复核' % cnt)

    dt2 = dt.replace(b'read-only\x00', b'read-onlX\x00')
    assert len(dt2) == len(dt), '等长约束被破坏'
    blob[voff:voff + vlen] = dt2

    for hn in ('hash-1', 'hash-2'):
        h = fdt.child(hn)
        algo = h.props['algo'].val.rstrip(b'\x00').decode()
        calc = hval(algo, dt2)
        if len(calc) != h.props['value'].vlen:
            raise SystemExit('%s 值长度不符' % hn)
        blob[h.props['value'].voff:h.props['value'].voff + h.props['value'].vlen] = calc
        print('  更新 %s (%s) -> %s' % (hn, algo, calc.hex()))

    root2 = parse(bytes(blob))
    print('打补丁后校验:')
    if not verify_all(blob):
        raise SystemExit('补丁后 hash 校验失败')

    open(dst, 'wb').write(bytes(blob))
    dtb_path = os.path.splitext(dst)[0] + '.dtb'
    open(dtb_path, 'wb').write(dt2)
    print('\n已写出: %s (%d 字节)' % (dst, os.path.getsize(dst)))
    print('       %s (%d 字节)' % (dtb_path, os.path.getsize(dtb_path)))
    print('sha256: %s' % hashlib.sha256(bytes(blob)).hexdigest())


def main():
    args = [a for a in sys.argv[1:]]
    if not args or args[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    if args[0] == '--check':
        if len(args) != 2:
            print('用法: fit_patch.py --check <file.itb>')
            return 2
        ok = verify_all(open(args[1], 'rb').read())
        print('结果: %s' % ('全部 hash 通过' if ok else '存在不符'))
        return 0 if ok else 1
    if len(args) != 2:
        print('用法: fit_patch.py <src.itb> <dst.itb>')
        return 2
    patch(args[0], args[1])
    return 0


if __name__ == '__main__':
    sys.exit(main())
