#!/usr/bin/env python3
"""Check the required build inputs before attempting a firmware compile."""
import json
import pathlib
import sys

source = pathlib.Path(sys.argv[1]).resolve()

def contains(relative, text):
    path = source / relative
    return path.is_file() and text in path.read_text()

checks = {
    "rm520_pci_id_patch": contains("target/linux/generic/pending-6.12/gl-x3000-quectel-pci-id.patch", "0x0308, PCI_VENDOR_ID_QCOM, 0x5201"),
    "mbim_rx_mac_header_fix": contains("target/linux/generic/pending-6.12/gl-x3000-mhi-wwan-mbim-mac-header.patch", "+\t\t\tskb_reset_mac_header(skbn);"),
    "skb_mac_length_safety": contains("target/linux/generic/backport-6.12/614-v6.13-net-skb_reset_mac_len-must-check-if-mac_header-was-set.patch", "+\tif (!skb_mac_header_was_set(skb))"),
    "root_port_runtime_pm_off": contains("target/linux/mediatek/dts/mt7981a-glinet-gl-x3000-xe3000-common.dtsi", "pcie_port_pm=off"),
    "endpoint_runtime_pm_pinned": contains("target/linux/mediatek/filogic/base-files/etc/hotplug.d/wwan/10-mhi-runtime-pm", 'echo on > "$dev/power/control"'),
}
print(json.dumps({"source": str(source), "checks": checks, "passed": all(checks.values())}, indent=2))
sys.exit(0 if all(checks.values()) else 1)
