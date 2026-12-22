# Later MHI work: experimental review bundle

**Historical snapshot.** The new [GNSS/MHI follow-up](../gnss-work/README.md) contains the subsequent source changes, matching build, recipe integration and successful cellular/lifecycle tests. Its NMEA stream failure remains open. Statements about latest/current or unfinished work below describe this older snapshot.

This directory supplements the earlier five-file GL-X3000/RM520N baseline in
`encodedpr/babylon-modem-fixes`. That baseline alone does not describe the
currently tested driver. This is an experimental investigation snapshot, not a confirmed RX-stall fix
or a production release. The earlier baseline package is unchanged.

The retained build inputs target OpenWrt Linux `6.12.112` on AArch64 with the
RM520N PCIe/MHI modem. Apply these deltas to the exact prepared kernel source
that already contains the earlier PCI-ID, MAC-header, skb-safety and board
power-management changes. They are kernel-source deltas, not a ready-to-use
OpenWrt package recipe. Follow `series` order:

| Patch | Scope |
| --- | --- |
| `mhi-syserr-reset-poll.patch` | Poll for SYS_ERR reset completion; retains Qingtao Cao attribution and upstream commit `22568e8f13a42ab69b7d624741768cbf15dded74` |
| `mhi-mbim-registration-failure.patch` | Publish MBIM links only after netdevice registration succeeds; retains Xia Yan attribution and upstream reference `500da33276f5` |
| `mhi-wwan-diagnostics.patch` | Bounded refill, completion and recovery failure diagnostics |
| `rx-counters.patch` | Read-only per-device buffer posting, allocation/queue failure and completion counters |
| `refill-retry-stop.patch` | Retry partial RX allocation failure and close refill/TX stop gates before teardown |

Headers and patch bytes are preserved. No new sign-off, authorship or upstream
acceptance is claimed. The last patch adds a delayed retry after partial
allocation failure. Partial queue failures are not newly retried. A full ring
with no completions is not established as fixed; a full-ring message is a
buffer-queue observation, not evidence of packet reception.

## Earlier normal-traffic result: failed

The latest recorded device observation matched the retained module file
hashes recorded in `STATUS.json`. With IPv4 mark `0x200` routing through
`wwan0`, two ping probes received no replies and an HTTPS probe timed out.
Boot identity and interface index stayed stable. TX increased by 902 packets (70,960 bytes);
RX bytes, RX completions and RX buffer postings did not advance. IPv6 routing
was not verified, so its probe was skipped. No recovery was performed during
that test. These observations supersede the earlier short successful checks
as evidence of current connectivity; they do not locate the stall's cause.

The installed files were direct module replacements, not APK installations.
Package metadata, upgrade/reinstall persistence and a complete reproducible
firmware integration are not established. Hashes of installed files do not
prove every in-memory byte or all ABI/concurrency properties.

## Retained build and test evidence

Retained records describe diagnostics built on the designated Linux build
host and later counters/refill modules built in local Debian WSL with OpenWrt
GCC 14.3.0, isolated networking and disk-backed writable build/temp storage.
The refill MBIM module hash is
`b84d19fd0d5d155490e812ba7a58df53b519bde00996b5571d2f45fcd7a26820`,
vermagic `6.12.112 SMP mod_unload aarch64`, dependencies `mhi,wwan`.
Earlier source checks demonstrated partial-allocation Red and candidate Green.
All three included model scripts were rerun against the included exact source
on Linux with native GCC 16.2.1 and passed; see `TEST-RESULTS.json`.
`tests/README.md` documents exact input and portability requirements.

The older retained `recipe-input-manifest.json` omits diagnostics, counters
and refill. The current `firmware/waypoint/sources.lock.json` includes the
exact staged diagnostics patch hash; counters and refill are absent from both.
`STATUS.json` records both distinct file identities. Complete counters/refill
recipe integration remains unresolved; the current diagnostics lock must not
be described as missing.

## Completed guest KUnit progress

The retained guest provenance records an implemented fixture and successful
kernel build: all four tests passed without skips on one vCPU, then all four
passed in a two-vCPU follow-up using the same final Image. These runs execute
real guest-kernel workqueues and tested driver paths with fake MHI descriptors
and explicit guest-only seams. They are stronger than the userspace scripts
and supersede the earlier unimplemented/unrun draft status. The final guest
Image SHA-256 is
`58a8556ecceab22f3e71b4e48b7527709872f1272acf2248f0abedc2b9c9c1ee`.
`STATUS.json` preserves exact driver, seam, fixture, config and both log hashes.

The guest-only modifications are not an installable production driver. The
runs do not emulate actual PCIe, modem DMA or interrupts, prove production ABI
or hardware teardown, or establish sustained SMP race freedom. The two-vCPU
follow-up was one run. Exact tested guest fixture sources, the seam patch and production MBIM source
are now included; guest binaries are excluded. See `vm-tests/README.md` for
the verified contract and missing full-guest inputs. This staging correction
did not build or rerun them. Future
`014-arm64-kvm.patch` work has not been built or installed. GNSS/NMEA remains
unfinished according to the archived handoff; no completed backport is claimed.

The five later patches, three exact userspace model scripts, tested guest
fixture sources/seam patch, exact production MBIM source, ordered series and
sanitized status/documentation are included. No private paths,
raw logs, module binaries, firmware/configuration, device credentials,
watchdog or UI code is bundled. `STATUS.json` records known limits and source
hashes; `SHA256SUMS` covers every bundled file except itself. This packaging
performed no device operation, compilation, test execution or external write.
