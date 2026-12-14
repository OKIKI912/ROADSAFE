import sqlite3
from pathlib import Path
from contextlib import contextmanager


class Database:
    def __init__(self):
        self.db_path = Path(__file__).parent.parent / "data" / "roadsafe.db"

    def connect(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def session(self):
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self):
        with self.session() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS accidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    state TEXT NOT NULL,
                    lga TEXT,
                    accident_date TEXT NOT NULL,
                    accident_time TEXT,
                    road_location TEXT,
                    accident_type TEXT,
                    cause TEXT,
                    weather TEXT,
                    vehicle_type TEXT,
                    fatalities INTEGER DEFAULT 0 CHECK(fatalities >= 0),
                    injuries INTEGER DEFAULT 0 CHECK(injuries >= 0),
                    latitude REAL,
                    longitude REAL,
                    data_source TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_accident_state
                ON accidents(state)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_accident_date
                ON accidents(accident_date)
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS quarterly_state_statistics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    quarter TEXT NOT NULL,
                    state TEXT NOT NULL,
                    fatal_crashes INTEGER NOT NULL DEFAULT 0,
                    serious_crashes INTEGER NOT NULL DEFAULT 0,
                    minor_crashes INTEGER NOT NULL DEFAULT 0,
                    total_cases INTEGER NOT NULL DEFAULT 0,
                    number_injured INTEGER NOT NULL DEFAULT 0,
                    number_killed INTEGER NOT NULL DEFAULT 0,
                    total_casualty INTEGER NOT NULL DEFAULT 0,
                    people_involved INTEGER NOT NULL DEFAULT 0,
                    data_source TEXT NOT NULL,
                    UNIQUE(quarter, state)
                )
            """)

    def get_all_accidents(self):
        with self.session() as conn:
            return conn.execute(
                "SELECT * FROM accidents ORDER BY accident_date DESC"
            ).fetchall()


if __name__ == "__main__":
    database = Database()
    database.initialize()
    print("ROADSAFE database initialized successfully!")
