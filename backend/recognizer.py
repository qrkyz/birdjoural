"""
鸟类识别模块。
默认 MOCK 模式：返回本地鸟种库里的候选，方便无 key / 断网时跑通闭环和录视频。
接真实 API 时只需配置环境变量 BIRD_RECOGNIZE_API 和 BIRD_API_KEY，
并在 _call_real_api() 里按服务商文档填请求/响应解析（已留好位置）。

决策边界（写进作品说明文档）：
  模型决定 -> 返回哪些候选鸟种、各自的置信度
  代码决定 -> 候选排序、阈值过滤、top-3 截取
  人决定   -> 最终确认鸟种或手动修正
"""
import hashlib
import os

from database import get_db

# 置信度低于此值的候选不展示
CONFIDENCE_THRESHOLD = 0.20
TOP_N = 3


def _call_real_api(image_path):
    """
    【待填】接入真实识别服务时实现此函数。
    可选用百度/腾讯动植物识别 API 或 iNaturalist 接口，返回格式与 mock 一致：
        [{"species_id": int, "name_cn": str, "confidence": float}, ...]
    当前未配置 key 时不会被调用。
    """
    import requests  # noqa: F401  真实接入时才需要

    api = os.environ.get("BIRD_RECOGNIZE_API", "")
    key = os.environ.get("BIRD_API_KEY", "")
    if not api or not key:
        raise RuntimeError("未配置 BIRD_RECOGNIZE_API / BIRD_API_KEY")
    # TODO: 按所选服务商的文档构造请求、解析响应、映射到本地 species.id
    raise NotImplementedError("请在此处接入真实识别 API")


def _mock_candidates(image_path):
    """用图片名做稳定哈希，返回 3 个本地候选，保证同一张图结果一致、便于演示。"""
    with open(image_path, "rb") as f:
        digest = hashlib.sha1(f.read(4096)).hexdigest()
    seed = int(digest[:8], 16)

    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, name_cn, family FROM species ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return []

    start = seed % len(rows)
    picked = [(rows[(start + i) % len(rows)]) for i in range(TOP_N)]
    scores = [round(0.86 - i * 0.21 - (seed % 7) / 100, 3) for i in range(TOP_N)]
    return [
        {
            "species_id": r["id"],
            "name_cn": r["name_cn"],
            "family": r["family"],
            "confidence": max(s, 0.01),
        }
        for r, s in zip(picked, scores)
    ]


def recognize(image_path):
    """
    识别入口：返回 top-N 候选（已按置信度过滤和排序）。
    配置真实 API 则走真实服务，否则走 mock；任何异常都回退 mock，保证不崩溃。
    """
    if os.environ.get("BIRD_RECOGNIZE_API") and os.environ.get("BIRD_API_KEY"):
        try:
            candidates = _call_real_api(image_path)
        except Exception:
            candidates = _mock_candidates(image_path)
    else:
        candidates = _mock_candidates(image_path)

    candidates = [c for c in candidates if c["confidence"] >= CONFIDENCE_THRESHOLD]
    candidates.sort(key=lambda c: c["confidence"], reverse=True)
    return candidates[:TOP_N]
