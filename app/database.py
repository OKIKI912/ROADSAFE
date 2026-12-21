import os
import re
import sqlite3
import ssl
from pathlib import Path
from contextlib import contextmanager
from collections.abc import Mapping

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool


class CompatRow(Mapping):
    """Row supporting both SQLite-style indexing and dictionary access."""

    def __init__(self, row):
        self._data = dict(row._mapping)

    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self._data.values())[key]
        return self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)

    def keys(self):
        return self._data.keys()


class CompatResult:
    def __init__(self, result):
        self.result = result

    def fetchone(self):
        row = self.result.fetchone()
        return CompatRow(row) if row is not None else None

    def fetchall(self):
        return [CompatRow(row) for row in self.result.fetchall()]


class CompatConnection:
    """Preserves the existing SQLite-like query interface."""

    def __init__(self, connection):
        self.connection = connection

    @staticmethod
    def _convert(sql, params):
        if isinstance(params, dict):
            return text(sql), params

        values = tuple(params or ())
        index = 0

        def replace(_match):
            nonlocal index
            name = f"p{index}"
            index += 1
            return f":{name}"

        converted = re.sub(r"\?", replace, sql)

        if index != len(values):
            raise ValueError(
                f"SQL parameter mismatch: expected {index}, received {len(values)}"
            )

        return text(converted), {
            f"p{i}": value for i, value in enumerate(values)
        }

    def execute(self, sql, params=()):
        statement, values = self._convert(sql, params)
        return CompatResult(self.connection.execute(statement, values))

    def executemany(self, sql, parameter_sets):
        parameter_sets = list(parameter_sets)
        if not parameter_sets:
            return CompatResult(self.connection.execute(text("SELECT 1 WHERE 1=0")))

        statement, _ = self._convert(sql, parameter_sets[0])
        converted_sets = [
            self._convert(sql, params)[1] for params in parameter_sets
        ]
        return CompatResult(
            self.connection.execute(statement, converted_sets)
        )


class Database:
    def __init__(self):
        self._default_path = (
            Path(__file__).parent.parent / "data" / "roadsafe.db"
        )
        self._db_path = self._default_path
        self._force_sqlite = False
        self._engine = None
        self._engine_url = None

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        self._db_path = Path(value)
        self._force_sqlite = True
        self._dispose_engine()

    def _dispose_engine(self):
        if self._engine is not None:
            self._engine.dispose()
        self._engine = None
        self._engine_url = None

    def _get_engine(self):
        database_url = (
            None if self._force_sqlite
            else os.environ.get("DATABASE_URL")
        )

        if database_url:
            parsed_url = make_url(database_url)

            if parsed_url.drivername in ("postgres", "postgresql"):
                parsed_url = parsed_url.set(
                    drivername="postgresql+pg8000"
                )

            query = dict(parsed_url.query)
            query.pop("sslmode", None)
            parsed_url = parsed_url.set(query=query)

            engine_key = parsed_url.render_as_string(
                hide_password=False
            )

            if self._engine is None or self._engine_url != engine_key:
                self._dispose_engine()

                connect_args = {}

                if parsed_url.drivername == "postgresql+pg8000":
                    certificate = (
                        Path(__file__).resolve().parent.parent
                        / "certs"
                        / "prod-ca-2021.crt"
                    )

                    if not certificate.is_file():
                        raise FileNotFoundError(
                            f"Supabase SSL certificate not found: {certificate}"
                        )

                    connect_args["ssl_context"] = ssl.create_default_context(
                        cafile=str(certificate)
                    )

                self._engine = create_engine(
                    parsed_url,
                    pool_pre_ping=True,
                    connect_args=connect_args,
                )

                self._engine_url = engine_key

            return self._engine

        sqlite_url = f"sqlite:///{self._db_path}"

        if self._engine is None or self._engine_url != sqlite_url:
            self._dispose_engine()
            self._db_path.parent.mkdir(parents=True, exist_ok=True)

            self._engine = create_engine(
                sqlite_url,
                connect_args={"check_same_thread": False},
                poolclass=NullPool,
            )

            self._engine_url = sqlite_url

        return self._engine

    @contextmanager
    def session(self):
        engine = self._get_engine()

        with engine.begin() as connection:
            yield CompatConnection(connection)

    def connect(self):
        return self._get_engine().connect()

    def initialize(self):
        engine = self._get_engine()
        is_postgres = engine.dialect.name == "postgresql"

        if is_postgres:
            id_column = "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"
            real_type = "DOUBLE PRECISION"
            created_type = "TIMESTAMP"
        else:
            id_column = "INTEGER PRIMARY KEY AUTOINCREMENT"
            real_type = "REAL"
            created_type = "TEXT"

        with self.session() as conn:
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS accidents (
                    id {id_column},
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
                    latitude {real_type},
                    longitude {real_type},
                    data_source TEXT NOT NULL,
                    created_at {created_type} DEFAULT CURRENT_TIMESTAMP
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

            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS quarterly_state_statistics (
                    id {id_column},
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

    def read_dataframe(self, query, params=()):
        """Read SQL results into a pandas DataFrame using a managed connection."""
        import pandas as pd

        engine = self._get_engine()
        statement, values = CompatConnection._convert(query, params)

        with engine.connect() as connection:
            return pd.read_sql_query(
                statement,
                connection,
                params=values
            )

    def get_all_accidents(self):
        with self.session() as conn:
            return conn.execute(
                "SELECT * FROM accidents ORDER BY accident_date DESC"
            ).fetchall()


if __name__ == "__main__":
    database = Database()
    database.initialize()
    print("ROADSAFE database initialized successfully!")
