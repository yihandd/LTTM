# Data accompanying the LTTM manuscript

This directory contains the data tables prepared for submission to *Plant Phenomics* as Supplementary
Data S1, in browsable form.

| Path | Bytes |
|---|---:|
| `integrity/manifest_sha256.csv` | 5,366 |
| `integrity/version_metadata_correction_log.json` | 13,504 |
| `manual_reference/叶片厚度数据_清洗版_已匹配图片.xlsx` | 67,991 |
| `manual_reference/叶片厚度数据人工.xlsx` | 44,160 |
| `model_comparison/all_models_test_results1024-4.csv` | 4,848 |
| `model_comparison/all_models_test_results640-16.csv` | 3,933 |
| `model_comparison/all_models_weights_size.csv` | 9,916 |
| `model_comparison/per_class_50img.csv` | 6,868 |
| `model_comparison/YOLO_47_models_merged_accuracy_size_speed.csv` | 10,231 |
| `pairs/box_statistics.csv` | 8,394 |
| `pairs/scale_adjustments.csv` | 43,230 |
| `pairs/study_image_ids_680.csv` | 8,015 |
| `pairs/study_image_pair_provenance.csv` | 5,527,016 |
| `pairs/verified_leaf_means.csv` | 282,431 |
| `README.txt` | 4,030 |
| `software_exports/yolo11m/2-2736_results.csv` | 13,564 |
| `software_exports/yolo11m/2-3200_results.csv` | 167,914 |
| `software_exports/yolo11m/3-2_results.csv` | 149,376 |
| `software_exports/yolo11n/2-2736_results.csv` | 13,418 |
| `software_exports/yolo11n/2-3200_results.csv` | 164,200 |
| `software_exports/yolo11n/3-2_results.csv` | 149,340 |
| `software_exports/yolo11s/2-2736_results.csv` | 13,585 |
| `software_exports/yolo11s/2-3200_results.csv` | 168,228 |
| `software_exports/yolo11s/3-2_results.csv` | 149,722 |
| `software_exports/yolo26m/2-2736_results.csv` | 13,538 |
| `software_exports/yolo26m/2-3200_results.csv` | 167,454 |
| `software_exports/yolo26m/3-2_results.csv` | 149,034 |
| `software_exports/yolo26n/2-2736_results.csv` | 13,561 |
| `software_exports/yolo26n/2-3200_results.csv` | 167,955 |
| `software_exports/yolo26n/3-2_results.csv` | 149,333 |
| `software_exports/yolo26s/2-2736_results.csv` | 13,536 |
| `software_exports/yolo26s/2-3200_results.csv` | 167,276 |
| `software_exports/yolo26s/3-2_results.csv` | 149,016 |
| `software_exports/yolov8m/2-2736_results.csv` | 13,569 |
| `software_exports/yolov8m/2-3200_results.csv` | 167,960 |
| `software_exports/yolov8m/3-2_results.csv` | 149,359 |
| `software_exports/yolov8n/2-2736_results.csv` | 13,564 |
| `software_exports/yolov8n/2-3200_results.csv` | 167,969 |
| `software_exports/yolov8n/3-2_results.csv` | 149,396 |
| `software_exports/yolov8s/2-2736_results.csv` | 13,564 |
| `software_exports/yolov8s/2-3200_results.csv` | 167,945 |
| `software_exports/yolov8s/3-2_results.csv` | 149,327 |
| `tools/Figure6_A.R` | 4,729 |
| `tools/Figure6_B.R` | 4,731 |
| `tools/Figure6_C.R` | 4,728 |
| `tools/Figure6_D.R` | 4,729 |
| `tools/Figure6_E.R` | 4,732 |
| `tools/reconstruct_paired_metrics.py` | 6,296 |
| `tools/run_all.R` | 533 |

The journal submission uses an identical archive packaged as a zip file
(`Supplementary_Data_S1_Raw_data.zip`, SHA-256 `dd4d4df3de8e77955d3ac6241fcea093c019b0e30b1c7689db464360834e347b`, 1,553,422 bytes).

## Content

- `software_exports/<model>/<batch>.csv` — per-image LTTM measurement exports for the 680
  images analysed (680 records per model, nine models). Columns include image filename,
  four tissue thicknesses, total thickness, derived ratios, processing status, model name and
  SHA-256, software version, scale factor, scan direction, input size, thresholds and timestamp.
- `manual_reference/` — manual ImageJ-derived reference measurements and an original-labelled
  copy of the same 1053 records.
- `pairs/` — image identifiers, per-image pairing provenance, leaf-level means, scale
  adjustments and the distribution statistics plotted in Fig. 6.
- `model_comparison/` — source tables of the architecture comparison.
- `tools/` — `reconstruct_paired_metrics.py` and the figure scripts.
- `integrity/` — SHA-256 manifest and the software-version metadata correction record.

## Verification

From the repository root:

```
python data/Supplementary_Data_S1/tools/reconstruct_paired_metrics.py
```

reproduces the reported total-thickness mean absolute difference range of 28.469-29.256 µm.

Scope note: the exports cover the images analysed in the study. Microscopy images and
segmentation masks are not included; native ImageJ ROI files and measurement-line
coordinates were not available for archiving.
