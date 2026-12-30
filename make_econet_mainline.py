#!/usr/bin/env python3
"""Generate ECONET EN7581 patches adapted to pbs05/ponwrt master and uboot-an758x v2026.07-4."""
import difflib, os, pathlib

ROOT = pathlib.Path("E:/TeleAgent/BUILD_SIDE/ECONET_MAINLINE")
PONWRT = pathlib.Path("E:/TeleAgent/BUILD_SIDE/ponwrt_mainline/ponwrt-master")
UBOOT = pathlib.Path("E:/TeleAgent/BUILD_SIDE/ponwrt_mainline/uboot-an758x-2026.07-4")
OLD = pathlib.Path("E:/TeleAgent/backup/AN7581CT")

def norm(text):
    text = text.replace("\r\n", "\n")
    if not text.endswith("\n"):
        text += "\n"
    return text

def diff_header(a, b):
    return f"diff --git a/{a} b/{b}\n"

def unified_file(path, old_text, new_text):
    """Unified diff with git-style headers for a modified file."""
    old_lines = norm(old_text).splitlines(keepends=True)
    new_lines = norm(new_text).splitlines(keepends=True)
    out = diff_header(path, path)
    out += f"--- a/{path}\n+++ b/{path}\n"
    out += "".join(difflib.unified_diff(old_lines, new_lines, fromfile=f"a/{path}", tofile=f"b/{path}", n=3))
    return out

def unified_new(path, new_text):
    """Unified diff with git-style headers for a new file."""
    lines = norm(new_text).splitlines(keepends=True)
    out = diff_header(path, path)
    out += "new file mode 100644\n"
    out += "--- /dev/null\n+++ b/" + path + "\n"
    out += "@@ -0,0 +1," + str(len(lines)) + " @@\n"
    out += "".join("+" + l for l in lines)
    if not out.endswith("\n"):
        out += "\n"
    return out

# ---------------- PonWrt: DTS + Device ----------------
dts_text = norm((OLD / "econet-en7581-ponwrt-dts.patch").read_text(encoding="utf-8"))
dts_lines = [l[1:] for l in dts_text.splitlines() if l.startswith("+") and not l.startswith("+++")]
dts_body = "\n".join(dts_lines) + "\n"

# BOB calibration really lives at factory volume offset 0x1c0400, not 0x2000.
dts_body = dts_body.replace(
    "pon_calibration: calibration@2000 {",
    "pon_calibration: calibration@1c0400 {")
dts_body = dts_body.replace(
    "reg = <0x00002000 0x00000200>;",
    "reg = <0x001c0400 0x00000200>;")

# Board-level TX_DISABLE (GPIO38, active-high) MUST be declared so the EN7572
# driver clears it at Soft_Release.  Without it the external 10G-EPON optics
# stay hardware-disabled and PON cannot register after reboot
# (tx_bias=0 / tx_path_ready=0 / register_acks=0).  Force-enable it here so
# the upstream dts patch can never ship with this line commented out again.
dts_body = dts_body.replace(
    "/* tx-disable-gpios = <&en7581_pinctrl 38 GPIO_ACTIVE_HIGH>; */",
    "tx-disable-gpios = <&en7581_pinctrl 38 GPIO_ACTIVE_HIGH>;")

mk_path = "target/linux/airoha/image/an7581.mk"
mk_old = norm((PONWRT / mk_path).read_text(encoding="utf-8"))
anchor = "TARGET_DEVICES += h3c_hm2004-du\n"
assert anchor in mk_old, "mainline anchor missing"

