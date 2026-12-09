import numpy as np
from PIL import Image

from .tissues import (
    TISSUE_COLORS,
    TISSUE_KEYS,
    UNKNOWN_COLOR,
    default_class_map,
)


# 按标准解剖顺序展开的配色（向后兼容旧引用；内部已改为按组织名取色）
COLORS = {i: TISSUE_COLORS[k] for i, k in enumerate(TISSUE_KEYS)}


def draw_segmentation(image: Image.Image, masks, class_ids, class_map=None):
    """
    在图像上绘制分割结果

    Args:
        image: PIL.Image, 原始图像
        masks: list of numpy array, mask 列表（bool）
        class_ids: list of int, 每个 mask 的类别 ID
        class_map: dict[int, str] 或 None, 类别 ID -> 标准组织 key。
                   None 时按标准解剖顺序回退。桌面版应传
                   core.tissues.resolve_class_map(res[0].names) 的结果，
                   这样"上表皮永远是深蓝、下表皮永远是浅蓝"，
                   与该权重 names 的书写顺序无关。

    Returns:
        PIL.Image: 叠加分割结果的图像
    """
    img_np = np.array(image.convert("RGB"))
    overlay = img_np.copy()
    orig_h, orig_w = img_np.shape[:2]

    if class_map is None:
        class_map = default_class_map()

    for i, mask in enumerate(masks):
        cls = int(class_ids[i]) if i < len(class_ids) else -1
        key = class_map.get(cls)
        color = TISSUE_COLORS.get(key, UNKNOWN_COLOR)

        mask_uint8 = mask.astype(np.uint8) * 255
        mask_pil = Image.fromarray(mask_uint8)
        if mask_pil.size != (orig_w, orig_h):
            # 只有非 retina_masks 输出才会走到这里
            mask_pil = mask_pil.resize((orig_w, orig_h), Image.NEAREST)
        mask_bool = np.array(mask_pil) > 128

        overlay[mask_bool] = (overlay[mask_bool] * 0.5 + np.array(color) * 0.5).astype(np.uint8)

    return Image.fromarray(overlay)
