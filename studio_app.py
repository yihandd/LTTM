#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LTTM Studio — presentation-only UI built on desktop_app.MainWindow.

Run with the project's Python environment: python studio_app.py
The measurement, model, export and worker implementations remain in desktop_app.
"""
import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QColor, QPainter, QFontDatabase
from PyQt6.QtWidgets import (
    QApplication, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout,
    QHBoxLayout, QSplitter, QStackedWidget, QScrollArea, QHeaderView,
    QSizePolicy, QButtonGroup,
)
from desktop_app import MainWindow as DesktopMainWindow
from core.tissues import TISSUE_COLORS_HEX


class SectionIllustration(QWidget):
    """Small schematic, explicitly illustrative rather than a sample result."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.dark = False
        self.setFixedSize(240, 106)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#254c42' if self.dark else '#e3f2e9'))
        p.drawRoundedRect(12, 14, 216, 78, 20, 20)
        for y, height, color in [(29, 9, '#75b69c'), (42, 23, '#369175'), (69, 10, '#a2cdb0')]:
            for i in range(9):
                p.setBrush(QColor(color))
                p.drawRoundedRect(27 + i * 21, y, 17, height, 4, 4)
        p.end()


class MainWindow(DesktopMainWindow):
    """Rearranges the original live widgets; preserves all measurement interfaces."""
    def init_ui(self):
        # Qt's Windows offscreen plugin does not discover system fonts itself.
        # Register installed fonts explicitly; no font files are bundled or copied.
        if sys.platform == 'win32' and not getattr(QApplication.instance(), '_studio_fonts_loaded', False):
            import os
            fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
            for name in ('segoeui.ttf', 'segoeuib.ttf', 'msyh.ttc', 'msyhbd.ttc'):
                if (fonts / name).exists():
                    QFontDatabase.addApplicationFont(str(fonts / name))
            QApplication.instance()._studio_fonts_loaded = True
        super().init_ui()
        old = self.takeCentralWidget()
        # Reparent every reused widget before disposing of the original containers.
        reused = (
            'file_label', 'file_path_label', 'browse_btn', 'model_label', 'model_combo',
            'scale_label', 'scale_input', 'calibrate_btn', 'dir_label', 'dir_combo',
            'predict_btn', 'batch_btn', 'progress_bar', 'progress_label', 'seg_title',
            'zoom_label', 'zoom_out_btn', 'zoom_in_btn', 'zoom_actual_btn',
            'zoom_fit_btn', 'zoom_value_label', 'result_scroll', 'table_title', 'table',
        )
        for name in reused:
            getattr(self, name).setParent(self)
        old.deleteLater()
        self._studio_texts = []
        root = QWidget()
        root.setObjectName('studioRoot')
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(22, 16, 22, 12)
        layout.setSpacing(16)

        header = QHBoxLayout()
        brand = QLabel('LTTM')
        brand.setObjectName('brand')
        header.addWidget(brand)
        header.addStretch()
        layout.addLayout(header)

        # Parameters are scrollable at the minimum window height.
        left, left_layout = self._panel('parameterPanel')
        left.setMinimumWidth(230)
        left.setMaximumWidth(310)
        left_layout.setSpacing(9)
        left_layout.addWidget(self._label('测量设置', 'Measurement setup', 'panelTitle'))
        self._step(left_layout, '01', self.file_label)
        self.file_path_label.setMaximumHeight(48)
        self.file_path_label.setToolTip(self.file_path_label.text())
        left_layout.addWidget(self.file_path_label)
        left_layout.addWidget(self.browse_btn)
        self._step(left_layout, '02', self.model_label)
        self.model_combo.setMinimumWidth(0)
        self.model_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        left_layout.addWidget(self.model_combo)
        self._step(left_layout, '03', self.scale_label)
        scale_row = QHBoxLayout()
        self.scale_input.setMinimumWidth(0)
        self.scale_input.setMaximumWidth(110)
        scale_row.addWidget(self.scale_input, 1)
        scale_row.addWidget(QLabel('μm / px'))
        scale_row.addStretch()
        left_layout.addLayout(scale_row)
        left_layout.addWidget(self.calibrate_btn)
        self._step(left_layout, '04', self.dir_label)
        left_layout.addWidget(self.dir_combo)
        left_layout.addSpacing(8)
        left_layout.addWidget(self.predict_btn)
        left_layout.addWidget(self.batch_btn)
        self.folder_batch_btn = QPushButton()
        self._text(self.folder_batch_btn, '选择文件夹批量处理…', 'Batch from folder…')
        self.folder_batch_btn.clicked.connect(lambda: self._call_backend('run_folder_batch'))
        left_layout.addWidget(self.folder_batch_btn)
        self.cancel_btn = QPushButton()
        self._text(self.cancel_btn, '取消批量处理', 'Cancel batch')
        self.cancel_btn.clicked.connect(lambda: self._call_backend('cancel_processing'))
        left_layout.addWidget(self.cancel_btn)
        left_layout.addWidget(self.progress_bar)
        self.progress_label.setWordWrap(True)
        left_layout.addWidget(self.progress_label)
        left_layout.addStretch()
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setWidget(left)
        left_scroll.setMinimumWidth(248)
        left_scroll.setMaximumWidth(318)

        workspace, work_layout = self._panel('workspacePanel')
        workspace.setMinimumWidth(360)
        work_header = QHBoxLayout()
        work_header.addWidget(self.seg_title)
        work_header.addStretch()
        self.preview_original_btn = QPushButton()
        self.preview_segmentation_btn = QPushButton()
        self.preview_group = QButtonGroup(self)
        self.preview_group.setExclusive(True)
        for button, mode, zh, en in (
            (self.preview_original_btn, 'original', '原图', 'Original'),
            (self.preview_segmentation_btn, 'segmentation', '分割', 'Segmentation'),
        ):
            button.setCheckable(True)
            button.setObjectName('previewChip')
            self._text(button, zh, en)
            self.preview_group.addButton(button)
            button.clicked.connect(lambda checked=False, m=mode: self._select_preview(m))
            work_header.addWidget(button)
        self.preview_segmentation_btn.setChecked(True)
        work_layout.addLayout(work_header)
        self.preview_stack = QStackedWidget()
        self.preview_stack.setObjectName('previewStack')
        empty = QWidget()
        empty.setObjectName('emptyCanvas')
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(20, 20, 20, 20)
        empty_layout.setSpacing(14)
        empty_layout.addStretch()
        self.section_illustration = SectionIllustration()
        empty_layout.addWidget(self.section_illustration, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addWidget(self._label('从一张叶片切片开始', 'Start with a leaf section', 'emptyTitle'), 0, Qt.AlignmentFlag.AlignHCenter)
        import_btn = QPushButton()
        import_btn.setObjectName('importButton')
        self._text(import_btn, '＋  导入切片图像', '＋  Import micrograph')
        import_btn.clicked.connect(self.browse_image)
        empty_layout.addWidget(import_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch()
        self.preview_stack.addWidget(empty)
        self.preview_stack.addWidget(self.result_scroll)
        work_layout.addWidget(self.preview_stack, 1)
        legend = QHBoxLayout()
        legend.setSpacing(10)
        for key, zh, en in (('upper_epidermis', '上表皮', 'Upper epidermis'), ('palisade_tissue', '栅栏', 'Palisade'), ('spongy_tissue', '海绵', 'Spongy'), ('lower_epidermis', '下表皮', 'Lower epidermis')):
            color = TISSUE_COLORS_HEX[key]
            swatch = f'<span style="color:{color}; font-size:16px">■</span>'
            legend.addWidget(self._label(f'{swatch} {zh}', f'{swatch} {en}', 'subtle'))
        legend.addStretch()
        work_layout.addLayout(legend)
        zoom_row = QHBoxLayout()
        self.zoom_label.hide()
        for widget in (self.zoom_out_btn, self.zoom_value_label, self.zoom_in_btn):
            zoom_row.addWidget(widget)
        zoom_row.addStretch()
        zoom_row.addWidget(self.zoom_actual_btn)
        zoom_row.addWidget(self.zoom_fit_btn)
        work_layout.addLayout(zoom_row)

        results, result_layout = self._panel('resultsPanel')
        results.setMinimumWidth(306)
        result_layout.addWidget(self.table_title)
        self.table.setWordWrap(True)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.horizontalHeader().setMinimumSectionSize(72)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 108)
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.horizontalHeader().setFixedHeight(42)
        self.table.setMinimumHeight(414)
        self.table.setMaximumHeight(414)
        result_layout.addWidget(self.table)
        result_layout.addSpacing(6)
        result_layout.addWidget(self._label('导出当前测量', 'Export current measurement', 'smallTitle'))
        exports = QHBoxLayout()
        self.export_csv_btn = QPushButton('CSV ↗')
        self.export_png_btn = QPushButton('PNG ↗')
        self.export_csv_btn.clicked.connect(lambda: self._call_backend('export_current_csv'))
        self.export_png_btn.clicked.connect(lambda: self._call_backend('export_current_image'))
        exports.addWidget(self.export_csv_btn)
        exports.addWidget(self.export_png_btn)
        result_layout.addLayout(exports)
        result_layout.addStretch()

        self.right_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.right_splitter.setChildrenCollapsible(False)
        self.right_splitter.addWidget(workspace)
        # A short window must scroll results instead of compressing exports over rows.
        results.setMinimumHeight(650)
        results_scroll = QScrollArea()
        results_scroll.setWidgetResizable(True)
        results_scroll.setFrameShape(QFrame.Shape.NoFrame)
        results_scroll.setMinimumWidth(306)
        results_scroll.setWidget(results)
        self.right_splitter.addWidget(results_scroll)
        self.right_splitter.setStretchFactor(0, 1)
        self.right_splitter.setStretchFactor(1, 0)
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(left_scroll)
        self.main_splitter.addWidget(self.right_splitter)
        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        layout.addWidget(self.main_splitter, 1)
        footer = QHBoxLayout()
        self.footer_status = self._label('●  就绪 · 导入图像以开始测量', '●  Ready · Import an image to begin', 'footerStatus')
        footer.addWidget(self.footer_status)
        footer.addStretch()
        footer.addWidget(self._label('本地处理  ·  μm 标定', 'Local processing  ·  μm calibration', 'subtle'))
        layout.addLayout(footer)
        self.resize(1280, 820)
        self.setMinimumSize(1100, 700)
        self._update_studio_actions()

    def _panel(self, name):
        panel = QFrame()
        panel.setObjectName(name)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(12)
        return panel, layout

    def _label(self, zh, en, name):
        label = QLabel()
        label.setObjectName(name)
        self._text(label, zh, en)
        return label

    def _text(self, widget, zh, en):
        self._studio_texts.append((widget, zh, en))
        widget.setText(zh if self.lang == 'zh' else en)

    def _step(self, layout, number, label):
        row = QHBoxLayout()
        row.setSpacing(9)
        badge = QLabel(number)
        badge.setObjectName('stepBadge')
        badge.setFixedSize(26, 26)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(badge)
        label.setObjectName('stepTitle')
        row.addWidget(label, 1)
        layout.addLayout(row)

    def _call_backend(self, name, *args):
        callback = getattr(self, name, None)
        if callable(callback):
            callback(*args)
        self._update_studio_actions()

    def _select_preview(self, mode):
        self._call_backend('set_preview_mode', mode)

    def _update_studio_actions(self):
        if not hasattr(self, 'export_csv_btn'):
            return
        busy = getattr(self, 'processing', False)
        has_record = bool(getattr(self, 'result_record', None) or getattr(self, 'batch_records', None))
        has_segmentation = getattr(self, 'segmentation_image', None) is not None
        self.export_csv_btn.setEnabled(not busy and callable(getattr(self, 'export_current_csv', None)) and has_record)
        has_batch_pngs = bool(self.batch_previews) and not has_segmentation
        self.export_png_btn.setEnabled(not busy and callable(getattr(self, 'export_current_image', None))
                                       and (has_segmentation or has_batch_pngs))
        if has_batch_pngs:
            count = len(self.batch_previews)
            self.export_png_btn.setText(f'PNG × {count} ↗')
            self.export_png_btn.setToolTip('选择文件夹，导出本批全部可用 PNG' if self.lang == 'zh' else 'Choose a folder to export all available batch PNG files')
        else:
            self.export_png_btn.setText('PNG ↗')
            self.export_png_btn.setToolTip('导出当前分割 PNG' if self.lang == 'zh' else 'Export current segmentation PNG')
        self.cancel_btn.setEnabled(busy and callable(getattr(self, 'cancel_processing', None)))
        self.preview_original_btn.setEnabled(not busy and self.current_image_path is not None)
        self.preview_segmentation_btn.setEnabled(not busy and has_segmentation)
        if hasattr(self, 'footer_status'):
            if busy:
                zh, en = '●  正在处理 · 可取消并保留已完成结果', '●  Processing · Cancel to retain completed results'
            elif getattr(self, 'result_record', None):
                zh, en = '●  测量完成 · 请检查组织分割与指标', '●  Measurement ready · Review tissues and metrics'
            elif getattr(self, 'batch_records', None):
                count = len(self.batch_records)
                png_count = len(self.batch_previews)
                zh, en = (f'●  {count} 条批量结果 · 可导出 CSV / {png_count} 张 PNG',
                          f'●  {count} batch records · Export CSV / {png_count} PNG files')
            elif len(self.selected_image_paths) > 1:
                count = len(self.selected_image_paths)
                zh, en = f'●  已选择 {count} 张 · 确认共用比例尺后统一测量', f'●  {count} selected · Confirm shared calibration, then measure all'
            elif self.current_image_path:
                zh, en = '●  图像已载入 · 确认比例尺后开始测量', '●  Image loaded · Calibrate before measuring'
            else:
                zh, en = '●  就绪 · 导入图像以开始测量', '●  Ready · Import an image to begin'
            self.footer_status.setText(zh if self.lang == 'zh' else en)

    def _update_result_view(self):
        super()._update_result_view()
        if hasattr(self, 'preview_stack'):
            has_image = self.result_pixmap is not None and not self.result_pixmap.isNull()
            self.preview_stack.setCurrentIndex(1 if has_image else 0)
            self._update_studio_actions()

    def _set_busy(self, busy):
        super()._set_busy(busy)
        self._update_studio_actions()

    def load_image(self, path):
        super().load_image(path)
        self.preview_original_btn.setChecked(True)
        self._update_studio_actions()

    def set_preview_mode(self, mode):
        super().set_preview_mode(mode)
        if mode == 'original' and self.current_pil_image is not None:
            self.preview_original_btn.setChecked(True)
        elif mode == 'segmentation' and getattr(self, 'segmentation_image', None) is not None:
            self.preview_segmentation_btn.setChecked(True)
        self._update_studio_actions()

    def _worker_completed(self, payload):
        super()._worker_completed(payload)
        if getattr(self, '_single_job', False) and getattr(self, 'result_record', None):
            for row in range(5):
                item = self.table.item(row, 1)
                if item is not None and item.text() not in ('N/A', '—', '-') and not item.text().endswith('μm'):
                    item.setText(item.text() + ' μm')
            if getattr(self, 'segmentation_image', None) is not None:
                self.preview_segmentation_btn.setChecked(True)
        self._update_studio_actions()

    def apply_language(self):
        super().apply_language()
        if not hasattr(self, '_studio_texts'):
            return
        self.setWindowTitle('LTTM Studio')
        for widget, zh, en in self._studio_texts:
            widget.setText(zh if self.lang == 'zh' else en)
        self.seg_title.setText('图像工作区' if self.lang == 'zh' else 'Image workspace')
        self.table_title.setText('测量结果' if self.lang == 'zh' else 'Measurements')
        # Thickness and dimensionless ratios share this table; preserve base values.
        self.table.setHorizontalHeaderLabels(['组织 / 指标', '数值 / 单位'] if self.lang == 'zh' else ['Tissue / metric', 'Value / unit'])
        self.browse_btn.setText('选择图像（可多选）…' if self.lang == 'zh' else 'Choose images…')
        self.browse_btn.setToolTip('按住 Ctrl 或 Shift 选择多张图像' if self.lang == 'zh' else 'Hold Ctrl or Shift to select multiple images')
        self.calibrate_btn.setText('在图像上标定' if self.lang == 'zh' else 'Calibrate on image')
        self.batch_btn.setToolTip('测量已选图片并自动导出 CSV；尚未选择图片时可选择文件夹。' if self.lang == 'zh' else 'Measure selected images and save CSV automatically; choose a folder if no images are selected.')
        self._update_studio_actions()

    def apply_theme(self):
        super().apply_theme()
        dark = self.theme == 'dark'
        c = dict(bg='#151e1c', panel='#1e2926', text='#e2ede7', muted='#9aafa5', border='#344840',
                 field='#24342e', hover='#30473d', green='#70c5a1', primary='#2a8966', canvas='#18221f', alt='#23312b') if dark else dict(
                 bg='#f1f4f1', panel='#ffffff', text='#233d32', muted='#74827a', border='#dce5df',
                 field='#fbfcfa', hover='#eaf3ed', green='#237957', primary='#247b59', canvas='#f8faf7', alt='#f5f8f4')
        self.setStyleSheet(self.styleSheet() + f'''
            QWidget {{ font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif; font-size: 12px; color: {c['text']}; }}
            QMainWindow, QWidget#studioRoot {{ background: {c['bg']}; }}
            QFrame#parameterPanel, QFrame#workspacePanel, QFrame#resultsPanel {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 12px; }}
            QLabel {{ background: transparent; }}
            QLabel#brand {{ font-size: 35px; font-weight: 800; color: {c['green']}; padding-right: 12px; }}
            QLabel#brandSubtitle {{ font-size: 17px; font-weight: 600; }}
            QLabel#eyebrow {{ font-size: 10px; color: {c['muted']}; letter-spacing: 2px; }}
            QLabel#subtle, QLabel#emptyHint, QLabel#mutedLabel {{ color: {c['muted']}; font-size: 11px; }}
            QLabel#panelTitle, QLabel#sectionTitle {{ font-size: 16px; font-weight: 700; }}
            QLabel#smallTitle, QLabel#stepTitle {{ font-weight: 600; }}
            QLabel#stepBadge {{ color: {c['green']}; background: {c['hover']}; border-radius: 8px; font-size: 11px; font-weight: 700; }}
            QLabel#emptyTitle {{ font-size: 21px; font-weight: 600; }}
            QLabel#emptyHint {{ font-size: 12px; }}
            QLabel#footerStatus {{ font-size: 11px; color: {c['green']}; }}
            QPushButton {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 7px 10px; min-height: 20px; }}
            QPushButton:hover {{ background: {c['hover']}; border-color: {c['green']}; }}
            QPushButton:disabled {{ color: {c['muted']}; background: {c['canvas']}; border-color: {c['border']}; }}
            QPushButton#primaryBtn, QPushButton#importButton {{ background: {c['primary']}; color: white; border-color: {c['primary']}; font-weight: 600; padding: 10px 14px; }}
            QPushButton#primaryBtn:hover, QPushButton#importButton:hover {{ background: #31936d; }}
            QPushButton#secondaryBtn {{ font-size: 12px; padding: 7px 10px; }}
            QPushButton#previewChip {{ font-size: 11px; padding: 4px 9px; }}
            /* Keep theme text metrics stable when checked, including at high DPI. */
            QPushButton#themeChip, QPushButton#themeChip:checked {{ font-weight: normal; }}
            QPushButton#previewChip:checked, QPushButton#themeChip:checked {{ color: {c['green']}; background: {c['hover']}; border-color: {c['border']}; }}
            QPushButton#zoomBtn {{ padding: 3px 8px; font-size: 11px; }}
            QLineEdit, QComboBox {{ background: {c['field']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 6px 8px; min-height: 20px; }}
            QComboBox QAbstractItemView {{ background: {c['panel']}; color: {c['text']}; selection-background-color: {c['primary']}; }}
            QWidget#emptyCanvas, QStackedWidget#previewStack, QLabel#resultImage {{ background: {c['canvas']}; border: none; border-radius: 9px; }}
            QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
            QTableWidget {{ background: {c['panel']}; alternate-background-color: {c['alt']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 8px; font-size: 11px; }}
            QTableWidget::item {{ padding: 6px; border-bottom: 1px solid {c['border']}; }}
            QHeaderView::section {{ color: {c['muted']}; background: {c['canvas']}; border: none; padding: 7px; font-size: 11px; }}
            QSplitter::handle {{ background: transparent; width: 12px; }}
            QSplitter::handle:hover {{ background: {c['border']}; }}
            QMenuBar, QMenu {{ background: {c['panel']}; color: {c['text']}; }}
            QMenuBar::item:selected, QMenu::item:selected {{ background: {c['hover']}; color: {c['text']}; }}
            QScrollBar:vertical {{ width: 6px; background: transparent; }}
            QScrollBar::handle:vertical {{ background: {c['border']}; min-width: 6px; min-height: 30px; border-radius: 3px; }}
            QProgressBar::chunk {{ background: {c['primary']}; }}
        ''')
        if hasattr(self, 'section_illustration'):
            self.section_illustration.dark = dark
            self.section_illustration.update()

    def _restore_splitter_sizes(self):
        # Separate keys keep the desktop's vertical split preferences intact.
        for key, splitter, default in (
            ('studio/splitter_main', self.main_splitter, [258, 956]),
            ('studio/splitter_workspace', self.right_splitter, [606, 330]),
        ):
            try:
                sizes = [int(x) for x in str(self.settings.value(key, '')).split(',')]
                if len(sizes) != 2 or not all(x > 0 for x in sizes):
                    sizes = default
            except ValueError:
                sizes = default
            splitter.setSizes(sizes)

    def _save_splitter_sizes(self):
        for key, splitter in (('studio/splitter_main', self.main_splitter), ('studio/splitter_workspace', self.right_splitter)):
            self.settings.setValue(key, ','.join(map(str, splitter.sizes())))
        self.settings.sync()


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle('Fusion')
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())
