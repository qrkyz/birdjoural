# 观鸟手账 BirdJournal

> 《数智编程技术基础及应用》个人标志性成果 · v0.4.0（交付版）
> 作者：左雨彤 ｜ 学号：1025007532

拍一张鸟的照片 → **本地 CLIP 模型真实识别鸟种** → 确认入册 → 攒成名录、复习计划、相似种鉴别、观鸟年鉴。

## 一、这是什么（当前进度）

v0.4.0 完成全部交付形态：**真实识别 + 四大深度功能 + 离线地图 + CSV 导出 + 安装包 + 演示视频 + 作品说明文档**。
整个应用的 AI 能力全部在本地实现，无需任何外部 API key、断网可跑——「AI 不可替代」贯穿主流程。

### v0.4.0 交付物
- **安装包**：`dist/installer/BirdJournal-0.4.0.AppImage`（Linux，127MB，内含 PyInstaller 打包的独立后端）
- **演示视频草稿**：`docs/观鸟手账_演示视频草稿.mp4`（107 秒，含失败场景，配字幕；本人配音见分镜脚本）
- **作品说明文档**：`/workspace/观鸟手账_作品说明文档.docx`（十章 + 附录，已按真实实现回填）
- **分镜脚本**：`docs/演示视频分镜.md`

### v0.4.0 新增功能
- **离线中国地图**：GeoJSON 转 SVG 路径，按经纬度投影标点，完全离线，不依赖在线地图服务
- **名录导出 CSV**：UTF-8 BOM，Excel 打开不乱码
- **失败场景**：无鸟/模糊图置信度低于阈值时，明确提示"没有识别到鸟，请重拍"，不乱认
- **安装包打包**：PyInstaller（后端）+ electron-builder（AppImage），双击可运行

### 真实图像识别（v0.3.0 起）
- 用 `OFA-Sys/chinese-clip-vit-base-patch16`（1.88 亿参数）做零样本图文匹配
- 把 30 种鸟的「中文名 + 科属 + 颜色 + 鉴别要点」写成文本 prompt，与照片在语义空间比对
- 实测：真实普通翠鸟照片 → 识别为「普通翠鸟」，置信度 **99.75%**
- 单例加载 + 文本特征预计算缓存，单次识别约 0.17 秒（CPU）
- 模型加载失败或安装包未带 torch 时自动回退 mock，演示永不崩溃
- 为什么不用 MobileNet：ImageNet 只有几种笼统的鸟，认不出麻雀/白头鹎这类中国常见鸟；CLIP 用文字引导无需训练图

### 已搭好的部分

**基础闭环**
- Electron 桌面壳（7 个页面）+ Python 后端 + SQLite
- 三张主表（species / locations / observations）+ 两张智能表（mastery / review_log）
- 30 种国内常见鸟示例数据，含多维特征标签（体型/颜色/栖息地/行为/叫声）
- 识别模块（**CLIP 本地真实识别**，mock 仅作兜底）、鉴别说明（本地兜底）

**四大深度功能（本地智能引擎驱动）**
- 🧠 **复习中心**：SM-2 遗忘曲线，按「逾期天数 × 掌握度」动态排复习优先级，自评后自动算下次复习日
- ✨ **发现相似种**：多维特征相似度（同科加权 + 罕见色 IDF + 加权 Jaccard），找出易混淆种并生成鉴别对比
- 💡 **你可能见过的鸟**：基于用户画像（科属/颜色/栖息地偏好）的内容推荐
- 📖 **观鸟年鉴**：时间线回顾 + 本地生成的自然语言年度文案

**本地智能推理引擎（`backend/intelligence.py`）**
- 多维特征相似度 · SM-2 遗忘曲线 · 内容推荐 · 结构化文案生成
- **拿掉这个引擎，四大功能全部失效**——这就是「AI 不可替代」的证明

**验证**：冒烟测试 **19 项全过**（含真实翠鸟识别 + 本地 AI 模式校验）；前端七页面无头浏览器渲染验证通过。

### 还没做（后续迭代）
- ⬜ 大模型个性化鉴别说明（留了接口位；当前本地模板可演示）
- ⬜ 更多鸟种扩展（当前 30 种，识别 prompt 由数据库特征自动生成，加种即可识别）
- ⬜ Windows / macOS 安装包（当前在 Linux 环境产出 AppImage；打包配置已就绪，换平台执行 `npm run dist` 即可）

### 安装包说明（重要）
`BirdJournal-0.4.0.AppImage` 已在 Linux 环境验证可运行（解包 + 内嵌后端启动 + health 接口通过）。
**说明**：安装包内嵌 PyInstaller 打好的独立后端，但它**不含 torch/CLIP 模型**（体积过大）。
- 开箱即用：识别走演示模式（mock），其余所有功能（名录/复习/相似种/推荐/年鉴/地图/导出）完全正常。
- 启用真实识别：在目标机器安装 `torch transformers Pillow` 并下载模型（见第六节），重启即自动切换为 CLIP 真实识别。

## 二、怎么跑起来

### 方式 A：只跑后端（最快验证）
```bash
cd backend
python3.11 app.py          # Windows 用 python app.py
```
访问 `http://127.0.0.1:5000/api/health` 应返回 `{"ok": true}`。
首次启动自动建库并灌入 30 种鸟 + 6 条演示观察 + 复习演示数据。

### 方式 B：跑完整桌面应用
```bash
npm install                # 首次，需联网
npm start                  # 自动拉起 Python 后端
```
> 前提：Python 3.10+ 且 `python3`（Windows 为 `python`）在 PATH 中。
> Linux 以 root 运行若报 sandbox 错误，在 `main.js` 加 `app.commandLine.appendSwitch('no-sandbox')`。

