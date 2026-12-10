"""
Phase A: read-only dataset inventory and audit for the NASA PCoE / Stanford CFRP
fatigue dataset.

Nothing under data/ is modified. All outputs go to results/audit/.

Outputs
-------
file_inventory.csv      every file on disk (coupon, modality folder, name, size)
logbook_entries.csv     all logbook rows, columns standardised
pzt_files.csv           one row per PZT .mat file: name-derived and embedded metadata,
                        path configuration and signal-quality summaries
pzt_paths.csv.gz        one row per (file, path): per-path signal summaries
strain_files.csv        one row per strain file: format, variables, length
xray_files.csv          one row per X-ray file: format, readability, cycle in name

Run from the project root:  python scripts/phase_a_audit.py
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.io as sio
from PIL import Image

warnings.filterwarnings("ignore", category=UserWarning)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = PROJECT_ROOT / "data" / "2.+Composites" / "2. Composites"
OUT_DIR = PROJECT_ROOT / "results" / "audit"

# Folder names vary between coupons (e.g. "PZT-data" vs "PZTdata", "XRay" vs "Xrays");
# they are normalised to a modality label by pattern, not by an assumed exact name.
MODALITY_PATTERNS = [
    (re.compile(r"^pzt", re.I), "pzt"),
    (re.compile(r"^strain", re.I), "strain"),
    (re.compile(r"^rawstrain", re.I), "strain_raw"),
    (re.compile(r"^x-?rays?$", re.I), "xray"),
    (re.compile(r"transparenc", re.I), "xray_transparencies"),
]
JUNK = re.compile(r"^\._|^\.DS_Store$|^Thumbs\.db$|^~\$")

# PZT file name: <coupon>_<cycles>_<condition>[_<repeat>].mat
PZT_NAME = re.compile(r"^(L\dS\d+)_(\d+)_(\d)(?:_(\d+))?\.mat$")
CONDITION_CODE = {0: "baseline", 1: "loaded", 2: "clamped", 3: "traction_free"}


def coupon_id(folder_name: str) -> str:
    """'L1_S11_F' -> 'L1S11'."""
    m = re.match(r"^(L\d)_(S\d+)_F$", folder_name)
    return f"{m.group(1)}{m.group(2)}" if m else folder_name


def modality_of(folder: str) -> str:
    for pattern, label in MODALITY_PATTERNS:
        if pattern.search(folder):
            return label
    return "other"


def coupon_dirs() -> list[tuple[str, Path]]:
    out = []
    for layup_dir in sorted(DATA_ROOT.glob("Layup*")):
        for d in sorted(layup_dir.iterdir()):
            if d.is_dir() and re.match(r"^L\d_S\d+_F$", d.name):
                out.append((layup_dir.name, d))
    return out


# --------------------------------------------------------------------------- inventory
def build_inventory() -> pd.DataFrame:
    rows = []
    for f in DATA_ROOT.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(DATA_ROOT)
        parts = rel.parts
        coupon = coupon_id(parts[1]) if len(parts) > 2 and parts[1].startswith("L") else None
        folder = parts[2] if len(parts) > 3 else ""
        rows.append(
            dict(
                rel_path=str(rel).replace("\\", "/"),
                layup=parts[0] if len(parts) > 1 else "",
                coupon=coupon,
                folder=folder,
                modality=modality_of(folder) if folder else ("logbook" if f.suffix == ".xlsx" else "doc"),
                name=f.name,
                ext=f.suffix.lower() or "<none>",
                size_bytes=f.stat().st_size,
                is_junk=bool(JUNK.search(f.name)),
            )
        )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- logbooks
LOG_COLS = ["date", "time", "record_info", "cycles", "load_kips", "boundary_condition",
            "data_file", "mts_file", "remarks"]


def read_logbook(xlsx: Path, coupon: str) -> pd.DataFrame:
    raw = pd.read_excel(xlsx, sheet_name=0, header=None, dtype=object)
    header_rows = raw.index[raw.iloc[:, 0].astype(str).str.strip().str.lower() == "date"]
    start = header_rows[0] + 1 if len(header_rows) else 0
    df = raw.iloc[start:, :9].copy()
    df.columns = LOG_COLS
    df.insert(0, "excel_row", df.index + 1)  # 1-based row number as seen in Excel
    df.insert(0, "coupon", coupon)
    df = df.dropna(how="all", subset=LOG_COLS)
    df["data_file"] = df["data_file"].astype("string").str.strip().str.strip("'").str.strip()
    df["cycles_numeric"] = pd.to_numeric(df["cycles"], errors="coerce")
    df["load_numeric"] = pd.to_numeric(df["load_kips"], errors="coerce")
    return df


# --------------------------------------------------------------------------- PZT files
def _scalar(x):
    return x.item() if isinstance(x, np.ndarray) and x.size == 1 else x


def audit_pzt_file(path: Path, coupon: str) -> tuple[dict, list[dict]]:
    rec = dict(coupon=coupon, file=path.name, size_bytes=path.stat().st_size)
    m = PZT_NAME.match(path.name)
    rec.update(
        name_ok=bool(m),
        name_coupon=m.group(1) if m else None,
        name_cycles=int(m.group(2)) if m else None,
        name_condition=int(m.group(3)) if m else None,
        name_repeat=int(m.group(4)) if (m and m.group(4)) else None,
    )
    try:
        d = sio.loadmat(path, squeeze_me=True, struct_as_record=False)
    except Exception as e:  # unreadable file is itself an audit finding
        rec.update(load_ok=False, load_error=f"{type(e).__name__}: {e}"[:200])
        return rec, []
    rec["load_ok"] = True
    rec["mat_header"] = d.get("__header__", b"").decode(errors="replace")[:120]
    c = d.get("coupon")
    if c is None:
        rec["load_error"] = "no 'coupon' variable"
        return rec, []
    fields = list(c._fieldnames)
    rec["fields"] = ";".join(fields)
    rec["emb_cycles"] = _scalar(getattr(c, "cycles", None))
    rec["emb_load"] = _scalar(getattr(c, "load", None))
    rec["emb_condition"] = str(getattr(c, "condition", ""))
    rec["emb_comment"] = str(getattr(c, "comment", ""))[:200]
    sg = getattr(c, "straingage_data", None)
    if sg is not None:
        rec["emb_stiffness_degradation"] = _scalar(getattr(sg, "stiffness_degradation", None))
        loc = getattr(sg, "file_location", None)
        rec["emb_strain_files"] = ";".join(np.atleast_1d(loc).astype(str)) if loc is not None else ""
    xr = getattr(c, "XRay_data", None)
    if xr is not None:
        loc = getattr(xr, "file_location", None)
        rec["emb_xray_file"] = ";".join(np.atleast_1d(loc).astype(str)) if loc is not None else ""

    paths = np.atleast_1d(getattr(c, "path_data", np.array([])))
    rec["n_paths"] = len(paths)
    path_rows, config, sig_hash = [], [], hashlib.md5()
    for j, p in enumerate(paths):
        s = np.asarray(getattr(p, "signal_sensor", np.array([])), dtype=np.float64).ravel()
        a = np.asarray(getattr(p, "signal_actuator", np.array([])), dtype=np.float64).ravel()
        act, sen, freq = (_scalar(getattr(p, k, None)) for k in ("actuator", "sensor", "frequency"))
        config.append((act, sen, freq))
        sig_hash.update(s.astype(np.float32).tobytes())
        finite = np.isfinite(s)
        sf = s[finite]
        absmax = float(np.max(np.abs(sf))) if sf.size else np.nan
        path_rows.append(
            dict(
                coupon=coupon, file=path.name, path_index=j + 1,
                actuator=act, sensor=sen, frequency=freq,
                amplitude=_scalar(getattr(p, "amplitude", None)),
                gain=_scalar(getattr(p, "gain", None)),
                sampling_rate=_scalar(getattr(p, "sampling_rate", None)),
                n_sensor=s.size, n_actuator=a.size,
                n_nonfinite=int((~finite).sum()),
                sensor_std=float(np.std(sf)) if sf.size else np.nan,
                sensor_rms=float(np.sqrt(np.mean(sf**2))) if sf.size else np.nan,
                sensor_absmax=absmax,
                # samples sitting at the extreme value: a run of these suggests clipping
                n_at_absmax=int(np.sum(np.abs(sf) >= 0.999 * absmax)) if sf.size and absmax > 0 else 0,
                actuator_rms=float(np.sqrt(np.mean(a**2))) if a.size else np.nan,
            )
        )
    pr = pd.DataFrame(path_rows)
    rec["config_signature"] = hashlib.md5(repr(config).encode()).hexdigest()[:10]
    rec["signal_md5"] = sig_hash.hexdigest()
    if len(pr):
        rec["n_unique_act_sen_freq"] = len(set(config))
        rec["n_unique_act_sen"] = len({(a, s) for a, s, _ in config})
        rec["frequencies"] = ",".join(map(str, sorted({f for *_, f in config})))
        rec["actuators"] = ",".join(map(str, sorted({a for a, *_ in config})))
        rec["sensors"] = ",".join(map(str, sorted({s for _, s, _ in config})))
        rec["sampling_rates"] = ",".join(map(str, sorted(pr["sampling_rate"].dropna().unique())))
        rec["signal_lengths"] = ",".join(map(str, sorted(pr["n_sensor"].unique())))
        rec["n_nonfinite_total"] = int(pr["n_nonfinite"].sum())
        rec["n_paths_zero_signal"] = int((pr["sensor_std"] == 0).sum())
        rec["median_path_rms"] = float(pr["sensor_rms"].median())
        rec["max_path_absmax"] = float(pr["sensor_absmax"].max())
    return rec, path_rows


# --------------------------------------------------------------------------- strain files
def audit_strain_file(path: Path, coupon: str, folder: str) -> dict:
    rec = dict(coupon=coupon, folder=folder, file=path.name, size_bytes=path.stat().st_size)
    if path.suffix.lower() == ".mat":
        rec["format"] = "mat"
        try:
            d = sio.loadmat(path, squeeze_me=True)
            vars_ = {k: v for k, v in d.items() if not k.startswith("__")}
            rec["variables"] = ";".join(f"{k}{list(np.shape(v))}" for k, v in vars_.items())
            arrs = [np.asarray(v, dtype=float).ravel() for v in vars_.values()
                    if isinstance(v, np.ndarray) and v.dtype.kind in "fiu"]
            rec["n_samples"] = max((a.size for a in arrs), default=0)
            rec["n_nonfinite"] = int(sum((~np.isfinite(a)).sum() for a in arrs))
            rec["n_all_zero_channels"] = int(sum(np.all(a == 0) for a in arrs))
            rec["load_ok"] = True
        except Exception as e:
            rec.update(load_ok=False, load_error=f"{type(e).__name__}: {e}"[:200])
    elif path.suffix == "":
        head = path.read_bytes()[:4096]
        text = head.decode("latin-1")
        rec["format"] = "binary_no_ext"
        m = re.search(r"Load[^\x00]*?(?=\x00)", text)
        rec["header_channels"] = m.group(0)[:200] if m else ""
        rec["header_has_strain_gage"] = "Strain Gage" in text
        rec["load_ok"] = None  # not decoded: proprietary MTS/LabVIEW binary
    else:
        rec["format"] = path.suffix.lower()
    return rec


# --------------------------------------------------------------------------- X-ray files
XRAY_CYCLE = re.compile(r"^(L\d_?S\d+)_(\d+|baseline)(xx)?$", re.I)


def audit_xray_file(path: Path, coupon: str, folder: str) -> dict:
    rec = dict(coupon=coupon, folder=folder, file=path.name, ext=path.suffix.lower(),
               size_bytes=path.stat().st_size)
    m = XRAY_CYCLE.match(path.stem)
    rec["name_coupon"] = m.group(1).replace("_", "") if m else None
    rec["name_cycle"] = m.group(2).lower() if m else None
    rec["name_flag_xx"] = bool(m and m.group(3))
    if rec["ext"] in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
        try:
            with Image.open(path) as im:
                rec["width"], rec["height"], rec["mode"] = im.width, im.height, im.mode
                im.verify()
            rec["readable"] = True
        except Exception as e:
            rec["readable"], rec["error"] = False, f"{type(e).__name__}: {e}"[:200]
    elif rec["ext"] == ".pdf":
        try:
            info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=30)
            pages = re.search(r"Pages:\s+(\d+)", info.stdout)
            rec["pdf_pages"] = int(pages.group(1)) if pages else None
            rec["readable"] = info.returncode == 0
        except Exception as e:
            rec["readable"], rec["error"] = None, f"{type(e).__name__}"
    return rec


# --------------------------------------------------------------------------- main
def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    inv = build_inventory()
    inv.to_csv(OUT_DIR / "file_inventory.csv", index=False)
    print(f"inventory: {len(inv)} files")

    logs, pzt_recs, path_rows, strain_recs, xray_recs = [], [], [], [], []
    for layup, cdir in coupon_dirs():
        cid = coupon_id(cdir.name)
        for x in sorted(cdir.glob("*.xlsx")):
            if not JUNK.search(x.name):
                lb = read_logbook(x, cid)
                lb.insert(1, "layup", layup)
                lb.insert(2, "logbook_file", x.name)
                logs.append(lb)
        for sub in sorted(p for p in cdir.iterdir() if p.is_dir()):
            mod = modality_of(sub.name)
            files = sorted(f for f in sub.rglob("*") if f.is_file() and not JUNK.search(f.name))
            for f in files:
                if mod == "pzt" and f.suffix == ".mat":
                    rec, prow = audit_pzt_file(f, cid)
                    rec["layup"], rec["folder"] = layup, sub.name
                    pzt_recs.append(rec)
                    path_rows.extend(prow)
                elif mod in ("strain", "strain_raw"):
                    strain_recs.append(audit_strain_file(f, cid, sub.name))
                elif mod in ("xray", "xray_transparencies"):
                    xray_recs.append(audit_xray_file(f, cid, sub.name))
            print(f"  {cid:6s} {sub.name:20s} {len(files):4d} files", flush=True)

    pd.concat(logs, ignore_index=True).to_csv(OUT_DIR / "logbook_entries.csv", index=False)
    pd.DataFrame(pzt_recs).to_csv(OUT_DIR / "pzt_files.csv", index=False)
    pd.DataFrame(path_rows).to_csv(OUT_DIR / "pzt_paths.csv.gz", index=False)
    pd.DataFrame(strain_recs).to_csv(OUT_DIR / "strain_files.csv", index=False)
    pd.DataFrame(xray_recs).to_csv(OUT_DIR / "xray_files.csv", index=False)
    print("done ->", OUT_DIR)


if __name__ == "__main__":
    sys.exit(main())
