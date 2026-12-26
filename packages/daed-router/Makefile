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
PKG_VERSION:=0.6.100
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
	# ---- core state 目录权限补丁（v1.0.18）----
	# 上游 init 顺序：mkdir /etc/daed → chmod 700 /etc/daed → daed prepare-luci → daed run。
	# 而 /etc/daed/cores 是 prepare-luci 现建的（Go MkdirAll，默认 0755；ipk 内并不带
	# /etc/daed 目录），于是 cores 永远不是 0700。daed 的 core manager 要求 core state
	# 目录必须 0700，构造阶段直接 fatal："Core state unavailable: unsafe_core_state"，
	# procd crash loop 10 次、2023 端口不监听（0.6.98 真机实测）。
	# 补法：把 cores 挪进 init 的 mkdir/chmod 清单 —— 它先存在且 0700，prepare-luci 的
	# MkdirAll 对已存在目录不改权限，检查即通过。
	# v1.0.19 起改用 0.6.100：上游 init 第 48-49 行已原生把 /etc/daed/cores 并进
	# mkdir/chmod 清单，上面这条 sed 只对旧包兜底（未命中是正常的），下面的 grep
	# 断言对新旧两种 init 形态都成立 —— 换包后若上游又把 cores 拿掉，构建直接失败。
	$(SED) 's#/etc/daed /var/log/daed /var/run/daed#/etc/daed /etc/daed/cores /var/log/daed /var/run/daed#' \
		$(PKG_BUILD_DIR)/root-daed/etc/init.d/daed
	grep -q '/etc/daed/cores' $(PKG_BUILD_DIR)/root-daed/etc/init.d/daed || \
		{ echo "daed init: cores 权限补丁未命中（上游 init 脚本结构变了）" >&2; false; }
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
