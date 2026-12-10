# Phase A — Dataset Inspection and Audit (Objective O1)

**Project:** Bayesian Hierarchical Modelling of Fatigue-Damage Progression and Probabilistic RUL in CFRP Composites
**Dataset:** NASA PCoE / Stanford SACL CFRP fatigue dataset (`data/2.+Composites/`)
**Audit date:** 2026-12-10
**Status:** Inspection only. No raw data were modified, and no preprocessing has been done.

---

## 1. How the audit was done

| Step | Evidence used |
|---|---|
| Documentation | Dataset `README.pdf` (one version for Layup 1, another for Layups 2–3; the text is identical), *Technical Report* (Chiachio et al., 2013), Saxena et al. (2011), and both Chiachio et al. (2013) papers |
| Archive check | Listed the original `2.+Composites.zip` and its nested `Layup*.zip` files, to confirm whether coupons were lost during extraction |
| File contents | **Every** PZT `.mat` file (1,495), every strain `.mat` file (317) and every X-ray image or PDF was opened and its contents checked. Availability was **not** inferred from file names. |
| Logbooks | All 13 Excel logbooks were parsed and cross-checked row by row against the files on disk and against the metadata stored inside each `.mat` file |

**Reproducibility.** Two read-only scripts produce every number in this report:

- `scripts/phase_a_audit.py`: inventory and per-file content audit (about 3 minutes)
- `scripts/phase_a_quality_checks.py`: cross-checks and the coupon table

Outputs are written to `results/audit/`:

- `file_inventory.csv`
- `logbook_entries.csv`
- `pzt_files.csv`
- `pzt_paths.csv.gz` (one row per file × path)
- `strain_files.csv`
- `xray_files.csv`
- `pzt_file_signal_quality.csv`
- `pzt_label_conflicts.csv`
- `pzt_duplicate_signals.csv`
- `logbook_disk_mismatch.csv`
- `coupon_audit.csv`

---

## 2. Data inventory

### 2.1 Organisation

```
data/2.+Composites/2. Composites/
  LayupN/
    README.pdf, Documentation/ (4 PDFs, identical in each layup)
    LN_Sxx_F/                       one folder per coupon
      LNSxx.xlsx                    logbook (operator log, 1 sheet; L2S20 has an extra path-table sheet)
      PZT-data/  (L3S13: "PZTdata") guided-wave .mat files
      StrainData/ (+ L3S14: rawstrain/)  strain .mat and/or raw MTS binary files
      XRay/ | XRays/ | Xray/ | Xrays/    X-ray .jpg (L3S13: PDF tracings)
```

- **Total:** 2,567 files, 9.4 GB extracted. The original archive is a further 4.6 GB.
- **Folder names are inconsistent.** There are 4 spellings of the X-ray folder, and L3S13 uses `PZTdata`. Code must find modalities by pattern, not by a hard-coded folder name. The current `functions/dataset_utils.get_coupon_path` produces a **wrong path for L3S13**.
- **macOS metadata files.** The folders contain `._*`, `.DS_Store`, `Thumbs.db` and `.picasa.ini` files. These must be ignored.

### 2.2 Guided-wave (PZT) data

These facts were checked in every file.

