#!/usr/bin/env python3
"""Reconstruct the paired LTTM-versus-manual leaf-mean metrics from the archived raw exports.

Usage: python reconstruct_paired_metrics.py [archive_root]
Default archive root is the directory containing this script's parent.

Inputs expected under <root>:
  software_exports/<model>/<batch>_results.csv   raw per-image LTTM exports (27 files)
  manual_reference/叶片厚度数据_清洗版_已匹配图片.xlsx  sheet 清洗数据
  pairs/study_image_ids_680.csv                  image IDs of the reported 680-image set

Outputs written to <root>/derived/:
  reconstructed_leaf_means.csv, reconstructed_metrics.csv, cohort_summary.csv
No file in the archive is modified. Requires pandas and openpyxl.
"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

TRAITS = [('UE', '上表皮(μm)', '上表皮厚度 (μm)'),
          ('PT', '栅栏组织(μm)', '栅栏组织厚度 (μm)'),
          ('ST', '海绵组织(μm)', '海绵组织厚度 (μm)'),
          ('LE', '下表皮(μm)', '下表皮厚度 (μm)'),
          ('TT', '全长(μm)', '总厚度 (μm)')]
MODELS = ['yolov8n', 'yolov8s', 'yolov8m', 'yolo11n', 'yolo11s',
          'yolo11m', 'yolo26n', 'yolo26s', 'yolo26m']
LABELS = {'yolov8n': 'YOLOv8n', 'yolov8s': 'YOLOv8s', 'yolov8m': 'YOLOv8m',
          'yolo11n': 'YOLO11n', 'yolo11s': 'YOLO11s', 'yolo11m': 'YOLO11m',
          'yolo26n': 'YOLO26n', 'yolo26s': 'YOLO26s', 'yolo26m': 'YOLO26m'}


def load_raw(root):
    parts = []
    for model in MODELS:
        paths = sorted((root / 'software_exports' / model).glob('*_results.csv'))
        assert len(paths) == 3, (model, paths)
        for path in paths:
            frame = pd.read_csv(path)
            frame['image_id'] = frame['文件名'].str.replace(r'\.[^.]+$', '', regex=True).str.strip()
            frame['model'] = model
            frame['batch'] = path.stem
            frame['source_file'] = path.name
            frame['csv_row'] = np.arange(2, len(frame) + 2)
            parts.append(frame)
    raw = pd.concat(parts, ignore_index=True)
    assert not raw.duplicated(['model', 'image_id']).any()
    per_model = [set(raw.loc[raw.model == m, 'image_id']) for m in MODELS]
    assert all(s == per_model[0] for s in per_model), 'model image sets differ'
    return raw


def main(root):
    raw = load_raw(root)
    manual = pd.read_excel(root / 'manual_reference' / '叶片厚度数据_清洗版_已匹配图片.xlsx',
                           sheet_name='清洗数据')
    manual['image_id'] = manual.iloc[:, 0].astype(str).str.strip()
    manual['manual_excel_row'] = np.arange(2, len(manual) + 2)
    assert not manual.image_id.duplicated().any()

    # Batch-level scale harmonisation documented in the source exports.
    raw['scale_raw'] = raw['比例因子 (μm/pixel)']
    assert np.isfinite(raw.scale_raw).all() and (raw.scale_raw > 0).all()
    modes = {b: float(g.scale_raw.mode().iloc[0]) for b, g in raw.groupby('batch')}
    raw['scale_used'] = raw.batch.map(modes)
    raw['leaf'] = raw.image_id.str.rsplit('-', n=2).str[0]

    study = pd.read_csv(root / 'pairs' / 'study_image_ids_680.csv')
    study_ids = set(study.iloc[:, 0].astype(str).str.strip())
    assert len(study_ids) == 680 and study_ids <= set(raw.image_id)

    joined = raw.merge(manual[['image_id', 'manual_excel_row'] + [t[1] for t in TRAITS]],
                       on='image_id', how='left', validate='many_to_one', indicator=True)
    assert (joined['_merge'] == 'both').all()

    leaves, metrics, support = [], [], []
    for code, manual_col, software_col in TRAITS:
        common = set(raw.image_id)
        for model in MODELS:
            g = joined[joined.model == model]
            ok = np.isfinite(g[manual_col]) & np.isfinite(g[software_col])
            common &= set(g.loc[ok, 'image_id'])
        ids = common & study_ids
        cohort = 'study_set'
        support.append({'trait': code, 'cohort': cohort, 'images': len(ids),
                        'leaves': len({i.rsplit('-', 2)[0] for i in ids})})
        for model in MODELS:
            g = joined[(joined.model == model) & joined.image_id.isin(ids)].copy()
            g['manual'] = g[manual_col]
            g['software'] = g[software_col] * g.scale_used / g.scale_raw
            agg = g.groupby('leaf', sort=True).agg(
                manual=('manual', 'mean'), software=('software', 'mean'),
                n_images=('image_id', 'size')).reset_index()
            for _, r in agg.iterrows():
                leaves.append({'trait': code, 'cohort': cohort, 'model': LABELS[model],
                               'leaf': r.leaf, 'manual_um': r.manual,
                               'software_um': r.software, 'n_images': int(r.n_images)})
            err = agg.software - agg.manual
            pct = 100 * err / agg.manual
            metrics.append({'trait': code, 'cohort': cohort, 'model': LABELS[model],
                            'n_leaves': len(agg), 'n_images': len(g),
                            'manual_mean_um': float(agg.manual.mean()),
                            'software_mean_um': float(agg.software.mean()),
                            'MAE_um': float(err.abs().mean()),
                            'bias_um': float(err.mean()),
                            'mean_D_pct': float(pct.mean()),
                            'mean_abs_D_pct': float(pct.abs().mean()),
                            'MAPE_pct': float(pct.abs().mean())})
    leaves = pd.DataFrame(leaves)
    metrics = pd.DataFrame(metrics)
    support = pd.DataFrame(support)
    out = root / 'derived'
    out.mkdir(exist_ok=True)
    leaves.to_csv(out / 'reconstructed_leaf_means.csv', index=False, encoding='utf-8-sig')
    metrics.to_csv(out / 'reconstructed_metrics.csv', index=False, encoding='utf-8-sig')
    support.to_csv(out / 'cohort_summary.csv', index=False, encoding='utf-8-sig')

    retained = metrics[metrics.cohort == 'study_set']
    tt = retained[retained.trait == 'TT']
    print(support.to_string(index=False))
    print('\nTotal thickness, study set:')
    print(tt[['MAE_um', 'bias_um', 'mean_D_pct']].describe().loc[['min', 'max']].to_string())


if __name__ == '__main__':
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    main(target)
