"""
自动生成《观鸟手账》演示视频草稿（画面 + 中文字幕卡）。
正式提交时请本人按《演示视频分镜.md》配音替换/叠加音轨。

依赖：PIL（生成字幕卡）、ffmpeg（合成视频）。
运行：python3 docs/make_video.py
"""
import os
import subprocess
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "docs", "_video_tmp")
OUT = os.path.join(ROOT, "docs", "观鸟手账_演示视频草稿.mp4")
os.makedirs(TMP, exist_ok=True)

FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
W, H = 1280, 720

# 场景：(截图路径 or None, 字幕标题, 字幕正文, 时长秒)
SCENES = [
    (None, "观鸟手账", "拍一张鸟的照片 · 本地 AI 识别 · 沉淀成个人名录与年鉴\n数智编程技术基础及应用 · 个人标志性成果", 6),
    ("screenshots/01_名录.png", "01 名录总览", "按科属整理的个人鸟种名录\n红色徽章提示待复习数量，新用户有空状态引导", 11),
    ("screenshots/02_识别页.png", "02 拍照识别（核心）", "选一张照片，点击「本地 AI 模型」识别\nChineseCLIP 零样本图文匹配，无需联网、无需 API key", 13),
    (None, "03 识别结果", "普通翠鸟照片 → 识别为普通翠鸟，置信度 99.75%\n低置信度或无鸟时提示重拍，不崩溃、不乱认", 10),
    ("screenshots/02_识别页.png", "04 失败场景（硬性要求）", "上传模糊 / 无鸟照片\n应用明确提示「没有识别到鸟，请重拍或手动选种」", 11),
    ("screenshots/03_年鉴.png", "05 观鸟年鉴", "本地生成的年度回顾文案 + 观察时间线\n把零散记录变成可回顾的故事", 12),
    ("screenshots/04_统计地图.png", "06 统计与分布地图", "科属分布统计 + 离线中国地图标点\n按经纬度投影，标记大小随观察次数变化", 12),
    (None, "07 四大深度功能", "复习中心：SM-2 遗忘曲线动态排期\n相似种对比：多维特征相似度\n个性化推荐：用户画像匹配\n名录导出：CSV 表格", 13),
    (None, "技术亮点", "全部 AI 能力本地实现：识别 / 相似度 / 复习 / 推荐\n5 张 SQLite 表 · 离线地图 · 断网可跑\n19 项自动化测试全过 · Git 四轮迭代留痕", 13),
    (None, "观鸟手账", "源码 · 安装包 · 作品说明文档 · 演示视频\n谢谢观看", 6),
]

# 总时长约 97 秒，控制在 3 分钟内


def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_PATH, size)


def make_title_card(title, subtitle, path):
    img = Image.new("RGB", (W, H), (28, 52, 40))
    d = ImageDraw.Draw(img)
    # 顶部装饰线
    d.rectangle([0, 0, W, 8], fill=(47, 125, 84))
    # 标题
    f_title = font(60, bold=True)
    f_sub = font(28)
    tb = d.textbbox((0, 0), title, font=f_title)
    d.text(((W - (tb[2] - tb[0])) / 2, H / 2 - 110), title, font=f_title, fill=(255, 255, 255))
    # 副标题（支持多行）
    lines = subtitle.split("\n")
    y = H / 2 + 10
    for line in lines:
        lb = d.textbbox((0, 0), line, font=f_sub)
        d.text(((W - (lb[2] - lb[0])) / 2, y), line, font=f_sub, fill=(200, 220, 208))
        y += 48
    img.save(path)


def make_caption_overlay(shot_path, title, subtitle, path):
    """在截图下方叠加一条字幕带。"""
    img = Image.open(shot_path).convert("RGB")
    # 缩放到 1280x720（保持比例，居中）
    img.thumbnail((W, H - 90))
    canvas = Image.new("RGB", (W, H), (245, 247, 244))
    canvas.paste(img, ((W - img.width) // 2, 0))
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, H - 90, W, H], fill=(28, 52, 40))
    f_title = font(30, bold=True)
    f_sub = font(20)
    d.text((30, H - 82), title, font=f_title, fill=(255, 255, 255))
    first = subtitle.split("\n")[0]
    d.text((30, H - 44), first, font=f_sub, fill=(200, 220, 208))
    canvas.save(path)


def main():
    segments = []
    for i, (shot, title, subtitle, dur) in enumerate(SCENES):
        img_path = os.path.join(TMP, f"frame_{i:02d}.png")
        if shot is None:
            make_title_card(title, subtitle, img_path)
        else:
            # shot 相对项目根 assets/screenshots/
            full_shot = os.path.join(ROOT, "assets", "screenshots", os.path.basename(shot)) \
                if shot.startswith("screenshots/") else shot
            if not os.path.exists(full_shot):
                full_shot = os.path.join(ROOT, shot)
            make_caption_overlay(full_shot, title, subtitle, img_path)

        seg_path = os.path.join(TMP, f"seg_{i:02d}.mp4")
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", img_path,
            "-t", str(dur), "-r", "24",
            "-vf", f"scale={W}:{H},format=yuv420p",
            "-c:v", "libopenh264", "-b:v", "1.8M",
            seg_path,
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        segments.append(seg_path)
        print(f"场景 {i+1}/{len(SCENES)}: {title} ({dur}s)")

    # concat
    list_file = os.path.join(TMP, "list.txt")
    with open(list_file, "w", encoding="utf-8") as f:
        for seg in segments:
            f.write(f"file '{seg}'\n")

    cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
        "-c", "copy", OUT,
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    size_mb = os.path.getsize(OUT) / 1024 / 1024
    print(f"\n视频草稿生成完成：{OUT} ({size_mb:.1f} MB)")
    print("注意：此为无音轨字幕版草稿，正式提交请按分镜脚本本人配音。")


if __name__ == "__main__":
    main()
