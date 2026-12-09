"""Shared, asynchronous measurement and traceable exports for LTTM Studio."""
import csv
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QMessageBox, QDialog

from core.thickness import (compute_thickness, compute_derived_metrics, TISSUE_NAMES,
                            validate_scale as _core_validate_scale)
from core.tissues import resolve_class_map
from core.visualization import draw_segmentation
from core.model_pool import weight_meta

# 推理口径集中在此；imgsz 不写死，改为随权重自带的训练尺寸恢复（见 inference_kwargs）。
INFERENCE = dict(conf=0.25, iou=0.70, retina_masks=True, verbose=False)
TISSUES = list(TISSUE_NAMES.values())
FIELDS = ['filename', 'source_path', *TISSUES, 'total', 'ratio_ps', 'tightness', 'looseness',
          'status', 'error', 'model', 'model_sha256', 'software_version', 'scale_um_per_px', 'direction', 'imgsz', 'conf', 'iou',
          'retina_masks', 'class_map', 'measured_at_utc', 'train_dataset']


CSV_LABELS = {
    'filename': ('文件名', 'Filename'),
    'source_path': ('源文件路径', 'Source path'),
    '上表皮': ('上表皮厚度 (μm)', 'Upper epidermis thickness (μm)'),
    '栅栏组织': ('栅栏组织厚度 (μm)', 'Palisade tissue thickness (μm)'),
    '海绵组织': ('海绵组织厚度 (μm)', 'Spongy tissue thickness (μm)'),
    '下表皮': ('下表皮厚度 (μm)', 'Lower epidermis thickness (μm)'),
    'total': ('总厚度 (μm)', 'Total thickness (μm)'),
    'ratio_ps': ('栅海比', 'P/S ratio'),
    'tightness': ('紧密度 (%)', 'Tightness (%)'),
    'looseness': ('疏松度 (%)', 'Looseness (%)'),
    'status': ('处理状态', 'Status'),
    'error': ('错误或缺失说明', 'Error or missing tissues'),
    'model': ('模型名称', 'Model'),
    'model_sha256': ('模型 SHA256', 'Model SHA256'),
    'software_version': ('软件版本', 'Software version'),
    'scale_um_per_px': ('比例因子 (μm/pixel)', 'Scale (μm/pixel)'),
    'direction': ('测量方向', 'Measurement direction'),
    'imgsz': ('推理输入尺寸 (px)', 'Inference image size (px)'),
    'conf': ('置信度阈值', 'Confidence threshold'),
    'iou': ('交并比阈值', 'IoU threshold'),
    'retina_masks': ('原分辨率掩膜', 'Retina masks'),
    'class_map': ('组织类别映射', 'Tissue class mapping'),
    'measured_at_utc': ('测量时间 (UTC)', 'Measured at (UTC)'),
    'train_dataset': ('训练数据集', 'Training dataset'),
}


def csv_headers(language=None):
    # Keep the programmatic legacy format available; all GUI exports pass a language.
    if language is None:
        return list(FIELDS)
    if language not in ('zh', 'en'):
        raise ValueError('Unsupported CSV language: ' + str(language))
    index = 0 if language == 'zh' else 1
    return [CSV_LABELS[field][index] for field in FIELDS]


def export_batch_pngs(folder, previews):
    """Copy cached overlays without overwriting existing or same-stem files."""
    folder = Path(folder)
    saved, errors = [], []
    for item in previews:
        suffix = '_no_mask' if item['status'] == 'no_mask' else '_segmentation'
        stem = Path(item['source_path']).stem + suffix
        target = None
        try:
            with open(item['path'], 'rb') as source:
                number = 1
                while True:
                    candidate = folder / (stem + (f'_{number}' if number > 1 else '') + '.png')
                    try:
                        output = candidate.open('xb')
                        target = candidate
                        break
                    except FileExistsError:
                        number += 1
                with output:
                    shutil.copyfileobj(source, output)
            saved.append(str(target))
        except Exception as error:
            if target is not None:
                target.unlink(missing_ok=True)
            errors.append(f"{Path(item['source_path']).name}: {error}")
    return saved, errors


