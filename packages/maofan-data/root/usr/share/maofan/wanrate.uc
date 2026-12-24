'use strict';
// 实时 WAN 字节计数（仪表盘顶部「下载速率 / 上传速率」专用）
//
// 只做三件事：取当前在线 WAN 设备名 → 读 sysfs 计数器 → 带上单调时间输出。
// 不解析 UCI、不跑 ubus，单次调用只有「一个很小的 json + 每设备两个 sysfs 读」，
// 因此前端可以按 1 秒频率调用而不影响路由器。
//
// 设备清单来自采集器写的 /tmp/maofan-history.json（3 秒刷新一次，含 up_devices），
// 采集器没跑或文件缺失时退化为 history 里的 device 主接口；都拿不到就返回 null，
// 前端会自动回退到 snapshot 里的速率字段。

import * as fs from 'fs';

const HISTORY_PATH = '/tmp/maofan-history.json';

function read_uptime() {
	let raw = fs.readfile('/proc/uptime');
	if (!raw)
		return null;
	let parts = split(trim(raw), /\s+/);
	return length(parts) ? +parts[0] : null;
}

function num(path) {
	let v = fs.readfile(path);
	return v == null ? null : +trim(v);
}

function wan_devices() {
	let raw = fs.readfile(HISTORY_PATH);
	if (!raw)
		return [];
	try {
		let data = json(raw);
		// 优先物理口（ethX）：pppoe-wan 的计数器每次重拨清零，物理口从开机累计
		for (let key in ['up_count_devices', 'up_phy_devices', 'up_devices']) {
			let list = data[key];
			if (type(list) != 'array')
				continue;
			let out = [];
			for (let dev in list)
				if (type(dev) == 'string' && match(dev, /^[A-Za-z0-9_.:-]{1,32}$/))
					push(out, dev);
			if (length(out))
				return out;
		}
		if (type(data?.device) == 'string' && match(data.device, /^[A-Za-z0-9_.:-]{1,32}$/))
			return [data.device];
		return [];
	} catch (e) {
		return [];
	}
}

let rx = 0, tx = 0, used = [], seen = {};
for (let dev in wan_devices()) {
	if (seen[dev])
		continue;
	seen[dev] = true;
	let r = num('/sys/class/net/' + dev + '/statistics/rx_bytes');
	let t = num('/sys/class/net/' + dev + '/statistics/tx_bytes');
	if (r == null || t == null)
		continue;
	rx += r;
	tx += t;
	push(used, dev);
}

let mono = read_uptime();
print(sprintf('%J\n', {
	t: mono == null ? null : int(mono * 1000),
	rx: length(used) ? rx : null,
	tx: length(used) ? tx : null,
	dev: used
}));
