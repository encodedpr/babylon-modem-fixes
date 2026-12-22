# Tested guest-only MHI KUnit fixture

These are the exact fixture, KUnit test and API-header bytes from the retained
Linux 6.12.112 guest tree that passed 4/4 tests on one vCPU and 4/4 on two
vCPUs. `guest-only-seams.patch` matches the tested seam-patch identity. Exact
file, final Image and log hashes are recorded in the root `STATUS.json`.
No guest build or tests were repeated while copying this package.

The included production input is `../source/mhi_wwan_mbim.c`, SHA-256
`a3620b5364f314b071bd4c315788849d575e77f694e6edb98a7c2fc60ecda68d`.
It is the source before guest-only seams. Apply the seam patch only to a
copy in a disposable Linux 6.12.112 guest source tree, from its
`drivers/net/wwan` directory with `patch -p1`. The recorded driver hash after
seams is
`372a6e99624e68623593316f6573149cb8ce3d2c5ea626f7666217f4b5941448`.
Keep the fixture include and API header alongside that driver. Compile
`mhi_mbim_kunit.c` as a separate built-in object; the observed guest Makefile
contains `obj-y += mhi_mbim_kunit.o`. Do not add a second module init to the
driver translation unit and do not use the seams on a production device.

The verified guest configuration built in KUNIT, MHI_BUS, MHI_BUS_PCI_GENERIC,
WWAN, MHI_WWAN_CTRL, MHI_WWAN_MBIM and SERIAL_AMBA_PL011_CONSOLE. It used the
OpenWrt AArch64 GCC 14.3.0 cross-toolchain, disk-backed source/output/temp and
two make jobs. Its resolved config hash is in `STATUS.json`. The observed
build target was `make -j2 ARCH=arm64 CROSS_COMPILE=<toolchain-prefix> Image`.

The final Image included a minimal initramfs. Observed boot used QEMU 10.0.13,
`virt`, `cortex-a53`, 384 MiB, no NIC/network, no display or monitor, serial
stdio, `-no-reboot`, and kernel arguments
`console=ttyAMA0,115200 rdinit=/init panic=-1`, with a 90-second host timeout.
The one-vCPU run used `-accel tcg,thread=single -smp 1`; the follow-up used
`-accel tcg,thread=multi -smp 2`. Each completed four tests with no failures
or skips, printed the init-ready marker and exited 0.

This preserves the tested source contract, not a turnkey standalone guest
builder. The full guest kernel tree, resolved configuration, cross-toolchain,
minimal init/initramfs inputs, QEMU executable and Image are not bundled.
Those exact inputs must be supplied and verified independently before a
reproduction can be claimed. This directory adds no fixture generator,
replacement model, build framework or binaries.

The fixture drives real guest kernel workqueues and tested driver paths,
with fake descriptors and explicit MHI seams. It does not emulate physical
PCIe, modem DMA or interrupts, establish production ABI, prove hardware
teardown or sustained SMP race freedom. The two-vCPU result is one run.
Future `014-arm64-kvm.patch` work was not built or installed. The latest
real-traffic failure recorded in the root README remains unresolved.
