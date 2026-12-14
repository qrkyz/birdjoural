# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：Flask 后端 + 本地智能引擎。
CLIP/torch 不打入包内（体积过大），运行时按需加载；未安装则自动回退 mock 模式。
"""
import os

block_cipher = None

BACKEND_DIR = os.path.dirname(os.path.abspath(SPEC))

a = Analysis(
    ['app.py'],
    pathex=[BACKEND_DIR],
    binaries=[],
    datas=[
        # 示例数据与地图数据随包携带
        (os.path.join(BACKEND_DIR, 'seed.py'), '.'),
    ],
    hiddenimports=[
        'flask', 'werkzeug', 'jinja2', 'itsdangerous', 'click', 'blinker',
        'recognizer', 'recognizer_v2', 'llm', 'intelligence', 'database', 'seed',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 排除体积大且与后端无关的库（注意：不能排除 http.server，werkzeug 依赖它）
        # torch/transformers 为可选增强，运行时按需加载，不打入安装包以控制体积
        'matplotlib', 'pandas', 'cv2', 'scipy', 'torch', 'transformers',
        'tkinter', 'unittest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='birdjournal-backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # 无控制台窗口，作为后台服务运行
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, upx_exclude=[],
    name='birdjournal-backend',
)