| Item | Finding |
|---|---|
| Files | 1,495 `.mat` files across 12 coupons. All load without error. |
| File name | `<coupon>_<cycles>_<condition>[_<repeat>].mat`. All 1,495 names follow this pattern. |
| Condition code | `0` baseline · `1` loaded (at mean load) · `2` clamped, 0 load · `3` traction-free, removed from the machine (Technical Report §1.1) |
| Structure | `coupon` struct with fields `cycles, load, comment, condition, path_data, straingage_data, XRay_data` |
| Paths per file | **252 in every file**: 6 actuators (IDs 1–6) × 6 sensors (IDs 7–12) × 7 frequencies |
| Frequencies | 150, 200, 250, 300, 350, 400, 450 in every file. The unit is kHz according to the README. The Technical Report says "Hz" in places, but the 1.2 MHz sampling rate only makes sense for kHz excitation. |
| Signals | `signal_actuator` and `signal_sensor`, each with 2,000 samples (float32) at **1.2 MHz**, i.e. a 1.67 ms record. Same in every file. |
| Missing or non-finite values | **None.** No path in any file is entirely zero. |
| Clipping | No evidence. At most 6 samples sit at the record's maximum value. |
| Baseline | One baseline file per coupon, present for **all 12 PZT coupons**. Three of them (L2S11, L2S17, L2S20) were taken at cycle 1, not cycle 0. |
| Embedded metadata | Cycles stored in the file match the file name in **1,495 of 1,495** files |
| Excitation settings | Amplitude 15–75 V and gain 19–43 vary **by path**. Within a coupon they stay fixed over time, **except L2S11**, whose first 12 files use different settings for 84–195 paths. |

### 2.3 Strain data

| Type | Coupons | Content |
|---|---|---|
| Strain `.mat`, quasi-static rosette records (`_STRAIN_A/M/S_DAT`, taken at actuator, middle and sensor positions during loading to the mean load) | L1S11, L1S12, L2S11, L3S13 (partial), L3S14 (partial) | Variables `strain1`–`strain4` only. **No load channel**, so stiffness cannot be computed from these files alone. |
| Strain `.mat`, records taken during fatigue cycling (`_F##_DAT`) | L1S11, L1S12, L1S19 (3 short files), L2S11, L3S11, L3S13, L3S14 | `strain1`–`strain4`, about 92k samples |
| Raw MTS binary (no file extension) | L1S18, L2S17, L2S18, L2S20, L3S14, L3S18, L3S20 | Proprietary LabVIEW binary. Its header lists 7 channels: *Load, Extensometer, Displacement, Strain Gage 1–4*. **Not decoded yet.** |
| Stiffness degradation stored in the PZT `.mat` files | **L1S11 (14 cycles), L1S12 (13), L2S11 (9) only** | These match the values hard-coded in the Technical Report script. They exist only up to 100k / 100k / 60k cycles. |

The logbooks record extensive **strain-gauge failure** in the 2011–12 test campaign. Typical remarks are "bal high", "saturated" and "no strain gage data", for example:

- L2S11 from 50k cycles
- L3S11 from 10–20k cycles
- L3S13 from 10k cycles
- L3S14 from 11k cycles

### 2.4 X-ray data

- **Format.** 221 JPG images and 14 PDFs. All open without error. Image sizes range from about 1.5k to 2.6k by 1.7k to 3.3k pixels, and the files mix greyscale and RGB.
- **Content.** I checked the content visually for two of them. The real X-rays (e.g. L1S11) show delamination as bright regions, but the images also contain handwritten labels, sensor wires and varying exposure. L3S13's JPGs and PDFs are **scans of hand-traced drawings** (crack lines and delamination outline), not X-rays.
- **L3S14 has no X-ray data in its own folder.** Its `transparencies` folder is empty. One L3S14 tracing (`L3_S14_40000.pdf`) is **misfiled in L3S13's folder**.
- **Naming.** X-ray file names follow several conventions (`L2S11_10000_2.jpg`, `L3S11_XRay_10kcycl_2.jpg`, `L3S13_20kcycles.jpg`, `baseline2`…). With a single naming pattern, a cycle number could be parsed from the name for only 171 of the 235 image and PDF files. The X-ray paths stored inside the PZT `.mat` files are malformed (missing path separator), so the folder listing is the reliable source.
- **Extra files.** L1S19 includes a `DelaminationAreas.pdf`, possibly ready-made measurements (not yet read). L2S20 includes `xx.txt`, which explains that "xx" in a file name marks a non-standard image size.

---

## 3. Coupon-level audit

The table covers the 14 coupons named in the proposal, plus L3S18, which is on disk but not in the proposal.

