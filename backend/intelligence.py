"""
本地智能推理引擎（无外部 API，纯本地算法）。
这是「AI 不可替代」的核心：四个纵深功能全部依赖这里的推理，
把引擎拿掉，相似种对比 / 复习优先级 / 推荐 / 年鉴文案全部失效。

四种能力：
  1. 多维特征相似度  -> 相似种对比（加权欧氏 + 标签 Jaccard）
  2. SM-2 遗忘曲线   -> 复习优先级与下次复习日期
  3. 内容推荐        -> 「你可能见过的鸟」（画像匹配 + 协同信号）
  4. 结构化文案生成  -> 年鉴与鉴别对比的自然语言描述

所有决策边界说明：
  模型/算法决定 -> 相似度分数、复习间隔、推荐排序、生成的对比文案骨架
  代码决定      -> 阈值、top-N 截取、日期计算、异常回退
  人决定        -> 是否采纳推荐、自评复习结果（记得/模糊/忘记）
"""
import math
import re
from collections import Counter
from datetime import date, datetime, timedelta

from database import get_db

# ---------- 特征定义 ----------
COLORS = ["白", "黑", "灰", "褐", "棕", "红", "黄", "蓝", "绿", "橘", "紫", "粉"]
HABITATS = ["城市", "林地", "水边", "农田", "草地", "灌丛", "山地", "湿地"]
BEHAVIORS = ["地面觅食", "树冠", "空中", "涉水", "潜水", "群居", "独居", "鸣叫婉转", "鸣叫嘈杂"]
CALLS = ["婉转", "嘈杂", "单一", "尖锐", "无声"]

# 相似度权重（代码决定，答辩可解释）
# 观鸟鉴别的核心是「同科 + 体型接近 + 颜色相近」，栖息地只是弱辅助
W = {"family": 0.30, "size": 0.18, "colors": 0.27, "habitat": 0.08, "behavior": 0.12, "call": 0.05}
# 罕见色权重更高：白/黑/褐太常见、区分度低，紫/粉/橘/红能一眼分辨
COLOR_IDF = {"白": 0.6, "黑": 0.6, "灰": 0.8, "褐": 0.5, "棕": 0.8,
             "红": 1.3, "黄": 1.1, "蓝": 1.2, "绿": 1.0, "橘": 1.4, "紫": 1.6, "粉": 1.5}


def _tags(text):
    """把逗号分隔的标签串拆成集合。"""
    return {t.strip() for t in (text or "").split(",") if t.strip()}


def _jaccard(a, b):
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def _color_sim(a, b):
    """加权颜色相似度：共同罕见色贡献更大，比普通 Jaccard 更贴合肉眼鉴别。"""
    if not a and not b:
        return 0.0
    inter = a & b
    union = a | b
    num = sum(COLOR_IDF.get(c, 1.0) for c in inter)
    den = sum(COLOR_IDF.get(c, 1.0) for c in union)
    return num / den if den else 0.0


def _size_sim(a, b):
    """体型差 0 -> 1，差 4 级 -> 0。"""
    try:
        return 1 - abs(int(a) - int(b)) / 4.0
    except (TypeError, ValueError):
        return 0.5


def feature_vector(row):
    return {
        "family": row["family"] or "",
        "size": row["size"] or 3,
        "colors": _tags(row["colors"]),
        "habitat": _tags(row["habitat"]),
        "behavior": _tags(row["behavior"]),
        "call": _tags(row["call"]),
    }


def similarity(a, b):
    """返回 0~1 的相似度。同科有明显的加权加成（模型决定部分）。"""
    fa, fb = feature_vector(a), feature_vector(b)
    same_family = 1.0 if fa["family"] and fa["family"] == fb["family"] else 0.0
    s = (
        W["family"] * same_family
        + W["size"] * _size_sim(fa["size"], fb["size"])
        + W["colors"] * _color_sim(fa["colors"], fb["colors"])
        + W["habitat"] * _jaccard(fa["habitat"], fb["habitat"])
        + W["behavior"] * _jaccard(fa["behavior"], fb["behavior"])
        + W["call"] * (1.0 if fa["call"] and fa["call"] == fb["call"] else 0.0)
    )
    return round(s, 4)


