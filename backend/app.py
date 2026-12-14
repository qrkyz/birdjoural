"""
Flask 后端：给 Electron 前端提供 REST API。
启动：python3 backend/app.py   默认 http://127.0.0.1:5000

路由一览（对应作品说明文档的功能模块）：
  GET    /api/health                 健康检查
  GET    /api/species                名录列表（支持 ?group=1 按科分组）
  POST   /api/species                用户补充鸟种
  PUT    /api/species/<id>           编辑鸟种
  DELETE /api/species/<id>           删除鸟种
  GET    /api/locations              地点列表
  POST   /api/locations              新增地点
  GET    /api/observations           观察记录列表
  POST   /api/recognize              选图识别 -> top-3 候选（CLIP 本地真实识别）
  GET    /api/recognize/status       当前识别模式（clip/mock）
  POST   /api/observations           确认后写入观察记录
  PUT    /api/observations/<id>      编辑记录（改鸟种/地点/备注）
  DELETE /api/observations/<id>      删除误录
  POST   /api/explain                生成鉴别特征说明
  GET    /api/stats                  统计与地图标点数据
  -- 以下为「功能做出深度」新增（本地智能引擎）--
  GET    /api/similar/<id>           相似种对比（易混淆鸟种 + 鉴别差异）
  POST   /api/review                 记录一次复习自评（SM-2 更新掌握度）
  GET    /api/review/due             该复习的鸟种清单（按优先级）
  GET    /api/mastery                所有鸟种掌握度
  GET    /api/recommend              「你可能见过的鸟」推荐
  GET    /api/timeline               相册时间线 + 年鉴文案
  GET    /api/export.csv             导出名录为 CSV 表格
"""
import os
import sys
import csv
import io
from datetime import datetime

from flask import Flask, jsonify, request, Response

# 让脚本既能 python backend/app.py 也能从项目根目录导入同目录模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from database import get_db, init_db  # noqa: E402
from seed import seed  # noqa: E402
import recognizer  # noqa: E402  V1 mock 兜底
import recognizer_v2  # noqa: E402  V2 CLIP 本地真实识别
import llm  # noqa: E402
import intelligence  # noqa: E402  本地智能推理引擎

app = Flask(__name__)


# Electron 用 file:// 加载页面，跨域请求需要放行
@app.after_request
def allow_local_origin(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
    return resp


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "service": "BirdJournal API"})


# ---------- 鸟种名录 ----------
@app.route("/api/species", methods=["GET"])
def list_species():
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT * FROM species ORDER BY family, name_cn"
        ).fetchall()
    finally:
        conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/species", methods=["POST"])
def add_species():
    data = request.get_json(force=True) or {}
    if not data.get("name_cn"):
        return jsonify({"error": "中文名不能为空"}), 400
    conn = get_db()
    try:
        cur = conn.execute(
            """INSERT INTO species
               (name_cn,name_latin,family,genus,description,ref_image,is_user_added)
               VALUES (?,?,?,?,?,?,1)""",
            (data["name_cn"], data.get("name_latin"), data.get("family"),
             data.get("genus"), data.get("description"), data.get("ref_image")),
        )
        conn.commit()
        new_id = cur.lastrowid
        row = conn.execute("SELECT * FROM species WHERE id=?", (new_id,)).fetchone()
    except Exception as e:
        return jsonify({"error": f"保存失败：{e}"}), 400
    finally:
        conn.close()
    return jsonify(dict(row)), 201


