import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import csv
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox, QFileDialog
from processing import (analyze_image, write_csv, validate_scale, MeasurementWorker,
                        FIELDS, CSV_LABELS, csv_headers, export_batch_pngs)
from desktop_app import MainWindow, CalibrateDialog

APP = QApplication.instance() or QApplication([])
NAMES = {0:'Upper epidermis',1:'Palisade tissue',2:'Spongy tissue',3:'Lower epidermis'}

class Array:
    def __init__(self, a): self.a = np.array(a)
    def cpu(self): return self
    def numpy(self): return self.a

class Model:
    def __init__(self, missing=False): self.missing = missing
    def __call__(self, image, **kwargs):
        w,h=image.size
        masks = []
        for y in range(4):
            m=np.zeros((h,w),dtype=bool); m[y:y+1,:]=True; masks.append(Array(m))
        if self.missing: masks=masks[:3]
        return [SimpleNamespace(names=NAMES,masks=SimpleNamespace(data=masks),
                                boxes=SimpleNamespace(cls=Array(list(range(len(masks))))))]

class ProcessingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'sample.png'
        Image.new('RGB',(8,8),'red').save(self.path)
    def tearDown(self): self.tmp.cleanup()

    def _read_export(self, path, language):
        with Path(path).open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.reader(stream)
            self.assertEqual(next(reader), csv_headers(language))
            return [dict(zip(FIELDS, row)) for row in reader]

    def test_localized_csv_headers_preserve_values_and_units(self):
        record = dict(filename='=sample.png', 上表皮=1.25, total=10.5, ratio_ps=1.5,
                      tightness=40, looseness=60, status='ok', scale_um_per_px=0.5)
        original = record.copy()
        self.assertEqual(set(CSV_LABELS), set(FIELDS))
        exported = []
        for language in ('zh', 'en'):
            destination = Path(self.tmp.name)/f'{language}.csv'
            write_csv(destination, [record], language=language)
            self.assertTrue(destination.read_bytes().startswith(b'\xef\xbb\xbf'))
            self.assertEqual(len(csv_headers(language)), len(set(csv_headers(language))))
            exported.append(self._read_export(destination, language)[0])
        self.assertEqual(exported[0], exported[1])
        self.assertEqual(exported[0]['filename'], "'=sample.png")
        self.assertEqual(exported[0]['total'], '10.5')
        self.assertEqual(exported[0]['ratio_ps'], '1.5')
        self.assertEqual(record, original)
        self.assertIn('总厚度 (μm)', csv_headers('zh'))
        self.assertIn('Total thickness (μm)', csv_headers('en'))
        self.assertTrue(all(not any('\u4e00' <= ch <= '\u9fff' for ch in header)
                            for header in csv_headers('en')))

    def test_invalid_scale_rejected(self):
        for v in ('abc','nan','inf','0','-1'):
            with self.subTest(v=v), self.assertRaises(ValueError): validate_scale(v)

    def test_analyze_and_traceability(self):
        r,p=analyze_image(self.path,Model(),'fake',.004,'col',True)
        self.assertAlmostEqual(r['total'],.016)
        self.assertEqual(r['ratio_ps'],1)
        self.assertEqual(r['status'],'ok')
        self.assertEqual(p.size,(8,8))
        self.assertEqual(r['source_path'],str(self.path.resolve()))
        self.assertIn('class_map',r)

    def test_partial_tissues_are_flagged(self):
        r,_=analyze_image(self.path,Model(True),'fake',1,'col')
        self.assertEqual(r['status'],'incomplete')
        self.assertIsNone(r['下表皮'])
        self.assertIsNone(r['total'])
        self.assertIsNone(r['tightness'])

    def test_mask_resolution_mismatch_rejected(self):
        model=Model()
        result=model(Image.new('RGB',(4,4)))[0]
        with self.assertRaises(ValueError):
            analyze_image(self.path,lambda *a,**k:[result],'fake',1,'col')

    def test_csv_blank_missing_bom_metadata_and_formula_guard(self):
        dest=Path(self.tmp.name)/'out.csv'
        write_csv(dest,[{'filename':'=1+1','total':None,'scale_um_per_px':.5,'status':'error'}])
        self.assertTrue(dest.read_bytes().startswith(b'\xef\xbb\xbf'))
        with dest.open(encoding='utf-8-sig',newline='') as f: row=next(csv.DictReader(f))
        self.assertEqual(row['filename'],"'=1+1")
        self.assertEqual(row['total'],'')
        self.assertEqual(row['scale_um_per_px'],'0.5')
        self.assertEqual(list(Path(self.tmp.name).glob('*.tmp')),[])

    def test_failed_csv_preserves_existing_file(self):
        dest=Path(self.tmp.name)/'out.csv'; dest.write_text('previous',encoding='utf-8')
        with patch('processing.os.replace',side_effect=PermissionError('locked')):
            with self.assertRaises(PermissionError): write_csv(dest,[{'filename':'a'}])
        self.assertEqual(dest.read_text(),'previous')
        self.assertEqual(list(Path(self.tmp.name).glob('*.tmp')),[])

    def test_worker_reports_bad_image_without_stopping_batch(self):
        pool=SimpleNamespace(get=lambda _:Model())
        w=MeasurementWorker(pool,'fake',[str(self.path),str(self.path)+'.missing'],1,'col')
        received=[]; w.completed.connect(received.append); w.run()
        self.assertEqual([x['status'] for x in received[0]['records']],['ok','error'])
        self.assertNotIn('total',received[0]['records'][1])
        self.assertEqual(len(received[0]['previews']), 1)
        received[0]['preview_cache'].cleanup()

    def test_image_load_is_transactional_and_clears_previous_result(self):
        w=MainWindow()
        try:
            w.load_image(self.path)
            old=w.current_pil_image
            w.result_record={'filename':'old'}; w.table.item(0,1).setText('123')
            bad=Path(self.tmp.name)/'bad.png'; bad.write_bytes(b'not an image')
            with self.assertRaises(Exception): w.load_image(bad)
            self.assertEqual(w.current_image_path,str(self.path))
            self.assertIs(w.current_pil_image,old)
            w.scale_input.setText('0.5')
            w.load_image(self.path)
            self.assertIsNone(w.result_record)
            self.assertEqual(w.scale_input.text(), '')
            self.assertEqual(w.table.item(0,1).text(),'—')
        finally: w.close()

    def test_parameter_changes_invalidate_completed_measurement(self):
        w=MainWindow()
        try:
            w.load_image(self.path); w.result_record={'filename':'old'}
            w.scale_input.setText('.8')
            self.assertIsNone(w.result_record)
        finally: w.close()

    def _wait_for_measurement(self, window):
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        window.thread.finished.connect(loop.quit)
        timer.start(10000)
        if window.thread.isRunning():
            loop.exec()
        APP.processEvents()
        self.assertFalse(window.thread.isRunning())
        self.assertFalse(window.processing)

    def test_multiselect_measures_all_and_exports_full_batch(self):
        from studio_app import MainWindow as StudioWindow
        second = Path(self.tmp.name)/'第二张.tif'
        Image.new('RGB', (12, 8), 'green').save(second)
        broken = Path(self.tmp.name)/'broken.png'
        broken.write_bytes(b'broken')
        paths = [str(self.path), str(broken), str(second)]
        w = StudioWindow()
        w.set_language('zh', persist=False)
        try:
            with patch.object(QFileDialog, 'getOpenFileNames', return_value=(paths, '')):
                w.browse_btn.click()
            self.assertEqual(w.selected_image_paths, paths)
            self.assertIn('3', w.predict_btn.text())
            self.assertIn(str(second), w.file_path_label.toolTip())
            self.assertEqual(w.current_image_path, str(self.path))
            w.set_language('en', persist=False)
            self.assertIn('3', w.predict_btn.text())
            w.scale_input.setText('0.5')
            # Regression: an earlier single result must not shadow the batch export.
            w.result_record = {'filename': 'old.png'}
            with patch.object(w.model_pool, 'get', return_value=Model()):
                w.predict_btn.click()
                self.assertFalse(w.browse_btn.isEnabled())
                self._wait_for_measurement(w)
            self.assertEqual([r['status'] for r in w.batch_records], ['ok', 'error', 'ok'])
            self.assertEqual([r['source_path'] for r in w.batch_records], paths)
            self.assertTrue(all(r['scale_um_per_px'] == 0.5 for r in w.batch_records))
            self.assertIsNone(w.result_record)
            self.assertTrue(w.export_csv_btn.isEnabled())
            self.assertTrue(w.export_png_btn.isEnabled())
            self.assertEqual(len(w.batch_previews), 2)
            self.assertIn('2', w.export_png_btn.text())
            self.assertTrue(w.browse_btn.isEnabled())
            png_folder = Path(self.tmp.name)/'png_exports'
            png_folder.mkdir()
            with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(png_folder)), \
                 patch.object(QMessageBox, 'information'):
                w.export_png_btn.click()
            self.assertEqual(len(list(png_folder.glob('*.png'))), 2)
            for source in (self.path, second):
                with Image.open(png_folder/(source.stem+'_segmentation.png')) as overlay:
                    with Image.open(source) as original:
                        self.assertEqual(overlay.size, original.size)
                        self.assertNotEqual(overlay.getpixel((0, 0)), original.getpixel((0, 0)))
            destination = Path(self.tmp.name)/'selected.csv'
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(destination), 'CSV')):
                w.export_csv_btn.click()
            rows = self._read_export(destination, w.lang)
            self.assertEqual([r['filename'] for r in rows], [Path(p).name for p in paths])
            self.assertEqual(rows[1]['total'], '')
            # Returning to single selection restores the original preview/result workflow.
            w.load_image(second)
            self.assertEqual(w.selected_image_paths, [str(second)])
            self.assertEqual(w.predict_btn.text(), w.t('start_measure'))
            self.assertEqual(w.scale_input.text(), '')
            w.scale_input.setText('0.5')
            with patch.object(w.model_pool, 'get', return_value=Model()):
                w.predict_btn.click()
                self._wait_for_measurement(w)
            self.assertEqual(w.result_record['filename'], second.name)
            self.assertTrue(w.export_png_btn.isEnabled())
        finally:
            w.close()

    def test_selected_batch_button_exports_without_asking_for_folder(self):
        from studio_app import MainWindow as StudioWindow
        w = StudioWindow()
        paths = [str(self.path), str(self.path)+'.missing']
        destination = Path(self.tmp.name)/'automatic.csv'
        try:
            w.load_images(paths)
            w.scale_input.setText('0.5')
            self.assertTrue(w.batch_btn.isEnabled())
            # Cancelling the save dialog must leave the selection and file untouched.
            with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')):
                w.batch_btn.click()
            self.assertFalse(w.processing)
            self.assertEqual(w.selected_image_paths, paths)
            with patch.object(QFileDialog, 'getExistingDirectory') as choose_folder, \
                 patch.object(QFileDialog, 'getSaveFileName', return_value=(str(destination), 'CSV')), \
                 patch.object(QMessageBox, 'information'), \
                 patch.object(w.model_pool, 'get', return_value=Model()):
                w.batch_btn.click()
                self.assertFalse(w.batch_btn.isEnabled())
                self.assertFalse(w.folder_batch_btn.isEnabled())
                self._wait_for_measurement(w)
                choose_folder.assert_not_called()
            rows = self._read_export(destination, w.lang)
            self.assertEqual([r['status'] for r in rows], ['ok', 'error'])
            self.assertEqual([r['source_path'] for r in rows], paths)
            self.assertTrue(w.batch_btn.isEnabled())
            self.assertTrue(w.folder_batch_btn.isEnabled())
        finally:
            w.close()

    def test_completed_single_csv_follows_current_ui_language(self):
        from studio_app import MainWindow as StudioWindow
        w = StudioWindow()
        try:
            w.load_image(self.path)
            w.scale_input.setText('0.5')
            with patch.object(w.model_pool, 'get', return_value=Model()):
                w.run_prediction()
                self._wait_for_measurement(w)
            previous = dict(w.result_record)
            for language in ('zh', 'en'):
                w.set_language(language, persist=False)
                destination = Path(self.tmp.name)/f'ui_{language}.csv'
                with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(destination), 'CSV')):
                    w.export_csv_btn.click()
                rows = self._read_export(destination, language)
                self.assertEqual(rows[0]['total'], '2.0')
            self.assertEqual(w.result_record, previous)
            png = Path(self.tmp.name)/'single.png'
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(png), 'PNG')):
                w.export_png_btn.click()
            with Image.open(png) as image:
                self.assertEqual(image.size, (8, 8))
        finally:
            w.close()

    def test_batch_png_collision_and_write_failure_allow_retry(self):
        folder = Path(self.tmp.name)/'exports'
        folder.mkdir()
        cache = Path(self.tmp.name)/'cached.png'
        Image.new('RGB', (8, 8), 'green').save(cache)
        existing = folder/'same_segmentation.png'
        existing.write_bytes(b'original existing output')
        previews = [dict(source_path='a/same.tif', path=str(cache), status='ok'),
                    dict(source_path='b/same.jpg', path=str(cache), status='incomplete'),
                    dict(source_path='c/blank.tif', path=str(cache), status='no_mask')]
        saved, errors = export_batch_pngs(folder, previews)
        self.assertEqual(errors, [])
        self.assertEqual([Path(p).name for p in saved],
                         ['same_segmentation_2.png', 'same_segmentation_3.png', 'blank_no_mask.png'])
        self.assertEqual(existing.read_bytes(), b'original existing output')
        with patch('processing.shutil.copyfileobj', side_effect=OSError('disk full')):
            saved, errors = export_batch_pngs(folder, previews[:1])
        self.assertEqual(saved, [])
        self.assertEqual(len(errors), 1)
        self.assertFalse((folder/'same_segmentation_4.png').exists())
        saved, errors = export_batch_pngs(folder, previews[:1])
        self.assertEqual(errors, [])
        self.assertEqual(Path(saved[0]).name, 'same_segmentation_4.png')

    def test_new_batch_replaces_png_cache_and_close_cleans_it(self):
        from studio_app import MainWindow as StudioWindow
        w = StudioWindow()
        first_cache = second_cache = None
        try:
            w.load_images([str(self.path), str(self.path)+'.missing'])
            w.scale_input.setText('0.5')
            with patch.object(w.model_pool, 'get', return_value=Model()):
                w.run_prediction()
                self._wait_for_measurement(w)
                first_cache = Path(w._batch_preview_cache.name)
                self.assertTrue(first_cache.exists())
                w.run_prediction()
                self._wait_for_measurement(w)
                second_cache = Path(w._batch_preview_cache.name)
            self.assertNotEqual(first_cache, second_cache)
            self.assertFalse(first_cache.exists())
            self.assertTrue(second_cache.exists())
            self.assertEqual(len(w.batch_previews), 1)
        finally:
            w.close()
        self.assertFalse(second_cache.exists())

    def test_new_image_or_changed_batch_parameters_disable_stale_exports(self):
        from studio_app import MainWindow as StudioWindow
        w = StudioWindow()
        try:
            w.load_images([str(self.path), str(self.path)+'.missing'])
            w.scale_input.setText('0.5')
            with patch.object(w.model_pool, 'get', return_value=Model()):
                w.run_prediction()
                self._wait_for_measurement(w)
            cache = Path(w._batch_preview_cache.name)
            w.scale_input.setText('0.75')
            self.assertFalse(w.export_csv_btn.isEnabled())
            self.assertFalse(w.export_png_btn.isEnabled())
            self.assertEqual(w.batch_records, [])
            self.assertFalse(cache.exists())
            with patch.object(w.model_pool, 'get', return_value=Model()):
                w.run_prediction()
                self._wait_for_measurement(w)
            self.assertTrue(w.export_png_btn.isEnabled())
            cache = Path(w._batch_preview_cache.name)
            w.load_image(self.path)
            self.assertEqual(w.batch_records, [])
            self.assertEqual(w.batch_previews, [])
            self.assertFalse(w.export_csv_btn.isEnabled())
            self.assertFalse(w.export_png_btn.isEnabled())
            self.assertFalse(cache.exists())
        finally:
            w.close()

    def test_failed_automatic_csv_retains_results_and_png_for_retry(self):
        from studio_app import MainWindow as StudioWindow
        w = StudioWindow()
        destination = Path(self.tmp.name)/'retry.csv'
        destination.write_text('previous file', encoding='utf-8')
        try:
            w.load_images([str(self.path), str(self.path)+'.missing'])
            w.scale_input.setText('0.5')
            with patch.object(w.model_pool, 'get', return_value=Model()), \
                 patch('processing.os.replace', side_effect=PermissionError('CSV locked')), \
                 patch.object(QMessageBox, 'critical') as failed:
                w._start_worker(w.selected_image_paths, False, str(destination))
                self._wait_for_measurement(w)
                failed.assert_called_once()
            self.assertEqual(destination.read_text(encoding='utf-8'), 'previous file')
            self.assertEqual(len(w.batch_records), 2)
            self.assertTrue(w.export_csv_btn.isEnabled())
            self.assertTrue(w.export_png_btn.isEnabled())
            self.assertTrue(Path(w.batch_previews[0]['path']).exists())
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(destination), 'CSV')):
                w.export_csv_btn.click()
            self.assertEqual(len(self._read_export(destination, w.lang)), 2)
        finally:
            w.close()

    def test_batch_preview_cache_failure_preserves_measurement(self):
        pool = SimpleNamespace(get=lambda _: Model())
        worker = MeasurementWorker(pool, 'fake', [str(self.path)], 1, 'col')
        received = []
        worker.completed.connect(received.append)
        with patch('PIL.Image.Image.save', side_effect=OSError('cache is full')):
            worker.run()
        payload = received[0]
        try:
            self.assertEqual(payload['records'][0]['status'], 'ok')
            self.assertEqual(payload['previews'], [])
            self.assertEqual(len(payload['preview_errors']), 1)
        finally:
            payload['preview_cache'].cleanup()

    def test_folder_button_uses_folder_instead_of_selected_images(self):
        from studio_app import MainWindow as StudioWindow
        w = StudioWindow()
        folder = Path(self.tmp.name)/'folder'
        folder.mkdir()
        Image.new('RGB', (8, 8), 'green').save(folder/'folder_image.png')
        destination = Path(self.tmp.name)/'folder.csv'
        try:
            w.load_image(self.path)
            w.scale_input.setText('0.5')
            with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(folder)), \
                 patch.object(QFileDialog, 'getSaveFileName', return_value=(str(destination), 'CSV')), \
                 patch.object(QMessageBox, 'information'), \
                 patch.object(w.model_pool, 'get', return_value=Model()):
                w.folder_batch_btn.click()
                self._wait_for_measurement(w)
            rows = self._read_export(destination, w.lang)
            self.assertEqual([r['filename'] for r in rows], ['folder_image.png'])
            self.assertEqual(w.selected_image_paths, [str(self.path)])
        finally:
            w.close()

    def test_selection_cancel_and_unreadable_files_preserve_current_selection(self):
        w = MainWindow()
        broken = Path(self.tmp.name)/'bad.png'
        broken.write_bytes(b'broken')
        try:
            w.load_images([str(broken), str(self.path)])
            self.assertEqual(w.current_image_path, str(self.path))
            self.assertEqual(w.selected_image_paths, [str(broken), str(self.path)])
            w.scale_input.setText('0.5')
            with patch.object(QFileDialog, 'getOpenFileNames', return_value=([], '')):
                w.browse_image()
            self.assertEqual(len(w.selected_image_paths), 2)
            with self.assertRaises(ValueError):
                w.load_images([str(broken)])
            self.assertEqual(len(w.selected_image_paths), 2)
            self.assertEqual(w.scale_input.text(), '0.5')
        finally:
            w.close()

    def test_multiselect_requires_scale_before_starting(self):
        w = MainWindow()
        try:
            w.load_images([str(self.path), str(self.path)+'.missing'])
            with patch.object(QMessageBox, 'warning') as warning:
                w.run_prediction()
            warning.assert_called_once()
            self.assertFalse(w.processing)
        finally:
            w.close()

    def test_multiselect_cancel_retains_completed_records(self):
        from studio_app import MainWindow as StudioWindow
        w = StudioWindow()
        class CancellingModel(Model):
            def __call__(self, image, **kwargs):
                result = super().__call__(image, **kwargs)
                w.thread.requestInterruption()
                return result
        try:
            w.load_images([str(self.path), str(self.path)+'.missing'])
            w.scale_input.setText('0.5')
            with patch.object(w.model_pool, 'get', return_value=CancellingModel()):
                w.run_prediction()
                self._wait_for_measurement(w)
            self.assertEqual(len(w.batch_records), 1)
            self.assertEqual(w.batch_records[0]['status'], 'ok')
            self.assertEqual(len(w.batch_previews), 1)
            self.assertTrue(Path(w.batch_previews[0]['path']).exists())
            self.assertTrue(w.export_png_btn.isEnabled())
            self.assertTrue(w.export_csv_btn.isEnabled())
            self.assertIn('取消' if w.lang == 'zh' else 'Cancelled', w.progress_label.text())
        finally:
            w.close()

    def test_calibration_maps_display_to_original_pixels(self):
        from PyQt6.QtCore import QPoint
        image=Path(self.tmp.name)/'wide.png'; Image.new('RGB',(1600,800)).save(image)
        d=CalibrateDialog(str(image)); d.resize(900,650); d.show(); APP.processEvents()
        rect=d.image_label.geometry(); pm=d.image_label.pixmap()
        offset_x=(rect.width()-pm.width())//2; offset_y=(rect.height()-pm.height())//2
        origin=QPoint(rect.x()+offset_x,rect.y()+offset_y)
        a=d._map_pos(origin+QPoint(100,100)); b=d._map_pos(origin+QPoint(200,100))
        self.assertEqual(b.x()-a.x(),200)
        d.close()

if __name__=='__main__': unittest.main()
