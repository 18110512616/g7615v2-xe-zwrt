# SPDX-License-Identifier: MIT
#
# Mdns：轻量 DDNS / 域名反向代理 / ACME 证书工具（Go 单文件二进制，内嵌管理后台）。
# 上游产物是 GitHub Release 里的裸 ELF（无压缩包），这里按目标架构取对应文件。

include $(TOPDIR)/rules.mk

PKG_NAME:=mdns
PKG_VERSION:=0.1.19
PKG_RELEASE:=1

PKG_LICENSE:=MIT
PKG_MAINTAINER:=18110512616

MDNS_ARCH:=
PKG_HASH:=

ifeq ($(ARCH),aarch64)
  MDNS_ARCH:=arm64
  PKG_HASH:=f7c25729a06d0eba6037ca747f9eedf4036e8d5a9c54091968497ddd072da33a
else ifeq ($(ARCH),x86_64)
  MDNS_ARCH:=amd64
  PKG_HASH:=899b111adb2325808a83114198ffebc202cab15438ad7e92e0ad736c17ecb9cf
else ifeq ($(ARCH),mipsel)
  MDNS_ARCH:=mipsle
  PKG_HASH:=1e3cf33cd04cadc1c0092dbe1bc617c21cee8bb06aaf5cfff5cf785328b69706
endif

PKG_SOURCE:=mdns-linux-$(MDNS_ARCH)
PKG_SOURCE_URL:=https://github.com/18110512616/mdns/releases/download/v$(PKG_VERSION)
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)

include $(INCLUDE_DIR)/package.mk

define Package/mdns
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Mdns - DDNS / reverse proxy / ACME
  DEPENDS:=@(aarch64||x86_64||mipsel)
  URL:=https://github.com/18110512616/mdns
endef

define Package/mdns/description
 Mdns 是轻量级 OpenWrt 路由工具：Cloudflare DDNS、域名反向代理、
 ACME 证书自动申请续签，管理面板内嵌在二进制里（默认 :8888）。
endef

define Package/mdns/conffiles
/etc/config/mdns
endef

# 下载下来就是可直接运行的裸 ELF，没有解包步骤，直接放进 build 目录
define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(CP) $(DL_DIR)/$(PKG_SOURCE) $(PKG_BUILD_DIR)/mdns
	$(Build/Patch)
endef

define Build/Compile
endef

define Package/mdns/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/mdns $(1)/usr/bin/mdns
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/mdns.init $(1)/etc/init.d/mdns
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/mdns.config $(1)/etc/config/mdns
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/uci-defaults/90-mdns $(1)/etc/uci-defaults/90-mdns
endef

define Package/mdns/postinst
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] || {
	/etc/init.d/mdns enable
	/etc/init.d/mdns restart
}
exit 0
endef

define Package/mdns/prerm
#!/bin/sh
if [ -z "$${IPKG_INSTROOT}" ] && [ "$${PKG_UPGRADE}" != 1 ]; then
	/etc/init.d/mdns stop
	/etc/init.d/mdns disable
fi
exit 0
endef

$(eval $(call BuildPackage,mdns))