# ---------- 能力 1：相似种对比 ----------
def find_similar(species_id, top_n=3):
    """找出最容易混淆的相似种，并生成结构化鉴别对比。"""
    conn = get_db()
    try:
        target = conn.execute("SELECT * FROM species WHERE id=?", (species_id,)).fetchone()
        if target is None:
            return []
        others = conn.execute(
            "SELECT * FROM species WHERE id != ?", (species_id,)
        ).fetchall()
    finally:
        conn.close()

    scored = [(similarity(target, o), o) for o in others]
    scored = [x for x in scored if x[0] >= 0.30]  # 阈值：低于此分不算易混淆
    scored.sort(key=lambda x: x[0], reverse=True)

    result = []
    for score, other in scored[:top_n]:
        result.append({
            "species_id": other["id"],
            "name_cn": other["name_cn"],
            "family": other["family"],
            "similarity": score,
            "comparison": compare_text(target, other),
        })
    return result


def compare_text(a, b):
    """基于特征差异生成鉴别对比文案（本地生成的骨架，不是硬编码）。"""
    fa, fb = feature_vector(a), feature_vector(b)
    parts = []
    common_color = fa["colors"] & fb["colors"]
    diff_color_a = fa["colors"] - fb["colors"]
    diff_color_b = fb["colors"] - fa["colors"]

    if fa["family"] == fb["family"]:
        parts.append(f"两者同属{fb['family']}，外形本就接近，最容易认错。")
    else:
        parts.append(f"{a['name_cn']}属{fa['family']}，{b['name_cn']}属{fb['family']}，科不同但外观相似。")

    if common_color:
        parts.append(f"共同点是都有{'、'.join(sorted(common_color))}色。")
    if diff_color_a and diff_color_b:
        parts.append(
            f"关键区别：{a['name_cn']}有{'、'.join(sorted(diff_color_a))}色，"
            f"而{b['name_cn']}有{'、'.join(sorted(diff_color_b))}色。"
        )
    if fa["size"] != fb["size"]:
        size_word = {1: "极小", 2: "小", 3: "中", 4: "大", 5: "极大"}
        parts.append(f"体型上 {a['name_cn']}偏{size_word.get(fa['size'],'中')}，"
                     f"{b['name_cn']}偏{size_word.get(fb['size'],'中')}。")
    common_hab = fa["habitat"] & fb["habitat"]
    if common_hab:
        parts.append(f"都常见于{'、'.join(sorted(common_hab))}，需结合上面特征细看。")
    return "".join(parts)


# ---------- 能力 2：SM-2 遗忘曲线复习 ----------
def sm2_update(species_id, rating):
    """
    根据自评结果更新掌握度（SM-2 简化版）。
    rating: 0=忘记 3=模糊 5=记得
    """
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM mastery WHERE species_id=?", (species_id,)).fetchone()
        if row is None:
            reps, ease, interval = 0, 2.5, 0
        else:
            reps, ease, interval = row["repetitions"], row["ease_factor"], row["interval_days"]

        # SM-2 核心：质量分低于 3 归零重来，否则递增间隔
        if rating < 3:
            reps = 0
            interval = 1
        else:
            if reps == 0:
                interval = 1
            elif reps == 1:
                interval = 6
            else:
                interval = max(1, round(interval * ease))
            reps += 1
            ease = max(1.3, ease + (0.1 - (5 - rating) * (0.08 + (5 - rating) * 0.02)))

        today = date.today()
        next_review = today + timedelta(days=interval)
        conn.execute(
            """INSERT INTO mastery
               (species_id,repetitions,ease_factor,interval_days,next_review,
                correct_count,practice_count,last_reviewed)
               VALUES (?,?,?,?,?,
                       CASE WHEN ?>=3 THEN 1 ELSE 0 END, 1, ?)
               ON CONFLICT(species_id) DO UPDATE SET
                 repetitions=excluded.repetitions,
                 ease_factor=excluded.ease_factor,
                 interval_days=excluded.interval_days,
                 next_review=excluded.next_review,
                 correct_count=mastery.correct_count + CASE WHEN ?>=3 THEN 1 ELSE 0 END,
                 practice_count=mastery.practice_count + 1,
                 last_reviewed=excluded.last_reviewed""",
            (species_id, reps, round(ease, 2), interval, next_review.isoformat(),
             rating, today.isoformat(), rating),
        )
        conn.execute(
            "INSERT INTO review_log (species_id,reviewed_at,rating,remembered) VALUES (?,?,?,?)",
            (species_id, datetime.now().isoformat(timespec="minutes"), rating, 1 if rating >= 3 else 0),
        )
        conn.commit()
        return {"next_review": next_review.isoformat(), "interval_days": interval, "repetitions": reps}
    finally:
        conn.close()


