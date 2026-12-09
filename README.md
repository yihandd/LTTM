# LTTM Studio

**Leaf Tissue Thickness Measurement Studio** — 叶片显微切片组织厚度测量桌面软件。

对叶片横切显微图像自动分割四类组织（上表皮、栅栏组织、海绵组织、下表皮），在 μm/pixel 标定下批量测量厚度，并派生栅海比、紧密度、疏松度等解剖学指标。全程本地计算，不上传图像。

![测量界面](screenshots/studio_measurement.png)

> 截图使用**人为演示比例因子 0.5 μm/px**，不代表该切片已真实标定，数值不可用于生物学分析。

---

## 功能特性

- **四类组织实例分割**：基于 Ultralytics YOLO 分割模型，内置 9 个权重（YOLOv8 / YOLO11 / YOLO26 的 n/s/m 各一档）
- **真实尺度标定**：输入 μm/pixel，或在图像上沿比例尺拖线标定；比例因子为空时不允许测量
- **单图 / 多选 / 整文件夹批量**：整批共用同一模型与标定参数，损坏图片记为 `error` 而不影响其余
- **派生指标**：总厚度、栅海比（无量纲比值）、紧密度、疏松度
- **可追溯导出**：CSV（UTF-8 BOM，中英表头随界面语言切换）+ 原分辨率分割叠加 PNG
- **诚实的缺失值语义**：未检出组织记 `N/A`，状态区分 `ok / incomplete / no_mask / error`，不把漏检当作 0
- **双语界面**：中文 / English 实时切换，导出表头跟随当前语言
- **后台线程推理**：测量不阻塞界面，取消在当张结束后生效

---

## 安装与运行

三种方式任选其一。**推荐方式一**。

### 方式一：一键安装脚本（推荐）

适合已安装或愿意安装 Python 的用户，安装后体积小、可改源码。

```text
1. 下载仓库 ZIP 并解压到任意目录
2. 双击  安装并启动.cmd
3. 等待自动完成（首次约 5–15 分钟，取决于网速）
```

脚本自动完成：

