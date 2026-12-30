"""Install pinned SKY130A simulation files and ngspice for Circuit Lab on x64 Windows."""

import argparse
import hashlib
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

REV = "fa87f8f4bbcc7255b6f0c0fb506960f531ae2392"
PDK = f"https://github.com/chipfoundry/volare/releases/download/sky130-{REV}/"
MSYS = "https://repo.msys2.org/mingw/ucrt64/mingw-w64-ucrt-x86_64-"
PACKAGES = {
    "ngspice-47-1": "A9F615DA61165C79A904232641E5C3E31FCC5B21C01B1018965B95D543FAADF4",
    "fftw-3.3.11-2": "8BCFFC286600AE011726E9356F19EA8AFBA0A622427C77E89B5A09ECCE252D95",
    "libgcc-16.2.0-9": "26166B44C58F27B1425F58EF7D774DDE170716CF1B2E4EFD37E827A96E6FE8C7",
    "libgomp-16.2.0-9": "39BBD5F3894F7556CD6AEFE9A4E7CD1F7C41B8F754A3BF7B5E6106CC29DF4603",
    "libwinpthread-14.0.0.r98.g19f5121a2-1": "13ADABF058D83B01BF504773081CDC9813AA85A9401DAD62188CD513D4C56A8A",
    "ncurses-6.6-5": "1B06207BDD4FB14F9D227775D29527FFC06BB75D7457A4796E00C6480677C432",
    "pcre2-10.50-2": "27D024DDB232D43F899F7F0E858A27606D4948B97B206D9CD1046B0BFFC3E9C2",
    "readline-8.3.006-1": "71FDB42A9EA7EC2595788D02F72A819E02D4FB5A92353628E0FA050698ADF8EB",
    "termcap-1.3.1-8": "C7891143E252568D8D46DF72B3AEFEA932F4166771E17F22317218D7DD2AF23C",
}


def install(root):
    if any((root / key).exists() for key in ("sky130A", "tools")):
        raise SystemExit(
            "Existing installation detected. Choose a fresh --destination to keep it intact."
        )
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)

        def extract(url, digest, *members):
            print(url, flush=True)
            archive = work / "package.zst"
            subprocess.run(
                [
                    "curl.exe",
                    "-fsSL",
                    "--retry",
                    "2",
                    "--max-time",
                    "180",
                    "-o",
                    str(archive),
                    url,
                ],
                check=True,
            )
            if hashlib.sha256(archive.read_bytes()).hexdigest().upper() != digest:
                raise SystemExit("Package checksum mismatch. Installation stopped.")
            subprocess.run(
                ["tar.exe", "-xf", str(archive), *members], cwd=work, check=True
            )

        extract(
            PDK + "common.tar.zst",
            "C7C155596A1FD1FCF6D5414DFCFFCBBCF4E35B2B33160AF97F4340E763C97406",
            "sky130A/libs.tech/ngspice",
            "sky130A/SOURCES",
            "sky130A/.config/nodeinfo.json",
        )
        extract(
            PDK + "sky130_fd_pr.tar.zst",
            "41DC9098541ED3329EBA4EC7F5DFD1422EB09E94B623EA1F6DC3895F9CCEBF63",
            "sky130A/libs.ref/sky130_fd_pr/spice",
        )
        for name, digest in PACKAGES.items():
            extract(MSYS + name + "-any.pkg.tar.zst", digest, "ucrt64")
        # Standalone MOS decks need no MSYS2-specific XSPICE plugins.
        init = work / "ucrt64/share/ngspice/scripts/spinit"
        init.write_text(init.read_text().replace("\n codemodel ", "\n* codemodel "))
        subprocess.run(
            [str(work / "ucrt64/bin/ngspice_con.exe"), "-v"], check=True, timeout=15
        )
        (root / "tools").mkdir()
        (work / "ucrt64").rename(root / "tools/ucrt64")
        (work / "sky130A").rename(root / "sky130A")
    print("SKY130A_PATH=" + str(root / "sky130A"))
    print("NGSPICE_BIN=" + str(root / "tools/ucrt64/bin/ngspice_con.exe"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--destination",
        type=Path,
        default=Path(os.environ["LOCALAPPDATA"]) / "CircuitLab",
    )
    install(parser.parse_args().destination.resolve())