@app.route("/api/species/<int:sid>", methods=["PUT"])
def update_species(sid):
    data = request.get_json(force=True) or {}
    fields = ["name_cn", "name_latin", "family", "genus", "description", "ref_image"]
    sets = [f"{k}=?" for k in fields if k in data]
    if not sets:
        return jsonify({"error": "没有可更新的字段"}), 400
    conn = get_db()
    try:
        conn.execute(
            f"UPDATE species SET {','.join(sets)} WHERE id=?",
            [data[k] for k in fields if k in data] + [sid],
        )
        conn.commit()
        row = conn.execute("SELECT * FROM species WHERE id=?", (sid,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return jsonify({"error": "鸟种不存在"}), 404
    return jsonify(dict(row))


@app.route("/api/species/<int:sid>", methods=["DELETE"])
def delete_species(sid):
    conn = get_db()
    try:
        used = conn.execute(
            "SELECT COUNT(*) FROM observations WHERE species_id=?", (sid,)
        ).fetchone()[0]
        if used:
            return jsonify({"error": f"该鸟种有 {used} 条观察记录，不能删除"}), 409
        conn.execute("DELETE FROM species WHERE id=?", (sid,))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"ok": True})


# ---------- 地点 ----------
@app.route("/api/locations", methods=["GET"])
def list_locations():
    conn = get_db()
    try:
        rows = conn.execute("SELECT * FROM locations ORDER BY name").fetchall()
    finally:
        conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/locations", methods=["POST"])
def add_location():
    data = request.get_json(force=True) or {}
    if not data.get("name"):
        return jsonify({"error": "地点名不能为空"}), 400
    conn = get_db()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO locations (name,latitude,longitude,type) VALUES (?,?,?,?)",
            (data["name"], data.get("latitude"), data.get("longitude"),
             data.get("type", "其他")),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM locations WHERE name=?", (data["name"],)
        ).fetchone()
    finally:
        conn.close()
    return jsonify(dict(row)), 201


# ---------- 识别（核心） ----------
@app.route("/api/recognize/status")
def recognize_status_api():
    """返回当前识别模式：clip（本地真实识别）/ mock（兜底），供前端显示。"""
    return jsonify(recognizer_v2.mode_info())


@app.route("/api/recognize", methods=["POST", "OPTIONS"])
def recognize_api():
    if request.method == "OPTIONS":
        return jsonify({"ok": True})
    data = request.get_json(force=True, silent=True) or {}
    image_path = data.get("image_path")
    if not image_path or not os.path.isfile(image_path):
        return jsonify({"error": "图片文件不存在，请重新选择"}), 400
    try:
        # 优先用 CLIP 真实识别；模型不可用时分模块内部已回退 mock
        candidates = recognizer_v2.recognize(image_path)
        mode = recognizer_v2.mode()
    except Exception as e:
        return jsonify({"error": f"识别失败：{e}"}), 500
    if not candidates:
        return jsonify({"error": "没有识别到鸟，请重拍或手动选种"}), 422
    return jsonify({"candidates": candidates, "mode": mode})


