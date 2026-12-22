# Retained model scripts: portability and requirements

These three scripts are exact retained copies. Python syntax was parsed
while packaging; all three were then rerun successfully against the exact
included source on Linux using native GCC 16.2.1. See `../TEST-RESULTS.json`. No fixture was
invented. Each script embeds its own userspace C stubs, extracts actual
functions by textual boundaries from a supplied `mhi_wwan_mbim.c`, compiles
with native `gcc -Werror`, and executes assertion-based native harnesses.
They need Python 3, a native GCC/C library toolchain and a compatible source
file. Do not use an AArch64 cross-compiler to build host executables.

Use the included exact production input; a full kernel tree is not bundled:

```sh
export TMPDIR=/absolute/path/to/disk-backed-new-test-temp
python3 tests/test_refill.py source/mhi_wwan_mbim.c
python3 tests/test_rx_counters.py source/mhi_wwan_mbim.c
python3 tests/test_partial_retry.py source/mhi_wwan_mbim.c
```

Create/verify that disk-backed temporary directory first. The package directory
must also be writable and disk-backed: `test_refill.py` explicitly creates its
temporary build directories beside the script, independently of `TMPDIR`.
The other scripts use Python's default temporary-directory selection, so set
`TMPDIR` before Python starts. The scripts automatically delete their own
TemporaryDirectory outputs; they do not preserve compilation receipts.

| Script | Required source surface | Main limits |
| --- | --- | --- |
| `test_refill.py` | Worker through DL callback, stats boundary, expected refill scheduler/counter fields | Models allocation/queue failures, half-free refill threshold and ENOTCONN; its default `../mbim-baseline.c` is not supplied |
| `test_rx_counters.py` | Worker/DL callback plus `rx_diagnostics_show` and device-attribute marker from the counters candidate | Models posting/failure/completion bookkeeping and exact diagnostic formatting; requires explicit source argument |
| `test_partial_retry.py` | Final candidate worker, callback, scheduling helper, open/remove/TX functions and their existing textual boundary markers | Models partial allocation retry, stop gates, teardown ordering and TX drops; its default baseline file is not supplied |

Extraction is layout-sensitive and modeled struct fields/API stubs must match
the relevant candidate. Kernel sources without the counter or scheduling APIs
may fail during extraction/compilation: that is setup failure, not behavioral
Red. Do not count a compiler failure as a reproduced driver defect.

The scripts model locks/work scheduling and MHI operations; they do not run
real kernel workqueues, DMA, interrupts or concurrent teardown. Passing these
models does not show the real modem can receive traffic or recover a full-ring
no-completion stall. No runner, compatibility abstraction or additional
fixtures have been added. The included production source makes the candidate input available; the current recorded run used verified disk-backed test and temporary
storage with unchanged source/helper identities. A separate baseline
source is needed to repeat the before-change behavioral comparison.

## Separate completed kernel-guest work

The retained guest fixture progressed beyond its earlier draft: 4/4 KUnit
tests passed on one vCPU and 4/4 on two vCPUs using real kernel workqueues and
fake MHI seams. See the root README and STATUS.json for exact identities and
limits. This progress does not turn these three Python scripts into kernel
or hardware tests. Exact tested guest fixture sources are preserved in `../vm-tests/`, with
the verified production input in `../source/`. The three userspace models were rerun; the completed guest runs were verified
from their retained exact log hashes rather than repeated.
