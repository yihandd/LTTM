# -*- coding: utf-8 -*-
"""组织类别注册表：类名 -> 组织语义 -> 颜色 的唯一事实来源。

设计原则：**语义跟名字走，不跟 class id 的偶然顺序走。**

YOLO 权重的 ``results[0].names`` 就是 ``{class_id: 类名字符串}``。不同轮次
训练的权重（529 / 4833、不同 run、不同 data.yaml）里 names 的书写顺序未必
一致；一旦软件按 id 0..3 硬编码查表，就会出现两类事故：

    1. 厚度串位——上表皮的厚度被算成下表皮；
    2. 颜色串位——同一张图换个权重，栅栏组织突然变成红色。

因此本模块把颜色与厚度统计统一挂在**组织名字**上：先把 names 里的字符串
归一成标准 key，再按 key 取颜色、按 key 分组。这样换任何权重都不会串色，
也不需要事先知道该权重的 id 顺序。
"""

import re
from numbers import Integral

# ==================== 标准组织 key ====================
# 顺序 = 解剖顺序（外 -> 内），同时也是图例、表格、CSV 的固定顺序。
TISSUE_KEYS = (
    "upper_epidermis",   # 上表皮
    "palisade_tissue",   # 栅栏组织
    "spongy_tissue",     # 海绵组织
    "lower_epidermis",   # 下表皮
)

TISSUE_ZH = {
    "upper_epidermis": "上表皮",
    "palisade_tissue": "栅栏组织",
    "spongy_tissue": "海绵组织",
    "lower_epidermis": "下表皮",
}

TISSUE_EN = {
    "upper_epidermis": "Upper Epidermis",
    "palisade_tissue": "Palisade Tissue",
    "spongy_tissue": "Spongy Tissue",
    "lower_epidermis": "Lower Epidermis",
}

# ==================== 固定配色 ====================
# Four distinct hues shared by the legend, segmentation preview and PNG export.
TISSUE_COLORS = {
    "upper_epidermis": (0x00, 0x72, 0xB2),   # #0072B2 蓝
    "palisade_tissue": (0xF0, 0x8C, 0x00),   # #F08C00 橙
    "spongy_tissue":   (0xA6, 0x3D, 0xD9),   # #A63DD9 紫
    "lower_epidermis": (0x00, 0xA8, 0x7D),   # #00A87D 青绿
}

TISSUE_COLORS_HEX = {
    k: "#%02X%02X%02X" % v for k, v in TISSUE_COLORS.items()
}

# 无法识别的类别（names 里出现意料之外的名字）统一画灰，绝不猜颜色。
UNKNOWN_COLOR = (0x8C, 0x8C, 0x8C)

# ==================== 别名表 ====================
# 覆盖常见的 data.yaml 写法：下划线 / 空格 / 连字符、简写、带 tissue 后缀、中文。
_ALIASES = {
    "upper_epidermis": (
        "upper_epidermis", "upper", "ue", "up_epi", "adaxial_epidermis",
        "upper_ep", "上表皮",
    ),
    "palisade_tissue": (
        "palisade_tissue", "palisade", "pal", "palisade_mesophyll",
        "palisade_parenchyma", "palisade_cell", "栅栏组织", "栅栏",
    ),
    "spongy_tissue": (
        "spongy_tissue", "spongy", "spo", "spongy_mesophyll",
        "spongy_parenchyma", "spongy_cell", "海绵组织", "海绵",
    ),
    "lower_epidermis": (
        "lower_epidermis", "lower", "le", "low_epi", "abaxial_epidermis",
        "lower_ep", "下表皮",
    ),
}

_LOOKUP = {}
for _key, _names in _ALIASES.items():
    for _n in _names:
        _LOOKUP[_n] = _key

# 前缀兜底规则：只在精确匹配失败后使用，避免 "upper_xxx_2024" 之类漏网。
_PREFIX_RULES = (
    ("upper", "upper_epidermis"),
    ("adaxial", "upper_epidermis"),
    ("palisade", "palisade_tissue"),
    ("spongy", "spongy_tissue"),
    ("lower", "lower_epidermis"),
    ("abaxial", "lower_epidermis"),
)


def canon_tissue(raw_name):
    """把权重 names 里的原始字符串归一成标准组织 key。

    Returns:
        str 或 None——None 表示无法识别（测量调用方必须报错，不要猜）。
    """
    if raw_name is None:
        return None
    s = str(raw_name).strip().lower()
    if not s:
        return None
    # 空格、连字符、多余下划线统一成单个下划线
    s = re.sub(r"[\s\-]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")

    key = _LOOKUP.get(s)
    if key is not None:
        return key

    for prefix, target in _PREFIX_RULES:
        if s.startswith(prefix + "_"):
            return target
    return None


def default_class_map():
    """按标准解剖顺序回退：{0: upper, 1: palisade, 2: spongy, 3: lower}。

    仅供已明确确认 id 顺序的调用方使用；不得自动猜测权重语义。
    """
    return {i: k for i, k in enumerate(TISSUE_KEYS)}


def resolve_class_map(names, *, allow_order_fallback=False):
    """Resolve semantic names without silently assigning an anatomical ID order.

    Unknown/duplicate names and invalid IDs raise ValueError. Known subsets are
    preserved; absent detections are reported by compute_thickness as None.
    Legacy callers may explicitly opt into the old fallback, whose source is
    returned as 'order' so the caller can disclose it to the user.
    """
    def invalid(message):
        if allow_order_fallback:
            return default_class_map(), "order"
        raise ValueError(message)

    if names is None or (isinstance(names, (dict, list, tuple)) and not names):
        return invalid("Model class names are missing; anatomical order cannot be inferred")
    if isinstance(names, (list, tuple)):
        items = list(enumerate(names))
    elif isinstance(names, dict):
        items = list(names.items())
    else:
        return invalid("Model names must be a dictionary or a list")

    parsed = {}
    for cid, raw in items:
        # JSON metadata may use decimal string keys; never truncate float IDs.
        if isinstance(cid, str) and re.fullmatch(r"0|[1-9][0-9]*", cid):
            cid = int(cid)
        if isinstance(cid, bool) or not isinstance(cid, Integral) or cid < 0:
            return invalid(f"Invalid model class ID: {cid!r}")
        key = canon_tissue(raw)
        if key is None:
            return invalid(f"Unrecognized tissue class {cid}: {raw!r}")
        if cid in parsed or key in parsed.values():
            return invalid(f"Duplicate tissue class: {cid!r} / {raw!r}")
        parsed[int(cid)] = key
    return parsed, "names"


def describe_class_map(class_map, use_en=False):
    """生成一行可读的映射说明，供启动时打印 / 排查串色问题。"""
    label = TISSUE_EN if use_en else TISSUE_ZH
    parts = [f"{cid}->{label.get(key, key)}" for cid, key in sorted(class_map.items())]
    return "  ".join(parts)
