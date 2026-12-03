import sqlite3

from django.db import connection


def is_sqlite_busy(error):
    code = getattr(error.__cause__, 'sqlite_errorcode', 0)
    return connection.vendor == 'sqlite' and (code & 255) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
