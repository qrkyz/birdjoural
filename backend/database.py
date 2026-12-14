"""
数据库层：SQLite 连接与建表。
表：species / locations / observations / mastery / review_log
所有 SQL 集中在这里，方便答辩时讲清楚数据设计。
"""
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "birdjournal.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS species (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name_cn       TEXT NOT NULL UNIQUE,
    name_latin    TEXT,
    family        TEXT,
    genus         TEXT,
    description   TEXT,
    ref_image     TEXT,
    is_user_added INTEGER DEFAULT 0,
    size          INTEGER DEFAULT 3,     -- 体型 1极小 2小 3中 4大 5极大
    colors        TEXT,                   -- 颜色标签，逗号分隔
    habitat       TEXT,                   -- 栖息地标签
    behavior      TEXT,                   -- 行为标签
    call          TEXT,                   -- 叫声标签
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS locations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    latitude   REAL,
    longitude  REAL,
    type       TEXT DEFAULT '其他',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(name, latitude, longitude)
);

CREATE TABLE IF NOT EXISTS observations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    species_id        INTEGER NOT NULL REFERENCES species(id) ON DELETE RESTRICT,
    location_id       INTEGER REFERENCES locations(id) ON DELETE SET NULL,
    observed_at       TEXT NOT NULL,
    photo_path        TEXT,
    note              TEXT,
    confidence        REAL,
    confirmed_by_human INTEGER DEFAULT 0,
    created_at        TEXT DEFAULT CURRENT_TIMESTAMP
);

-- 掌握度表：SM-2 遗忘曲线状态，驱动复习优先级
CREATE TABLE IF NOT EXISTS mastery (
    species_id    INTEGER PRIMARY KEY REFERENCES species(id) ON DELETE CASCADE,
    repetitions   INTEGER DEFAULT 0,      -- 连续答对次数
    ease_factor   REAL DEFAULT 2.5,        -- 难度系数（越大间隔越长）
    interval_days INTEGER DEFAULT 0,       -- 当前复习间隔
    next_review   TEXT,                    -- 下次复习日期 YYYY-MM-DD
    correct_count INTEGER DEFAULT 0,       -- 累计认对次数
    practice_count INTEGER DEFAULT 0,      -- 累计练习次数
    last_reviewed TEXT
);

-- 复习记录表：每次自测的结果留痕
CREATE TABLE IF NOT EXISTS review_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    species_id  INTEGER NOT NULL REFERENCES species(id) ON DELETE CASCADE,
    reviewed_at TEXT NOT NULL,
    rating      INTEGER,                   -- 0忘记 3模糊 5记得
    remembered  INTEGER
);

CREATE INDEX IF NOT EXISTS idx_observations_species ON observations(species_id);
CREATE INDEX IF NOT EXISTS idx_observations_location ON observations(location_id);
CREATE INDEX IF NOT EXISTS idx_review_log_species ON review_log(species_id);
"""

# 老数据库升级用：给已存在的 species 表补列
SPECIES_NEW_COLUMNS = {
    "size": "INTEGER DEFAULT 3",
    "colors": "TEXT",
    "habitat": "TEXT",
    "behavior": "TEXT",
    "call": "TEXT",
}


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_db()
    try:
        conn.executescript(SCHEMA)
        # 迁移：骨架阶段建的旧表可能缺列，补上
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(species)")}
        for name, ddl in SPECIES_NEW_COLUMNS.items():
            if name not in cols:
                conn.execute(f"ALTER TABLE species ADD COLUMN {name} {ddl}")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"数据库已初始化：{DB_PATH}")