device_block = """define Device/econet_en7581
  $(call Device/FitImageLzma)
  DEVICE_VENDOR := ECONET
  DEVICE_MODEL := EN7581 xPON ONU (FTTR)
  DEVICE_DTS := an7581-econet-en7581
  KERNEL_LOADADDR := 0x8a000000
  BLOCKSIZE := 128k
  PAGESIZE := 2048
  UBOOTENV_IN_UBI := 1
  KERNEL_IN_UBI := 1
  KERNEL := kernel-bin | libdeflate-gzip
  KERNEL_INITRAMFS := kernel-bin | lzma | \\
\tfit lzma $$(KDIR)/image-$$(DEVICE_DTS).dtb with-initrd | pad-to 128k
  KERNEL_INITRAMFS_SUFFIX := -recovery.itb
  IMAGES := sysupgrade.itb
  IMAGE/sysupgrade.itb := append-kernel | \\
\tfit gzip $$(KDIR)/image-$$(DEVICE_DTS).dtb external-static-with-rootfs | \\
\tappend-metadata
  # Full build: PON + ETH + WiFi + LuCI(zh-cn) + USB storage.
  DEVICE_PACKAGES := kmod-gpio-button-hotplug kmod-leds-gpio \\
\tkmod-phy-airoha-en8811h kmod-airoha-en7572 kmod-airoha-xpon \\
\tairoha-ponctl airoha-pond luci-app-pon \\
\tkmod-mt7915e kmod-mt7916-firmware wpad-openssl \\
\tfitblk nand-utils ubi-utils \\
\tluci luci-ssl luci-compat \\
\tluci-i18n-base-zh-cn luci-i18n-firewall-zh-cn \\
\tluci-i18n-status-zh-cn luci-i18n-network-zh-cn \\
\tluci-i18n-system-zh-cn luci-i18n-opkg-zh-cn \\
\tluci-app-firewall luci-app-opkg \\
\tkmod-usb-core kmod-usb-xhci-mtk kmod-usb3 \\
\tkmod-usb-storage kmod-usb-storage-uas usbutils \\
\tblock-mount kmod-fs-ext4 kmod-fs-vfat kmod-fs-exfat \\
\tkmod-nls-utf8 \\
\tethtool
endef
TARGET_DEVICES += econet_en7581

"""
mk_new = mk_old.replace(anchor, anchor + device_block, 1)

ponwrt_patch = (
    "From: ECONET EN7581 port <local>\n"
    "Subject: [PATCH] airoha: an7581: add ECONET EN7581 xPON ONU (FTTR)\n\n"
    "Signed-off-by: ECONET EN7581 port <local>\n\n"
    + unified_new("target/linux/airoha/dts/an7581-econet-en7581.dts", dts_body)
    + unified_file(mk_path, mk_old, mk_new)
)

# ---------------- U-Boot: defconfig / env / u-boot.dtsi / upstream dts / build script ----------------
ub_def_old = norm((UBOOT / "configs/an7581_unionman_ung00a_defconfig").read_text(encoding="utf-8"))
ub_def_new = (ub_def_old
    .replace('CONFIG_DEFAULT_DEVICE_TREE="airoha/an7581-unionman-ung00a"', 'CONFIG_DEFAULT_DEVICE_TREE="airoha/an7581-econet-en7581"')
    .replace('CONFIG_DEFAULT_FDT_FILE="airoha/an7581-unionman-ung00a.dtb"', 'CONFIG_DEFAULT_FDT_FILE="airoha/an7581-econet-en7581.dtb"')
    .replace('CONFIG_SYS_PROMPT="UNG00A> "', 'CONFIG_SYS_PROMPT="ECONET-EN7581> "')
    .replace('CONFIG_ENV_SOURCE_FILE="an7581_unionman_ung00a"', 'CONFIG_ENV_SOURCE_FILE="an7581_econet_en7581"')
)
assert ub_def_new != ub_def_old

ub_env = """#include <env/airoha/an758x.env>
#include <env/airoha/an758x-ubi.env>
loadaddr=0x90000000
bootfile=luminalwrt-airoha-an7581-econet_en7581-initramfs-recovery.itb
bootfile_bl2=an7581-econet-en7581-preloader.bin
bootfile_fip=an7581-econet-en7581-bl31-u-boot.fip
bootfile_upg=luminalwrt-airoha-an7581-econet_en7581-squashfs-sysupgrade.itb
bootled_status=green:power
bootmenu_title=U-Boot ECONET EN7581
mtdids=nand0=nand0
mtdparts=mtdparts=nand0:128k(bl2),-(ubi)
"""

ub_dtsi = """// SPDX-License-Identifier: (GPL-2.0-only OR BSD-2-Clause)

#include "an7581-u-boot.dtsi"
#include "an758x-recovery-layout-u-boot.dtsi"

status_led: &{/leds/led-power} {
};

#include "an758x-status-led-u-boot.dtsi"

&recovery_layout {
\tfactory {
\t\tvolume-name = "factory";
\t\t/* mtd12 reservearea is 0x240000 (2.25 MiB), verified on COM7. */
\t\tvolume-size = <0x240000>;
\t\tvolume-type = "dynamic";
\t\tbootph-all;
\t};
};

&spi_nand {
\t/* W25N02K: mfr 0xef / dev 0xaa22 in the COM7 U-Boot log. */
\tcompatible = "winbond,w25n02kv", "spi-nand";
};

&gdm1 {
\t/* Recovery networking requires gdm1 before relocation. */
\tstatus = "okay";
\tbootph-all;
};
"""

