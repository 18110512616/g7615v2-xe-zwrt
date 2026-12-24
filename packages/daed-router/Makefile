# SPDX-License-Identifier: MIT
#
# NaiLink（daed-router）透明代理 —— 自有 fork 预编译资产打包
#
# 主包 daed-router 不在本固件树交叉编译 Go 后端 / btf-probe / luci-proxy，
# 而是从 https://github.com/18110512616/NaiLink 的 Release 下载对应 aarch64
# 预编译 ipk，解出 data.tar.gz 根文件系统后随固件打包；面板（arch all）的
# 脚本 / 视图 / ACL 较小，直接内置在本目录 luci-rootfs/ 下。
#
# 依赖对齐 NaiLink openwrt/Makefile 的 Depends：
#   ca-bundle jshn jsonfilter uclient-fetch
#   kmod-sched-core kmod-sched-bpf kmod-veth v2ray-geoip v2ray-geosite

include $(TOPDIR)/rules.mk

PKG_NAME:=daed-router
PKG_VERSION:=0.6.98
PKG_RELEASE:=1
PKG_LICENSE:=MIT AGPL-3.0-only
PKG_MAINTAINER:=18110512616

PKG_SOURCE:=daed-router-$(PKG_VERSION)-aarch64_cortex-a53.ipk
PKG_SOURCE_URL:=https://github.com/18110512616/NaiLink/releases/download/openwrt-v$(PKG_VERSION)
PKG_HASH:=skip
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)

include $(INCLUDE_DIR)/package.mk

define Package/daed-router
  SECTION:=net
  CATEGORY:=Network
  TITLE:=NaiLink router runtime
  URL:=https://github.com/18110512616/NaiLink
  DEPENDS:=+ca-bundle +jshn +jsonfilter +uclient-fetch \
    +kmod-sched-core +kmod-sched-bpf +kmod-veth \
    +v2ray-geoip +v2ray-geosite
  CONFLICTS:=daed
  PKGARCH:=aarch64_cortex-a53
endef

define Package/daed-router/conffiles
/etc/config/daed
endef

define Package/luci-app-daed-router
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=3. Applications
  TITLE:=LuCI support for NaiLink
  DEPENDS:=+daed-router +luci-base +rpcd
  CONFLICTS:=luci-app-daed
  PKGARCH:=all
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)/root-daed
	# 外层 .ipk 是 gzip tar（成员带 ./ 前缀），只取 data.tar.gz 解出根文件系统（control/postinst 不重放）
	$(HOST_TAR) -xzOf $(DL_DIR)/$(PKG_SOURCE) ./data.tar.gz | $(HOST_TAR) -xzC $(PKG_BUILD_DIR)/root-daed
endef

define Build/Compile
endef

define Package/daed-router/install
	$(CP) $(PKG_BUILD_DIR)/root-daed/* $(1)/
endef

define Package/luci-app-daed-router/install
	$(CP) ./luci-rootfs/* $(1)/
endef

define Package/luci-app-daed-router/postinst
#!/bin/sh
[ -n "$$IPKG_INSTROOT" ] && exit 0
rm -f /tmp/luci-indexcache /tmp/luci-indexcache.*.json
rm -rf /tmp/luci-modulecache
/etc/init.d/rpcd reload
exit 0
endef

$(eval $(call BuildPackage,daed-router))
$(eval $(call BuildPackage,luci-app-daed-router))