### 方式 C：浏览器看界面（本次已验证）
```bash
cd renderer && python3.11 -m http.server 8080
```
然后访问 `http://127.0.0.1:8080/index.html`（需后端同时运行）。
支持深链接：`#timeline` 直达年鉴、`#review` 直达复习中心。

### 方式 D：直接用安装包（已打包验证）
```bash
chmod +x dist/installer/BirdJournal-0.4.0.AppImage
./dist/installer/BirdJournal-0.4.0.AppImage
```
> AppImage 无需安装，双击或命令行即可运行；内含独立后端，无需本机 Python。

### 重新打包
```bash
# ① 打包后端（需带 shared library 的 Python，如系统 python3）
cd backend && /usr/bin/python3 -m PyInstaller backend.spec \
  --distpath ../dist/backend --workpath ../build/backend --noconfirm
# ② 打包桌面安装包
cd .. && npx electron-builder --linux AppImage --publish never
```

### 跑冒烟测试
```bash
python3.11 tests/smoke_test.py    # 19 项
```

## 三、目录结构
```
birdjournal/
├── main.js / preload.js / package.json   # Electron 壳
├── renderer/
│   ├── index.html        # 七个页面：名录/识别/复习/相似种/统计/年鉴/管理
│   ├── styles.css
│   └── app.js            # 调 API + 深链接路由
├── backend/
│   ├── app.py            # Flask 路由（全部 API）
│   ├── database.py       # 建表 + 迁移（5 张表）
│   ├── seed.py           # 30 种鸟 + 多维特征标签
│   ├── intelligence.py   # ★ 本地智能推理引擎（四大功能的大脑）
│   ├── recognizer_v2.py  # ★ 识别：ChineseCLIP 零样本真实识别
│   ├── recognizer.py     # 识别兜底：mock（模型不可用时）
│   ├── llm.py            # 鉴别说明：本地模板 / 大模型接口位
│   └── requirements.txt
│   ├── china_map.js      # 离线中国地图 SVG 路径数据
│   └── assets/screenshots # 真实运行截图（文档引用）
├── backend/
│   └── backend.spec      # PyInstaller 打包配置
├── assets/
│   ├── icon.png          # 应用图标
│   ├── china_geo.json    # 中国 GeoJSON 原始数据
│   └── screenshots/      # 六张真实界面截图
├── docs/
│   ├── 演示视频分镜.md   # 3 分钟视频脚本
│   ├── make_video.py     # 视频草稿生成脚本
│   └── 观鸟手账_演示视频草稿.mp4
├── data/birdjournal.db   # 本地数据库（首次启动生成，含演示数据）
├── dist/
│   ├── backend/          # PyInstaller 打包的独立后端
│   └── installer/BirdJournal-0.4.0.AppImage  # 安装包
├── tests/images/         # 真实鸟类测试图（翠鸟等）
├── tests/smoke_test.py   # 19 项冒烟测试
└── README.md
```

## 四、数据表设计（5 张表）

| 表 | 关键字段 | 说明 |
|---|---|---|
| `species` | 中文名、拉丁名、科、属、特征、**size/colors/habitat/behavior/call** | 鸟种库 + 推理特征 |
| `locations` | 名称、经纬度、类型 | 观察地点 |
| `observations` | 鸟种FK、地点FK、时间、照片、备注、置信度 | 核心记录 |
| `mastery` | 鸟种FK、重复次数、难度系数、间隔、下次复习、正确/练习次数 | SM-2 掌握度 |
| `review_log` | 鸟种FK、复习时间、评分、是否记得 | 复习留痕 |

## 五、AI 决策边界（写进作品说明文档用）

- **算法决定**：特征相似度分数、同科加权、遗忘曲线间隔、推荐排序、对比/年鉴文案骨架
- **代码决定**：相似度阈值、top-N 截取、日期计算、异常回退
- **人决定**：确认鸟种、复习自评（记得/模糊/忘记）、是否采纳推荐
- **何时结束**：记录入册并更新名录即结束；复习自评后算出下次日期即结束
- **不可替代性自检**：拿掉 `intelligence.py`，相似种对比变空、复习无排期、推荐失效、年鉴无文案——效果明显下降 ✓

## 六、模型依赖与首次运行
识别用的 ChineseCLIP 模型（约 600MB）**已下载到本地缓存**（`~/.cache/huggingface`）。
换机器时需联网下载一次：
```bash
HF_ENDPOINT=https://hf-mirror.com python3 -c "
from transformers import ChineseCLIPModel, ChineseCLIPProcessor
ChineseCLIPModel.from_pretrained('OFA-Sys/chinese-clip-vit-base-patch16')
ChineseCLIPProcessor.from_pretrained('OFA-Sys/chinese-clip-vit-base-patch16')"
```
依赖：`torch>=2.0`、`transformers>=4.30`、`Pillow`（见 `backend/requirements.txt`）。
无模型时自动回退 mock 模式，功能不崩、仍可演示。

## 七、Git 迭代记录
- `v0.1.0` 骨架：Electron+Flask+SQLite，识别闭环跑通
- `v0.2.0` 功能深化：本地智能引擎 + 四大深度功能
- `v0.3.0` 真实识别：ChineseCLIP 零样本识别
- `v0.4.0` 交付：离线地图 + CSV 导出 + 安装包 + 演示视频 + 说明文档回填（当前）