ub_upstream_dts = """// SPDX-License-Identifier: (GPL-2.0-only OR BSD-2-Clause)
/dts-v1/;

/* BL2 and TF-A reserve the first 2 MiB of DRAM. */
/memreserve/ 0x80000000 0x200000;

#include <dt-bindings/gpio/gpio.h>
#include <dt-bindings/input/input.h>
#include <dt-bindings/leds/common.h>
#include "en7581.dtsi"

/ {
\tmodel = "ECONET EN7581 xPON ONU (FTTR)";
\tcompatible = "econet,en7581-onu", "econet,en7581",
\t\t     "airoha,an7581", "airoha,en7581";

\taliases {
\t\tserial0 = &uart1;
\t};

\tchosen {
\t\tstdout-path = "serial0:115200n8";
\t};

\tmemory@80000000 {
\t\tdevice_type = "memory";
\t\treg = <0x0 0x80000000 0x0 0x20000000>;
\t};

\t/*
\t * Minimal keys/LEDs for U-Boot recovery only. LED GPIO is cosmetic;
\t * reset GPIO0 is inherited from HM2004-DU / UNG00A (verify on board).
\t * Serial XMODEM fallback exists if reset does not enter recovery.
\t */
\tkeys {
\t\tcompatible = "gpio-keys";

\t\tkey-reset {
\t\t\tlabel = "reset";
\t\t\tlinux,code = <KEY_RESTART>;
\t\t\tgpios = <&en7581_pinctrl 0 GPIO_ACTIVE_LOW>;
\t\t};
\t};

\tleds {
\t\tcompatible = "gpio-leds";
\t\tled_power: led-power {
\t\t\tlabel = "green:power";
\t\t\tgpios = <&en7581_pinctrl 17 GPIO_ACTIVE_LOW>;
\t\t\tdefault-state = "keep";
\t\t};
\t};
};

&en7581_pinctrl {
\tgpio-ranges = <&en7581_pinctrl 0 13 50>;
};

&snfi {
\tstatus = "okay";
};

&spi_nand {
\t/* W25N02K verified on COM7 U-Boot log: mfr 0xef / dev 0xaa22. */
\tcompatible = "winbond,w25n02kv", "spi-nand";

\tpartitions {
\t\tcompatible = "fixed-partitions";
\t\t#address-cells = <1>;
\t\t#size-cells = <1>;

\t\tpartition@0 {
\t\t\tlabel = "bl2";
\t\t\treg = <0x00000000 0x00020000>;
\t\t};

\t\tpartition@20000 {
\t\t\tlabel = "ubi";
\t\t\treg = <0x00020000 0x00000000>;
\t\t};
\t};
};

/* Recovery web page needs the Ethernet MAC up before relocation. */
&eth {
\tstatus = "okay";
};

&gdm1 {
\tstatus = "okay";
};
"""

sh_path = "scripts/build-an758x.sh"
sh_old = norm((UBOOT / sh_path).read_text(encoding="utf-8"))
sh_new = sh_old.replace(
    "usage: build-an758x.sh <hg5382a|hg5585f-ct|hg5585f-cu|xg2010g|zn504xg-d|zn515xg-d|ung00a|xg-040g-md|xg-040g-tf|xg-040g-mf>",
    "usage: build-an758x.sh <hg5382a|hg5585f-ct|hg5585f-cu|xg2010g|zn504xg-d|zn515xg-d|ung00a|econet-en7581|xg-040g-md|xg-040g-tf|xg-040g-mf>",
    1
).replace(
    """ung00a)
\tdefconfig=an7581_unionman_ung00a_defconfig
\tartifact_prefix=an7581-unionman-ung00a
\tsoc=EN7581
\tparallel_nand=0
\t;;
""",
    """ung00a)
\tdefconfig=an7581_unionman_ung00a_defconfig
\tartifact_prefix=an7581-unionman-ung00a
\tsoc=EN7581
\tparallel_nand=0
\t;;
econet-en7581)
\tdefconfig=an7581_econet_en7581_defconfig
\tartifact_prefix=an7581-econet-en7581
\tsoc=EN7581
\tparallel_nand=0
\t;;
""",
    1
)
assert sh_new != sh_old and "econet-en7581)" in sh_new