"Mean load" is the load recorded for loaded-condition (code 1) files at or after 1,000 cycles. Because R ≈ 0.14, peak load ≈ 1.75 × mean load.

| Coupon | Layup | Guided-wave | Strain gauge | X-ray | Inspection cycles (PZT) | Failure cycle | Data issues |
|---|---|---|---|---|---|---|---|
| **L1S11** | 1 | ✅ 145 files, baseline ✓ | ✅ rosette and fatigue `.mat` files; stiffness at 14 cycles (≤100k) | ✅ 15 JPGs (to 100k) | 21 cycles, 0–227,000 | **Not recorded.** PZT ends at 227k with no remark on why. | 2 label conflicts; logbook dates inconsistent with cycle order |
| **L1S12** | 1 | ✅ 109 files, baseline ✓ | ✅ rosette and fatigue `.mat` files; stiffness at 13 cycles | ✅ 21 JPGs (to **300k**) | 17 cycles, 0–100,000 | **Not recorded.** X-rays continue to 300k, so the test ran past the last PZT record. | 1 label conflict; "slight shift, dye or temperature" |
| **L1S17** | 1 | ❌ coupon absent | ❌ | ❌ | – | – | **Not in the distributed dataset**, including the original zip |
| **L1S18** | 1 | ✅ 180 files, baseline ✓ | ⚠️ raw MTS binary only, undecoded | ✅ 12 JPGs (X-ray film photos) | 63 cycles, 0–1,650,000 | **Not recorded.** Ends with "no signals in any path in loaded condition". | **5 files at 300k are exact duplicates across conditions**; sensors 8, 10, 11, 12 intermittent from 325k; 7 loaded files with most paths near zero signal; 1 duplicate logbook row; **mean load 3.5 kips vs 4.0 for other Layup 1 coupons** |
| **L1S19** | 1 | ✅ 82 files, baseline ✓ | ⚠️ 3 short `.mat` files (1,000 samples, 6 all-zero channels) | ✅ 14 JPGs + `DelaminationAreas.pdf` | 14 cycles, 0–125,000 | **Not recorded.** At 125k: "delamination all the way to glass tabs; SMART strip cut; sensors 7, 8 separated". | Dye affecting signals (10k–100k) |
| **L2S11** | 2 | ✅ 128 files, baseline ✓ (at cycle 1) | ✅ rosette and fatigue `.mat` files; stiffness at 9 cycles (≤60k); gauges unreliable from 50k | ✅ 26 JPGs (to 210k) | 20 cycles, 0–207,000 | **Test stopped at 207k** "due to large delamination". This is an end-of-test decision, not a recorded fracture. | **Acquisition settings changed after the first 12 files**; no baseline row in the logbook; **mean load 4.58 kips vs 4.0 for other Layup 2 coupons** |
| **L2S12** | 2 | ❌ coupon absent | ❌ | ❌ | – | – | **Not in the distributed dataset.** Only its stiffness values appear in the Technical Report script. |
| **L2S17** | 2 | ✅ 108 files, baseline ✓ (cycle 1) | ⚠️ raw MTS binary only | ✅ 16 JPGs (to **1.25M**) | 38 cycles, 1–900,000; **loaded only to 150k** | **Not recorded.** At 850k–900k: "No signal anywhere". X-rays continue to 1.25M. | Sensor strip cracked at 150k; sensors 7–10 unreliable from 325k; crosstalk changes from 650k |
| **L2S18** | 2 | ⚠️ 110 files, baseline ✓ | ⚠️ raw MTS binary only | ✅ 15 JPGs (to 1.25M) | 35 cycles, 0–1,250,000 | **Not recorded.** "PZT sensors were broken" from 900k. | **Logbook file-name column misaligned with all other columns (99 rows)**; files from 900k exist although the logbook says "No PZT-data"; "no signal" remarks at 275k–700k |
| **L2S20** | 2 | ✅ 107 files, baseline ✓ (cycle 1) | ⚠️ raw MTS binary only | ✅ 11 JPGs (to 1.25M) | 35 cycles, 1–1,250,000 | **Not recorded** | Remarks: "BAD DATA" at 700k; sensors 7–9 crosstalk anomalies from 700k |
| **L3S11** | 3 | ✅ 122 files, baseline ✓ | ⚠️ fatigue `.mat` only; gauges failed by 20k | ✅ 27 JPGs (to 80k) | 18 cycles, 0–150,000 | **Not recorded.** Ends with "big delamination". | 2 label conflicts; 80k data flagged "BOTH ARE BAD – DO NOT USE" |
| **L3S13** | 3 | ✅ 147 files, baseline ✓ | ⚠️ partial rosette and fatigue `.mat`; gauges failing from 10k | ⚠️ **hand-traced drawings only** (13 PDFs + 5 scanned tracings) | 21 cycles, 0–300,000 | **Not recorded.** Ends with "delam increased a lot". | Folder named `PZTdata`; holds a misfiled L3S14 tracing |
| **L3S14** | 3 | ❌ **no PZT files.** The logbook lists 134 that are not in the dataset or the zip. | ✅ most strain files of any coupon: `.mat` + raw + `rawstrain/` | ❌ none in its own folder; 1 tracing misfiled in L3S13 | (logbook: 0–200,000) | **Not recorded.** Ends with "delam has grown a lot". | Cannot enter the guided-wave model |
| **L3S18** | 3 | ✅ 134 files, baseline ✓ | ⚠️ raw MTS binary only | ✅ 13 JPGs (to 750k) | 41 cycles, 0–895,000; **loaded only to 325k** | **Not recorded.** At 895k: "visible damage everywhere… not more to go". | **Not in the proposal or README coupon list.** Remark at 500k suggests **sensors were re-attached** ("…the previous state before attaching new sensors"). Dye shifting baselines. Mean load 3.5 vs 4.25 for L3S11/S13. |
| **L3S20** | 3 | ✅ 123 files, baseline ✓ | ⚠️ raw MTS binary only | ✅ 46 JPGs (to 700k) | 38 cycles, 0–750,000; **loaded only to 600k** | **Not recorded.** At 750k: "lower left side of notch completely detached". | **Mean load stepped up during the test: 3.5 → 4.0 (~525k) → 4.5 (~700k) kips.** Several inspections flagged "do not use / disregard". |

