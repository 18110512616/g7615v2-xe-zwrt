include $(TOPDIR)/rules.mk

PKG_NAME:=lucky
PKG_VERSION:=3.5.0
PKG_RELEASE:=2

PKG_SOURCE:=lucky_$(PKG_VERSION)_Linux_arm64.tar.gz
PKG_SOURCE_URL:=https://github.com/gdy666/lucky/releases/download/v$(PKG_VERSION)
PKG_HASH:=e79982e1733d51b3237838e251bbc606e65aad1904884fb65a427d57bb6f83e3

PKG_LICENSE:=Apache-2.0
PKG_LICENSE_FILES:=LICENSE
PKG_MAINTAINER:=18110512616
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)

include $(INCLUDE_DIR)/package.mk

define Package/lucky
  SECTION:=net
  CATEGORY:=Network
  SUBMENU:=Web Servers/Proxies
  TITLE:=Lucky 内网穿透 / 反代 / DDNS / 端口转发
  URL:=https://github.com/gdy666/lucky
  DEPENDS:=+ca-bundle
endef

define Package/lucky/description
 预编译 aarch64 静态二进制（上游官方 release，不做本地编译）。
 集成端口转发、内网穿透(STUN)、DDNS、反向代理、Web 服务、
 WebDAV、远程桌面等能力，自带 Web 面板，默认监听 :16601。
 包内只放二进制与 procd 启动脚本，配置由 Lucky 自身在 /etc/lucky 维护。
endef

# 上游 tarball 没有顶层目录（根下直接是 lucky / LICENSE / scripts/），
# 默认的 PKG_UNPACK 是 `tar -C $(PKG_BUILD_DIR)/..`，会把文件散到 build_dir 根下，
# 导致 $(PKG_BUILD_DIR)/lucky 不存在、安装阶段报 cannot stat。这里改成解进 $(PKG_BUILD_DIR)。
define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	tar -xzf $(DL_DIR)/$(PKG_SOURCE) -C $(PKG_BUILD_DIR)
endef

define Build/Configure
endef

define Build/Compile
endef

define Package/lucky/install
	$(INSTALL_DIR) $(1)/usr/share/lucky
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/lucky $(1)/usr/share/lucky/lucky
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/lucky.init $(1)/etc/init.d/lucky
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/lucky.config $(1)/etc/config/lucky
	$(INSTALL_DIR) $(1)/etc/lucky
	$(INSTALL_DIR) $(1)/usr/share/lucky/data
endef

$(eval $(call BuildPackage,lucky))
