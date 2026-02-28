import sqlite3
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def format_price(price: int) -> str:
    """원 단위 정수를 '14억 5,000만' 형태로 변환."""
    if not price:
        return "0"
    억 = price // 100000000
    만 = (price % 100000000) // 10000
    if 억 and 만:
        return f"{억}억 {만:,}만"
    elif 억:
        return f"{억}억"
    else:
        return f"{만:,}만"


class PriceStorage:
    def __init__(self, db_path: str):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complex_no TEXT NOT NULL,
                article_no TEXT NOT NULL,
                complex_name TEXT,
                dong_name TEXT,
                deal_price INTEGER,
                supply_space REAL,
                exclusive_space REAL,
                space_name TEXT,
                floor_info TEXT,
                direction TEXT,
                description TEXT,
                confirm_date TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(complex_no, article_no, deal_price)
            );

            CREATE TABLE IF NOT EXISTS price_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complex_no TEXT NOT NULL,
                complex_name TEXT,
                min_price INTEGER,
                max_price INTEGER,
                article_count INTEGER,
                snapshot_at TEXT NOT NULL
            );
        """)
        self.conn.commit()

    def save_articles(self, complex_no: str, articles: list[dict]) -> dict:
        """매물 저장. 새 매물을 반환."""
        now = datetime.now().isoformat()
        new_articles = []
        for a in articles:
            try:
                self.conn.execute(
                    """INSERT INTO articles
                       (complex_no, article_no, complex_name, dong_name,
                        deal_price, supply_space, exclusive_space, space_name,
                        floor_info, direction, description, confirm_date, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (complex_no, a["articleNo"], a["complexName"], a["dongName"],
                     a["dealPrice"], a["supplySpace"], a["exclusiveSpace"],
                     a["supplySpaceName"], a["floorInfo"], a["direction"],
                     a["description"], a["confirmDate"], now),
                )
                new_articles.append(a)
            except sqlite3.IntegrityError:
                pass
        self.conn.commit()
        return {"new_articles": new_articles, "total": len(articles)}

    def save_snapshot(self, complex_no: str, complex_name: str, articles: list[dict]):
        """시세 스냅샷 저장."""
        now = datetime.now().isoformat()
        prices = [a["dealPrice"] for a in articles if a.get("dealPrice")]
        self.conn.execute(
            """INSERT INTO price_snapshots
               (complex_no, complex_name, min_price, max_price, article_count, snapshot_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (complex_no, complex_name,
             min(prices) if prices else 0,
             max(prices) if prices else 0,
             len(articles), now),
        )
        self.conn.commit()

    def get_last_snapshot(self, complex_no: str) -> dict | None:
        row = self.conn.execute(
            """SELECT * FROM price_snapshots
               WHERE complex_no = ? ORDER BY id DESC LIMIT 1""",
            (complex_no,),
        ).fetchone()
        return dict(row) if row else None

    def close(self):
        self.conn.close()