uboot_patch = (
    "From: ECONET EN7581 port <local>\n"
    "Subject: [PATCH] an7581: add ECONET EN7581 xPON ONU (FTTR) board\n\n"
    "Signed-off-by: ECONET EN7581 port <local>\n\n"
    + unified_new("configs/an7581_econet_en7581_defconfig", ub_def_new)
    + unified_new("board/airoha/an7581/an7581_econet_en7581.env", ub_env)
    + unified_new("arch/arm/dts/an7581-econet-en7581-u-boot.dtsi", ub_dtsi)
    + unified_new("dts/upstream/src/arm64/airoha/an7581-econet-en7581.dts", ub_upstream_dts)
    + unified_file(sh_path, sh_old, sh_new)
)

# ---------------- config override for cloud build ----------------
cfg = norm((PONWRT / "configs/an7581.config").read_text(encoding="utf-8"))
cfg_lines = cfg.splitlines()
out_lines = []
for line in cfg_lines:
    if line.startswith("CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_") and line.endswith("=y"):
        out_lines.append("# " + line[:-2] + " is not set")
    elif line.startswith("CONFIG_TARGET_DEVICE_PACKAGES_airoha_an7581_DEVICE_"):
        continue
    else:
        out_lines.append(line)
out_lines.append("CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_econet_en7581=y")
out_lines.append('CONFIG_TARGET_DEVICE_PACKAGES_airoha_an7581_DEVICE_econet_en7581=""')
econet_cfg = "\n".join(out_lines) + "\n"

# airoha-pond (airoha-pon-daemons) is a Rust crate; the current ponwrt core
# ships the native Rust toolchain (tools/rust + package/libs/libstd-rust), but
# the packages feed no longer provides rust/host, so enable the prebuilt
# toolchain here. Patch 0003 ports the package Makefile to include/rust-package.mk.
econet_cfg = econet_cfg.replace(
    "# CONFIG_EXPERIMENTAL is not set",
    "CONFIG_EXPERIMENTAL=y\nCONFIG_RUST_TOOLCHAIN_PREBUILT=y",
    1,
)

# ---------------- rebrand: PonWrt -> LuminaWrt ----------------
vmk_path = "include/version.mk"
vmk_old = norm((PONWRT / vmk_path).read_text(encoding="utf-8"))
vmk_new = (vmk_old
    .replace('VERSION_DIST:=$(if $(VERSION_DIST),$(VERSION_DIST),PonWrt)',
             'VERSION_DIST:=$(if $(VERSION_DIST),$(VERSION_DIST),LuminaWrt)')
    .replace('VERSION_HOME_URL:=$(if $(VERSION_HOME_URL),$(VERSION_HOME_URL),https://github.com/pbs05/ponwrt)',
             'VERSION_HOME_URL:=$(if $(VERSION_HOME_URL),$(VERSION_HOME_URL),https://github.com/qzkind/econet-en7581)')
)
assert vmk_new != vmk_old, "version.mk rebrand produced no change"

cgen_path = "package/base-files/files/bin/config_generate"
cgen_old = norm((PONWRT / cgen_path).read_text(encoding="utf-8"))
cgen_new = cgen_old.replace(
    "set system.@system[-1].hostname='ponwrt'",
    "set system.@system[-1].hostname='LuminaWrt'")
assert cgen_new != cgen_old, "config_generate hostname rebrand produced no change"

rebrand_patch = (
    "From: ECONET EN7581 port <local>\n"
    "Subject: [PATCH] airoha: rebrand distribution from PonWrt to LuminaWrt\n\n"
    "Rename the firmware distribution identifier and default hostname to\n"
    "\"LuminaWrt\" (曜光) and point the homepage to the ECONET EN7581\n"
    "packaging repository.\n\n"
    "Signed-off-by: ECONET EN7581 port <local>\n\n"
    + unified_file(vmk_path, vmk_old, vmk_new)
    + unified_file(cgen_path, cgen_old, cgen_new)
)

