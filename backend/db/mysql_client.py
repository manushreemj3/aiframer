"""
MySQL client - thin wrapper around mysql-connector-python.
Handles crop queries, document storage, and chat history.
"""

from __future__ import annotations
import mysql.connector
from mysql.connector import pooling
from typing import Any


class MySQLClient:
    def __init__(self, host: str, port: int, user: str, password: str, database: str):
        self._pool = pooling.MySQLConnectionPool(
            pool_name="crop_pool",
            pool_size=5,
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            autocommit=True,
        )

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict]:
        conn = self._pool.get_connection()
        try:
            cur = conn.cursor(dictionary=True)
            cur.execute(sql, params)
            return cur.fetchall()
        finally:
            conn.close()

    def execute(self, sql: str, params: tuple = ()) -> int:
        conn = self._pool.get_connection()
        try:
            cur = conn.cursor()
            cur.execute(sql, params)
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def close(self):
        pass

    # Crop queries

    def get_all_crops_as_text(self) -> list[dict]:
        rows = self.fetch_all("""
            SELECT crop, soil_ph_min, soil_ph_max, soil_type,
                   humidity_min, humidity_max, temp_min_c, temp_max_c,
                   rainfall_mm, season, notes
            FROM crops
        """)
        return rows

    def query_crops_by_ph(self, ph_min: float, ph_max: float) -> list[dict]:
        return self.fetch_all("""
            SELECT * FROM crops
            WHERE soil_ph_min <= %s AND soil_ph_max >= %s
            ORDER BY crop
        """, (ph_max, ph_min))

    def query_crops_by_conditions(
        self,
        ph_min: float | None = None,
        ph_max: float | None = None,
        humidity: float | None = None,
        temp: float | None = None,
        season: str | None = None,
    ) -> list[dict]:
        clauses = []
        params: list[Any] = []

        if ph_min is not None and ph_max is not None:
            clauses.append("soil_ph_min <= %s AND soil_ph_max >= %s")
            params += [ph_max, ph_min]
        if humidity is not None:
            clauses.append("humidity_min <= %s AND humidity_max >= %s")
            params += [humidity, humidity]
        if temp is not None:
            clauses.append("temp_min_c <= %s AND temp_max_c >= %s")
            params += [temp, temp]
        if season:
            clauses.append("(season = %s OR season = 'Annual')")
            params.append(season)

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return self.fetch_all(f"SELECT * FROM crops {where} ORDER BY crop", tuple(params))

    # Document storage

    def save_document(self, title: str, source: str, content: str, doc_type: str) -> int:
        return self.execute(
            "INSERT INTO documents (title, source, content, doc_type) VALUES (%s, %s, %s, %s)",
            (title, source, content, doc_type),
        )

    def get_all_documents(self) -> list[dict]:
        return self.fetch_all("SELECT id, title, source, content FROM documents")

    # Chat history

    def save_chat(self, session_id: str, role: str, message: str):
        self.execute(
            "INSERT INTO chat_history (session_id, role, message) VALUES (%s, %s, %s)",
            (session_id, role, message),
        )

    def get_chat_history(self, session_id: str, limit: int = 20) -> list[dict]:
        return self.fetch_all(
            "SELECT role, message, created_at FROM chat_history "
            "WHERE session_id = %s ORDER BY created_at DESC LIMIT %s",
            (session_id, limit),
        )
