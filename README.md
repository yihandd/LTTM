# LTTM Studio

**Version 1.0.0 — first public release.**

**Leaf Tissue Thickness Measurement Studio** — a desktop application for measuring tissue thickness in leaf micrographs.

It segments four tissue classes (upper epidermis, palisade tissue, spongy tissue, lower epidermis) from transverse leaf sections, measures their thickness under a μm/pixel calibration, and derives anatomical metrics such as palisade/spongy ratio, tightness and looseness. All processing is local; images are never uploaded.

![LTTM Studio workspace](screenshots/studio_workspace.png)

> The screenshot shows a loaded leaf section before calibration and measurement. Enter a valid μm/pixel scale or calibrate against a known scale bar before measuring.

---

## Features

- **Four-class instance segmentation** — Ultralytics YOLO segmentation models, 9 weights bundled (YOLOv8 / YOLO11 / YOLO26 in n / s / m)
- **Real-scale calibration** — type a μm/pixel factor, or draw a line along a scale bar in the image. Measurement is blocked while the factor is empty
- **Single image, multi-select and folder batch** — one model and one calibration per batch; corrupted images are recorded as `error` without affecting the rest
- **Derived metrics** — total thickness, palisade/spongy ratio (dimensionless), tightness, looseness
- **Traceable export** — CSV (UTF-8 BOM, Chinese or English headers following the UI language) plus full-resolution segmentation overlay PNGs
- **Honest missing-value semantics** — undetected tissues are reported as `N/A` with status `ok / incomplete / no_mask / error`; a miss is never silently turned into zero
- **Bilingual UI** — switch between Chinese and English at any time; exported headers follow the current language
- **Background-thread inference** — the UI stays responsive; cancellation takes effect after the current image finishes

---

## Installation

Pick one of three options. **Option 1 is recommended.**

### Option 1: one-click script (recommended)

Best if Python is installed or installable. Small footprint, and the source stays editable.

```text
1. Download the repository ZIP and extract it anywhere
2. Double-click  install-and-run.cmd
3. Wait for it to finish (first run: 5-15 min depending on your network)
```

The script performs the following automatically:

