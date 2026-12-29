# luci-app-mdns

Mdns 的 LuCI 面板（菜单：**服务 → Mdns**）。只含前端与菜单/权限声明，主体在 `packages/mdns`。

## 装了什么

| 路径 | 作用 |
|---|---|
| `/www/luci-static/resources/view/mdns/overview.js` | JS 视图（LuCI 21.02+ 均可，不需要 Lua 视图） |
| `/usr/share/luci/menu.d/luci-app-mdns.json` | 菜单项 `admin/services/mdns` |
| `/usr/share/rpcd/acl.d/luci-app-mdns.json` | 权限：uci `mdns`、执行 `/etc/init.d/mdns`、读 `/etc/mdns/mdns.json` |

## 页面能做什么

- 服务开关（`mdns.main.enabled`）、管理端口（`mdns.main.port`）、配置文件路径（`mdns.main.conf`）
- 显示 `init.d/mdns status` 的运行状态
- 启动 / 停止 / 重启
- 一键打开 Mdns 自己的 Web 面板（`http://<当前主机>:<port>/`）

DDNS 记录、反向代理规则、ACME 证书这些业务配置都在 Mdns 自己的面板里做，不在 LuCI 里重复实现。

## 依赖

`+mdns`（二进制与 procd 脚本）、`+luci-base`、`+rpcd-mod-file`（视图里用 `fs.exec` 查服务状态）。