def inference_kwargs(model=None):
    """生成推理参数：输入尺寸取该权重训练时的 imgsz。

    九个部署权重里八个是 640、YOLO11s 是 1024。若统一按 640 推理，后者等于
    被降级使用，测出的厚度与表 3 报告的条件不一致；因此这里逐权重恢复。
    """
    kwargs = dict(INFERENCE)
    kwargs["imgsz"] = weight_meta(model)["imgsz"]
    return kwargs


def validate_scale(text):
    """解析并校验比例尺，把失败原因说成用户能照做的话。

    旧实现第一行就是 float(text)：输入框为空时 Python 抛出的是
    ValueError("could not convert string to float: ''")，这串英文会被
    QMessageBox 原样弹到界面上，用户只看到一句莫名其妙的报错。
    比例尺为空是正常操作顺序（换图后输入框会被清空），应当给出可执行的指引。
    """
    if text is None:
        raise ValueError('比例尺未填写：请在「03 比例尺」填入 μm/px 数值，'
                         '或点击「在图像上标定」用已知长度换算。'
                         ' / Scale is empty: enter μm/px or click "Calibrate on image".')
    if isinstance(text, str):
        raw = text.strip()
        if not raw:
            raise ValueError('比例尺未填写：请在「03 比例尺」填入 μm/px 数值，'
                             '或点击「在图像上标定」用已知长度换算。'
                             ' / Scale is empty: enter μm/px or click "Calibrate on image".')
        try:
            float(raw)
        except ValueError:
            raise ValueError(f'比例尺“{raw}”不是有效数字，请输入例如 0.2847（μm/px）。'
                             ' / Scale must be a number, e.g. 0.2847.') from None
        text = raw
    try:
        return _core_validate_scale(text)
    except ValueError:
        raise ValueError('比例尺必须为大于 0 的有限数值（μm/px）。'
                         ' / Scale must be a finite positive number (μm/px).') from None


def analyze_image(path, model, model_name, scale, direction, with_preview=False):
    scale = validate_scale(scale)
    if direction not in ('row', 'col'):
        raise ValueError('Invalid measurement direction')
    with Image.open(path) as source:
        # Keep stored pixel orientation consistent between calibration and inference.
        image = source.convert('RGB')
    kwargs = inference_kwargs(model)
    record = dict(filename=Path(path).name, source_path=str(Path(path).resolve()),
                  model=model_name, scale_um_per_px=scale, direction=direction,
                  measured_at_utc=datetime.now(timezone.utc).isoformat(),
                  train_dataset=weight_meta(model)["dataset"] or 'unknown',
                  **{k: kwargs[k] for k in kwargs if k != 'verbose'})
    prediction = model(image, **kwargs)[0]
    mapping, source = resolve_class_map(getattr(prediction, 'names', None))
    if source != 'names':
        raise ValueError('无法可靠识别权重组织类别，已停止测量 / Unrecognized tissue labels')
    record['class_map'] = json.dumps(mapping, ensure_ascii=False, sort_keys=True)
    masks, classes = [], []
    if prediction.masks is not None:
        masks = [m.cpu().numpy().astype(bool) for m in prediction.masks.data]
        classes = prediction.boxes.cls.cpu().numpy().astype(int).tolist()
    if any(m.shape != (image.height, image.width) for m in masks):
        raise ValueError('掩膜与原图尺寸不一致 / Mask resolution differs from original image')
    thickness = compute_thickness(masks, classes, scale, direction, class_map=mapping)
    missing = [name for name in TISSUES if thickness.get(name) is None or thickness[name] <= 0]
    for name in TISSUES:
        record[name] = thickness.get(name) if name not in missing else None
    # No complete phenotype is claimed if a tissue is absent.
    if missing:
        record.update(total=None, ratio_ps=None, tightness=None, looseness=None,
                      status='no_mask' if len(missing) == 4 else 'incomplete',
                      error='未检出 / Missing: ' + ', '.join(missing))
    else:
        total, ratio, tightness, looseness = compute_derived_metrics(thickness)
        record.update(total=total, ratio_ps=ratio, tightness=tightness, looseness=looseness,
                      status='ok', error='')
    preview = draw_segmentation(image, masks, classes, mapping) if with_preview else None
    return record, preview


