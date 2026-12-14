"""
冒烟测试：验证最小闭环「识别 -> 确认 -> 入册 -> 名录 -> 统计 -> 删除」。
运行前确保后端已启动：python3 backend/app.py
运行：python3 tests/smoke_test.py
"""
import json
import os
import sys
import tempfile
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:5000"


def call(path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def main():
    ok = 0
    fail = 0

    def check(name, cond, extra=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  [PASS] {name}")
        else:
            fail += 1
            print(f"  [FAIL] {name} {extra}")

    print("1) 健康检查")
    code, data = call("/api/health")
    check("health 200", code == 200 and data.get("ok"), str(data))

    print("2) 鸟种库有示例数据")
    code, species = call("/api/species")
    check("鸟种 >= 30", code == 200 and len(species) >= 30, f"实际 {len(species) if code==200 else code}")

    print("3) 地点新增与列表")
    code, loc = call("/api/locations", "POST", {"name": "测试公园", "type": "公园",
                                                 "latitude": 22.5, "longitude": 114.0})
    check("新增地点", code == 201, str(loc))
    loc_id = loc.get("id")

    print("4) 选图识别（CLIP 本地模型）")
    # 用项目自带的真实翠鸟照片验证识别准确性
    bird_img = os.path.join(os.path.dirname(__file__), "images", "bird_generic.jpg")
    img = bird_img if os.path.isfile(bird_img) else None
    is_temp = img is None
    if is_temp:
        fd, img = tempfile.mkstemp(suffix=".jpg")
        with os.fdopen(fd, "wb") as f:
            f.write(b"fake image bytes")
    code, rec = call("/api/recognize", "POST", {"image_path": img})
    check("识别返回候选", code == 200 and len(rec.get("candidates", [])) >= 1, str(rec)[:200])
    candidates = rec.get("candidates", [])
    first = candidates[0]["species_id"] if candidates else None
    # 若用的是真实翠鸟图，验证识别准确且为真实模式
    if bird_img == img:
        check("识别为普通翠鸟", code == 200 and candidates[0]["name_cn"] == "普通翠鸟", str(rec)[:200])
        check("使用本地AI模式", code == 200 and rec.get("mode") == "clip", str(rec)[:200])
    print("   （识别模式：{}）".format(rec.get("mode", "?") if code == 200 else "error"))

    print("5) 鉴别说明（本地兜底）")
    code, ex = call("/api/explain", "POST", {"species_id": first})
    check("有说明文字", code == 200 and len(ex.get("text", "")) > 5, str(ex))

    print("6) 确认入册")
    code, obs = call("/api/observations", "POST", {
        "species_id": first, "observed_at": "2026-12-14T10:00",
        "location_id": loc_id, "note": "冒烟测试记录", "confidence": 0.86,
        "confirmed_by_human": 1,
    })
    check("写入观察记录", code == 201, str(obs))
    obs_id = obs.get("id")

    print("7) 名录可见")
    code, obs_list = call("/api/observations")
    check("记录可列出", code == 200 and any(o["id"] == obs_id for o in obs_list), str(obs_list)[:200])

    print("8) 统计更新")
    code, st = call("/api/stats")
    check("统计有数据", code == 200 and st.get("total_observations", 0) >= 1, str(st))

    print("9) 编辑记录")
    code, edited = call(f"/api/observations/{obs_id}", "PUT", {"note": "已修改备注"})
    check("编辑成功", code == 200 and edited.get("note") == "已修改备注", str(edited))

    print("10) 删除记录")
    code, d = call(f"/api/observations/{obs_id}", "DELETE")
    check("删除成功", code == 200 and d.get("ok"), str(d))

    print("11) 相似种对比（本地推理引擎）")
    code, sim = call("/api/similar/2")  # 喜鹊
    check("返回易混淆种", code == 200 and len(sim) >= 1, str(sim)[:200])
    check("相似种同科优先", code == 200 and any(s["family"] == "鸦科" for s in sim), str(sim)[:200])

    print("12) 复习自评（SM-2 遗忘曲线）")
    code, rv = call("/api/review", "POST", {"species_id": first, "rating": 5})
    check("自评成功", code == 200 and rv.get("ok") and "next_review" in rv, str(rv))
    code, due = call("/api/review/due")
    check("复习清单可列出", code == 200 and isinstance(due, list), str(due)[:100])

    print("13) 掌握度")
    code, mastery = call("/api/mastery")
    check("掌握度有记录", code == 200 and len(mastery) >= 1, str(mastery)[:100])

    print("14) 推荐（内容推荐）")
    code, rec = call("/api/recommend")
    check("推荐结果可列出", code == 200 and isinstance(rec, list), str(rec)[:100])

    print("15) 年鉴（时间线 + 智能文案）")
    code, yb = call("/api/timeline")
    check("年鉴有文案和时间线", code == 200 and yb.get("yearbook") and "timeline" in yb, str(yb)[:150])

    if is_temp:
        os.unlink(img)
    print(f"\n结果：{ok} 通过 / {fail} 失败")
    sys.exit(0 if fail == 0 else 1)


if __name__ == "__main__":
    main()
