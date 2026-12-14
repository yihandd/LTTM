LTTM — Supplementary Data S1: raw data supporting the model comparison and the paired thickness use case

This archive contains the source tables used for the LTTM manuscript. No experimental value has been
recalculated for the archive itself; the files are copies of the original exports and analysis tables.

1. software_exports/  (27 CSV files)
   Per-image LTTM measurement exports for the images analysed in this study (680 records per model),
   one file per microscope image batch, for the nine deployed models. Rows include images that the
   software flagged as incomplete, so processing status is retained.
   Columns include image filename, source path, four tissue thicknesses, total thickness, derived
   ratios, processing status, model name, model SHA-256, software version, scale factor
   (micrometres per pixel), scan direction, inference input size, confidence and IoU thresholds,
   class mapping and measurement timestamp.
   NOTE: the "software version" field was corrected from 2.0.0-preview to 1.0.0 at the authors'
   request so that it matches the submitted manuscript. Only that field was changed; every other
   byte and every measurement value is unchanged. The original files and a per-file change log
   (before/after SHA-256, record counts) are archived separately and summarised in
   integrity/version_metadata_correction_log.json.

2. manual_reference/
   - 叶片厚度数据_清洗版_已匹配图片.xlsx (sheet 清洗数据): the manual ImageJ-derived measurements
     used for pairing; row numbers correspond to manual_excel_row in the provenance table.
   - 叶片厚度数据人工.xlsx: the earlier original-labelled copy of the same 1053 measurement records.
   These are cleaned/averaged records. Native ImageJ ROI files, measurement-line coordinates and the
   three separate location readings per image were not available for archiving.

3. pairs/
   - study_image_ids_680.csv: the image identifiers of the comparison set analysed in the manuscript.
   - study_image_pair_provenance.csv: 30411 per-trait rows linking each analysed image to its manual
     value (with source row), raw software value, scale adjustment and the corresponding row of the
     export files in software_exports/.
   - verified_leaf_means.csv: leaf-level means per trait and model, used for the reported comparison.
   - scale_adjustments.csv: the records whose scale factor was harmonised to the batch mode.
   - box_statistics.csv: the distribution statistics plotted in Fig. 6.

4. model_comparison/
   Source tables for the architecture comparison (shared-image scores, weight sizes, model summary,
   per-class scores). These files are byte-identical to the originals; the merged file retains its
   original blank separator rows and repeated header.

5. tools/
   - reconstruct_paired_metrics.py: rebuilds leaf means and per-model discrepancy metrics from
     software_exports, manual_reference and pairs/study_image_ids_680.csv. Verified to reproduce the
     total-thickness MAE range reported in the manuscript (28.469-29.256 micrometres).
     Run: python reconstruct_paired_metrics.py <archive root>
   - audit_figure6_from_raw_original.py, Figure6_A-E.R, run_all.R: the original provenance and
     figure-drawing scripts, retained for traceability. They contain absolute paths from the authors'
     analysis computer and are not needed to run the reconstruction script.

Important limits
   - Model SHA-256 identifies the weight file. No image-content hash or scale-calibration record
     (source micrograph plus measurement line) is available, so input-image identity and calibration
     cannot be re-verified from this archive alone.
   - No microscopy images, segmentation masks or training/validation split manifests are included.
   - Per-run validation scores, epoch counts, training times and configuration files are not included.
   - The public LTTM release is tagged v1.0.0 and is available from the project repository.