**Summary of usable coverage**

- **Guided-wave:** 12 coupons (Layup 1: 4 · Layup 2: 4 · Layup 3: 4).
- **Stiffness, already processed:** 3 coupons.
- **Strain records needing processing:** 7 coupons. 5 of them also have PZT data.
- **X-ray images:** 11 coupons, plus 1 coupon with tracings only.

---

## 4. Discrepancies between the proposal and the dataset

| # | Proposal says | Dataset shows | Consequence |
|---|---|---|---|
| D1 | 14 coupons, including **L1S17** and **L2S12** | Neither is in the distributed data, including the original zip. The README lists them by mistake. | The coupon count is 13, not 14 |
| D2 | L3S18 not listed | **L3S18 is present** with complete PZT data | Adds one Layup 3 coupon |
| D3 | All 14 coupons enter the guided-wave model (O1–O3) | **L3S14 has no PZT data** | **12 coupons** for O2/O3, **4 per layup** |
| D4 | Strain is unavailable for L1S17, L1S18, L2S17, L2S18, L2S20, L3S18 and L3S20 (copied from the README) | Correct for the 2010 coupons in the sense that there are **no processed strain-gauge records**. However, raw MTS binaries exist for these coupons, with an extensometer and 4 strain-gauge channels in the header. Among the "available" coupons, L3S11 and L1S19 have little usable strain, and gauges failed early in most of the others. | Processed stiffness exists for **3 coupons only**. O4 depends on whether the raw MTS binaries can be decoded. |
| D5 | X-ray: L3S13 and L3S14 have hand-traced drawings | L3S13: tracings ✓. **L3S14: no X-ray data**, apart from 1 misfiled tracing. | X-ray features are possible for at most 11 coupons with images |
| D6 | "Each fatigue-cycled to failure" | **No logbook records a fracture or failure cycle.** Tests ended because of large delamination, sensor loss, or an operator decision. In several coupons, X-rays continue after the last PZT record. Prior work on this dataset defined end-of-life through damage thresholds (Chiachio et al.: crack-density saturation, stiffness loss of 0.88), not observed failure. | **The RUL target is not directly observed.** This needs a methodological decision (§6). |
| D7 | Stress ratio R ≈ 0.14 at a fixed load per layup | Mean fatigue load **differs between coupons within the same layup**: L1: 3.5 vs 4.0 kips · L2: 4.0 vs 4.58 · L3: 3.5 vs 4.25. L3S20's load **changed during the test**. | Load level is a coupon-level covariate, confounded with layup and campaign |
| D8 | PZT inspections "every 50,000 cycles" | The actual schedule is dense early (cycles 0, 1, 10, 100, 1k, 10k, then every 10k) and every 25k–50k later. Inspection timing differs by coupon. | Observation times are irregular and different for each coupon |

