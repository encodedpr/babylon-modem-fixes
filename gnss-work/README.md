# GNSS and MHI follow-up: experimental review series

These five kernel deltas extend the preceding `later-work` series for OpenWrt
commit `64900e756efa667774214f9c6b17c113222e01f7`, prepared Linux `6.12.112`,
AArch64 GL-X3000/RM520N-GL. They preserve the earlier counters/refill progress.
This is a source review bundle, not an upstream-accepted series or firmware release.

**Cellular and lifecycle checks passed after module replacement/rebind. GNSS
node creation and receiver activation work, but the NMEA stream still returned
zero bytes. A position fix and permanent RX-stall elimination are not established.**

| Patch | Purpose |
|---|---|
| `gnss-registration-safety.patch` | Disconnect/drain backing state when GNSS cdev registration fails after an early open |
| `mhi-pci-remove-pm.patch` | Forbid runtime PM before PCI removal bookkeeping |
| `mhi-wwan-rx-retry-enomem.patch` | Retry partial RX DMA allocation failure; preserve existing terminal-error behavior |
| `wwan-gnss-lifetime.patch` | Backport the WWAN GNSS bridge and explicit shared-parent ownership |
| `wwan-mhi-nmea-publication.patch` | Match NMEA and publish MHI port identity before early-open transfer callbacks |

Apply the earlier baseline integration and `later-work/series` first, then this
directory's `series` to the exact prepared kernel. The new patches are ordered
kernel-source deltas. `source/` is an exact 14-file snapshot for review and tests,
not a complete kernel tree. Existing notices remain intact; no new sign-off is
invented. The GNSS backport is adapted from mainline
[`5b2e294e0cd1380886db700b5b2907a68adab5c7`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=5b2e294e0cd1380886db700b5b2907a68adab5c7).
The PCI PM correction corresponds to upstream
[`f227b246307e0cf3091e13e7fbae3974aaf38eb9`](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=f227b246307e0cf3091e13e7fbae3974aaf38eb9).
Registration cleanup, scoped MHI publication and the additional retry are
separately reviewed local corrections. The MHI publication correction does not
claim to implement a general readiness API for every WWAN client.

## Packaging and build evidence

`openwrt/015-wwan-gnss-package.patch` applies to the pinned OpenWrt
`package/kernel/linux/modules/netdevices.mk`: it defines `kmod-gnss` and adds
the WWAN dependency. Select `CONFIG_PACKAGE_kmod-gnss=y` in the device recipe.
The maintained device recipe's source queue reconstructed all 14 current source
identities and its pinned-input validator passed. Full APK/image generation,
signing and dependency solving were not performed for this change.

The real matching build ran on the designated Linux build host with OpenWrt
GCC 14.3.0/musl, `make -j2 ARCH=arm64 W=1`, networking disabled and disk-backed
source/output/TMPDIR. It built GNSS, WWAN, MHI host and a USB consumer control.
GNSS `Module.symvers` was supplied for the WWAN/control builds. Original retained
sources stayed unchanged; the configuration added GNSS only. `STATUS.json`
contains exact source/config/module hashes and build results.

The selected five modules loaded successfully on the matching device. The
existing diagnostic MHI core and `mhi_net` were retained; the rebuilt MHI core
and `cdc-wdm` were compile controls. All module imports resolved and vermagic
matched, but `MODVERSIONS` was disabled. Direct replacements do not update APK
metadata, and an upgrade/reinstall can replace them. No binaries are distributed.

Alternate configuration checks passed: GNSS disabled with real WWAN module
compilation and no GNSS imports; built-in GNSS/WWAN object compilation; and
Kconfig downgrade of built-in WWAN when GNSS is modular. The built-in control
was not a full kernel link or boot.

## Reproduce the captured-function checks

Use Linux with existing Python 3, GCC and `findmnt`, disk-backed storage and
more than 40 GiB free. No dependency download or device access is performed.
From the repository root, choose a new output directory outside the source tree:

```sh
python3 -B gnss-work/tests/run.py --output /disk/path/new-gnss-test-results
```

The runner supplies the included exact baseline/current sources to the six
GNSS scripts, RX/PM model and registration-failure model. It requires behavioral
Red assertions rather than compilation/setup failures, and runs the corresponding
Green controls. The publication copy was rerun on the Linux build host: all
12 runner invocations had their expected outcome. Green coverage comprises
19 RX/PM cases, 14 failed-registration cases and 24 GNSS/control case groups.
`evidence/` retains the earlier Red/Green receipts and publication runner receipt.

These fixtures capture actual functions but substitute devices, locks and DMA.
They do not establish kernel/VFS concurrency or race freedom. Older guest KUnit
results in `later-work` remain historical tests of the preceding MBIM source;
they do not test these new GNSS paths.

## Real-device result and remaining GNSS gap

On 2026-12-22, marked/source-routed IPv4 and IPv6 ping and HTTPS returned
success after activation and again after controller teardown/rebind. Ten
dual-stack rounds passed; the final round was resumed after SSH termination,
so this was not an uninterrupted background-job acceptance run. RX/completion
counters advanced. GNSS-only unbind with a blocked reader and full PCI controller
removal with an open reader both returned EOF and restored the device. A test
initially asserted readiness before asynchronous probing finished; a bounded
wait corrected the harness and the second full-controller run passed.

The GNSS node is NMEA, the receiver reports on, and existing settings were
`outport=usbnmea`, `nmeasrc=1`, `gpsnmeatype=31`. They were not changed. Channels
0/1 enabled during open and disabled after close. Nevertheless, 20/20/60/10-second
samples received zero bytes, including under exclusive USB control ownership.
Generic ModemManager QMI LOC tracking activation returned `InvalidArgument`.
The sentence mask does not identify which constellations are enabled.

No new Oops/BUG/warning/panic/AER appeared in the test window. The running boot
already had bad-page/RSS faults and a PCI warning before activation (taint 4640).
It was not a pristine kernel. Persistent network configuration stayed unchanged;
MTU 1472, manager/interface state and the deliberately stopped watchdog were
preserved. There was no router reboot, USB reset, firmware/SIM/APN/radio-mode/NV
change. Reboot persistence, GNSS reception/fix, and long-term stall recurrence
remain unvalidated. Raw logs, private configuration and device identifiers are
excluded from this publication.

A query-only follow-up at 14:56:45 UTC returned a checksum-valid AT GGA sentence
with fix quality 0 and no time; the GSV query returned OK without a parsed GSV
sentence. Existing gnssconfig was 1. No satellite count was inferred from missing
fields. These results establish an AT response path, not a position fix or the
cause of the silent MHI stream. No NV setting was changed.

The publication uses LF text to keep patch application and checksums stable
across checkout platforms. Historical helper hashes describe their retained
run inputs; the canonical publication copies were rerun with the included runner.