# ---------------- workflow ----------------
workflow = """name: Build ECONET EN7581 (LuminaWrt firmware)
run-name: ECONET EN7581 cloud build ${{ github.run_number }}

on:
  workflow_dispatch:
  push:
    branches: [main, master]

permissions:
  contents: read

concurrency:
  group: econet-en7581-build
  cancel-in-progress: true

jobs:
  openwrt:
    name: Build LuminaWrt ECONET EN7581 firmware
    runs-on: ubuntu-24.04
    timeout-minutes: 360
    steps:
      - uses: actions/checkout@v6
        with:
          repository: pbs05/ponwrt
          ref: c2dec6dfb81255ba739eec13f186573318316fb8
          path: ponwrt

      - uses: actions/checkout@v6
        with:
          path: econet

      - name: Free build space
        run: |
          sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc
          sudo apt-get clean

      - name: Install build dependencies
        env:
          DEBIAN_FRONTEND: noninteractive
        run: |
          sudo apt-get update
          sudo apt-get install -y --no-install-recommends \\
            asciidoc autoconf automake autopoint binutils bison build-essential \\
            bzip2 ccache clang cmake cpio curl device-tree-compiler flex gawk \\
            gettext git g++-multilib gcc-multilib gperf help2man intltool \\
            libelf-dev libglib2.0-dev libgmp3-dev libltdl-dev libmpc-dev \\
            libmpfr-dev libncurses-dev libpython3-dev libreadline-dev libssl-dev \\
            libtool libyaml-dev lld llvm ninja-build p7zip-full patch pkgconf \\
            python3 python3-docutils python3-pip python3-ply python3-pyelftools \\
            qemu-utils re2c rsync scons squashfs-tools subversion swig texinfo \\
            uglifyjs unzip wget xmlto xxd zlib1g-dev zstd

      - name: Apply ECONET patch
        working-directory: ponwrt
        run: |
          git apply --verbose ../econet/patches/0001-airoha-an7581-add-ECONET-EN7581-xPON-ONU.patch
          test -f target/linux/airoha/dts/an7581-econet-en7581.dts
          grep -q 'TARGET_DEVICES += econet_en7581' target/linux/airoha/image/an7581.mk

      - name: Rebrand distribution (LuminaWrt)
        working-directory: ponwrt
        run: |
          git apply --verbose ../econet/patches/0005-airoha-rebrand-PonWrt-to-LuminaWrt.patch
          grep -q 'LuminaWrt' include/version.mk

      - name: Configure (ECONET only)
        working-directory: ponwrt
        run: |
          cp ../econet/config/an7581-econet.config .config
          make defconfig
          grep 'CONFIG_TARGET_DEVICE_airoha_an7581_DEVICE_econet_en7581=y' .config

      - name: Cache downloads
        uses: actions/cache@v4
        with:
          path: ponwrt/dl
          key: ponwrt-econet-dl-${{ hashFiles('ponwrt/feeds.conf.default') }}
          restore-keys: ponwrt-econet-dl-

      - name: Cache compiler output
        uses: actions/cache@v4
        with:
          path: ponwrt/.ccache
          key: ponwrt-econet-ccache-${{ github.sha }}
          restore-keys: ponwrt-econet-ccache-

      - name: Install feeds
        working-directory: ponwrt
        run: |
          sed -i 's#src-git pon_drivers https://github.com/pbs05/openwrt-pon-drivers.git#src-git pon_drivers https://github.com/pbs05/openwrt-pon-drivers.git^bea1486fc63c4ad4c381fb179848b64b1a64e04b#' feeds.conf.default
          sed -i 's#src-git pon_userspace https://github.com/pbs05/openwrt-pon-userspace.git#src-git pon_userspace https://github.com/pbs05/openwrt-pon-userspace.git^c5c145a5dd551d78ae6384627b3257d3809ffdff#' feeds.conf.default
          ./scripts/feeds update -a
          ./scripts/feeds install -a

      - name: Patch EN7572 A0 calibration fallback
        working-directory: ponwrt
        run: |
          git -C feeds/pon_drivers apply --verbose ../../../econet/patches/0002-airoha-en7572-a0-calibration-fallback.patch

      - name: Patch airoha-pon-daemons (Rust toolchain port)
        working-directory: ponwrt
        run: |
          git -C feeds/pon_userspace apply --verbose ../../../econet/patches/0003-airoha-pon-daemons-rust-toolchain-port.patch

      - name: Patch airoha-ponctl (Rust toolchain port)
        working-directory: ponwrt
        run: |
          git -C feeds/pon_userspace apply --verbose ../../../econet/patches/0004-airoha-ponctl-rust-toolchain-port.patch

      - name: Patch luci-app-pon (ECONET customization)
        working-directory: ponwrt
        run: |
          git -C feeds/pon_userspace apply --verbose ../../../econet/patches/0006-airoha-luci-app-pon-econet-customization.patch

      - name: Patch luci-app-pon (FTTR daemons & 160 MHz wireless)
        working-directory: ponwrt
        run: |
          git -C feeds/pon_userspace apply --verbose ../../../econet/patches/0007-airoha-luci-app-pon-econet-fttr-daemons.patch

      - name: Patch luci-app-pon (show active WAN on overview)
        working-directory: ponwrt
        run: |
          git -C feeds/pon_userspace apply --verbose ../../../econet/patches/0008-airoha-luci-app-pon-econet-active-wan.patch

      - name: Download sources
        working-directory: ponwrt
        run: make download -j"$(nproc)"

      - name: Build
        working-directory: ponwrt
        run: |
          printf 'CONFIG_DEVEL=y\\nCONFIG_CCACHE=y\\n' >> .config
          make defconfig
          make -j"$(nproc)" || make -j1 V=s

      - name: Collect artifacts
        run: |
          mkdir -p out
          cp ponwrt/bin/targets/airoha/an7581/*econet* out/ 2>/dev/null
          cp ponwrt/bin/targets/airoha/an7581/sha256sums out/ 2>/dev/null || true
          (cd out && sha256sum *econet* > SHA256SUMS.txt)
          ls -lh out

      - uses: actions/upload-artifact@v4
        with:
          name: econet-en7581-luminalwrt
          path: out/*
          if-no-files-found: error
          retention-days: 14

  uboot:
    name: Build ECONET EN7581 U-Boot preloader / FIP
    runs-on: ubuntu-24.04
    timeout-minutes: 180
    continue-on-error: true
    steps:
      - uses: actions/checkout@v6
        with:
          repository: pbs05/uboot-an758x
          ref: v2026.07-4
          path: uboot

      - uses: actions/checkout@v6
        with:
          path: econet

      - name: Install toolchains
        env:
          DEBIAN_FRONTEND: noninteractive
        run: |
          sudo apt-get update
          sudo apt-get install -y --no-install-recommends \\
            build-essential gcc-aarch64-linux-gnu gcc-arm-none-eabi \\
            curl ca-certificates bison flex libssl-dev bc
          curl -L -o /tmp/mbedtls-3.4.1.tar.gz \\
            https://github.com/Mbed-TLS/mbedtls/archive/refs/tags/v3.4.1.tar.gz
          tar -xzf /tmp/mbedtls-3.4.1.tar.gz -C /tmp
          echo "MBEDTLS_DIR=/tmp/mbedtls-3.4.1" >> "$GITHUB_ENV"

      - name: Apply ECONET U-Boot patch
        working-directory: uboot
        run: git apply --verbose ../econet/patches/0001-an7581-add-ECONET-EN7581-board.patch

      - name: Build boot artifacts
        working-directory: uboot
        env:
          CROSS_COMPILE: aarch64-linux-gnu-
          ARM32_CROSS_COMPILE: arm-none-eabi-
        run: sh scripts/build-an758x.sh econet-en7581

      - uses: actions/upload-artifact@v4
        with:
          name: econet-en7581-uboot
          path: uboot/output/econet-en7581/*
          if-no-files-found: warn
          retention-days: 14
"""

# ---------------- write ----------------
(root := ROOT).mkdir(parents=True, exist_ok=True)
for rel, content in [
    ("patches/0001-airoha-an7581-add-ECONET-EN7581-xPON-ONU.patch", ponwrt_patch),
    ("patches/0001-an7581-add-ECONET-EN7581-board.patch", uboot_patch),
    ("config/an7581-econet.config", econet_cfg),
    ("patches/0005-airoha-rebrand-PonWrt-to-LuminaWrt.patch", rebrand_patch),
    (".github/workflows/build-econet-mainline.yml", workflow),
]:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(norm(content).encode("utf-8"))
    print("WROTE", p, p.stat().st_size)
