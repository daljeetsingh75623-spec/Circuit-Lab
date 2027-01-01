"""Safe user-uploaded PDK ZIP validation and ngspice NMOS/PMOS verification."""

import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path

from app.services.spice_runner import detect_simulator

MAX_ZIP_BYTES = 20 * 1024 * 1024
UNSAFE_SPICE_RE = re.compile(r"^\s*(?:\.control\b|shell\b|system\b|exec\b)", re.I | re.M)
USER_PDK_ROOT = Path(tempfile.gettempdir()) / "circuit_lab_user_pdks"


def validate_and_register_pdk(
    zip_bytes: bytes,
    library_file: str,
    corner: str,
    nmos_model: str,
    pmos_model: str,
    max_supply_v: float,
) -> dict:
    if len(zip_bytes) > MAX_ZIP_BYTES:
        raise ValueError("PDK ZIP exceeds 20 MB limit.")

    ngspice = detect_simulator()
    if not ngspice:
        raise RuntimeError("ngspice is not available to verify uploaded PDK.")

    pdk_id = str(uuid.uuid4())
    dest = USER_PDK_ROOT / pdk_id
    dest.mkdir(parents=True, exist_ok=True)
    try:
        zip_path = dest / "upload.zip"
        zip_path.write_bytes(zip_bytes)
        with zipfile.ZipFile(zip_path, "r") as zf:
            for info in zf.infolist():
                p = Path(info.filename)
                if p.is_absolute() or ".." in p.parts:
                    raise ValueError(f"Unsafe ZIP path: {info.filename}")
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError(f"Symlinks not allowed in PDK ZIP: {info.filename}")
            zf.extractall(dest)
        zip_path.unlink(missing_ok=True)

        for f in dest.rglob("*"):
            if f.is_file() and f.suffix.lower() in {".lib", ".spice", ".cir", ".sp", ".pm", ".scs"}:
                txt = f.read_text(encoding="utf-8", errors="ignore")
                if UNSAFE_SPICE_RE.search(txt):
                    raise ValueError(f"Unsafe ngspice directive found in {f.name}.")

        lib_path = (dest / library_file).resolve()
        if not str(lib_path).startswith(str(dest.resolve())) or not lib_path.is_file():
            raise ValueError(f"Library file '{library_file}' not found in ZIP.")

        test_cir = dest / "verify_pdk.cir"
        test_cir.write_text(
            f'PDK Verify\n.lib "{lib_path}" {corner}\n'
            f"Mn d1 g1 0 0 {nmos_model} w=1u l=0.18u\n"
            f"Mp d2 g2 vdd vdd {pmos_model} w=2u l=0.18u\n"
            f"Vdd vdd 0 {max_supply_v}\nVd1 d1 0 {max_supply_v}\nVg1 g1 0 {max_supply_v}\n"
            f"Vd2 d2 0 0\nVg2 g2 0 0\n.op\n.end\n",
            encoding="utf-8",
        )
        res = subprocess.run([ngspice, "-b", str(test_cir)], capture_output=True, text=True, timeout=15)
        if res.returncode != 0 or "error" in res.stderr.lower():
            raise ValueError(f"ngspice verification failed: {res.stderr.strip()[:400]}")

        return {
            "pdk_id": pdk_id,
            "library_path": str(lib_path),
            "corner": corner,
            "nmos_model": nmos_model,
            "pmos_model": pmos_model,
            "max_supply_v": max_supply_v,
        }
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
