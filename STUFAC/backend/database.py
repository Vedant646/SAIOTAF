"""
Unified database compatibility wrapper backed by Django's default connection.

Application code should use Django ORM models (`api.models` and `faculty_app.models`)
directly. This module preserves `db_layer` / `get_db()` imports for any legacy
helper scripts without opening a second database connection.
"""

from django.db import connection


class _CursorWrapper:
    def __init__(self, cursor, is_sqlite):
        self.cursor = cursor
        self.is_sqlite = is_sqlite

    def execute(self, query, params=()):
        if not self.is_sqlite and "?" in query:
            query = query.replace("?", "%s")
        self.cursor.execute(query, params)
        return self.cursor

    def fetchone(self):
        row = self.cursor.fetchone()
        if row is None:
            return None
        if self.cursor.description:
            cols = [col[0] for col in self.cursor.description]
            return dict(zip(cols, row))
        return row

    def fetchall(self):
        rows = self.cursor.fetchall()
        if rows and self.cursor.description:
            cols = [col[0] for col in self.cursor.description]
            return [dict(zip(cols, r)) for r in rows]
        return rows

    @property
    def lastrowid(self):
        return self.cursor.lastrowid


class _DBWrapper:
    def cursor(self):
        return _CursorWrapper(connection.cursor(), connection.vendor == "sqlite")

    def commit(self):
        if not connection.get_autocommit():
            connection.commit()

    def close(self):
        # Django manages the connection lifecycle; never close mid-request/test.
        return None


class DatabaseLayer:
    @property
    def db_type(self):
        return connection.vendor

    def get_connection(self):
        return _DBWrapper()

    def setup_tables(self):
        # Schema is now managed exclusively by Django migrations (`manage.py migrate`).
        return None


db_layer = DatabaseLayer()


def init_db():
    db_layer.setup_tables()


def get_db():
    return db_layer.get_connection()