def write_csv(path, records, language=None):
    """Write localized headers without changing record keys, values, or column order."""
    headers = csv_headers(language)
    target = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8-sig', newline='',
                                         dir=target.parent, suffix='.tmp', delete=False) as f:
            temporary = f.name
            writer = csv.writer(f)
            writer.writerow(headers)
            for record in records:
                # Spreadsheet formula injection in user-controlled paths and errors.
                values = [record.get(key) for key in FIELDS]
                writer.writerow(["'" + value if isinstance(value, str) and value.startswith(('=', '+', '-', '@'))
                                 else value for value in values])
        os.replace(temporary, target)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


class MeasurementWorker(QThread):
    progress = pyqtSignal(int, int)
    completed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, pool, model_name, paths, scale, direction, single=False):
        super().__init__()
        self.pool, self.model_name, self.paths = pool, model_name, list(paths)
        self.scale, self.direction, self.single = scale, direction, single

    def run(self):
        try:
            model = self.pool.get(self.model_name)
            if model is None:
                raise ValueError('模型加载失败 / Failed to load model: ' + self.model_name)
            records, preview = [], None
            previews, preview_errors = [], []
            preview_cache = tempfile.TemporaryDirectory(prefix='lttm-previews-', ignore_cleanup_errors=True) if not self.single else None
            weight_hash = getattr(self.pool, '_hashes', {}).get(self.model_name, '')
            for path in self.paths:
                if self.isInterruptionRequested():
                    break
                preview = None
                try:
                    record, preview = analyze_image(path, model, self.model_name, self.scale,
                                                    self.direction, True)
                except Exception as e:
                    if self.single:
                        raise
                    failed_kwargs = inference_kwargs(model)
                    record = dict(filename=Path(path).name, source_path=str(Path(path).resolve()),
                                  status='error', error=str(e), model=self.model_name,
                                  scale_um_per_px=self.scale, direction=self.direction,
                                  train_dataset=weight_meta(model)["dataset"] or 'unknown',
                                  **{k: failed_kwargs[k] for k in failed_kwargs if k != 'verbose'})
                if preview is not None and preview_cache is not None:
                    try:
                        cached_path = Path(preview_cache.name) / f'{len(records):06d}.png'
                        preview.save(cached_path, format='PNG')
                        previews.append(dict(source_path=record['source_path'], path=str(cached_path),
                                             status=record['status']))
                    except Exception as error:
                        preview_errors.append(f'{Path(path).name}: {error}')
                    finally:
                        preview.close()
                        preview = None
                record.update(model_sha256=weight_hash, software_version='2.0.0-preview')
                record.setdefault('measured_at_utc', datetime.now(timezone.utc).isoformat())
                records.append(record)
                self.progress.emit(len(records), len(self.paths))
            self.completed.emit(dict(records=records, preview=preview,
                                     previews=previews, preview_cache=preview_cache, preview_errors=preview_errors,
                                     cancelled=self.isInterruptionRequested()))
        except Exception as e:
            self.failed.emit(str(e))


