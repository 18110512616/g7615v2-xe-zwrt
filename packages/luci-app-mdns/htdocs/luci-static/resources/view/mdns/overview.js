'use strict';
'require view';
'require form';
'require fs';
'require uci';
'require ui';
'require tools.widgets as widgets';

function svcStatus(res) {
	if (!res || typeof res.stdout !== 'string')
		return '-';
	var out = res.stdout.trim();
	return out === '' ? '-' : out;
}

return view.extend({
	load: function() {
		return Promise.all([
			uci.load('mdns'),
			L.resolveDefault(fs.exec('/etc/init.d/mdns', [ 'status' ]), {})
		]);
	},

	render: function(data) {
		var m, s, o, self = this;
		var port = uci.get('mdns', 'main', 'port') || '8888';
		var panel = 'http://' + window.location.hostname + ':' + port + '/';

		m = new form.Map('mdns', _('Mdns'),
			_('轻量级 DDNS / 域名反向代理 / ACME 证书工具，由 Mdns 二进制在后台常驻提供 Web 面板。'));

		s = m.section(form.NamedSection, 'main', 'mdns', _('服务状态'));
		s.anonymous = true;
		s.addremove = false;

		o = s.option(form.DummyValue, '_state', _('运行状态'));
		o.rawhtml = true;
		o.cfgvalue = function() {
			return svcStatus(data[1]);
		};

		o = s.option(form.DummyValue, '_panel', _('管理面板'));
		o.rawhtml = true;
		o.cfgvalue = function() {
			return E('a', {
				'href': panel,
				'target': '_blank',
				'rel': 'noopener noreferrer'
			}, panel);
		};

		s = m.section(form.NamedSection, 'main', 'mdns', _('基本设置'));
		s.anonymous = true;
		s.addremove = false;

		o = s.option(form.Flag, 'enabled', _('启用服务'),
			_('启用后开机自启，并由 procd 守护（异常退出自动拉起）。'));
		o.rmempty = false;
		o.default = '1';

		o = s.option(form.Value, 'port', _('后台端口'),
			_('Mdns Web 管理面板监听端口，修改后需重启服务。'));
		o.datatype = 'port';
		o.placeholder = '8888';
		o.default = '8888';

		o = s.option(form.Value, 'conf', _('配置文件'),
			_('mdns.json 的绝对路径，DDNS / 反向代理 / 证书配置都存在这个文件里。'));
		o.placeholder = '/etc/mdns/mdns.json';
		o.default = '/etc/mdns/mdns.json';
		o.rmempty = false;

		s = m.section(form.NamedSection, 'main', 'mdns', _('服务操作'));
		s.anonymous = true;
		s.addremove = false;

		o = s.option(form.DummyValue, '_ops', _('操作'));
		o.rawhtml = true;
		o.cfgvalue = function() {
			return E('div', { 'style': 'display:flex;gap:8px;flex-wrap:wrap' }, [
				E('button', {
					'class': 'cbi-button cbi-button-action',
					'click': function(ev) { ev.preventDefault(); return self.execAction('restart', _('重启')); }
				}, _('重启')),
				E('button', {
					'class': 'cbi-button cbi-button-action',
					'click': function(ev) { ev.preventDefault(); return self.execAction('start', _('启动')); }
				}, _('启动')),
				E('button', {
					'class': 'cbi-button cbi-button-reset',
					'click': function(ev) { ev.preventDefault(); return self.execAction('stop', _('停止')); }
				}, _('停止'))
			]);
		};

		return m.render();
	},

	execAction: function(action, label) {
		ui.showModal(_('请稍候'), [
			E('p', { 'class': 'spinning' }, _('正在执行：%s…').format(label))
		]);

		return fs.exec('/etc/init.d/mdns', [ action ]).then(function(res) {
			ui.hideModal();

			if (res.code !== 0)
				throw new Error((res.stderr || res.stdout || _('操作失败')).trim());

			ui.addNotification(null, E('p', {}, _('%s成功').format(label)), 'info');
			window.setTimeout(function() { location.reload(); }, 800);
		}).catch(function(e) {
			ui.hideModal();
			ui.addNotification(null, E('p', {}, e.message), 'danger');
		});
	}
});
