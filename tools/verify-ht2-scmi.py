#!/usr/bin/env python3
"""Check the audited HT2 BL31/CPU clock contract in a compiled DTB."""
import subprocess
import sys


def get(dtb, node, prop, kind="s"):
    return subprocess.check_output(
        ["fdtget", "-t", kind, dtb, node, prop], text=True
    ).strip()


def has_node(dtb, node):
    return subprocess.run(
        ["fdtget", "-p", dtb, node],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0


def props(dtb, node):
    return set(subprocess.check_output(["fdtget", "-p", dtb, node], text=True).split())


def verify(dtb):
    scmi = "/firmware/scmi"
    scmi_props = props(dtb, scmi)
    assert "status" not in scmi_props or get(dtb, scmi, "status") == "okay", "SCMI must remain enabled"
    assert get(dtb, scmi, "compatible") == "arm,scmi-smc"
    assert get(dtb, scmi, "arm,smc-id", "x") == "82000010"
    clock = get(dtb, scmi + "/protocol@14", "phandle", "u")
    for cpu in range(4):
        actual = get(dtb, f"/cpus/cpu@{cpu}", "clocks", "u")
        assert actual == clock + " 21", f"cpu{cpu}: expected audited SCMI CPU clock 21, got {actual}"
    assert get(dtb, "/reserved-memory/shmem@10f000", "reg", "x") == "0 10f000 0 100"

    # U-Boot 2017.09 creates /memory; a static /memory@200000 duplicates RAM nodes.
    assert not has_node(dtb, "/memory@200000"), "Static /memory@200000 must not duplicate U-Boot /memory"

    # GMAC1 must reset RTL8211F via snps,reset-gpio before MDIO probe.
    gmac = "/soc/ethernet@ffbe0000"
    gmac_props = props(dtb, gmac)
    assert get(dtb, gmac, "status") == "okay"
    assert get(dtb, gmac, "phy-mode") == "rgmii-rxid"
    assert get(dtb, gmac, "tx_delay", "x") == "30"
    assert "snps,reset-gpio" in gmac_props, "gmac1 must define snps,reset-gpio"
    assert "snps,reset-active-low" in gmac_props, "gmac1 must define snps,reset-active-low"
    assert get(dtb, gmac, "snps,reset-delays-us", "u") == "0 20000 100000"
    assert "phy-supply" in gmac_props, "gmac1 must define phy-supply"
    phy = gmac + "/mdio/ethernet-phy@1"
    phy_props = props(dtb, phy)
    assert "reset-gpios" not in phy_props, "PHY reset must live on gmac1, not ethernet-phy@1"

    # USB2/u2phy must hold RK3528_PD_VO (7) and DWC3 must hold RK3528_PD_VPU (8)
    # because HT2 disables sdmmc, otherwise genpd_power_off_unused isolates VO.
    power_phandle = get(dtb, "/soc/power-management@ff600000/power-controller", "phandle", "u")
    for vo_node in ("/soc/usb@ff100000", "/soc/usb@ff140000", "/soc/usb2phy@ffdf0000"):
        assert get(dtb, vo_node, "power-domains", "u") == f"{power_phandle} 7", (
            f"{vo_node} must reference RK3528_PD_VO (7)"
        )
    assert get(dtb, "/soc/usb@fe500000", "power-domains", "u") == f"{power_phandle} 8", (
        "/soc/usb@fe500000 must reference RK3528_PD_VPU (8)"
    )

    # eMMC HS200 requires both vmmc-supply and vqmmc-supply.
    sdhci_props = props(dtb, "/soc/mmc@ffbf0000")
    assert "vmmc-supply" in sdhci_props and "vqmmc-supply" in sdhci_props

    print("HT2 DTB contract PASS: SCMI CPU clock 21, GMAC1 PHY reset, USB PD_VO/PD_VPU, eMMC supplies, no /memory@200000")


if __name__ == "__main__":
    verify(sys.argv[1])