| 步骤 | 说明 |
|---|---|
| 检测 Python | 需要 3.9 – 3.13；找不到会提示安装地址 |
| 创建 `.venv` | 虚拟环境隔离，不影响系统 Python |
| 安装依赖 | 读取 `requirements.txt`；默认源失败自动切换国内镜像 |
| 下载权重 | 从 [Release](https://github.com/7mmpyrfcc4-web/LTTM/releases) 拉取 `models.zip` 并解压 |
| 校验 SHA-256 | 与 `models/manifest.json` 逐一比对 |
| 启动程序 | 执行 `studio_app.py` |

脚本可重复运行，已完成步骤自动跳过。只想安装不启动：`powershell -ExecutionPolicy Bypass -File .\setup.ps1 -NoLaunch`。

> ⚠️ **不要直接双击源码 ZIP 里的 `启动新版.cmd` 就用**：GitHub 的 ZIP 下载只含 Git LFS 指针文件，`models/*.pt` 只有 132 字节。请用 `安装并启动.cmd`，它会自动替换为真实权重。

### 方式二：独立 EXE（零依赖）

适合不想装 Python 的用户。从 [Releases](https://github.com/7mmpyrfcc4-web/LTTM/releases) 下载 `LTTM_Studio-2.0.0-preview-win64.zip`，解压后双击 `LTTM_Studio.exe` 即可。已内置 Python 运行时、全部依赖和 9 个模型权重，无需联网。

### 方式三：从源码手动安装（进阶）

```powershell
git lfs install
git clone https://github.com/7mmpyrfcc4-web/LTTM.git
cd LTTM
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python studio_app.py
```

`git lfs` 是必须的：仓库中 `models/*.pt` 由 Git LFS 存储，未安装 LFS 时克隆得到的是指针文件。

---

## 使用流程

1. **选择图像**：点击「选择图像…」，按住 Ctrl / Shift 可多选；鼠标悬停文件名区域可查看完整清单。
2. **选择模型**：9 个权重任选；推理分辨率随权重自带的训练尺寸自动恢复（YOLO11s 为 1024，其余 640）。
3. **填写比例因子**：输入 μm/pixel，或点击「在图像上标定」沿已知比例尺拖线并输入实际长度。留空则不能开始测量。
4. **选择方向**：切片层沿水平延伸时按列测垂直厚度；沿竖直延伸时按行测水平厚度。倾斜切片的轴向像素统计不等于沿边界法线的厚度。
5. **开始测量**：多选时按钮显示待测张数，按所选顺序逐张处理，整批共用同一模型与参数。
6. **导出**：单图可导出 CSV 与分割 PNG；批量可一次导出全部结果，PNG 保持原图分辨率。

批量模式下可直接点「批量处理并导出 CSV」，一次完成测量与保存。「选择文件夹批量处理…」为独立入口，不递归子文件夹。

取消任务会在当前图像结束后停止并保留已完成结果；关闭窗口时会等当前任务安全结束。

---

## 指标口径

| 指标 | 定义 | 单位 |
|---|---|---|
| 上表皮 / 栅栏组织 / 海绵组织 / 下表皮厚度 | 按原图分辨率合并同类实例，统计非零行/列的前景像素平均值 | μm |
| 总厚度 | 四类组织厚度之和 | μm |
| 栅海比（P/S） | 栅栏组织厚度 ÷ 海绵组织厚度 | 无量纲 |
| 紧密度 | 栅栏组织 ÷ 总厚度 × 100% | % |
| 疏松度 | 海绵组织 ÷ 总厚度 × 100% | % |

> **与旧版软件的口径差异**：旧版把栅海比乘以 100 并标为百分数（150%），本版按论文第 2.8 节定义为**直接比值**（1.5）。对照历史 CSV 时请先核对单位。

计算过程保留浮点精度，仅界面显示做舍入；CSV 保留完整精度。任一类组织缺失时，派生指标全部留空并标记 `incomplete`。

---

## CSV 字段

UTF-8 BOM 编码，可直接用 Excel 打开。**表头跟随导出时的界面语言**：中文界面导出中文列名，英文界面导出英文列名；数值、单位与状态代码保持一致。

| 中文表头 | 英文表头 |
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

`status` 取值：`ok`（完整）、`incomplete`（组织缺失）、`no_mask`（未检出组织）、`error`（读图或推理失败）。

导出采用「先写临时文件再替换」，保存失败不会破坏已有目标文件。

---

## 内置模型

9 个 YOLO 分割权重，覆盖三档规模（n / s / m）与三个系列（YOLOv8 / YOLO11 / YOLO26）。

| 文件 | 大小 | 推理尺寸 |
|---|---|---|
| `YOLOv8n.pt` / `YOLOv8s.pt` / `YOLOv8m.pt` | 6.5 / 22.8 / 52.3 MB | 640 |
| `YOLO11n.pt` / `YOLO11s.pt` / `YOLO11m.pt` | 5.8 / 19.7 / 43.1 MB | 640 / **1024** / 640 |
| `YOLO26n.pt` / `YOLO26s.pt` / `YOLO26m.pt` | 6.3 / 22.3 / 52.0 MB | 640 |

权重以 Git LFS 存储；完整 SHA-256 清单见 [`models/manifest.json`](models/manifest.json)，一键脚本会自动校验。

---

## 目录结构

```text
LTTM_Studio/
├── studio_app.py          # 程序入口与主界面
├── desktop_app.py         # 底层窗口、交互与导出逻辑
├── processing.py          # 共享测量流程、后台线程、CSV 写入
├── core/
│   ├── thickness.py       # 厚度计算与派生指标
│   ├── tissues.py         # 组织语义映射
│   ├── visualization.py   # 分割叠加渲染
│   └── model_pool.py      # 模型扫描与懒加载
├── models/                # 9 个权重（Git LFS）+ manifest.json
├── screenshots/           # 界面截图
├── setup.ps1              # 一键安装脚本（方式一）
├── 安装并启动.cmd          # 一键安装入口
├── 启动新版.cmd            # 已安装后直接启动
├── test_*.py              # 单元与回归测试
├── requirements.txt
└── README.md
```

---

## 测试

```powershell
.venv\Scripts\python.exe -m unittest test_core_regressions test_processing_regressions -v
```

覆盖标定校验、缺失值语义、栅海比口径、CSV 字段一致性与批量导出等回归点。

---

## 常见问题

**Q：解压 ZIP 后模型只有 132 字节？**
GitHub 的「Download ZIP」不包含 Git LFS 实体文件。请用 `安装并启动.cmd`（自动下载权重），或执行 `git lfs pull`。

**Q：双击提示找不到 Python？**
需要 Python 3.9–3.13。从 [python.org](https://www.python.org/downloads/) 安装 3.12，安装时勾选 *Add python.exe to PATH*。Python 3.14+ 暂不被 PyTorch 支持。

**Q：依赖下载很慢或失败？**
`setup.ps1` 默认源失败后会自动改用清华镜像；也可手动指定：`pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`。

**Q：无法访问 GitHub？**
`setup.ps1` 会检测系统代理并在直连失败时自动套用。手动配置：`git config --global http.proxy http://127.0.0.1:7890`。

**Q：测量结果可信吗？**
本版完成了功能与界面验证，但**尚未进行独立的分割精度评估和厚度误差分析**。结果适合流程演示与方法验证，不能直接作为生物学结论。

---

## 限制与免责

- 当前为 **2.0.0-preview 预览版**。
- 仅在 Windows + Python 3.11 + PyTorch（CPU）下验证；未测试 CUDA、macOS、Linux。
- 倾斜切片的厚度为轴向像素统计，不等于沿组织边界法线的真实厚度。
- 批量测量时整批共用同一比例因子；不同标定的图片请分批处理。
- 作者不对基于本软件输出的科研结论承担责任。

---

## 引用

如本软件对您的研究有帮助，欢迎引用相应工作。模型来源与训练配置见 [`models/manifest.json`](models/manifest.json)。