---

## 5. Data quality assessment

### 5.1 Four kinds of missingness

| Kind | Instances |
|---|---|
| **Missing files** (expected but absent) | L1S17 and L2S12 (whole coupons); 134 PZT files listed in the L3S14 logbook; L3S14 X-rays; L3S13 original X-rays (a note in the folder says "originals not available"); 10 strain files referenced inside PZT `.mat` files; L3S13's clamped measurement at 200k ("software froze") |
| **Missing observations** (file or cycle absent within a coupon's timeline) | The loaded condition stops early in L2S17 (150k of 900k), L3S18 (325k of 895k), L3S20 (600k of 750k) and L2S18 (700k of 1.25M). Traction-free inspections are sparse after about 200k in the 2010 coupons (10–15 cycles vs 23–33 clamped). Some coupons have no strain data at specific cycles ("no strain taken"). |
| **Missing sensor modalities** | Processed stiffness is absent for 9 of 12 PZT coupons; strain-gauge records are absent for the 2010 campaign; X-ray images are absent for L3S13 and L3S14 |
| **Present but not reliably interpretable** | L2S18 logbook (file names misaligned with the other columns); L1S18 duplicated signals at 300k; 7 files whose name-coded condition conflicts with the stored condition or load; operator-flagged files ("BAD DATA", "do not use", "disregard", "both are bad"); PZT data after sensor breakage (L2S18 ≥900k, L2S17 ≥850k); dye-penetrant effects on signals and baselines (L1S19, L2S17, L3S18, L3S20); possible re-attachment of sensors on L3S18; raw MTS binaries (format not decoded) |

### 5.2 Checklist

| Check | Result |
|---|---|
| Missing files or incomplete records | See §5.1. Every file on disk appears in a logbook (0 orphan files). |
| Missing values inside files | **None.** No NaN or Inf values in any PZT signal or strain `.mat` file. 1 L2S20 baseline and 1 L3S18 baseline have an empty `load` field. |
| Duplicate measurements | **Exact duplicates:** `L1S18_300000_{1,2,3}_1` share identical signals, as do `L1S18_300000_{1,3}_2`. These cannot be three different physical conditions, so this is a copy error. **Intended repeats:** typically 2 per (cycle, condition), and up to 25 at cycle 0/1, where the "loaded" files are a **quasi-static load-step series** (0.5, 1.0, 1.5 … kips), not repeats. Remarks suggest many pairs are "before / after X-ray (dye)". |
| Inconsistent cycle identifiers | File name and stored cycle agree in all 1,495 files. **L2S18 logbook:** cycle and condition columns disagree with the file-name column in 99 rows. L3S18: 2 logbook rows with an invalid condition code (11, blank). Isolated odd cycle values (L1S11 177,309; L2S18 755,000). |
| Inconsistent specimen identifiers | README and proposal coupon list vs disk (D1–D2); misfiled `L3_S14_40000.pdf` in L3S13; the logbook file name `L2S11 .xlsx` contains a space |
| Unexpected data types | The stored `condition` field uses 13 spellings, including typos such as "Clamaped" and "Loaeded"; it can be normalised. The L3S14 logbook has a time value in a load cell. L2S18 has the text "No PZT-data" in its file-name column. Strain `.mat` variables appear in two different orders. |
| Invalid or physically implausible values | No impossible signal values. Logbook **dates are inconsistent** with cycle order in L1S11 (e.g. 175k dated after 227k) and L2S20 (one row dated 2012), so dates should not be used as a time axis. Negative stiffness degradation at cycle 1 for L2S11 (−0.012) is plausible measurement noise around 0. |
| Irregular inspection intervals | Yes (D8). Gaps range from 10k to 130k cycles. The time axis should be cycles, ideally log-scaled for the early phase. |
| Missing baseline | None among the 12 PZT coupons. However, 3 baselines are at cycle 1, and dye and temperature drift in later "traction-free" data (remarks) mean the baseline may not stay comparable. |
| Inconsistent sensor-path information | **Two path orderings.** L2S17, L2S18, L2S20, L3S18 and L3S20 store the paths frequency-major; the other 7 coupons store them sensor-major. Both contain the same 252 (actuator, sensor, frequency) combinations, so **paths must be matched by those three values, never by position**. Path amplitude and gain change mid-test only in L2S11. |

### 5.3 A limitation of this audit

The signal screen compares each path's whole-record RMS with its own baseline. It flags only 12 files as having most paths with almost no signal. **This underestimates signal loss.** Electrical crosstalk at the start of each record can grow as damage develops (I checked one example: L2S17 at 850k), which hides sensor loss in the whole-record RMS. The operator remarks document much more loss than the screen finds. A reliable usability rule needs the S0-mode time windowing planned for Stage 1 feature extraction (Saxena et al., 2011). Until then, the operator remarks are the main evidence about which data can be trusted.

---

## 6. Implications and decisions needed

1. **Sample size for O2/O3:** 12 coupons (4 + 4 + 4), not 14. The proposal's §8.3 coupon list needs correcting: remove L1S17 and L2S12, add L3S18, and move L3S14 to the strain-only group.
2. **The RUL target is the main open methodological issue (D6).** No coupon has an observed failure cycle. The options I can see are:
   - (a) a damage-index threshold as the failure definition, as in prior work on this dataset;
   - (b) treating the last inspection as a censoring time;
   - (c) using operator-documented end-of-test as a proxy.

   Each changes what "calibrated RUL" means. I will present them properly in the preprocessing plan; this is your decision, and likely your supervisor's too.
3. **Load heterogeneity (D7)** is confounded with layup and with test campaign: the 2010 coupons are long-life, lower load and have no strain gauges, while the 2011–12 coupons are short-life with strain gauges. It probably needs to be a coupon-level covariate, and the L3S20 load changes need explicit handling.
4. **Choice of measurement condition.** Clamped (code 2) has the longest coverage in most coupons. Traction-free (code 3) is physically closest to the baseline. Loaded (code 1) is lost early in 4 coupons. This choice determines the number of usable observations per coupon.
5. **O4 feasibility.** On current evidence, strain fusion is feasible only for about 3–5 coupons, with gauges failing early. That is weak for a hierarchical comparison unless the raw MTS binaries can be decoded. Decoding them would make extensometer-based stiffness possible for the 2010 coupons. X-ray features are possible for 11 coupons, but would need image processing of inconsistent images.
6. **Exclusion candidates.** These should be decided against documented rules, never ad hoc: L1S18 duplicate files; operator-flagged "do not use" files; L2S18 data after 900k; and how much of the L2S18 logbook can be trusted at all.
