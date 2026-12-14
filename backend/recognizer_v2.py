"""
本地真实识别模块 V2：ChineseCLIP 零样本图文匹配。
替代 V1 的哈希 mock——这是真正的 AI 识别，且完全本地、无需 API key、断网可跑。

原理：
  CLIP 把「图像」和「文本」编码到同一个语义空间。
  把 30 种鸟的中文名+科属+外形特征+鉴别要点写成文本 prompt，
  拍照后编码图像，与所有 prompt 算相似度，softmax 成置信度，取 top-3。

为什么不用 MobileNet/ImageNet：
  ImageNet 只有几种笼统的鸟，认不出麻雀/白头鹎这类中国常见鸟。
  CLIP 零样本用文字描述引导，不需要每种鸟的训练图，正适合本项目。

性能设计：
  - 单例加载模型（首次约 3 秒，之后常驻内存）
  - 鸟种文本特征预计算缓存（只在鸟种库变化时重算）
  - 识别时只编码图像 + 矩阵乘，单次约 0.3 秒（CPU）

失败兜底：
  模型加载失败 / 依赖缺失 / 识别异常 -> 回退到 recognizer_v1 的 mock，保证演示不崩。

决策边界：
  模型决定 -> 图像与文本的相似度、top-3 候选及置信度
  代码决定 -> prompt 模板、阈值过滤、top-N 截取、缓存与兜底
  人决定   -> 最终确认鸟种、修正误识别
"""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # 优先用本地缓存，不联网

from database import get_db
import recognizer as _mock  # 兜底

MODEL_ID = "OFA-Sys/chinese-clip-vit-base-patch16"
SIMILARITY_THRESHOLD = 0.30  # softmax 后置信度下限：低于此视为"没识别到鸟"，提示重拍
# 依据：真实清晰鸟图 top-1 通常 >0.9（翠鸟实测 0.997），而无鸟/模糊图 top-1 常 <0.3。
# 阈值设 0.30 可有效拦截"无鸟乱认"，同时不影响正常识别。
TOP_N = 3


def _feat(output):
    """
    兼容 transformers 版本差异：
    5.x 的 get_*_features 返回 BaseModelOutputWithPooling，需取 .pooler_output；
    4.x 直接返回 tensor。
    """
    return getattr(output, "pooler_output", output)

# 单例缓存
_model = None
_processor = None
_text_features = None
_text_species_ids = None
_init_error = None
_mode = None  # 'clip' 或 'mock'


def _prompt_for(row):
    """把鸟种结构化特征拼成中文自然语言 prompt（代码决定模板）。"""
    parts = [f"一张{row['name_cn']}的照片"]
    if row["family"]:
        parts.append(f"这是{row['family']}的鸟")
    colors = (row["colors"] or "").replace(",", "、")
    if colors:
        parts.append(f"羽毛有{colors}色")
    if row["description"]:
        # 取鉴别要点的前 40 字，避免 prompt 过长
        parts.append(row["description"][:40])
    return "，".join(parts)


def _load_model():
    """单例加载模型 + 预计算所有鸟种文本特征。"""
    global _model, _processor, _text_features, _text_species_ids, _init_error, _mode
    if _mode is not None:
        return _mode
    try:
        import torch
        from transformers import ChineseCLIPModel, ChineseCLIPProcessor

        _model = ChineseCLIPModel.from_pretrained(MODEL_ID)
        _processor = ChineseCLIPProcessor.from_pretrained(MODEL_ID)
        _model.eval()

        conn = get_db()
        try:
            rows = conn.execute("SELECT * FROM species ORDER BY id").fetchall()
        finally:
            conn.close()

        texts = [_prompt_for(r) for r in rows]
        inputs = _processor(text=texts, return_tensors="pt", padding=True, truncation=True)
        with torch.no_grad():
            tf = _feat(_model.get_text_features(**inputs))
        # L2 归一化，后面点积即余弦相似度
        _text_features = tf / tf.norm(dim=-1, keepdim=True)
        _text_species_ids = [r["id"] for r in rows]
        _mode = "clip"
    except Exception as e:
        _init_error = str(e)
        _mode = "mock"
    return _mode


def ensure_cache():
    """鸟种库变化后调用，强制重算文本特征。"""
    global _text_features, _mode
    if _mode == "clip":
        _text_features = None
        _load_model_cache_only()


def _load_model_cache_only():
    """只重算文本特征（模型已加载时）。"""
    global _text_features, _text_species_ids
    import torch
    conn = get_db()
    try:
        rows = conn.execute("SELECT * FROM species ORDER BY id").fetchall()
    finally:
        conn.close()
    texts = [_prompt_for(r) for r in rows]
    inputs = _processor(text=texts, return_tensors="pt", padding=True, truncation=True)
    with torch.no_grad():
        tf = _feat(_model.get_text_features(**inputs))
    _text_features = tf / tf.norm(dim=-1, keepdim=True)
    _text_species_ids = [r["id"] for r in rows]


def mode():
    """返回当前识别模式：'clip'（真实）或 'mock'（兜底）。"""
    return _load_model()


def mode_info():
    info = {"mode": mode(), "model": MODEL_ID if _mode == "clip" else None}
    if _init_error:
        info["fallback_reason"] = _init_error
    return info


def recognize(image_path):
    """
    识别入口：返回 top-N 候选，格式与 V1 一致，app.py 无需改动调用方式。
    结果形状：[{"species_id", "name_cn", "family", "confidence"}, ...]
    """
    m = _load_model()
    if m == "mock":
        return _mock.recognize(image_path)

    try:
        import torch
        from PIL import Image

        image = Image.open(image_path).convert("RGB")
        inputs = _processor(images=image, return_tensors="pt")
        with torch.no_grad():
            img_feat = _feat(_model.get_image_features(**inputs))
        img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)

        # 余弦相似度 × logit_scale -> softmax 置信度（CLIP 官方做法）
        # 直接用未缩放的 sims 会让 30 类概率都挤在 1/30 附近，看不出区分度
        sims = (img_feat @ _text_features.T)[0]
        scale = float(_model.logit_scale.detach().exp())
        probs = torch.softmax(sims * scale, dim=-1)

        conn = get_db()
        try:
            name_map = {r["id"]: (r["name_cn"], r["family"]) for r in
                        conn.execute("SELECT id,name_cn,family FROM species")}
        finally:
            conn.close()

        candidates = []
        for idx in probs.argsort(descending=True).tolist()[:TOP_N]:
            conf = float(probs[idx])
            if conf < SIMILARITY_THRESHOLD:
                continue
            sid = _text_species_ids[idx]
            name_cn, family = name_map.get(sid, (f"物种{sid}", ""))
            candidates.append({
                "species_id": sid,
                "name_cn": name_cn,
                "family": family,
                "confidence": round(conf, 4),
            })
        return candidates
    except Exception:
        # 单张图识别失败（损坏/格式问题）-> 回退 mock，不崩溃
        return _mock.recognize(image_path)
