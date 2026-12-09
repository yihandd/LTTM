#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
叶片组织厚度测量系统 - 桌面版
使用 PyQt6 构建，替换原有的 FastAPI + 浏览器架构
"""

import sys
import os
import csv
import io
from pathlib import Path

import numpy as np
from PIL import Image
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QLineEdit, QTableWidget, QTableWidgetItem,
    QFileDialog, QProgressBar, QMessageBox, QDialog, QSplitter,
    QHeaderView, QMenuBar, QMenu, QFrame, QGridLayout, QInputDialog,
    QButtonGroup, QScrollArea
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QPoint, QSettings, QEvent, QTimer
from PyQt6.QtGui import (
    QPixmap, QImage, QPainter, QPen, QAction, QActionGroup, QKeySequence,
    QShortcut, QColor, QPalette
)

from processing import ProcessingMixin
from core.model_pool import ModelPool, weight_meta
from core.thickness import compute_thickness, compute_derived_metrics, TISSUE_NAMES
from core.visualization import draw_segmentation
from core.tissues import resolve_class_map, describe_class_map


# ==================== 常量 ====================
# QSettings 标识（用于持久化语言选择；三平台分别写入注册表 / plist / ini）
ORG_NAME = "LeafThickness"
APP_NAME = "LTTMStudioPreview"

# 支持的语言（元组顺序即界面按钮顺序）
AVAILABLE_LANGUAGES = ("zh", "en")

# 主题（元组顺序即界面按钮顺序）
AVAILABLE_THEMES = ("light", "dark")

# 结果表格行（顺序即显示顺序，取值必须与 I18N 的键一一对应）
TABLE_ROWS = [
    "upper_epidermis", "palisade", "spongy", "lower_epidermis",
    "total_thickness", "ratio_ps", "tightness", "looseness",
]

# 结果图像缩放范围与步进
ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 0.05, 8.0, 1.25

# 版本号与构建日期：启动时打印到控制台（.venv/stdout.log）与自检输出，
# 便于一眼判断"当前运行的到底是不是最新代码"。
# 本次构建标记：i18n-inwindow（窗口内语言切换按钮）+ retina-safe 检查。
APP_VERSION = "2.0.0-preview"
BUILD_DATE = "2026-11-16"
BUILD_TAG = "studio-audited"


# ==================== 推理参数 ====================
# 口径集中在此，单图测量与批量处理共用同一份。
# imgsz 不写死：九个部署权重中 YOLO11s 训练时是 1024，其余是 640，统一按 640
# 推理会让它被降级使用，与论文表 3 的评估条件不一致。因此 imgsz 随权重自带的
# train_args 恢复（见 core/model_pool.weight_meta），界面不提供该参数输入。
IMG_SIZE = 640          # 兜底值：仅当权重未记录训练尺寸时使用
CONF_THRES = 0.25       # 置信度阈值（部署演示口径）
IOU_THRES = 0.70        # NMS IoU 阈值
RETINA_MASKS = True     # 关键：掩膜还原到原图分辨率，再按原图标定的比例尺量厚度


def infer_kwargs(model=None):
    """统一推理参数。传入模型时，imgsz 取该权重训练时的真实尺寸。"""
    imgsz = IMG_SIZE if model is None else weight_meta(model, IMG_SIZE)["imgsz"]
    return {
        "imgsz": imgsz,
        "conf": CONF_THRES,
        "iou": IOU_THRES,
        "retina_masks": RETINA_MASKS,
        "verbose": False,
    }


def version_line():
    """返回一行版本信息，供启动日志与自检打印。"""
    return (f"LTTM desktop {APP_VERSION} ({BUILD_DATE}, {BUILD_TAG}) | "
            f"python {sys.version.split()[0]} | {sys.platform}")


# ==================== 主题（日间 / 夜间） ====================
# 所有界面配色集中在此；切换主题时统一重建样式表 + 调色板。
# 注意：各控件**不要**再单独 setStyleSheet 写颜色，否则切换主题会漏改。
THEMES = {
    "light": {
        "window_bg": "#F4F6F9",
        "panel_bg": "#FFFFFF",
        "text": "#243247",
        "muted": "#667085",
        "border": "#D0D7DE",
        "input_bg": "#FFFFFF",
        "btn_bg": "#FFFFFF",
        "btn_hover": "#EEF4F9",
        "btn_disabled": "#F2F4F7",
        "accent": "#2F6FB2",
        "accent_hover": "#3C82C9",
        "accent_text": "#FFFFFF",
        "header_bg": "#E9EEF4",
        "result_bg": "#F0F0F0",
        "result_text": "#666666",
        "tooltip_bg": "#FFFFFF",
    },
    "dark": {
        "window_bg": "#1B1F24",
        "panel_bg": "#23282F",
        "text": "#E6EAF0",
        "muted": "#98A2B3",
        "border": "#3A424D",
        "input_bg": "#2C323B",
        "btn_bg": "#2C323B",
        "btn_hover": "#39414C",
        "btn_disabled": "#242A31",
        "accent": "#4A90D9",
        "accent_hover": "#5C9EE2",
        "accent_text": "#FFFFFF",
        "header_bg": "#2A3038",
        "result_bg": "#1F242A",
        "result_text": "#98A2B3",
        "tooltip_bg": "#23282F",
    },
}


def build_theme_qss(theme):
    """按主题生成全局样式表（唯一配色来源）。"""
    c = THEMES[theme]
    return f"""
    QMainWindow, QDialog {{ background-color: {c['window_bg']}; }}
    QWidget {{ color: {c['text']}; }}
    QLabel {{ background: transparent; color: {c['text']}; }}
    QLabel#mutedLabel {{ color: {c['muted']}; font-size: 12px; }}
    QLabel#sectionTitle {{ font-size: 16px; font-weight: bold; }}
    QLabel#zoomValue {{ color: {c['muted']}; }}
    QFrame#hline {{ background-color: {c['border']}; border: none;
                    min-height: 1px; max-height: 1px; }}

    QPushButton {{
        background-color: {c['btn_bg']}; color: {c['text']};
        border: 1px solid {c['border']}; border-radius: 6px;
        padding: 6px 12px; min-height: 20px;
    }}
    QPushButton:hover {{ background-color: {c['btn_hover']}; border-color: {c['accent']}; }}
    QPushButton:pressed {{ background-color: {c['accent']}; color: {c['accent_text']}; }}
    QPushButton:disabled {{ background-color: {c['btn_disabled']}; color: {c['muted']}; }}
    QPushButton#primaryBtn {{ padding: 10px; font-size: 14px; font-weight: bold; }}
    QPushButton#secondaryBtn {{ padding: 10px; font-size: 14px; }}
    QPushButton#langBtn, QPushButton#themeBtn, QPushButton#zoomBtn {{
        padding: 4px 10px; min-height: 18px;
    }}
    QPushButton#langBtn:checked, QPushButton#themeBtn:checked {{
        background-color: {c['accent']}; color: {c['accent_text']};
        border-color: {c['accent']}; font-weight: bold;
    }}
    QPushButton#langBtn:hover:checked, QPushButton#themeBtn:hover:checked {{
        background-color: {c['accent_hover']};
    }}
    /* 菜单栏右上角的紧凑主题开关（corner widget），高度需与菜单项对齐 */
    QPushButton#themeChip {{
        padding: 1px 9px; min-height: 16px; max-height: 20px; font-size: 12px;
        border-radius: 5px;
    }}
    QPushButton#themeChip:checked {{
        background-color: {c['accent']}; color: {c['accent_text']};
        border-color: {c['accent']}; font-weight: bold;
    }}
    QPushButton#themeChip:hover:checked {{ background-color: {c['accent_hover']}; }}

    QComboBox, QLineEdit {{
        background-color: {c['input_bg']}; color: {c['text']};
        border: 1px solid {c['border']}; border-radius: 6px;
        padding: 4px 8px; min-height: 22px;
    }}
    QComboBox:disabled {{ color: {c['muted']}; }}
    QComboBox::drop-down {{ border: none; width: 18px; }}
    QComboBox QAbstractItemView {{
        background-color: {c['input_bg']}; color: {c['text']};
        border: 1px solid {c['border']};
        selection-background-color: {c['accent']}; selection-color: {c['accent_text']};
    }}

    QTableWidget {{
        background-color: {c['panel_bg']}; color: {c['text']};
        border: 1px solid {c['border']}; gridline-color: {c['border']};
    }}
    QTableWidget::item {{ padding: 4px; }}
    QHeaderView::section {{
        background-color: {c['header_bg']}; color: {c['text']};
        border: none; border-right: 1px solid {c['border']};
        border-bottom: 1px solid {c['border']}; padding: 6px;
    }}
    QTableCornerButton::section {{ background-color: {c['header_bg']}; border: none; }}

    QProgressBar {{
        background-color: {c['input_bg']}; color: {c['text']};
        border: 1px solid {c['border']}; border-radius: 6px;
        text-align: center; min-height: 18px;
    }}
    QProgressBar::chunk {{ background-color: {c['accent']}; border-radius: 5px; }}

    QScrollArea {{ background-color: {c['window_bg']}; border: none; }}

    /* 可拖动分隔条：平时是一条细线，悬停高亮，提示“可拖动调节” */
    QSplitter::handle {{ background-color: {c['border']}; }}
    QSplitter::handle:hover {{ background-color: {c['accent']}; }}
    QSplitter::handle:pressed {{ background-color: {c['accent_hover']}; }}
    QSplitter::handle:horizontal {{ width: 4px; }}
    QSplitter::handle:vertical {{ height: 4px; }}

    QScrollBar:vertical, QScrollBar:horizontal {{ background: transparent; border: none; }}
    QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
        background-color: {c['border']}; border-radius: 4px;
        min-height: 30px; min-width: 30px;
    }}
    QScrollBar::handle:hover {{ background-color: {c['muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line,
    QScrollBar::add-page, QScrollBar::sub-page {{
        background: none; border: none; height: 0; width: 0;
    }}

    QLabel#resultImage {{
        background-color: {c['result_bg']}; color: {c['result_text']};
        border: 1px solid {c['border']};
    }}

    QMenuBar {{ background-color: {c['panel_bg']}; color: {c['text']}; }}
    QMenuBar::item {{ background: transparent; padding: 4px 10px; }}
    QMenuBar::item:selected {{ background-color: {c['btn_hover']}; }}
    QMenu {{ background-color: {c['panel_bg']}; color: {c['text']};
             border: 1px solid {c['border']}; }}
    QMenu::item {{ padding: 6px 24px; }}
    QMenu::item:selected {{ background-color: {c['accent']}; color: {c['accent_text']}; }}
    QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 8px; }}
    QToolTip {{ background-color: {c['tooltip_bg']}; color: {c['text']};
                border: 1px solid {c['border']}; }}
    """


def build_theme_palette(theme):
    """构造与主题一致的 QPalette。

    主窗口有样式表覆盖，但消息框、文件对话框等独立顶层窗口不在其内，
    必须靠调色板保证深色模式下不会出现浅底浅字。
    """
    c = THEMES[theme]
    text, muted = QColor(c["text"]), QColor(c["muted"])
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: QColor(c["window_bg"]),
        QPalette.ColorRole.WindowText: text,
        QPalette.ColorRole.Base: QColor(c["input_bg"]),
        QPalette.ColorRole.AlternateBase: QColor(c["header_bg"]),
        QPalette.ColorRole.Text: text,
        QPalette.ColorRole.Button: QColor(c["btn_bg"]),
        QPalette.ColorRole.ButtonText: text,
        QPalette.ColorRole.Highlight: QColor(c["accent"]),
        QPalette.ColorRole.HighlightedText: QColor(c["accent_text"]),
        QPalette.ColorRole.ToolTipBase: QColor(c["tooltip_bg"]),
        QPalette.ColorRole.ToolTipText: text,
        QPalette.ColorRole.PlaceholderText: muted,
    }
    for role, color in roles.items():
        pal.setColor(QPalette.ColorGroup.Active, role, color)
        pal.setColor(QPalette.ColorGroup.Inactive, role, color)
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText,
                 QPalette.ColorRole.WindowText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, muted)
    return pal



# ==================== 国际化文本 ====================
# 注意：新增键必须**同时**补齐 zh 与 en，否则界面会显示原始键名。
# 可运行 `python desktop_app.py --check-i18n` 自检（三平台均可用）。
I18N = {
    "zh": {
        "window_title": "叶片组织厚度测量系统",
        "menu_file": "文件",
        "menu_language": "语言",
        "menu_view": "视图",
        "action_exit": "退出",
        "lang_label": "语言:",
        "lang_zh": "中文",
        "lang_en": "English",
        "theme_label": "模式:",
        "theme_light": "日间",
        "theme_dark": "夜间",
        "theme_tip": "切换日间 / 夜间模式（Ctrl+T）",
        "zoom_label": "缩放:",
        "zoom_in": "放大",
        "zoom_out": "缩小",
        "zoom_fit": "适应窗口",
        "zoom_actual": "1:1",
        "zoom_in_tip": "放大结果图（也可按住 Ctrl 滚轮）",
        "zoom_out_tip": "缩小结果图（也可按住 Ctrl 滚轮）",
        "zoom_fit_tip": "按窗口大小自适应显示",
        "zoom_actual_tip": "按原始像素 1:1 显示",
        "select_image": "选择图像:",
        "browse": "浏览...",
        "not_selected": "未选择",
        "select_model": "选择模型:",
        "no_models": "无可用模型",
        "scale_label": "比例尺 (μm/pixel):",
        "scale_from_image": "从图像标定",
        "direction_label": "厚度方向:",
        "direction_row": "行平均（水平厚度）",
        "direction_col": "列平均（垂直厚度）",
        "start_measure": "开始测量",
        "batch_process": "批量处理并导出 CSV",
        "seg_result": "分割结果",
        "no_result": "无结果",
        "avg_thickness": "平均厚度 (μm)",
        "tissue": "组织",
        "thickness": "厚度",
        "upper_epidermis": "上表皮",
        "palisade": "栅栏组织",
        "spongy": "海绵组织",
        "lower_epidermis": "下表皮",
        "total_thickness": "总厚度",
        "ratio_ps": "栅海比",
        "tightness": "紧密度",
        "looseness": "疏松度",
        "calibrate_title": "标定比例尺",
        "calibrate_prompt": "在图像上拖拽画一条与已知比例尺等长的线段，\n松开后输入实际长度（微米）。",
        "enter_actual_length": "请输入实际长度（微米）:",
        "segment_too_short": "线段太短，请重新画线",
        "cancel": "取消",
        "no_image": "请先选择图像",
        "no_model": "请先选择模型",
        "measuring": "正在测量...",
        "batch_progress": "正在处理: {current}/{total}",
        "batch_finished": "批量处理完成，结果已导出",
        "no_mask": "未检测到叶片组织",
        "error": "错误",
        "warning": "警告",
        "info": "提示",
        "save_csv_title": "保存 CSV 文件",
        "select_images_title": "选择叶片图像",
        "image_filter": "图像文件 (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)",
        # ---- 批量导出 CSV 表头（跟随界面语言）----
        "csv_filename": "文件名",
        "csv_upper_epidermis": "上表皮 (μm)",
        "csv_palisade": "栅栏组织 (μm)",
        "csv_spongy": "海绵组织 (μm)",
        "csv_lower_epidermis": "下表皮 (μm)",
        "csv_total": "总厚度 (μm)",
        "csv_ratio_ps": "栅海比",
        "csv_tightness": "紧密度 (%)",
        "csv_looseness": "疏松度 (%)",
        "csv_error": "错误信息",
    },
    "en": {
        "window_title": "Leaf Tissue Thickness Measurement",
        "menu_file": "File",
        "menu_language": "Language",
        "menu_view": "View",
        "action_exit": "Exit",
        "lang_label": "Language:",
        "lang_zh": "中文",
        "lang_en": "English",
        "theme_label": "Theme:",
        "theme_light": "Light",
        "theme_dark": "Dark",
        "theme_tip": "Switch between light / dark mode (Ctrl+T)",
        "zoom_label": "Zoom:",
        "zoom_in": "Zoom In",
        "zoom_out": "Zoom Out",
        "zoom_fit": "Fit to Window",
        "zoom_actual": "1:1",
        "zoom_in_tip": "Zoom in (or hold Ctrl and scroll)",
        "zoom_out_tip": "Zoom out (or hold Ctrl and scroll)",
        "zoom_fit_tip": "Fit the image to the window",
        "zoom_actual_tip": "Show the image at 1:1 pixel scale",
        "select_image": "Select Image:",
        "browse": "Browse...",
        "not_selected": "Not selected",
        "select_model": "Select Model:",
        "no_models": "No models available",
        "scale_label": "Scale (μm/pixel):",
        "scale_from_image": "Calibrate from Image",
        "direction_label": "Thickness Direction:",
        "direction_row": "Row Average (Horizontal)",
        "direction_col": "Column Average (Vertical)",
        "start_measure": "Measure",
        "batch_process": "Batch Process && Export CSV",
        "seg_result": "Segmentation Result",
        "no_result": "No result",
        "avg_thickness": "Avg. Thickness (μm)",
        "tissue": "Tissue",
        "thickness": "Thickness",
        "upper_epidermis": "Upper Epidermis",
        "palisade": "Palisade Tissue",
        "spongy": "Spongy Tissue",
        "lower_epidermis": "Lower Epidermis",
        "total_thickness": "Total Thickness",
        "ratio_ps": "P/S Ratio",
        "tightness": "Tightness",
        "looseness": "Looseness",
        "calibrate_title": "Calibrate Scale",
        "calibrate_prompt": "Drag to draw a line matching the scale bar,\nthen enter the actual length (μm).",
        "enter_actual_length": "Enter actual length (μm):",
        "segment_too_short": "The line is too short, please draw again",
        "cancel": "Cancel",
        "no_image": "Please select an image first",
        "no_model": "Please select a model first",
        "measuring": "Measuring...",
        "batch_progress": "Processing: {current}/{total}",
        "batch_finished": "Batch processing complete, results exported",
        "no_mask": "No leaf tissue detected",
        "error": "Error",
        "warning": "Warning",
        "info": "Info",
        "save_csv_title": "Save CSV File",
        "select_images_title": "Select Leaf Images",
        "image_filter": "Image Files (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)",
        # ---- CSV header for batch export (follows the UI language) ----
        "csv_filename": "Filename",
        "csv_upper_epidermis": "Upper Epidermis (μm)",
        "csv_palisade": "Palisade Tissue (μm)",
        "csv_spongy": "Spongy Tissue (μm)",
        "csv_lower_epidermis": "Lower Epidermis (μm)",
        "csv_total": "Total Thickness (μm)",
        "csv_ratio_ps": "Palisade/Spongy Ratio",
        "csv_tightness": "Tissue Tightness (%)",
        "csv_looseness": "Tissue Looseness (%)",
        "csv_error": "Error",
    },
}


# ==================== 标定对话框 ====================
class CalibrateDialog(QDialog):
    """比例尺标定对话框，支持鼠标画线"""

    def __init__(self, image_path, lang="zh", parent=None):
        super().__init__(parent)
        self.lang = lang
        self.t = lambda k: I18N[self.lang].get(k, k)
        self.setWindowTitle(self.t("calibrate_title"))
        self.setMinimumSize(600, 500)

        self.image_path = image_path
        self.pil_image = Image.open(image_path).convert("RGB")
        self.pixmap = pil_to_pixmap(self.pil_image)

        self.start_point = None
        self.end_point = None
        self.drawing = False
        self.scale_um_per_px = None

        layout = QVBoxLayout(self)

        self.info_label = QLabel(self.t("calibrate_prompt"))
        layout.addWidget(self.info_label)

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setPixmap(self.pixmap.scaled(
            800, 600,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        ))
        self.image_label.setMouseTracking(True)
        layout.addWidget(self.image_label)

        btn_layout = QHBoxLayout()
        self.cancel_btn = QPushButton(self.t("cancel"))
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.cancel_btn)
        layout.addLayout(btn_layout)

        self.setLayout(layout)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            label_pos = self.image_label.mapFrom(self, event.pos())
            pixmap = self.image_label.pixmap()
            if pixmap is None:
                return
            x0 = (self.image_label.width() - pixmap.width()) // 2
            y0 = (self.image_label.height() - pixmap.height()) // 2
            if not (x0 <= label_pos.x() < x0 + pixmap.width()
                    and y0 <= label_pos.y() < y0 + pixmap.height()):
                return
            self.drawing = True
            self.start_point = self._map_pos(event.pos())
            self.end_point = self.start_point

    def mouseMoveEvent(self, event):
        if self.drawing:
            self.end_point = self._map_pos(event.pos())
            self._redraw()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.drawing:
            self.drawing = False
            self.end_point = self._map_pos(event.pos())
            self._redraw()
            self._finish_calibration()

    def _map_pos(self, pos):
        """将鼠标坐标映射到图像实际像素坐标"""
        label_rect = self.image_label.geometry()
        pixmap = self.image_label.pixmap()
        if pixmap is None:
            return QPoint(0, 0)

        px = pixmap.width()
        py = pixmap.height()
        lx = label_rect.width()
        ly = label_rect.height()

        # 计算居中显示时的偏移
        offset_x = (lx - px) // 2
        offset_y = (ly - py) // 2

        x = pos.x() - label_rect.x() - offset_x
        y = pos.y() - label_rect.y() - offset_y

        # 限制在图像范围内
        x = max(0, min(x, px))
        y = max(0, min(y, py))

        # 映射回原始图像坐标
        orig_w = self.pil_image.width
        orig_h = self.pil_image.height
        orig_x = min(orig_w - 1, int(x * orig_w / px))
        orig_y = min(orig_h - 1, int(y * orig_h / py))

        return QPoint(orig_x, orig_y)

    def _redraw(self):
        """重绘带线段的图像"""
        if self.start_point is None or self.end_point is None:
            return

        scaled_pixmap = self.pixmap.scaled(
            800, 600,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        painter = QPainter(scaled_pixmap)
        pen = QPen(Qt.GlobalColor.red)
        pen.setWidth(2)
        painter.setPen(pen)

        # 将原始坐标映射到显示坐标
        orig_w = self.pil_image.width
        orig_h = self.pil_image.height
        px = scaled_pixmap.width()
        py = scaled_pixmap.height()

        sx = int(self.start_point.x() * px / orig_w)
        sy = int(self.start_point.y() * py / orig_h)
        ex = int(self.end_point.x() * px / orig_w)
        ey = int(self.end_point.y() * py / orig_h)

        painter.drawLine(sx, sy, ex, ey)
        painter.end()

        self.image_label.setPixmap(scaled_pixmap)

    def _finish_calibration(self):
        """完成标定，弹出输入框获取实际长度"""
        if self.start_point is None or self.end_point is None:
            return

        pixel_len = ((self.end_point.x() - self.start_point.x()) ** 2 +
                     (self.end_point.y() - self.start_point.y()) ** 2) ** 0.5

        if pixel_len < 1:
            QMessageBox.warning(self, self.t("warning"), self.t("segment_too_short"))
            return

        real_len, ok = QInputDialog.getDouble(
            self, self.t("calibrate_title"),
            self.t("enter_actual_length"),
            100.0, 0.0001, 999999.0, 4
        )

        if ok and real_len > 0:
            self.scale_um_per_px = real_len / pixel_len
            self.accept()


# ==================== 批量处理线程 ====================
class BatchProcessThread(QThread):
    """后台线程执行批量处理，避免阻塞 UI"""
    progress = pyqtSignal(int, int)  # current, total
    result = pyqtSignal(list)        # list of dict
    error = pyqtSignal(str)

    def __init__(self, file_paths, model, scale, direction):
        super().__init__()
        self.file_paths = file_paths
        self.model = model
        self.scale = scale
        self.direction = direction

    def run(self):
        results = []
        total = len(self.file_paths)
        class_map = None

        for i, path in enumerate(self.file_paths):
            self.progress.emit(i + 1, total)
            try:
                image = Image.open(path).convert("RGB")
                res = self.model(image, **infer_kwargs(self.model))

                # 类别映射只解析一次并复用：同一权重的 names 不会逐图变化
                if class_map is None:
                    cmap, cmap_src = resolve_class_map(getattr(res[0], "names", None))
                    class_map = cmap
                    if cmap_src == "order":
                        print("[警告] 该权重的 names 无法按组织名解析，已回退到默认 id 顺序："
                              + describe_class_map(class_map))

                if res[0].masks is None:
                    results.append({
                        "filename": os.path.basename(path),
                        "上表皮": 0, "栅栏组织": 0, "海绵组织": 0, "下表皮": 0,
                        "total": 0, "ratio_ps": None, "tightness": None, "looseness": None,
                        "error": "No mask"
                    })
                    continue

                masks_tensor = res[0].masks.data
                class_ids = res[0].boxes.cls.cpu().numpy().astype(int).tolist() if res[0].boxes else []
                masks_np = [m.cpu().numpy().astype(bool) for m in masks_tensor]

                thickness = compute_thickness(masks_np, class_ids, self.scale, self.direction,
                                              class_map=class_map)
                total_t, ratio_ps, tightness, looseness = compute_derived_metrics(thickness)

                results.append({
                    "filename": os.path.basename(path),
                    "上表皮": thickness.get("上表皮", 0),
                    "栅栏组织": thickness.get("栅栏组织", 0),
                    "海绵组织": thickness.get("海绵组织", 0),
                    "下表皮": thickness.get("下表皮", 0),
                    "total": total_t,
                    "ratio_ps": ratio_ps,
                    "tightness": tightness,
                    "looseness": looseness,
                    "error": None,
                })
            except Exception as e:
                results.append({
                    "filename": os.path.basename(path),
                    "上表皮": 0, "栅栏组织": 0, "海绵组织": 0, "下表皮": 0,
                    "total": 0, "ratio_ps": None, "tightness": None, "looseness": None,
                    "error": str(e),
                })

        self.result.emit(results)


# ==================== 辅助函数 ====================
def pil_to_pixmap(pil_image):
    """PIL.Image 转换为 QPixmap"""
    if pil_image.mode != "RGB":
        pil_image = pil_image.convert("RGB")
    data = pil_image.tobytes("raw", "RGB")
    image = QImage(data, pil_image.width, pil_image.height, pil_image.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(image)


# ==================== 主窗口 ====================
class MainWindow(ProcessingMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        # 语言 / 主题持久化：下次启动沿用上次选择（QSettings）
        self.settings = QSettings(ORG_NAME, APP_NAME)
        saved_lang = self.settings.value("ui/language", "zh")
        self.lang = saved_lang if saved_lang in AVAILABLE_LANGUAGES else "zh"
        saved_theme = self.settings.value("ui/theme", "light")
        self.theme = saved_theme if saved_theme in AVAILABLE_THEMES else "light"
        self.current_image_path = None
        self.current_pil_image = None
        self.selected_image_paths = []
        # 结果图缩放状态：zoom_mode = "fit"（适应窗口）或 "manual"（按 zoom_factor）
        self.result_pixmap = None
        self.zoom_mode = "fit"
        self.zoom_factor = 1.0
        self._splitters_restored = False
        self.model_pool = ModelPool()

        self.processing = False
        self.result_record = None
        self.segmentation_image = None
        self.batch_records = []
        self.batch_previews = []
        self._batch_preview_cache = None
        self.init_ui()
        self.scale_input.textChanged.connect(self.invalidate_measurement)
        self.model_combo.currentTextChanged.connect(self.invalidate_measurement)
        self.dir_combo.currentIndexChanged.connect(self.invalidate_measurement)
        self.apply_language()
        self.apply_theme()

    def t(self, key, **kwargs):
        """获取当前语言的文本"""
        text = I18N[self.lang].get(key, key)
        for k, v in kwargs.items():
            text = text.replace(f"{{{k}}}", str(v))
        return text

    def _build_menubar(self):
        """构建菜单栏与动作（整个生命周期只构建一次）。

        Note:
            切换语言时**绝不**调用 ``menuBar().clear()`` 重建菜单：
            1) macOS 下菜单栏是系统级原生菜单栏（``isNativeMenuBar()`` 为 True），
               清空/重建易导致原生菜单失联（菜单空白或消失）；
            2) 在 QAction 自身的槽函数里销毁该 QAction 属于 Qt 未定义行为。
            因此这里只在 :meth:`apply_language` 中更新既有对象的文字。
        """
        menubar = self.menuBar()

        # 关闭 macOS 原生全局菜单栏。两个原因：
        # 1) 原生模式下 QMenuBar 的 corner widget 不绘制，右上角的主题开关会消失；
        # 2) 通过 start-mac.command 后台启动时全局菜单栏常年不可见，用户的直观
        #    感受就是"mac 版没有语言切换"。统一成窗口内菜单栏后，三平台的菜单
        #    位置与右上角主题开关完全一致。
        menubar.setNativeMenuBar(False)

        # ---- 文件 ----
        self.menu_file = menubar.addMenu("")
        self.action_exit = QAction("", self)
        # macOS 会把文本含“退出/Exit/Quit”的动作自动搬到应用菜单，
        # 使「文件」菜单变空；显式 NoRole 保证三平台菜单结构一致。
        self.action_exit.setMenuRole(QAction.MenuRole.NoRole)
        self.action_exit.setShortcut(QKeySequence("Ctrl+Q"))
        self.action_exit.triggered.connect(self.close)
        self.menu_file.addAction(self.action_exit)

        # ---- 语言（互斥勾选）----
        self.menu_language = menubar.addMenu("")
        self.lang_action_group = QActionGroup(self)
        self.lang_action_group.setExclusive(True)
        self.action_lang_zh = QAction("", self)
        self.action_lang_en = QAction("", self)
        self.action_lang_zh.setData("zh")
        self.action_lang_en.setData("en")
        for action in (self.action_lang_zh, self.action_lang_en):
            action.setCheckable(True)
            action.setMenuRole(QAction.MenuRole.NoRole)  # 避免被 macOS 当作特殊角色搬运
            self.lang_action_group.addAction(action)
            self.menu_language.addAction(action)
        self.action_lang_zh.triggered.connect(lambda: self.set_language("zh"))
        self.action_lang_en.triggered.connect(lambda: self.set_language("en"))

        # ---- 视图（主题 + 结果图缩放）----
        self.menu_view = menubar.addMenu("")

        self.theme_action_group = QActionGroup(self)
        self.theme_action_group.setExclusive(True)
        self.action_theme_light = QAction("", self)
        self.action_theme_dark = QAction("", self)
        for action in (self.action_theme_light, self.action_theme_dark):
            action.setCheckable(True)
            action.setMenuRole(QAction.MenuRole.NoRole)
            self.theme_action_group.addAction(action)
            self.menu_view.addAction(action)
        self.action_theme_light.triggered.connect(lambda: self.set_theme("light"))
        self.action_theme_dark.triggered.connect(lambda: self.set_theme("dark"))

        self.menu_view.addSeparator()

        self.action_zoom_in = QAction("", self)
        self.action_zoom_out = QAction("", self)
        self.action_zoom_fit = QAction("", self)
        self.action_zoom_actual = QAction("", self)
        self.action_zoom_in.setShortcut(QKeySequence("Ctrl+="))
        self.action_zoom_out.setShortcut(QKeySequence("Ctrl+-"))
        self.action_zoom_fit.setShortcut(QKeySequence("Ctrl+0"))
        self.action_zoom_in.triggered.connect(self.zoom_in)
        self.action_zoom_out.triggered.connect(self.zoom_out)
        self.action_zoom_fit.triggered.connect(self.zoom_fit)
        self.action_zoom_actual.triggered.connect(self.zoom_actual)
        for action in (self.action_zoom_in, self.action_zoom_out,
                       self.action_zoom_fit, self.action_zoom_actual):
            action.setMenuRole(QAction.MenuRole.NoRole)
            self.menu_view.addAction(action)

        # 主题快捷切换
        self.shortcut_toggle_theme = QShortcut(QKeySequence("Ctrl+T"), self)
        self.shortcut_toggle_theme.activated.connect(self.toggle_theme)

        # 主题切换固定到菜单栏最右侧（corner widget）。
        # 语言切换只保留上方「语言」菜单，左侧面板不再重复一份。
        self.theme_corner = self._build_theme_switch()
        menubar.setCornerWidget(self.theme_corner, Qt.Corner.TopRightCorner)

    def _build_theme_switch(self):
        """菜单栏右上角的主题开关（紧凑按钮组，不带文字标签）。

        Note:
            语言与主题原先在左侧面板各占一行，与菜单栏的「语言」菜单、
            「视图」菜单重复。现在左侧面板只放测量相关控件：
            * 语言 —— 只保留菜单栏「语言」菜单；
            * 主题 —— 收进菜单栏最右侧的 corner widget（本方法），
              与「视图」菜单里的同名勾选项联动，习惯用菜单的人也能切。
        """
        box = QWidget()
        box.setObjectName("themeCorner")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(4, 0, 6, 0)
        layout.setSpacing(4)

        self.theme_group = QButtonGroup(self)
        self.theme_group.setExclusive(True)
        self.btn_theme_light = QPushButton(self.t("theme_light"))
        self.btn_theme_dark = QPushButton(self.t("theme_dark"))
        for btn in (self.btn_theme_light, self.btn_theme_dark):
            btn.setObjectName("themeChip")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(self.t("theme_tip"))
            # 不抢焦点：点击后焦点仍留在主操作区，空格键不会误触主题
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.theme_group.addButton(btn)
            layout.addWidget(btn)

        self.btn_theme_light.clicked.connect(lambda: self.set_theme("light"))
        self.btn_theme_dark.clicked.connect(lambda: self.set_theme("dark"))
        return box

    def init_ui(self):
        self.setWindowTitle(self.t("window_title"))
        self.setMinimumSize(1100, 700)

        self._build_menubar()

        # Ctrl+L 在中英文之间快速切换（macOS 上自动映射为 Cmd+L）
        self.shortcut_toggle_lang = QShortcut(QKeySequence("Ctrl+L"), self)
        self.shortcut_toggle_lang.activated.connect(self.toggle_language)

        # ---- 中央部件 ----
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # ---- 左侧控制面板 ----
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setSpacing(12)
        left_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # 语言与主题均收进顶部菜单栏（语言=「语言」菜单，主题=右上角开关），
        # 左侧面板只放测量相关控件，不再重复一份切换入口。

        # 文件选择
        file_layout = QGridLayout()
        self.file_label = QLabel(self.t("select_image"))
        file_layout.addWidget(self.file_label, 0, 0)
        self.file_path_label = QLabel(self.t("not_selected"))
        self.file_path_label.setObjectName("mutedLabel")
        self.file_path_label.setWordWrap(True)
        file_layout.addWidget(self.file_path_label, 0, 1)
        self.browse_btn = QPushButton(self.t("browse"))
        self.browse_btn.clicked.connect(self.browse_image)
        file_layout.addWidget(self.browse_btn, 1, 1)
        left_layout.addLayout(file_layout)

        left_layout.addWidget(self._hline())

        # 模型选择
        model_layout = QHBoxLayout()
        self.model_label = QLabel(self.t("select_model"))
        model_layout.addWidget(self.model_label)
        self.model_combo = QComboBox()
        models = self.model_pool.list_models()
        if models:
            self.model_combo.addItems(models)
        else:
            self.model_combo.addItem(self.t("no_models"))
            self.model_combo.setEnabled(False)
        model_layout.addWidget(self.model_combo, 1)
        left_layout.addLayout(model_layout)

        # 比例尺
        scale_layout = QHBoxLayout()
        self.scale_label = QLabel(self.t("scale_label"))
        scale_layout.addWidget(self.scale_label)
        self.scale_input = QLineEdit("")
        self.scale_input.setPlaceholderText("μm / px")
        self.scale_input.setFixedWidth(80)
        scale_layout.addWidget(self.scale_input)
        self.calibrate_btn = QPushButton(self.t("scale_from_image"))
        self.calibrate_btn.clicked.connect(self.open_calibrate_dialog)
        scale_layout.addWidget(self.calibrate_btn)
        scale_layout.addStretch()
        left_layout.addLayout(scale_layout)

        # 方向
        dir_layout = QHBoxLayout()
        self.dir_label = QLabel(self.t("direction_label"))
        dir_layout.addWidget(self.dir_label)
        self.dir_combo = QComboBox()
        self.dir_combo.addItem(self.t("direction_row"), "row")
        self.dir_combo.addItem(self.t("direction_col"), "col")
        # 默认列平均：切片水平放置时量的是垂直厚度，与论文式(1)的口径一致
        self.dir_combo.setCurrentIndex(1)
        dir_layout.addWidget(self.dir_combo, 1)
        left_layout.addLayout(dir_layout)

        left_layout.addWidget(self._hline())

        # 操作按钮（配色由主题样式表统一提供，这里只给对象名）
        self.predict_btn = QPushButton(self.t("start_measure"))
        self.predict_btn.setObjectName("primaryBtn")
        self.predict_btn.clicked.connect(self.run_prediction)
        left_layout.addWidget(self.predict_btn)

        self.batch_btn = QPushButton(self.t("batch_process"))
        self.batch_btn.setObjectName("secondaryBtn")
        self.batch_btn.clicked.connect(self.run_batch)
        left_layout.addWidget(self.batch_btn)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        left_layout.addWidget(self.progress_bar)

        self.progress_label = QLabel("")
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left_layout.addWidget(self.progress_label)

        left_layout.addStretch()

        # ---- 右侧结果面板 ----
        # 「分割结果」与「平均厚度」之间用垂直分隔条，可上下拖动调节各自高度
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.right_splitter = QSplitter(Qt.Orientation.Vertical)
        self.right_splitter.setChildrenCollapsible(False)  # 不允许拖到完全消失
        self.right_splitter.setHandleWidth(6)
        right_layout.addWidget(self.right_splitter)

        # ===== 上半区：分割结果 =====
        result_panel = QWidget()
        result_panel.setMinimumHeight(150)
        result_layout = QVBoxLayout(result_panel)
        result_layout.setContentsMargins(0, 0, 0, 0)
        result_layout.setSpacing(6)

        # 分割结果图标题 + 缩放工具条
        title_row = QHBoxLayout()
        self.seg_title = QLabel(self.t("seg_result"))
        self.seg_title.setObjectName("sectionTitle")
        title_row.addWidget(self.seg_title)
        title_row.addStretch()

        self.zoom_label = QLabel(self.t("zoom_label"))
        title_row.addWidget(self.zoom_label)

        self.zoom_out_btn = QPushButton("−")
        self.zoom_in_btn = QPushButton("＋")
        self.zoom_actual_btn = QPushButton(self.t("zoom_actual"))
        self.zoom_fit_btn = QPushButton(self.t("zoom_fit"))
        self.zoom_value_label = QLabel("--")
        self.zoom_value_label.setObjectName("zoomValue")
        self.zoom_value_label.setMinimumWidth(48)
        self.zoom_value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for btn in (self.zoom_out_btn, self.zoom_in_btn,
                    self.zoom_actual_btn, self.zoom_fit_btn):
            btn.setObjectName("zoomBtn")
            title_row.addWidget(btn)
        title_row.addWidget(self.zoom_value_label)

        self.zoom_out_btn.clicked.connect(self.zoom_out)
        self.zoom_in_btn.clicked.connect(self.zoom_in)
        self.zoom_actual_btn.clicked.connect(self.zoom_actual)
        self.zoom_fit_btn.clicked.connect(self.zoom_fit)
        result_layout.addLayout(title_row)

        # 结果图放在滚动区内：放大超出窗口时可拖动滚动条查看局部
        self.result_image = QLabel()
        self.result_image.setObjectName("resultImage")
        self.result_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_image.setMinimumSize(320, 240)
        self.result_image.setMouseTracking(True)
        self.result_scroll = QScrollArea()
        self.result_scroll.setWidgetResizable(True)
        self.result_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_scroll.setWidget(self.result_image)
        self.result_scroll.viewport().installEventFilter(self)  # 滚轮缩放 / 尺寸变化重排
        result_layout.addWidget(self.result_scroll, 1)
        self.right_splitter.addWidget(result_panel)

        # 适应窗口时，视口尺寸变化（窗口缩放、拖动分隔条）后延迟重排，
        # 避免连续 resize 期间反复做大幅缩放运算。
        self._refit_timer = QTimer(self)
        self._refit_timer.setSingleShot(True)
        self._refit_timer.setInterval(120)
        self._refit_timer.timeout.connect(self._refit_if_needed)

        # ===== 下半区：平均厚度 =====
        table_panel = QWidget()
        table_panel.setMinimumHeight(120)
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(6)

        self.table_title = QLabel(self.t("avg_thickness"))
        self.table_title.setObjectName("sectionTitle")
        table_layout.addWidget(self.table_title)

        self.table = QTableWidget(len(TABLE_ROWS), 2)
        self.table.setHorizontalHeaderLabels([self.t("tissue"), self.t("thickness")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)

        for i, key in enumerate(TABLE_ROWS):
            item = QTableWidgetItem(self.t(key))
            self.table.setItem(i, 0, item)
            self.table.setItem(i, 1, QTableWidgetItem("-"))

        table_layout.addWidget(self.table, 1)
        self.right_splitter.addWidget(table_panel)

        # 默认比例：图像区略大；实际尺寸在首次显示时由 QSettings 恢复
        self.right_splitter.setStretchFactor(0, 3)
        self.right_splitter.setStretchFactor(1, 2)
        self.right_splitter.setSizes([460, 240])

        # ---- 左右主分隔条 ----
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(left_panel)
        self.main_splitter.addWidget(right_panel)
        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([380, 720])
        main_layout.addWidget(self.main_splitter)

    def _hline(self):
        """创建水平分割线"""
        line = QFrame()
        line.setObjectName("hline")
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        return line

    # ================================================================
    # 分隔条尺寸持久化（拖动调节后下次启动沿用）
    # ================================================================
    def _save_splitter_sizes(self):
        for key, splitter in (("ui/splitter_main", self.main_splitter),
                              ("ui/splitter_right", self.right_splitter)):
            self.settings.setValue(
                key, ",".join(str(s) for s in splitter.sizes()))
        self.settings.sync()

    def _restore_splitter_sizes(self):
        """恢复上次的分隔条尺寸；无效值则退回默认比例。"""
        for key, splitter, default in (
                ("ui/splitter_main", self.main_splitter, [380, 720]),
                ("ui/splitter_right", self.right_splitter, [460, 240])):
            raw = str(self.settings.value(key, "") or "")
            try:
                sizes = [int(x) for x in raw.split(",") if x.strip()]
            except ValueError:
                sizes = []
            if len(sizes) == splitter.count() and all(s > 0 for s in sizes):
                splitter.setSizes(sizes)
            else:
                splitter.setSizes(default)

    def showEvent(self, event):
        """首次显示时恢复分隔条尺寸（布局未完成时 setSizes 可能不生效）。"""
        super().showEvent(event)
        if not self._splitters_restored:
            self._splitters_restored = True
            self._restore_splitter_sizes()

    def closeEvent(self, event):
        """Cooperatively stop an active worker before destroying its owner."""
        if getattr(self, 'processing', False):
            self._close_pending = True
            self.cancel_processing()
            event.ignore()
            return
        try:
            self._save_splitter_sizes()
        except Exception:
            pass  # 保存设置失败不应阻止退出
        if self._batch_preview_cache is not None:
            self._batch_preview_cache.cleanup()
            self._batch_preview_cache = None
            self.batch_previews = []
        super().closeEvent(event)

    # ================================================================
    # 主题（日间 / 夜间）
    # ================================================================
    def set_theme(self, theme, persist=True):
        """切换日间 / 夜间模式并立即刷新（无需重启）。

        Args:
            theme: ``"light"`` 或 ``"dark"``。
            persist: 是否写入 QSettings（自检时传 False）。
        """
        if theme not in AVAILABLE_THEMES:
            return
        self.theme = theme
        if persist:
            self.settings.setValue("ui/theme", theme)
            self.settings.sync()
        self.apply_theme()

    def toggle_theme(self):
        """在日间 / 夜间之间循环切换（Ctrl/Cmd+T）。"""
        idx = AVAILABLE_THEMES.index(self.theme)
        self.set_theme(AVAILABLE_THEMES[(idx + 1) % len(AVAILABLE_THEMES)])

    def apply_theme(self):
        """应用当前主题：重建全局样式表 + 应用级调色板，并同步所有主题按钮状态。"""
        # 窗口样式表负责窗口内所有控件；调色板负责消息框等独立顶层窗口
        self.setStyleSheet(build_theme_qss(self.theme))
        app = QApplication.instance()
        if app is not None:
            app.setPalette(build_theme_palette(self.theme))

        is_light = self.theme == "light"
        self.btn_theme_light.setChecked(is_light)
        self.btn_theme_dark.setChecked(not is_light)
        self.action_theme_light.setChecked(is_light)
        self.action_theme_dark.setChecked(not is_light)
        # 结果图占位文字 / 边框颜色由样式表决定，强制重刷一次
        self._update_result_view()

    # ================================================================
    # 结果图缩放
    # ================================================================
    def show_result_pixmap(self, pixmap):
        """记录分割结果原图并刷新显示（保持当前缩放模式）。"""
        self.result_pixmap = pixmap
        self._update_result_view()

    def _viewport_size(self):
        """结果图可用的视口尺寸（留 2px 给边框，避免刚好触发滚动条）。"""
        vp = self.result_scroll.viewport().size()
        return max(vp.width() - 2, 60), max(vp.height() - 2, 60)

    def _update_result_view(self):
        """按当前缩放模式重绘结果图。

        Note:
            ``fit`` 模式按视口尺寸等比缩放；``manual`` 模式按 ``zoom_factor``
            缩放，并把 QLabel 的最小尺寸设为缩放后尺寸，从而在滚动区内
            出现滚动条以便查看局部。
        """
        if self.result_pixmap is None or self.result_pixmap.isNull():
            self.result_image.setMinimumSize(320, 240)
            self.result_image.setPixmap(QPixmap())  # 先清图像再写文字
            self.result_image.setText(self.t("no_result"))
            self.zoom_value_label.setText("--")
            return

        src = self.result_pixmap
        if self.zoom_mode == "fit":
            vw, vh = self._viewport_size()
            scaled = src.scaled(vw, vh, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
            self.result_image.setMinimumSize(320, 240)
        else:
            target_w = max(1, int(round(src.width() * self.zoom_factor)))
            target_h = max(1, int(round(src.height() * self.zoom_factor)))
            scaled = src.scaled(target_w, target_h,
                                Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
            self.result_image.setMinimumSize(scaled.size())

        self.zoom_factor = scaled.width() / max(src.width(), 1)
        self.result_image.setPixmap(scaled)
        self.zoom_value_label.setText(f"{self.zoom_factor * 100:.0f}%")

    def set_zoom(self, factor):
        """设置手动缩放倍率（受 ZOOM_MIN / ZOOM_MAX 限制）。"""
        if self.result_pixmap is None or self.result_pixmap.isNull():
            return
        self.zoom_mode = "manual"
        self.zoom_factor = max(ZOOM_MIN, min(ZOOM_MAX, factor))
        self._update_result_view()

    def zoom_in(self):
        """放大结果图。"""
        self.set_zoom(self.zoom_factor * ZOOM_STEP)

    def zoom_out(self):
        """缩小结果图。"""
        self.set_zoom(self.zoom_factor / ZOOM_STEP)

    def zoom_fit(self):
        """适应窗口显示（随窗口大小自动重排）。"""
        self.zoom_mode = "fit"
        self._update_result_view()

    def zoom_actual(self):
        """按原始像素 1:1 显示（放大后可用滚动条查看局部）。"""
        self.set_zoom(1.0)

    def _refit_if_needed(self):
        if self.zoom_mode == "fit":
            self._update_result_view()

    def eventFilter(self, obj, event):
        """结果图滚动区：Ctrl/Cmd+滚轮缩放；视口尺寸变化时重排（适应窗口模式）。"""
        if obj is self.result_scroll.viewport():
            etype = event.type()
            if etype == QEvent.Type.Wheel:
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    delta = event.angleDelta().y()
                    if delta:
                        self.set_zoom(self.zoom_factor *
                                      (ZOOM_STEP if delta > 0 else 1.0 / ZOOM_STEP))
                    return True
            elif etype == QEvent.Type.Resize:
                self._refit_timer.start()
        return super().eventFilter(obj, event)

    def set_language(self, lang, persist=True):
        """切换语言并立即刷新界面（无需重启）。

        Args:
            lang: ``"zh"`` 或 ``"en"``。
            persist: 是否把选择写入 QSettings（自检时传 False，避免污染用户配置）。
        """
        if lang not in AVAILABLE_LANGUAGES:
            return
        self.lang = lang
        if persist:
            self.settings.setValue("ui/language", lang)
            self.settings.sync()
        self.apply_language()

    def toggle_language(self):
        """在支持的语言之间循环切换（Ctrl/Cmd+L）。"""
        idx = AVAILABLE_LANGUAGES.index(self.lang)
        self.set_language(AVAILABLE_LANGUAGES[(idx + 1) % len(AVAILABLE_LANGUAGES)])

    def apply_language(self):
        """更新所有 UI 文本。

        Note:
            只修改既有菜单/动作的文字，**不重建菜单栏**（见 :meth:`_build_menubar`）。
        """
        self.setWindowTitle(self.t("window_title"))

        # ---- 菜单与动作（仅改文字，避免 macOS 原生菜单栏重建）----
        self.menu_file.setTitle(self.t("menu_file"))
        self.menu_language.setTitle(self.t("menu_language"))
        self.menu_view.setTitle(self.t("menu_view"))
        self.action_exit.setText(self.t("action_exit"))
        self.action_lang_zh.setText(self.t("lang_zh"))
        self.action_lang_en.setText(self.t("lang_en"))
        self.action_lang_zh.setChecked(self.lang == "zh")
        self.action_lang_en.setChecked(self.lang == "en")
        self.action_theme_light.setText(self.t("theme_light"))
        self.action_theme_dark.setText(self.t("theme_dark"))
        self.action_zoom_in.setText(self.t("zoom_in"))
        self.action_zoom_out.setText(self.t("zoom_out"))
        self.action_zoom_fit.setText(self.t("zoom_fit"))
        self.action_zoom_actual.setText(self.t("zoom_actual"))

        # ---- 菜单栏右上角的主题开关 ----
        self.btn_theme_light.setText(self.t("theme_light"))
        self.btn_theme_dark.setText(self.t("theme_dark"))
        self.btn_theme_light.setToolTip(self.t("theme_tip"))
        self.btn_theme_dark.setToolTip(self.t("theme_tip"))

        # ---- 缩放工具条 ----
        self.zoom_label.setText(self.t("zoom_label"))
        self.zoom_fit_btn.setText(self.t("zoom_fit"))
        self.zoom_actual_btn.setText(self.t("zoom_actual"))
        self.zoom_in_btn.setToolTip(self.t("zoom_in_tip"))
        self.zoom_out_btn.setToolTip(self.t("zoom_out_tip"))
        self.zoom_fit_btn.setToolTip(self.t("zoom_fit_tip"))
        self.zoom_actual_btn.setToolTip(self.t("zoom_actual_tip"))

        # ---- 更新控件文本 ----
        self.file_label.setText(self.t("select_image"))
        if not self.current_image_path:
            self.file_path_label.setText(self.t("not_selected"))
        self.browse_btn.setText(self.t("browse"))
        self.model_label.setText(self.t("select_model"))
        if not self.model_pool.list_models() and self.model_combo.count() == 1:
            self.model_combo.setItemText(0, self.t("no_models"))
        self.scale_label.setText(self.t("scale_label"))
        self.calibrate_btn.setText(self.t("scale_from_image"))
        self.dir_label.setText(self.t("direction_label"))
        if self.dir_combo.count() >= 2:
            self.dir_combo.setItemText(0, self.t("direction_row"))
            self.dir_combo.setItemText(1, self.t("direction_col"))
        self._update_selection_label()
        self.batch_btn.setText(self.t("batch_process"))
        self.seg_title.setText(self.t("seg_result"))
        self.table_title.setText(self.t("avg_thickness"))
        self.table.setHorizontalHeaderLabels([self.t("tissue"), self.t("thickness")])

        for i, key in enumerate(TABLE_ROWS):
            item = self.table.item(i, 0)
            if item is not None:
                item.setText(self.t(key))

        # 结果区占位文字（未出图时才写，避免覆盖已显示的分割结果）
        if self.result_pixmap is None or self.result_pixmap.isNull():
            self._update_result_view()

# ==================== 自检（开发 / 部署期使用，三平台通用） ====================
def check_i18n_integrity():
    """检查中英文词条是否一一对应。返回问题列表（空列表表示通过）。"""
    problems = []
    zh_keys, en_keys = set(I18N["zh"].keys()), set(I18N["en"].keys())
    for key in sorted(zh_keys - en_keys):
        problems.append(f"zh 有而 en 缺失: {key}")
    for key in sorted(en_keys - zh_keys):
        problems.append(f"en 有而 zh 缺失: {key}")
    for key in sorted(zh_keys & en_keys):
        if not str(I18N["zh"][key]).strip():
            problems.append(f"中文词条为空: {key}")
        if not str(I18N["en"][key]).strip():
            problems.append(f"英文词条为空: {key}")
    for key in TABLE_ROWS:
        if key not in zh_keys or key not in en_keys:
            problems.append(f"结果表格行缺少词条: {key}")
    return problems


def collect_ui_texts(window):
    """收集窗口内所有“用户可见文字”，用于检测未翻译的原始键名。"""
    texts = [("窗口标题", window.windowTitle())]

    for label in window.findChildren(QLabel):
        if label.text():
            texts.append(("QLabel", label.text()))
    for btn in window.findChildren(QPushButton):
        if btn.text():
            texts.append(("QPushButton", btn.text()))
    for combo in window.findChildren(QComboBox):
        for i in range(combo.count()):
            texts.append(("QComboBox", combo.itemText(i)))

    table = window.table
    for i in range(table.rowCount()):
        for j in range(table.columnCount()):
            item = table.item(i, j)
            if item is not None and item.text():
                texts.append(("QTableWidget", item.text()))
    for j in range(table.columnCount()):
        header = table.horizontalHeaderItem(j)
        if header is not None:
            texts.append(("QTableWidget 表头", header.text()))

    for action in window.menuBar().actions():
        texts.append(("菜单栏", action.text()))
        menu = action.menu()
        if menu is not None:
            for sub in menu.actions():
                texts.append(("菜单项", sub.text()))
    return texts


def run_i18n_selfcheck():
    """无界面自检：词条完整性 + 语言 / 主题 / 缩放三项功能。

    用法::

        python desktop_app.py --check-i18n

    退出码 0 通过、1 存在问题。三平台（macOS / Windows / Linux）输出一致，
    可用于确认某个平台的“中英文切换 / 日间夜间模式 / 结果图缩放”是否受损。
    """
    problems = list(check_i18n_integrity())

    # 强制离屏渲染，避免自检时弹出窗口
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication(sys.argv[:1])

    window = MainWindow()
    known_keys = set(I18N["zh"]) | set(I18N["en"])

    print("=" * 64)
    print(" 界面自检 / UI self-check")
    print("=" * 64)
    print(version_line())
    print(f"操作系统 platform: {sys.platform}")
    print(f"Qt 平台插件: {app.platformName()} (自检固定使用离屏渲染，不弹窗)")
    print(f"支持语言: {', '.join(AVAILABLE_LANGUAGES)}"
          f" | 支持主题: {', '.join(AVAILABLE_THEMES)}")
    print(f"菜单栏是否原生系统菜单栏: {window.menuBar().isNativeMenuBar()}"
          "  ← 三平台统一为 False（窗口内菜单栏）；右上角主题开关依赖此设置")
    print("-" * 64)

    # ---------- 1) 语言 × 主题 组合下检查界面文字 ----------
    for theme in AVAILABLE_THEMES:
        window.set_theme(theme, persist=False)
        qss_len = len(window.styleSheet())
        if qss_len < 100:
            problems.append(f"[{theme}] 主题样式表未生效")
        for lang in AVAILABLE_LANGUAGES:
            window.set_language(lang, persist=False)
            tag = f"{lang}/{theme}"
            title = window.windowTitle()
            if title != I18N[lang]["window_title"]:
                problems.append(f"[{tag}] 窗口标题未切换: {title!r}")

            leaked = sorted({text for _kind, text in collect_ui_texts(window)
                             if text in known_keys})
            if leaked:
                problems.append(f"[{tag}] 界面出现未翻译的键名: {leaked}")

            rows = [window.table.item(i, 0).text() for i in range(len(TABLE_ROWS))]
            if rows[0] != I18N[lang]["upper_epidermis"]:
                problems.append(f"[{tag}] 组织行未本地化: {rows}")

            # 占位文字（清空结果后应显示当前语言的“无结果 / No result”）
            window.clear_results()
            placeholder = window.result_image.text()
            if placeholder != I18N[lang]["no_result"]:
                problems.append(f"[{tag}] 结果占位文字错误: {placeholder!r}")
            print(f"[{tag}] 标题: {title}")
            print(f"[{tag}] 表格行: {rows} | 结果占位: {placeholder}")

    # ---------- 2) 主题切换 ----------
    window.set_language("zh", persist=False)
    window.set_theme("light", persist=False)
    light_qss = window.styleSheet()
    light_win = app.palette().color(QPalette.ColorRole.Window).name()
    window.set_theme("dark", persist=False)
    dark_qss = window.styleSheet()
    dark_win = app.palette().color(QPalette.ColorRole.Window).name()
    if light_qss == dark_qss:
        problems.append("切换主题后样式表内容未变化")
    if light_win == dark_win:
        problems.append("切换主题后应用调色板未变化")
    if not window.btn_theme_dark.isChecked() or window.btn_theme_light.isChecked():
        problems.append("主题按钮选中状态与实际主题不一致")
    print(f"[theme] 日间窗口底色 {light_win} / 夜间窗口底色 {dark_win}"
          f" | 样式表字符数 {len(light_qss)} / {len(dark_qss)}")

    # ---------- 3) 结果图缩放 ----------
    window.resize(1100, 700)
    app.processEvents()
    probe = QPixmap(1200, 900)
    probe.fill(QColor("#336699"))
    window.show_result_pixmap(probe)
    fit_pct = window.zoom_value_label.text()

    window.zoom_in()
    zoomed_pct = window.zoom_value_label.text()
    zoomed_w = window.result_image.pixmap().width()
    window.zoom_actual()
    actual = window.zoom_factor
    window.zoom_out()
    out_pct = window.zoom_value_label.text()
    if window.zoom_factor >= actual:
        problems.append("缩小操作未生效")
    window.zoom_fit()
    if window.zoom_factor <= 0:
        problems.append("适应窗口后缩放系数异常")
    final_pct = window.zoom_value_label.text()
    print(f"[zoom] 适应窗口 {fit_pct} → 放大 {zoomed_pct} (像素宽 {zoomed_w})"
          f" → 1:1 ({actual * 100:.0f}%) → 缩小 {out_pct} → 适应窗口 {final_pct}")
    if fit_pct == zoomed_pct:
        problems.append("放大后缩放百分比未变化")

    # ---------- 4) CSV 表头跟随语言 ----------
    csv_keys = ("csv_filename", "csv_upper_epidermis", "csv_palisade",
                "csv_spongy", "csv_lower_epidermis", "csv_total",
                "csv_ratio_ps", "csv_tightness", "csv_looseness", "csv_error")
    for lang in AVAILABLE_LANGUAGES:
        window.set_language(lang, persist=False)
        header = [window.t(k) for k in csv_keys]
        if any(h in known_keys for h in header):
            problems.append(f"[csv/{lang}] 表头出现未翻译键名: {header}")
        print(f"[csv/{lang}] {','.join(header)}")

    # ---------- 5) 面板尺寸可拖动调节 + 记忆 ----------
    window.show()          # 离屏平台，不会真的弹出窗口
    for _ in range(6):
        app.processEvents()
    if window.right_splitter.childrenCollapsible():
        problems.append("垂直分隔条允许拖到完全折叠（应为 False）")
    before = window.right_splitter.sizes()
    target = [max(120, before[0] - 140), before[1] + 140]
    window.right_splitter.setSizes(target)
    for _ in range(6):
        app.processEvents()
    after = window.right_splitter.sizes()
    if after == before or min(after) <= 0:
        problems.append(f"垂直分隔条尺寸不可调节: {before} -> {after}")
    window._save_splitter_sizes()
    saved = str(window.settings.value("ui/splitter_right", ""))
    if saved != ",".join(str(s) for s in after):
        problems.append(f"分隔条尺寸未正确保存: {saved!r} != {after}")
    window._restore_splitter_sizes()
    for _ in range(4):
        app.processEvents()
    if window.right_splitter.sizes() != after:
        problems.append("分隔条尺寸恢复失败: "
                        f"{window.right_splitter.sizes()} != {after}")
    print(f"[splitter] 右栏上下 {before} → 拖动后 {after} → 保存 {saved!r} → "
          f"恢复 {window.right_splitter.sizes()}")
    # 自检写下的设置要清掉，避免污染用户配置
    window.settings.remove("ui/splitter_main")
    window.settings.remove("ui/splitter_right")
    window.settings.sync()

    print("-" * 64)
    if problems:
        print(f"发现 {len(problems)} 个问题:")
        for p in problems:
            print(f"  ✗ {p}")
        print("=" * 64)
        return 1

    print("全部通过 ✓ / all checks passed")
    print("=" * 64)
    return 0


# ==================== 入口 ====================
def main():
    if "--version" in sys.argv:
        print(version_line())
        sys.exit(0)

    if "--check-i18n" in sys.argv or "--check-ui" in sys.argv:
        sys.exit(run_i18n_selfcheck())

    print(version_line())

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(APP_NAME)

    # 设置应用程序级别的字体
    font = app.font()
    font.setPointSize(10)
    app.setFont(font)

    window = MainWindow()
    window.show()
    # 由终端/脚本（nohup 后台）启动时把窗口提到最前：
    # 否则 macOS 顶部系统菜单栏仍属于终端，「语言」菜单不可见。
    window.raise_()
    window.activateWindow()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