class ProcessingMixin:
    def _message(self, zh, en):
        return zh if self.lang == 'zh' else en

    def _set_busy(self, busy):
        self.processing = busy
        for control in (self.browse_btn, self.model_combo, self.scale_input, self.dir_combo,
                        self.calibrate_btn, self.predict_btn, self.batch_btn):
            control.setEnabled(not busy)
        folder_button = getattr(self, 'folder_batch_btn', None)
        if folder_button is not None:
            folder_button.setEnabled(not busy)
        if not busy and not self.model_pool.list_models():
            self.model_combo.setEnabled(False)
        for name in ('cancel_btn', 'cancel_process_btn'):
            control = getattr(self, name, None)
            if control is not None:
                control.setEnabled(busy)
        self.progress_bar.setVisible(busy)

    def load_image(self, path):
        """Commit the new image only after a successful decode."""
        from desktop_app import pil_to_pixmap
        if getattr(self, 'processing', False):
            raise RuntimeError('请等待当前任务结束 / Wait for the current task')
        with Image.open(path) as source:
            image = source.convert('RGB')
        self.clear_results()
        self.scale_input.clear()  # A new image requires an explicitly confirmed calibration.
        self.current_image_path, self.current_pil_image = str(path), image
        self.selected_image_paths = [str(path)]
        self._update_selection_label()
        self.show_result_pixmap(pil_to_pixmap(image))
        self.zoom_fit()
        self.progress_label.setText(self._message('图像已载入，请确认比例尺后测量', 'Image loaded. Verify scale before measuring.'))

    def _update_selection_label(self):
        paths = self.selected_image_paths
        if len(paths) > 1:
            count = len(paths)
            self.file_path_label.setText(self._message(
                f'已选择 {count} 张 · 预览 {Path(self.current_image_path).name}',
                f'{count} selected · Preview: {Path(self.current_image_path).name}'))
            self.predict_btn.setText(self._message(f'开始测量（{count} 张）', f'Measure {count} images'))
            self.calibrate_btn.setToolTip(self._message(
                '在预览图上标定；该比例因子将用于全部所选图像，请确认它们的 μm/pixel 相同。',
                'Calibrate the preview image. All selected images must share the same μm/pixel.'))
        else:
            self.file_path_label.setText(Path(paths[0]).name if paths else self.t('not_selected'))
            self.predict_btn.setText(self.t('start_measure'))
            self.calibrate_btn.setToolTip('')
        self.file_path_label.setToolTip('\n'.join(paths))

    def load_images(self, paths):
        """Keep the entire selection; use its first readable image for calibration."""
        if getattr(self, 'processing', False):
            raise RuntimeError('请等待当前任务结束 / Wait for the current task')
        paths = list(dict.fromkeys(str(path) for path in paths))
        if not paths:
            return
        last_error = None
        for path in paths:
            try:
                self.load_image(path)
                break
            except Exception as error:
                # Image decoders may also raise missing-plugin/import errors.
                last_error = error
        else:
            raise ValueError(self._message('所选文件均无法读取：', 'No selected image could be read: ') + str(last_error))
        self.selected_image_paths = paths
        self._update_selection_label()
        if len(paths) > 1:
            self.progress_label.setText(self._message(
                f'已选择 {len(paths)} 张图像；请确认全部使用相同的 μm/pixel，点击开始测量统一处理。',
                f'{len(paths)} images selected. Confirm shared μm/pixel, then measure all.'))
        update_actions = getattr(self, '_update_studio_actions', None)
        if update_actions:
            update_actions()

    def browse_image(self):
        if getattr(self, 'processing', False):
            return
        paths, _ = QFileDialog.getOpenFileNames(self, self.t('select_images_title'), '', self.t('image_filter'))
        if paths:
            try:
                self.load_images(paths)
            except Exception as e:
                QMessageBox.critical(self, self.t('error'), str(e))

    def open_calibrate_dialog(self):
        from desktop_app import CalibrateDialog
        if not self.current_image_path:
            QMessageBox.warning(self, self.t('warning'), self.t('no_image'))
            return
        try:
            dialog = CalibrateDialog(self.current_image_path, self.lang, self)
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.scale_um_per_px is not None:
                self.scale_input.setText(f'{dialog.scale_um_per_px:.12g}')
        except Exception as e:
            QMessageBox.critical(self, self.t('error'), str(e))

    def invalidate_measurement(self, *_):
        if getattr(self, 'processing', False):
            return
        if getattr(self, 'result_record', None) is not None or self.batch_records:
            self.clear_results()
            self.set_preview_mode('original')
            self.progress_label.setText(self._message('参数已改变，请重新测量', 'Parameters changed. Measure again.'))

    def _start_worker(self, paths, single, save_path=None):
        if getattr(self, 'processing', False):
            return
        try:
            scale = validate_scale(self.scale_input.text())
        except (ValueError, TypeError) as e:
            QMessageBox.warning(self, self.t('warning'), str(e))
            # 把焦点送回比例尺输入框：报错发生在 03 步，用户需要就地修正。
            if not self.scale_input.text().strip():
                self.scale_input.setFocus()
            return
        if not self.model_pool.list_models():
            QMessageBox.warning(self, self.t('warning'), self.t('no_model'))
            return
        self._save_path, self._single_job = save_path, single
        # Clear a previous single-image record so CSV export cannot hide this batch.
        self.clear_results()
        self.set_preview_mode('original')
        self._set_busy(True)
        self.progress_bar.setRange(0, len(paths))
        self.progress_bar.setValue(0)
        self.progress_label.setText(self._message('正在加载模型并测量…', 'Loading model and measuring…'))
        self.thread = MeasurementWorker(self.model_pool, self.model_combo.currentText(), paths,
                                        scale, self.dir_combo.currentData(), single)
        self.thread.progress.connect(self.on_batch_progress)
        self.thread.completed.connect(self._worker_completed)
        self.thread.failed.connect(self._worker_failed)
        self.thread.finished.connect(self._worker_finished)
        self.thread.start()

    def run_prediction(self):
        if not self.current_image_path:
            QMessageBox.warning(self, self.t('warning'), self.t('no_image'))
            return
        paths = self.selected_image_paths or [self.current_image_path]
        self._start_worker(paths, len(paths) == 1)

    def run_batch(self):
        """Measure the selected files and automatically save the full batch CSV."""
        if getattr(self, 'processing', False):
            return
        if not self.selected_image_paths:
            self.run_folder_batch()
            return
        save_path, _ = QFileDialog.getSaveFileName(
            self, self.t('save_csv_title'), 'thickness_results.csv', 'CSV (*.csv)')
        if save_path:
            self._start_worker(list(self.selected_image_paths), False, save_path)

    def run_folder_batch(self):
        if getattr(self, 'processing', False):
            return
        folder = QFileDialog.getExistingDirectory(self, self._message('选择批量图像文件夹（相同比例尺）', 'Choose image folder (shared calibration)'))
        if not folder:
            return
        paths = sorted(str(p) for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in
                       {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'})
        if not paths:
            QMessageBox.information(self, self.t('info'), self._message('此文件夹没有支持的图像', 'No supported images in this folder'))
            return
        save_path, _ = QFileDialog.getSaveFileName(self, self.t('save_csv_title'), 'thickness_results.csv', 'CSV (*.csv)')
        if save_path:
            self._start_worker(paths, False, save_path)

    def cancel_processing(self):
        if getattr(self, 'processing', False):
            self.thread.requestInterruption()
            self.progress_label.setText(self._message('将在当前图像完成后停止，并保留已完成结果', 'Stopping after current image; completed results will be retained.'))

    def on_batch_progress(self, current, total):
        self.progress_bar.setValue(current)
        self.progress_label.setText(self.t('batch_progress', current=current, total=total))

    def _worker_failed(self, message):
        self.progress_label.setText(self._message('测量失败', 'Measurement failed'))
        QMessageBox.critical(self, self.t('error'), message)

    def _worker_finished(self):
        self._set_busy(False)
        if getattr(self, '_close_pending', False):
            self.close()

    def _worker_completed(self, payload):
        from desktop_app import pil_to_pixmap
        records = payload['records']
        if self._single_job and records:
            record = records[0]
            self.result_record = record
            self.segmentation_image = payload['preview']
            if self.segmentation_image is not None:
                self.show_result_pixmap(pil_to_pixmap(self.segmentation_image))
            values = [record.get(k) for k in (*TISSUES, 'total', 'ratio_ps', 'tightness', 'looseness')]
            for i, value in enumerate(values):
                text = 'N/A' if value is None else f'{value:.4g}'
                if value is not None and i in (6, 7):
                    text += '%'
                self.table.item(i, 1).setText(text)
            self.progress_label.setText(record['error'] or self._message('测量完成', 'Measurement complete'))
        elif not self._single_job:
            self.batch_records = records
            # Retain the temporary directory owner for export/retry until the next batch.
            if self._batch_preview_cache is not None:
                self._batch_preview_cache.cleanup()
            self._batch_preview_cache = payload.get('preview_cache')
            self.batch_previews = payload.get('previews', [])
            errors = sum(r['status'] != 'ok' for r in records)
            summary = self._message(f'已完成 {len(records)} 张，需检查 {errors} 张', f'{len(records)} processed; {errors} need review')
            if payload['cancelled']:
                summary += self._message('。任务已取消', '. Cancelled')
            if not self._save_path:
                summary += self._message('；可导出 CSV', '; Export CSV available')
            if self.batch_previews:
                summary += self._message(f'；可批量导出 {len(self.batch_previews)} 张 PNG',
                                         f'; {len(self.batch_previews)} PNG files available')
            if payload.get('preview_errors'):
                summary += self._message(f'；{len(payload["preview_errors"])} 张 PNG 缓存失败',
                                         f'; {len(payload["preview_errors"])} PNG cache failures')
            self.progress_label.setText(summary)
            if self._save_path:
                try:
                    write_csv(self._save_path, records, language=self.lang)
                    QMessageBox.information(self, self.t('info'), self._message(
                        f'已导出 {len(records)} 条结果，需检查 {errors} 条。' + ('任务已取消。' if payload['cancelled'] else ''),
                        f'Exported {len(records)} records; {errors} need review.' + (' Cancelled.' if payload['cancelled'] else '')))
                except Exception as e:
                    QMessageBox.critical(self, self.t('error'), str(e) + self._message('\n结果仍在内存，可点击导出重试。', '\nResults retained. Use Export to retry.'))

    def clear_results(self):
        self.result_record, self.segmentation_image = None, None
        self.batch_records = []
        self.batch_previews = []
        if self._batch_preview_cache is not None:
            self._batch_preview_cache.cleanup()
            self._batch_preview_cache = None
        self.result_pixmap = None
        self.zoom_mode, self.zoom_factor = 'fit', 1.0
        self._update_result_view()
        for i in range(self.table.rowCount()):
            self.table.item(i, 1).setText('—')

    def set_preview_mode(self, mode):
        from desktop_app import pil_to_pixmap
        image = self.current_pil_image if mode == 'original' else getattr(self, 'segmentation_image', None)
        if image is not None:
            self.show_result_pixmap(pil_to_pixmap(image))

    def export_current_csv(self):
        record = getattr(self, 'result_record', None)
        records = [record] if record else getattr(self, 'batch_records', [])
        if not records:
            QMessageBox.information(self, self.t('info'), self._message('请先完成测量', 'Measure an image first'))
            return
        path, _ = QFileDialog.getSaveFileName(self, self.t('save_csv_title'), 'measurement.csv', 'CSV (*.csv)')
        if path:
            try:
                write_csv(path, records, language=self.lang)
            except Exception as e:
                QMessageBox.critical(self, self.t('error'), str(e))

    def export_current_image(self):
        if getattr(self, 'processing', False):
            return
        image = getattr(self, 'segmentation_image', None)
        if image is None:
            previews = self.batch_previews
            if not previews:
                return
            folder = QFileDialog.getExistingDirectory(self, self._message(
                f'选择文件夹，导出 {len(previews)} 张 PNG',
                f'Choose folder to export {len(previews)} PNG files'))
            if not folder:
                return
            saved, errors = export_batch_pngs(folder, previews)
            summary = self._message(f'已导出 {len(saved)} 张 PNG。', f'Exported {len(saved)} PNG files.')
            if errors:
                QMessageBox.warning(self, self.t('warning'), summary + '\n' + '\n'.join(errors))
            else:
                QMessageBox.information(self, self.t('info'), summary)
            return
        path, _ = QFileDialog.getSaveFileName(self, self._message('保存分割图', 'Save segmentation'), 'segmentation.png', 'PNG (*.png)')
        if path:
            try:
                image.save(path, format='PNG')
            except Exception as e:
                QMessageBox.critical(self, self.t('error'), str(e))
