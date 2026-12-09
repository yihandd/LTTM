"""Thickness measurements in original-image pixels, without presentation rounding."""
import math
from numbers import Integral, Real

import numpy as np

from .tissues import TISSUE_KEYS, TISSUE_ZH, default_class_map

TISSUE_NAMES = {i: TISSUE_ZH[k] for i, k in enumerate(TISSUE_KEYS)}
TISSUE_NAMES_EN = {
    0: "Upper Epidermis", 1: "Palisade Tissue",
    2: "Spongy Tissue", 3: "Lower Epidermis",
}


def validate_scale(value):
    """Return a finite positive calibration; reject booleans and invalid text."""
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("Scale must be a finite positive number (um/pixel)")
    try:
        scale = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Scale must be a finite positive number (um/pixel)") from exc
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("Scale must be a finite positive number (um/pixel)")
    return scale


def compute_thickness(masks, class_ids, scale_um_per_px, direction='col',
                      class_map=None):
    """Return Chinese tissue keys mapped to unrounded micrometers or None.

    Masks must be equally shaped 2-D binary arrays at original-image resolution.
    None denotes an absent/empty tissue, not a measured zero thickness. The
    optional default class map is retained for callers explicitly using the
    standard anatomical ID order; model callers must resolve their names first.
    """
    scale = validate_scale(scale_um_per_px)
    if direction not in ('row', 'col'):
        raise ValueError("Direction must be 'row' or 'col'")
    masks, class_ids = list(masks), list(class_ids)
    if len(masks) != len(class_ids):
        raise ValueError("Each mask must have exactly one class ID")
    if class_map is None:
        class_map = default_class_map()
    if not isinstance(class_map, dict) or not class_map:
        raise ValueError("A nonempty class-to-tissue map is required")
    if any(isinstance(cid, (bool, np.bool_)) or not isinstance(cid, Integral)
           or cid < 0 or key not in TISSUE_KEYS
           for cid, key in class_map.items()):
        raise ValueError("Invalid class-to-tissue map")
    if len(set(class_map.values())) != len(class_map):
        raise ValueError("Each tissue must have a unique class ID")

    groups = {key: [] for key in TISSUE_KEYS}
    shape = None
    for mask, cid in zip(masks, class_ids):
        if isinstance(cid, (bool, np.bool_)) or not isinstance(cid, Integral):
            raise ValueError("Class IDs must be nonnegative integers")
        if cid not in class_map:
            raise ValueError(f"Unmapped class ID: {cid}")
        array = np.asarray(mask)
        if array.ndim != 2 or not all(array.shape):
            raise ValueError("Masks must be nonempty two-dimensional arrays")
        if shape is None:
            shape = array.shape
        if array.shape != shape:
            raise ValueError("All masks must have the same original-image shape")
        if array.dtype.kind not in 'buif' or not np.all((array == 0) | (array == 1)):
            raise ValueError("Masks must contain only binary values 0 and 1")
        groups[class_map[cid]].append(array.astype(bool, copy=False))

    result = {name: None for name in TISSUE_NAMES.values()}
    for key, instances in groups.items():
        if not instances:
            continue
        combined = np.logical_or.reduce(instances)
        local = combined.sum(axis=0 if direction == 'col' else 1)
        nonzero = local[local > 0]
        if nonzero.size:
            value = float(nonzero.mean()) * scale
            if not math.isfinite(value):
                raise ValueError("Measured thickness exceeds the finite numeric range")
            result[TISSUE_ZH[key]] = value
    return result


def compute_derived_metrics(thickness_dict):
    """Return (total_um, palisade/spongy, tightness_percent, looseness_percent).

    A missing tissue invalidates total thickness and both percentages. The P/S
    ratio only needs the two mesophyll tissues. Values remain unrounded until
    presentation; unavailable values and zero denominators return None.
    """
    values = {}
    for name in TISSUE_NAMES.values():
        value = thickness_dict.get(name)
        if value is not None:
            if (isinstance(value, (bool, np.bool_)) or not isinstance(value, Real)
                    or not math.isfinite(value) or value < 0):
                raise ValueError(f"Invalid thickness for {name}: {value!r}")
            value = float(value)
        values[name] = value
    palisade, spongy = values['栅栏组织'], values['海绵组织']
    ratio = palisade / spongy if palisade is not None and spongy is not None and spongy > 0 else None
    total = sum(values.values()) if all(v is not None for v in values.values()) else None
    if total is not None and not math.isfinite(total):
        raise ValueError("Total thickness exceeds the finite numeric range")
    tightness = palisade / total * 100 if total is not None and total > 0 else None
    looseness = spongy / total * 100 if total is not None and total > 0 else None
    if ratio is not None and not math.isfinite(ratio):
        raise ValueError("P/S ratio exceeds the finite numeric range")
    return total, ratio, tightness, looseness
