from pathlib import Path

# Base dataset directory
BASE_DIR = Path(r"E:\cfrp-fatigue-rul\data\2.+Composites\2. Composites")

# Mapping of Layups and Coupons
LAYUP_INFO = {
    "Layup1": ['L1_S11_F', 'L1_S12_F', 'L1_S18_F', 'L1_S19_F'],
    "Layup2": ['L2_S11_F', 'L2_S17_F', 'L2_S18_F', 'L2_S20_F'],
    "Layup3": ['L3_S11_F', 'L3_S13_F', 'L3_S14_F', 'L3_S18_F', 'L3_S20_F']
}


def get_coupon_path(layup: int, coupon: int, data_type: str = "PZT-data", base_dir: Path = BASE_DIR) -> Path:
    """
    Returns the file path using 1-based integer indexing for layup and coupon.

    Parameters:
    - layup (int): 1, 2, or 3
    - coupon (int): 1-based index for coupons in selected layup
    - data_type (str): "PZT-data", "StrainData", or "XRay"
    - base_dir (Path): Optional override for base dataset folder

    Returns:
    - Path: Target directory path
    """
    # 1. Map and Validate Layup
    layup_key = f"Layup{layup}"
    if layup_key not in LAYUP_INFO:
        raise ValueError(f"Invalid layup index '{layup}'. Valid options: 1, 2, 3")

    coupons_list = LAYUP_INFO[layup_key]

    # 2. Validate Coupon Index (1-based indexing)
    if not (1 <= coupon <= len(coupons_list)):
        raise ValueError(
            f"Invalid coupon index '{coupon}' for {layup_key}. "
            f"Must be between 1 and {len(coupons_list)}."
        )

    # 3. Retrieve actual folder name
    coupon_folder = coupons_list[coupon - 1]

    # 4. Construct Path
    path = base_dir / layup_key / coupon_folder / data_type

    return path


def get_all_coupon_paths(data_type: str = "PZT-data", base_dir: Path = BASE_DIR):
    """
    Generator that yields (layup_int, coupon_int, coupon_name, path) for all coupons.
    Useful for batch processing loops.
    """
    for layup_idx, (layup_key, coupons) in enumerate(LAYUP_INFO.items(), start=1):
        for coupon_idx, coupon_name in enumerate(coupons, start=1):
            path = base_dir / layup_key / coupon_name / data_type
            yield layup_idx, coupon_idx, coupon_name, path