# SPDX-License-Identifier: MIT
#
# Mdns 的 LuCI 应用：服务开关 / 后台端口 / 状态查看 / 一键打开面板。
# 只负责 LuCI 前端部分；二进制、procd 服务脚本和默认 UCI 配置在 packages/mdns 里。

include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-mdns
PKG_VERSION:=0.1.19
PKG_RELEASE:=1

PKG_LICENSE:=MIT
PKG_MAINTAINER:=18110512616

LUCI_TITLE:=LuCI support for Mdns (DDNS / reverse proxy / ACME)
LUCI_DESCRIPTION:=Manage the Mdns service: enable switch, admin port, status and panel link.
LUCI_DEPENDS:=+mdns +luci-base +rpcd-mod-file
LUCI_PKGARCH:=all

include $(TOPDIR)/feeds/luci/luci.mk

# 显式装盘，不依赖上游 luci.mk 版本的默认 root/htdocs 安装行为（fxfall/luci 分支较旧）
define Package/luci-app-mdns/install
	$(INSTALL_DIR) $(1)/www/luci-static/resources/view/mdns
	$(INSTALL_DATA) ./htdocs/luci-static/resources/view/mdns/overview.js $(1)/www/luci-static/resources/view/mdns/overview.js
	$(INSTALL_DIR) $(1)/usr/share/luci/menu.d
	$(INSTALL_DATA) ./root/usr/share/luci/menu.d/luci-app-mdns.json $(1)/usr/share/luci/menu.d/luci-app-mdns.json
	$(INSTALL_DIR) $(1)/usr/share/rpcd/acl.d
	$(INSTALL_DATA) ./root/usr/share/rpcd/acl.d/luci-app-mdns.json $(1)/usr/share/rpcd/acl.d/luci-app-mdns.json
endef

# call BuildPackage - OpenWrt buildroot signature
