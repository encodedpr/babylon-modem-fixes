# GL-X3000 / RM520N PCIe modem fixes

## Newer modem investigation

The five retained inputs below are the historical baseline. Later SYS_ERR/registration backports, diagnostics, RX counters and refill/teardown work, the exact candidate source, three rerun model suites and completed guest KUnit fixtures are preserved [on the experimental review branch](https://github.com/encodedpr/babylon-modem-fixes/tree/investigation/mhi-rx-refill/later-work). The latest bounded live cellular test failed: TX advanced while RX and receive completions stayed unchanged. This is not a confirmed RX-stall fix; GNSS/NMEA remains unfinished. No rollback or device change was performed during this publication.

This bundle collects existing driver and power-management fixes for a GL.iNet
GL-X3000 with a Quectel RM520N-GL PCIe/MHI modem. The intended public repository
is `encodedpr/babylon-modem-fixes`. These are retained upstream/community
changes, not a claim of new original authorship.

Base: OpenWrt `v25.12.6`, commit
`64900e756efa667774214f9c6b17c113222e01f7`, kernel `6.12.112`, target
`mediatek/filogic`, device `glinet_gl-x3000`.
Reference: [Jeeves r15](https://github.com/vjt/openwrt-glinet-x3000/tree/dad075713cab71aad8022be1531a202c6233d444),
commit `dad075713cab71aad8022be1531a202c6233d444`.

| File under `patches/` | Integration target in OpenWrt | Purpose |
| --- | --- | --- |
| `gl-x3000-quectel-pci-id.patch` | `target/linux/generic/pending-6.12/` | RM520N Qualcomm vendor/subvendor PCI ID matching |
| `gl-x3000-mhi-wwan-mbim-mac-header.patch` | `target/linux/generic/pending-6.12/` | Initialize the received packet MAC header |
| `614-v6.13-net-skb_reset_mac_len-must-check-if-mac_header-was-set.patch` | `target/linux/generic/backport-6.12/` | Guard MAC-length calculation when the header was not set |
| `root-port-pm.patch` | Apply from OpenWrt root to `target/linux/mediatek/dts/mt7981a-glinet-gl-x3000-xe3000-common.dtsi` | Add `pcie_port_pm=off` |
| `10-mhi-runtime-pm` | `target/linux/mediatek/filogic/base-files/etc/hotplug.d/wwan/10-mhi-runtime-pm`, mode `0755` | Keep modem endpoint runtime power control on after WWAN port creation |

The three kernel patches and hotplug script came from the pinned Jeeves
reference. The root-port patch is the retained local device-tree delta.
The hotplug script also retains its GL-XE3000 board guard; no new validation
on that device is claimed. Disabling runtime power saving can increase power
use and does not replace hardware diagnosis or general PCIe recovery.

## Local integration

Use an existing clean checkout at the exact OpenWrt base. The following
commands only integrate source inputs locally; no download, build or router
operation is performed. Copy the kernel patches into OpenWrt's patch queues;
OpenWrt applies them to the prepared kernel, not the OpenWrt Git tree.

```sh
set -eu
OPENWRT_DIR=/absolute/path/to/openwrt
FIXES_DIR=/absolute/path/to/babylon-modem-fixes
cd "$FIXES_DIR"
sha256sum -c SHA256SUMS
cd "$OPENWRT_DIR"
test "$(git rev-parse HEAD)" = 64900e756efa667774214f9c6b17c113222e01f7
git diff --quiet
git diff --cached --quiet
for PATCH_NAME in gl-x3000-quectel-pci-id.patch gl-x3000-mhi-wwan-mbim-mac-header.patch
do
  test ! -e "target/linux/generic/pending-6.12/$PATCH_NAME"
  install -m 0644 "$FIXES_DIR/patches/$PATCH_NAME" "target/linux/generic/pending-6.12/$PATCH_NAME"
done
PATCH_NAME=614-v6.13-net-skb_reset_mac_len-must-check-if-mac_header-was-set.patch
test ! -e "target/linux/generic/backport-6.12/$PATCH_NAME"
install -m 0644 "$FIXES_DIR/patches/$PATCH_NAME" "target/linux/generic/backport-6.12/$PATCH_NAME"
git apply --check "$FIXES_DIR/patches/root-port-pm.patch"
git apply "$FIXES_DIR/patches/root-port-pm.patch"
HOOK=target/linux/mediatek/filogic/base-files/etc/hotplug.d/wwan/10-mhi-runtime-pm
test ! -e "$HOOK"
install -D -m 0755 "$FIXES_DIR/patches/10-mhi-runtime-pm" "$HOOK"
python3 "$FIXES_DIR/verify-source.py" "$OPENWRT_DIR"
```

The exact retained helper checks five file/content markers, exits 0 when all
are present, and prints your local absolute source path. Keep or sanitize its
output before sharing. These are static integration checks, not behavioral
or hardware tests. Build the selected target through your normal OpenWrt
workflow on disk-backed storage. This bundle has no complete firmware config
or build/deployment framework. Official prebuilt kernel-module compatibility
with a custom kernel/configuration is not claimed.

## Validation boundary

`PROVENANCE.json` contains exact file hashes and sanitized historical facts.
The earlier compile ran in **local Debian WSL** with the official OpenWrt
mediatek/filogic GCC 14.3.0 musl toolchain and `make -j4 V=s`; its retained
status reports success. Static source markers were false before integration
and true after integration and before compile. Historical image inspection
confirmed the compiled PCI ID, root-port device-tree change, MHI/WWAN AArch64
modules, effective receive-path/header fixes and exact executable hotplug
script. Historical package checksums and repository signature checks passed;
individual package signatures were not verified.

Packaging rechecked the five input hashes, Python syntax and shell syntax
without executing the hotplug hook. This publication does not perform a new
modem compile or revalidate hardware, current installed firmware, cellular
connectivity, PCIe recovery or power behavior. The historical receipt reports
no flash or hardware boot test. The separate earlier firmware image is not
distributed here. Full firmware/configuration, APN/LAN provisioning, private
keys, host paths/logs, binaries, watchdog services and UI code are excluded.

## Attribution and licensing

Original patch headers, authorship, links, sign-offs and review tags are
preserved byte for byte. The skb safety patch retains Eric Dumazet's upstream
authorship and original certification/review chain. No new sign-off or
upstream acceptance claim has been added.

`COPYING` and `LICENSES/GPL-2.0` are exact files from the pinned Jeeves
reference. Its COPYING declares GPL-2.0-only for OpenWrt except where other
licenses apply; individual notices and upstream rights remain applicable.
Source URLs and license hashes are in `PROVENANCE.json`. `SHA256SUMS` covers
all bundled files except itself.