| Step | What it does |
|---|---|
| Detect Python | Requires 3.9 – 3.13; prints an install link if missing |
| Create `.venv` | Isolated virtual environment, leaves your system Python untouched |
| Install dependencies | Reads `requirements.txt`; falls back to a mirror if the default index fails |
| Download weights | Fetches `models.zip` from [Releases](https://github.com/yihandd/LTTM/releases) and extracts it |
| Verify SHA-256 | Compares every weight against `models/manifest.json` |
| Launch | Runs `studio_app.py` |

The script is idempotent — completed steps are skipped on re-runs. To install without launching:
`powershell -ExecutionPolicy Bypass -File .\setup.ps1 -NoLaunch`.

> ⚠️ **Do not just double-click `launch.cmd` from a plain source ZIP.** GitHub's "Download ZIP" contains Git LFS pointer files only, so each `models/*.pt` is 132 bytes. Use `install-and-run.cmd`, which downloads the real weights.

### Option 2: standalone EXE (no dependencies)

Best if you would rather not install Python. Download `LTTM_Studio-1.0.0-win64.zip` from [Releases](https://github.com/yihandd/LTTM/releases), extract it, and double-click `LTTM_Studio.exe`. The Python runtime, all dependencies and the 9 model weights are bundled — no network access required.

### Option 3: manual install from source (advanced)

```powershell
git lfs install
git clone https://github.com/yihandd/LTTM.git
cd LTTM
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python studio_app.py
```

`git lfs` is mandatory: the `models/*.pt` files are stored in Git LFS, and a clone without LFS yields pointer files.

---

## Usage

1. **Select images** — click "Select images…"; hold Ctrl / Shift to pick several. Hover the filename label to see the full list.
2. **Select a model** — choose one of the 9 weights. The inference resolution is restored from each checkpoint (1024 for YOLO11s, 640 for the rest).
3. **Enter the scale factor** — type μm/pixel, or click "Calibrate on image" and drag along a known scale bar, then enter its real length in μm. Measurement is blocked while this field is empty.
4. **Choose the direction** — measure vertical thickness column-wise when the layer runs horizontally, and horizontal thickness row-wise when it runs vertically. On oblique sections the axial pixel statistic is not the thickness along the boundary normal.
5. **Start measurement** — in multi-select mode the button shows how many images are queued; images are processed in order with the same model and parameters.
6. **Export** — per image you can export a CSV and a segmentation PNG; for a batch you can export everything at once. PNGs keep the original resolution.

In batch mode, "Batch process and export CSV" performs measurement and saving in one step. "Select folder for batch processing…" is a separate entry point and does not recurse into subfolders.

Cancelling stops after the current image and keeps completed results. Closing the window waits for the active job to finish safely.

---

## Metric definitions

| Metric | Definition | Unit |
|---|---|---|
| Upper epidermis / palisade / spongy / lower epidermis thickness | Instances of the same class are merged at the original resolution, then the mean foreground pixels of non-zero rows/columns is taken | μm |
| Total thickness | Sum of the four tissue thicknesses | μm |
| Palisade/spongy ratio (P/S) | Palisade thickness ÷ spongy thickness | dimensionless |
| Tightness | Palisade ÷ total thickness × 100% | % |
| Looseness | Spongy ÷ total thickness × 100% | % |

> **Difference from the legacy build:** the old version multiplied the P/S ratio by 100 and labelled it a percentage (150%), whereas this build follows Section 2.8 of the paper and reports a **direct ratio** (1.5). Check the unit before comparing against historical CSV files.

Computation keeps full floating-point precision; rounding happens only for display, and CSV files retain full precision. If any tissue class is missing, all derived metrics are left blank and the row is marked `incomplete`.

---

## CSV fields

Encoded as UTF-8 with BOM, so it opens directly in Excel. **Headers follow the UI language at export time**: a Chinese UI exports Chinese column names and an English UI exports English ones, while values, units and status codes stay identical.

| Chinese header | English header |
|---|---|
| 文件名 | Filename |
| 完整路径 | Source path |
| 上表皮厚度 (μm) | Upper epidermis thickness (μm) |
| 栅栏组织厚度 (μm) | Palisade thickness (μm) |
| 海绵组织厚度 (μm) | Spongy thickness (μm) |
| 下表皮厚度 (μm) | Lower epidermis thickness (μm) |
| 总厚度 (μm) | Total thickness (μm) |
| 栅海比 | P/S ratio |
| 紧密度 (%) | Tightness (%) |
| 疏松度 (%) | Looseness (%) |
| 处理状态 | Status |
| 模型 / 权重哈希 / 版本 | Model / weight SHA-256 / version |
| 比例因子 / 方向 | Scale factor / direction |
| 推理参数 | Inference parameters |
| 类别映射 / 时间 | Class map / timestamp (UTC) |

`status` values: `ok` (complete), `incomplete` (missing tissue), `no_mask` (no tissue detected), `error` (read or inference failure).

Exports write to a temporary file and then replace the target, so a failed save never corrupts an existing file.

---

## Bundled models

Nine YOLO segmentation weights covering three sizes (n / s / m) across three families (YOLOv8 / YOLO11 / YOLO26).

| File | Size | Inference size |
|---|---|---|
| `YOLOv8n.pt` / `YOLOv8s.pt` / `YOLOv8m.pt` | 6.5 / 22.8 / 52.3 MB | 640 |
| `YOLO11n.pt` / `YOLO11s.pt` / `YOLO11m.pt` | 5.8 / 19.7 / 43.1 MB | 640 / **1024** / 640 |
| `YOLO26n.pt` / `YOLO26s.pt` / `YOLO26m.pt` | 6.3 / 22.3 / 52.0 MB | 640 |

Weights are stored in Git LFS. The full SHA-256 list is in [`models/manifest.json`](models/manifest.json) and is verified automatically by the installer.

---

## Repository layout

```text
LTTM_Studio/
├── studio_app.py          # entry point and main window
├── desktop_app.py         # base window, interaction and export logic
├── processing.py          # shared measurement flow, worker thread, CSV writing
├── core/
│   ├── thickness.py       # thickness computation and derived metrics
│   ├── tissues.py         # tissue semantics mapping
│   ├── visualization.py   # segmentation overlay rendering
│   └── model_pool.py      # model discovery and lazy loading
├── models/                # 9 weights (Git LFS) + manifest.json
├── screenshots/           # UI screenshots
├── setup.ps1              # one-click installer (Option 1)
├── install-and-run.cmd    # one-click entry point
├── launch.cmd             # launch after setup
├── test_*.py              # unit and regression tests
├── requirements.txt
└── README.md
```

---

## Tests

```powershell
.venv\Scripts\python.exe -m unittest test_core_regressions test_processing_regressions -v
```

They cover calibration validation, missing-value semantics, the P/S ratio convention, CSV field consistency and batch export regressions.

---

## FAQ

**Q: After extracting the ZIP, each model is only 132 bytes.**
GitHub's "Download ZIP" does not include Git LFS contents. Use `install-and-run.cmd` (it downloads the weights), or run `git lfs pull`.

**Q: It says Python was not found.**
Python 3.9 – 3.13 is required. Install 3.12 from [python.org](https://www.python.org/downloads/) and tick *Add python.exe to PATH*. Python 3.14+ is not yet supported by PyTorch.

**Q: Dependency installation is slow or fails.**
`setup.ps1` retries with the Tsinghua mirror when the default index fails. You can also do it manually:
`pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`.

**Q: GitHub is unreachable.**
`setup.ps1` probes connectivity and applies the system proxy automatically when a direct connection fails. To configure it manually: `git config --global http.proxy http://127.0.0.1:7890`.

**Q: Are the measurements trustworthy?**
This build passes functional and UI validation, but has **not** undergone independent segmentation-accuracy evaluation or thickness-error analysis. Treat results as workflow demonstrations and method validation, not as biological conclusions.

---

## Limitations

- This is a **1.0.0** release.
- Validated only on Windows with Python 3.11 and PyTorch (CPU); CUDA, macOS and Linux are untested.
- On oblique sections the measured thickness is an axial pixel statistic, not the true thickness along the tissue boundary normal.
- Batch measurement applies one scale factor to the whole batch; images with different calibrations should be processed separately.
- The authors accept no responsibility for research conclusions drawn from this software.

---

## Citation

Citation details will be added when the corresponding publication is available. [`models/manifest.json`](models/manifest.json) records filenames, sizes, tissue classes and SHA-256 checksums; it is not a training configuration or an accuracy report.

## License

This project is released under the **GNU Affero General Public License v3.0** (AGPL-3.0).
See [LICENSE](LICENSE) for the full text. The licence covers the source code in this
repository. Model weight files and third-party dependencies remain subject to their own
terms; in particular, the segmentation models were trained with the Ultralytics YOLO
framework, which is distributed under the AGPL-3.0.

## Data availability

The data tables supporting the accompanying manuscript are provided in
[`data/Supplementary_Data_S1/`](data/Supplementary_Data_S1/) (the journal ZIP is 1.5 MB,
SHA-256 `dd4d4df3de8e77955d3ac6241fcea093c019b0e30b1c7689db464360834e347b`). They comprise per-image measurement exports for the 680 analysed
images (nine models), the manual reference measurements, per-image pairing provenance,
leaf-level means, the model-comparison source tables and the scripts used to reconstruct
the reported metrics. See [data/README.md](data/README.md) for the file inventory.

The accompanying data files are publicly available in this repository. A Zenodo
archive and DOI for this update have not yet been created; the DOI will be added here
and to the manuscript after archival deposit is complete.
