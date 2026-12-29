#
# wg-server —— WireGuard 服务端首启播种（纯脚本包，不含二进制）
#
# 提供：
#   /etc/uci-defaults/90-wg-server   首启生成服务端密钥、wg0 接口与防火墙规则（只跑一次）
#   /usr/sbin/wg-client              一键加客户端：分配地址、写 peer、出 .conf 与二维码
#
# 运行时依赖 wireguard-tools（wg / wg genkey）与 kmod-wireguard，由 config 一并选中。
#
include $(TOPDIR)/rules.mk

PKG_NAME:=wg-server
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=MIT
PKG_MAINTAINER:=18110512616

include $(INCLUDE_DIR)/package.mk

define Package/wg-server
  SECTION:=net
  CATEGORY:=Network
  SUBMENU:=VPN
  TITLE:=WireGuard server bootstrap (wg0 + firewall + client helper)
  DEPENDS:=+kmod-wireguard +wireguard-tools
  PKGARCH:=all
endef

define Package/wg-server/description
 把本机一键配成 WireGuard 服务端：首启生成密钥、建 wg0（默认 192.168.9.1/24、
 UDP 51820）、加 fw4 的 wg zone / 转发 / 放行规则；之后用 wg-client 命令
 生成客户端配置与二维码。已存在任何 wireguard 接口时不会覆盖。
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
endef

define Build/Compile
endef

define Package/wg-server/install
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) ./files/uci-defaults/90-wg-server $(1)/etc/uci-defaults/90-wg-server
	$(INSTALL_BIN) ./files/usr/sbin/wg-client $(1)/usr/sbin/wg-client
endef

$(eval $(call BuildPackage,wg-server))
