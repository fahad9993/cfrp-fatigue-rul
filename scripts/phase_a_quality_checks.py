"""
Phase A (part 2): data-quality checks built on the outputs of phase_a_audit.py.

Reads results/audit/*.csv (never the raw data) and writes:
  pzt_file_signal_quality.csv   per PZT file: fraction of paths whose sensor RMS is
                                below 10% of the same path's baseline RMS (indicative
                                screen only: whole-record RMS includes crosstalk)
  pzt_label_conflicts.csv       files whose name-coded condition disagrees with the
                                condition/load stored inside the file
  pzt_duplicate_signals.csv     files with byte-identical sensor signals
  logbook_disk_mismatch.csv     logbook rows whose file is missing, plus rows whose
                                cycles/condition disagree with the file name
  coupon_audit.csv              one row per coupon (proposal's 14 + any on disk)

Run from the project root:  python scripts/phase_a_quality_checks.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

AUDIT = Path(__file__).resolve().parents[1] / "results" / "audit"

# Coupons as listed in the proposal (Section 8.3) and the dataset README.
PROPOSAL_COUPONS = {
    "L1S11": "Layup1", "L1S12": "Layup1", "L1S17": "Layup1", "L1S18": "Layup1", "L1S19": "Layup1",
    "L2S11": "Layup2", "L2S12": "Layup2", "L2S17": "Layup2", "L2S18": "Layup2", "L2S20": "Layup2",
    "L3S11": "Layup3", "L3S13": "Layup3", "L3S14": "Layup3", "L3S20": "Layup3",
}
LAYUP_SPEC = {"Layup1": "[0_2/90_4]s", "Layup2": "[0/90_2/45/-45/90]s", "Layup3": "[90_2/45/-45]2s"}
CONDITION_TEXT = {"baseline": 0, "loaded": 1, "loaeded": 1, "clamped": 2, "clamaped": 2,
                  "traction free": 3}
DEAD_RATIO = 0.10      # path RMS below 10% of its baseline RMS
DEAD_FILE_FRAC = 0.50  # file flagged when more than half of its paths are "dead"


def load():
    pf = pd.read_csv(AUDIT / "pzt_files.csv")
    pp = pd.read_csv(AUDIT / "pzt_paths.csv.gz")
    lb = pd.read_csv(AUDIT / "logbook_entries.csv")
    sf = pd.read_csv(AUDIT / "strain_files.csv")
    xf = pd.read_csv(AUDIT / "xray_files.csv")
    return pf, pp, lb, sf, xf


def signal_quality(pf, pp):
    key = ["coupon", "actuator", "sensor", "frequency"]
    pp = pp.merge(pf[["file", "name_cycles", "name_condition"]], on="file")
    base = (pp[pp.name_condition == 0][key + ["sensor_rms"]]
            .rename(columns={"sensor_rms": "baseline_rms"}))
    pp = pp.merge(base, on=key, how="left")
    pp["rms_ratio"] = pp.sensor_rms / pp.baseline_rms
    q = (pp.groupby(["coupon", "file", "name_cycles", "name_condition"])
         .agg(frac_paths_below_10pct=("rms_ratio", lambda r: float(np.mean(r < DEAD_RATIO))),
              median_rms_ratio=("rms_ratio", "median"),
              max_samples_at_absmax=("n_at_absmax", "max"))
         .reset_index())
    q.to_csv(AUDIT / "pzt_file_signal_quality.csv", index=False)
    return q


def label_conflicts(pf):
    t = pf.emb_condition.astype(str).str.lower().str.replace(r"\s+", " ", regex=True).str.strip()
    pf = pf.assign(emb_condition_code=t.map(CONDITION_TEXT),
                   emb_load_num=pd.to_numeric(pf.emb_load, errors="coerce"))
    # Baseline files are stored as "Traction Free" (they are unloaded), which is consistent.
    conflict = pf[(pf.name_condition != pf.emb_condition_code)
                  & ~((pf.name_condition == 0) & (pf.emb_condition_code.isin([0, 3])))]
    out = conflict[["coupon", "file", "name_condition", "emb_condition", "emb_load"]]
    out.to_csv(AUDIT / "pzt_label_conflicts.csv", index=False)
    return out


def duplicates(pf):
    d = pf[pf.duplicated("signal_md5", keep=False)].sort_values("signal_md5")
    d[["coupon", "file", "emb_condition", "signal_md5"]].to_csv(AUDIT / "pzt_duplicate_signals.csv", index=False)
    return d


def logbook_vs_disk(pf, lb):
    lb = lb.assign(df=lb.data_file.fillna("").str.strip())
    named = lb[lb.df.str.endswith(".mat")]
    on_disk = set(zip(pf.coupon, pf.file))
    named = named.assign(on_disk=[(c, f) in on_disk for c, f in zip(named.coupon, named.df)])
    m = named.merge(pf[["coupon", "file", "name_cycles", "name_condition"]],
                    left_on=["coupon", "df"], right_on=["coupon", "file"], how="left")
    m["record_num"] = pd.to_numeric(m.record_info, errors="coerce")
    m["issue"] = np.select(
        [~m.on_disk,
         (m.cycles_numeric != m.name_cycles) | (m.record_num != m.name_condition)],
        ["file_missing_on_disk", "logbook_row_disagrees_with_file_name"], default="")
    out = m[m.issue != ""][["coupon", "excel_row", "cycles", "record_info",
                            "boundary_condition", "df", "issue"]]
    out.to_csv(AUDIT / "logbook_disk_mismatch.csv", index=False)
    return out


def coupon_table(pf, lb, sf, xf, q, conflicts, dups, lbmis):
    pf = pf.assign(stiff=pd.to_numeric(pf.emb_stiffness_degradation, errors="coerce"),
                   load_num=pd.to_numeric(pf.emb_load, errors="coerce"))
    on_disk = sorted(set(lb.coupon) | set(pf.coupon))
    rows = []
    for c in sorted(set(PROPOSAL_COUPONS) | set(on_disk)):
        layup = PROPOSAL_COUPONS.get(c) or f"Layup{c[1]}"
        g, s, x, L = pf[pf.coupon == c], sf[sf.coupon == c], xf[xf.coupon == c], lb[lb.coupon == c]
        r = dict(coupon=c, layup=layup, layup_spec=LAYUP_SPEC[layup],
                 in_proposal=c in PROPOSAL_COUPONS, on_disk=c in on_disk)
        # guided wave
        r["pzt_files"] = len(g)
        r["pzt_files_logged"] = int(L.data_file.fillna("").str.endswith(".mat").sum())
        r["pzt_has_baseline"] = bool((g.name_condition == 0).any())
        cyc = sorted(g.name_cycles.unique())
        r["pzt_n_inspection_cycles"] = len(cyc)
        r["pzt_last_cycle"] = int(max(cyc)) if cyc else np.nan
        for k, lab in ((1, "loaded"), (2, "clamped"), (3, "tractionfree")):
            gk = g[g.name_condition == k]
            r[f"pzt_n_cycles_{lab}"] = gk.name_cycles.nunique()
            r[f"pzt_last_cycle_{lab}"] = gk.name_cycles.max() if len(gk) else np.nan
        qq = q[q.coupon == c]
        r["pzt_files_majority_paths_low"] = int((qq.frac_paths_below_10pct > DEAD_FILE_FRAC).sum())
        r["pzt_label_conflicts"] = int((conflicts.coupon == c).sum())
        r["pzt_duplicate_signal_files"] = int((dups.coupon == c).sum())
        r["pzt_path_order"] = (g.config_signature.iloc[0] if len(g) else "")
        lw = g[(g.name_condition == 1) & (g.name_cycles >= 1000)].load_num
        r["mean_load_kips_median"] = round(float(lw.median()), 3) if len(lw) else np.nan
        r["mean_load_kips_range"] = f"{lw.min():.2f}-{lw.max():.2f}" if len(lw) else ""
        # strain
        r["strain_mat_files"] = int((s.format == "mat").sum())
        r["strain_rosette_files"] = int(s.file.str.contains("_STRAIN_[AMS]_DAT", regex=True).sum())
        r["strain_raw_binary_files"] = int((s.format == "binary_no_ext").sum())
        st = g.groupby("name_cycles").stiff.first()
        r["stiffness_values_embedded"] = int((st.fillna(0) != 0).sum())
        # X-ray
        r["xray_jpg"] = int((x.ext == ".jpg").sum())
        r["xray_pdf"] = int((x.ext == ".pdf").sum())
        r["xray_hand_traced"] = bool(x.folder.astype(str).str.contains("transparenc", case=False).any()
                                     or (x.ext == ".pdf").any() and c in ("L3S13", "L3S14"))
        nc = pd.to_numeric(x.name_cycle, errors="coerce")
        r["xray_last_cycle_in_name"] = nc.max()
        # logbook
        r["logbook_rows"] = len(L)
        r["logbook_last_cycle"] = L.cycles_numeric.max()
        r["logbook_file_mismatches"] = int((lbmis.coupon == c).sum())
        r["test_dates"] = (f"{str(L.date.min())[:10]} to {str(L.date.max())[:10]}" if len(L) else "")
        rows.append(r)
    t = pd.DataFrame(rows)
    t.to_csv(AUDIT / "coupon_audit.csv", index=False)
    return t


def main():
    pf, pp, lb, sf, xf = load()
    q = signal_quality(pf, pp)
    conflicts = label_conflicts(pf)
    dups = duplicates(pf)
    lbmis = logbook_vs_disk(pf, lb)
    t = coupon_table(pf, lb, sf, xf, q, conflicts, dups, lbmis)
    pd.set_option("display.width", 250)
    print(t.T.to_string())
    print("\nlabel conflicts:", len(conflicts), "| duplicate-signal files:", len(dups),
          "| logbook/disk issues:", lbmis.issue.value_counts().to_dict())


if __name__ == "__main__":
    main()