@app.route("/api/explain", methods=["POST"])
def explain_api():
    data = request.get_json(force=True) or {}
    try:
        sid = int(data.get("species_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "缺少有效的 species_id"}), 400
    text = llm.explain(sid, llm.history_hint(sid))
    return jsonify({"text": text})


# ---------- 观察记录 ----------
@app.route("/api/observations", methods=["GET"])
def list_observations():
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT o.*, s.name_cn AS species_name, l.name AS location_name
               FROM observations o
               LEFT JOIN species s ON s.id = o.species_id
               LEFT JOIN locations l ON l.id = o.location_id
               ORDER BY o.observed_at DESC"""
        ).fetchall()
    finally:
        conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/observations", methods=["POST"])
def add_observation():
    data = request.get_json(force=True) or {}
    if not data.get("species_id") or not data.get("observed_at"):
        return jsonify({"error": "鸟种和时间不能为空"}), 400
    conn = get_db()
    try:
        cur = conn.execute(
            """INSERT INTO observations
               (species_id,location_id,observed_at,photo_path,note,confidence,confirmed_by_human)
               VALUES (?,?,?,?,?,?,?)""",
            (data["species_id"], data.get("location_id"), data["observed_at"],
             data.get("photo_path"), data.get("note"), data.get("confidence"),
             1 if data.get("confirmed_by_human") else 0),
        )
        conn.commit()
        new_id = cur.lastrowid
        row = conn.execute(
            "SELECT * FROM observations WHERE id=?", (new_id,)
        ).fetchone()
    except Exception as e:
        return jsonify({"error": f"保存失败：{e}"}), 400
    finally:
        conn.close()
    return jsonify(dict(row)), 201


@app.route("/api/observations/<int:oid>", methods=["PUT"])
def update_observation(oid):
    data = request.get_json(force=True) or {}
    fields = ["species_id", "location_id", "observed_at", "photo_path", "note",
              "confidence", "confirmed_by_human"]
    sets = [f"{k}=?" for k in fields if k in data]
    if not sets:
        return jsonify({"error": "没有可更新的字段"}), 400
    conn = get_db()
    try:
        conn.execute(
            f"UPDATE observations SET {','.join(sets)} WHERE id=?",
            [data[k] for k in fields if k in data] + [oid],
        )
        conn.commit()
        row = conn.execute("SELECT * FROM observations WHERE id=?", (oid,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return jsonify({"error": "记录不存在"}), 404
    return jsonify(dict(row))


@app.route("/api/observations/<int:oid>", methods=["DELETE"])
def delete_observation(oid):
    conn = get_db()
    try:
        conn.execute("DELETE FROM observations WHERE id=?", (oid,))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"ok": True})


# ---------- 统计与地图 ----------
@app.route("/api/stats")
def stats():
    conn = get_db()
    try:
        total_obs = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        total_species = conn.execute("SELECT COUNT(DISTINCT species_id) FROM observations").fetchone()[0]
        by_family = conn.execute(
            """SELECT s.family AS family, COUNT(*) AS cnt
               FROM observations o JOIN species s ON s.id=o.species_id
               GROUP BY s.family ORDER BY cnt DESC"""
        ).fetchall()
        by_month = conn.execute(
            "SELECT substr(observed_at,1,7) AS month, COUNT(*) AS cnt "
            "FROM observations GROUP BY month ORDER BY month"
        ).fetchall()
        map_points = conn.execute(
            """SELECT l.name, l.latitude, l.longitude, COUNT(*) AS cnt
               FROM observations o JOIN locations l ON l.id=o.location_id
               GROUP BY l.id"""
        ).fetchall()
    finally:
        conn.close()
    return jsonify({
        "total_observations": total_obs,
        "total_species": total_species,
        "by_family": [dict(r) for r in by_family],
        "by_month": [dict(r) for r in by_month],
        "map_points": [dict(r) for r in map_points],
    })


# ==================== 功能做出深度：本地智能引擎 ====================

@app.route("/api/similar/<int:sid>")
def similar_api(sid):
    """相似种对比：本地多维特征相似度找出易混淆种并生成鉴别差异。"""
    return jsonify(intelligence.find_similar(sid, top_n=3))


@app.route("/api/review", methods=["POST"])
def review_api():
    """记录一次复习自评，SM-2 更新掌握度并算下次复习日期。"""
    data = request.get_json(force=True) or {}
    try:
        sid = int(data.get("species_id"))
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        return jsonify({"error": "需要 species_id 和 rating"}), 400
    if rating not in (0, 3, 5):
        return jsonify({"error": "rating 只能是 0(忘记)/3(模糊)/5(记得)"}), 400
    conn = get_db()
    try:
        exists = conn.execute("SELECT 1 FROM species WHERE id=?", (sid,)).fetchone()
    finally:
        conn.close()
    if not exists:
        return jsonify({"error": "鸟种不存在"}), 404
    result = intelligence.sm2_update(sid, rating)
    return jsonify({"ok": True, **result})


@app.route("/api/review/due")
def review_due_api():
    """按遗忘曲线排出该复习的鸟种（逾期久、掌握度低者优先）。"""
    return jsonify(intelligence.review_due(limit=20))


@app.route("/api/mastery")
def mastery_api():
    """所有有掌握度记录的鸟种，供名录页显示掌握度标签。"""
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT m.*, s.name_cn FROM mastery m
               JOIN species s ON s.id=m.species_id
               ORDER BY m.next_review"""
        ).fetchall()
    finally:
        conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/recommend")
def recommend_api():
    """「你可能见过的鸟」：基于用户画像的内容推荐。"""
    return jsonify(intelligence.recommend(limit=6))


@app.route("/api/timeline")
def timeline_api():
    """相册时间线 + 年鉴文案：按时间倒序的观察记录 + 本地生成的回顾。"""
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT o.*, s.name_cn AS species_name, l.name AS location_name
               FROM observations o
               JOIN species s ON s.id=o.species_id
               LEFT JOIN locations l ON l.id=o.location_id
               ORDER BY o.observed_at DESC"""
        ).fetchall()
    finally:
        conn.close()
    items = [dict(r) for r in rows]
    # 复用 stats 的逻辑生成年鉴文案
    conn = get_db()
    try:
        total_obs = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        total_species = conn.execute("SELECT COUNT(DISTINCT species_id) FROM observations").fetchone()[0]
        by_family = conn.execute(
            """SELECT s.family AS family, COUNT(*) AS cnt
               FROM observations o JOIN species s ON s.id=o.species_id
               GROUP BY s.family ORDER BY cnt DESC"""
        ).fetchall()
        by_month = conn.execute(
            "SELECT substr(observed_at,1,7) AS month, COUNT(*) AS cnt "
            "FROM observations GROUP BY month ORDER BY month"
        ).fetchall()
        map_points = conn.execute(
            """SELECT l.name, l.latitude, l.longitude, COUNT(*) AS cnt
               FROM observations o JOIN locations l ON l.id=o.location_id
               GROUP BY l.id"""
        ).fetchall()
    finally:
        conn.close()
    stats = {
        "total_observations": total_obs,
        "total_species": total_species,
        "by_family": [dict(r) for r in by_family],
        "by_month": [dict(r) for r in by_month],
        "map_points": [dict(r) for r in map_points],
    }
    # 按年月分组时间线
    timeline = {}
    for it in items:
        ym = (it["observed_at"] or "")[:7] or "未知时间"
        timeline.setdefault(ym, []).append(it)
    return jsonify({
        "items": items,
        "timeline": [{"month": k, "records": v} for k, v in sorted(timeline.items(), reverse=True)],
        "yearbook": intelligence.yearbook_text(stats),
        "stats": stats,
    })


@app.route("/api/export.csv")
def export_csv_api():
    """导出观察名录为 CSV 表格（UTF-8 BOM，Excel 直接打开不乱码）。"""
    conn = get_db()
    try:
        rows = conn.execute(
            """SELECT o.id, s.name_cn, s.name_latin, s.family,
                      l.name AS location, o.observed_at, o.note,
                      o.confidence, o.confirmed_by_human
               FROM observations o
               JOIN species s ON s.id = o.species_id
               LEFT JOIN locations l ON l.id = o.location_id
               ORDER BY o.observed_at DESC"""
        ).fetchall()
    finally:
        conn.close()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["编号", "中文名", "拉丁名", "科", "地点", "观察时间", "备注", "置信度", "人工确认"])
    for r in rows:
        writer.writerow([
            r["id"], r["name_cn"], r["name_latin"] or "", r["family"] or "",
            r["location"] or "", r["observed_at"], r["note"] or "",
            round(r["confidence"], 3) if r["confidence"] is not None else "",
            "是" if r["confirmed_by_human"] else "否",
        ])
    output = buf.getvalue()
    resp = Response("\ufeff" + output, mimetype="text/csv; charset=utf-8")
    resp.headers["Content-Disposition"] = "attachment; filename=birdjournal_export.csv"
    return resp


if __name__ == "__main__":
    init_db()
    # 总是跑 seed（幂等）：INSERT OR IGNORE 不重复，UPDATE 给旧库补全特征标签
    seed()
    print("BirdJournal API 启动：http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