def review_due(limit=20):
    """按遗忘曲线排出该复习的鸟种：逾期越久、掌握度越低越优先。"""
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT m.*, s.name_cn, s.family, s.description
               FROM mastery m JOIN species s ON s.id=m.species_id
               WHERE m.next_review IS NOT NULL AND m.next_review <= ?
               ORDER BY m.next_review ASC, m.ease_factor ASC""",
            (date.today().isoformat(),),
        ).fetchall()
    finally:
        conn.close()
    result = []
    for r in rows:
        overdue = (date.today() - date.fromisoformat(r["next_review"])).days
        master_rate = round(r["correct_count"] / max(1, r["practice_count"]) * 100)
        result.append({
            "species_id": r["species_id"],
            "name_cn": r["name_cn"],
            "family": r["family"],
            "overdue_days": overdue,
            "mastery_rate": master_rate,
            "priority": overdue * 10 + (100 - master_rate),
        })
    result.sort(key=lambda x: x["priority"], reverse=True)
    return result[:limit]


# ---------- 能力 3：内容推荐 ----------
def recommend(limit=6):
    """
    「你可能见过的鸟」：基于用户已有记录的科属/栖息地画像，
    推荐画像匹配但还没记录过的鸟（内容推荐 + 轻量协同信号）。
    """
    conn = get_db()
    try:
        observed = conn.execute(
            """SELECT s.* FROM observations o JOIN species s ON s.id=o.species_id
               GROUP BY s.id"""
        ).fetchall()
        all_species = conn.execute("SELECT * FROM species").fetchall()
    finally:
        conn.close()

    if not observed:
        return []

    # 用户画像：从已记录鸟种里统计高频科属、颜色、栖息地
    fam_count = Counter(o["family"] for o in observed if o["family"])
    color_count = Counter()
    hab_count = Counter()
    for o in observed:
        color_count.update(_tags(o["colors"]))
        hab_count.update(_tags(o["habitat"]))

    seen_ids = {o["id"] for o in observed}
    candidates = []
    for s in all_species:
        if s["id"] in seen_ids:
            continue
        score = 0.0
        if s["family"] in fam_count:
            score += 0.35 * min(1.0, fam_count[s["family"]] / 3)
        score += 0.30 * sum(color_count[c] for c in _tags(s["colors"])) / max(1, len(observed)) / 4
        score += 0.35 * sum(hab_count[h] for h in _tags(s["habitat"])) / max(1, len(observed)) / 3
        # 协同信号：和已记录的鸟越相似越可能被见到
        score += 0.20 * max((similarity(s, o) for o in observed), default=0)
        reasons = []
        if s["family"] in fam_count:
            reasons.append(f"你记录过不少{fam_count and s['family']}的鸟")
        common_h = _tags(s["habitat"]) & set(hab_count)
        if common_h:
            reasons.append(f"常出现在你关注的{'、'.join(sorted(common_h))}")
        candidates.append({
            "species_id": s["id"],
            "name_cn": s["name_cn"],
            "family": s["family"],
            "score": round(min(score, 1.0), 3),
            "reason": "；".join(reasons) if reasons else "与你已记录的鸟特征相近",
        })

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates[:limit]


# ---------- 能力 4：年鉴文案生成 ----------
def yearbook_text(stats):
    """把统计数据转成一段自然语言回顾（本地生成，非硬编码）。"""
    total = stats["total_observations"]
    if total == 0:
        return "这一年还没有观鸟记录。从记录第一只鸟开始，你的观鸟年鉴就诞生了。"
    species_n = stats["total_species"]
    top_family = stats["by_family"][0]["family"] if stats["by_family"] else "—"
    top_place = stats["map_points"][0]["name"] if stats["map_points"] else "—"
    months = stats["by_month"]
    active_month = max(months, key=lambda m: m["cnt"])["month"] if months else "—"

    text = (
        f"这一年你一共留下了 {total} 次观察，遇见了 {species_n} 种鸟。"
        f"其中{top_family}的鸟出现得最多，看来你格外关注这一类。"
    )
    if top_place != "—":
        text += f"{top_place}是你最常去的地方。"
    if active_month != "—":
        text += f"{active_month}是你的观鸟高峰月。"
    text += "继续记录，下一年会有更多故事。"
    return text
