import os
import hashlib
from pathlib import Path
# A desktop measurement must never install optional packages while opening a file.
os.environ['YOLO_AUTOINSTALL'] = 'false'
from ultralytics import YOLO


FALLBACK_IMGSZ = 640


def get_model_dir():
    """获取模型目录路径"""
    base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, "models")


def weight_meta(model, default=FALLBACK_IMGSZ):
    """读取权重自带的训练参数：推理输入尺寸与训练集标识。

    Ultralytics 会把 train_args 一起写进 checkpoint，所以九个部署权重的
    输入尺寸（640 / 1024）无需外部配置、也不该由界面输入，直接随权重恢复，
    换权重不会用错分辨率。默认值只用于无法读取参数的老权重。
    """
    meta = {"imgsz": default, "dataset": "", "train_batch": None}
    ckpt = getattr(model, "ckpt", None)
    if not isinstance(ckpt, dict):
        return meta
    args = ckpt.get("train_args") or ckpt.get("args") or {}
    if not isinstance(args, dict):
        args = vars(args)
    try:
        meta["imgsz"] = int(args.get("imgsz") or default)
    except (TypeError, ValueError):
        pass
    data = str(args.get("data") or "")
    for tag in ("4833", "529"):
        if tag in data:
            meta["dataset"] = tag
            break
    meta["train_batch"] = args.get("batch")
    return meta


class ModelPool:
    """YOLO 模型池，懒加载：启动时只扫描列表，用时才加载"""

    def __init__(self, model_dir=None):
        # 已加载的模型缓存
        self._loaded = {}
        self._hashes = {}
        # 扫描到的模型路径 {name: path}
        self._paths = {}

        if model_dir is None:
            model_dir = get_model_dir()

        if not os.path.exists(model_dir):
            print(f"警告: 模型目录不存在: {model_dir}")
            return

        for fname in sorted(os.listdir(model_dir)):
            if fname.endswith(".pt"):
                name = fname.replace(".pt", "")
                self._paths[name] = os.path.join(model_dir, fname)

        if not self._paths:
            print(f"警告: 在 {model_dir} 中未找到任何 .pt 模型文件")

    def list_models(self):
        """返回所有可用的模型名称列表（仅扫描，不加载）"""
        return list(self._paths.keys())

    def get(self, model_name):
        """获取指定模型，首次调用时加载并缓存

        Returns:
            YOLO 模型实例，或 None（模型不存在或加载失败）
        """
        if model_name in self._loaded:
            return self._loaded[model_name]

        path = self._paths.get(model_name)
        if path is None:
            print(f"错误: 未找到模型 '{model_name}'")
            return None

        try:
            print(f"正在加载模型: {model_name}")
            fingerprint = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            model = YOLO(path)
            self._hashes[model_name] = fingerprint
            self._loaded[model_name] = model
            return model
        except Exception as e:
            print(f"错误: 加载模型 '{model_name}' 失败: {e}")
            return None

    def meta(self, model_name):
        """返回该权重的训练元数据（输入尺寸、训练集标识）。"""
        return weight_meta(self.get(model_name))

    def imgsz_of(self, model_name):
        """该权重训练时使用的输入边长；读取失败时回退到 640。"""
        return self.meta(model_name)["imgsz"]

    def unload(self, model_name):
        """释放指定模型的内存（可选）"""
        if model_name in self._loaded:
            del self._loaded[model_name]

    def unload_all(self):
        """释放所有已加载模型的内存（可选）"""
        self._loaded.clear()
