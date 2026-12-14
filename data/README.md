# Data accompanying the LTTM manuscript

`Supplementary_Data_S1_Raw_data.zip` is the archive submitted to *Plant Phenomics* as Supplementary Data S1.
It contains 49 files:

| Path | Content |
|---|---|
| `software_exports/<model>/<batch>.csv` | Per-image LTTM measurement exports for the 680 images analysed (680 records per model, nine models), including processing status, model SHA-256, scale factor, scan direction, thresholds and timestamp. |
| `manual_reference/` | Manual ImageJ-derived reference measurements and the original-labelled copy of the same 1053 records. |
| `pairs/` | Image identifiers, per-image pairing provenance, leaf-level means, scale adjustments and Fig. 6 distribution statistics. |
| `model_comparison/` | Source tables of the architecture comparison (shared-image scores, weight sizes, model summary, per-class scores). |
| `tools/` | `reconstruct_paired_metrics.py` (rebuilds the reported thickness metrics) and the figure scripts. |
| `integrity/` | SHA-256 manifest and the record of the software-version metadata correction. |

Verification

- archive SHA-256: `dd4d4df3de8e77955d3ac6241fcea093c019b0e30b1c7689db464360834e347b`
- `python tools/reconstruct_paired_metrics.py <archive root>` reproduces the reported
  total-thickness mean absolute difference range of 28.469–29.256 µm.

Scope note: the exports cover the images analysed in the study. Microscopy images and
segmentation masks are not included in this archive; native ImageJ ROI files and
measurement-line coordinates were not available for archiving.
