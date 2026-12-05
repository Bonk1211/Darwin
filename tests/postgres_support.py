"""Disposable databases on an explicitly configured loopback server; never reset the source database."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
import secrets
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.store import validate_db_url


@dataclass(frozen=True)
class TestDatabase:
    admin_url: str = field(repr=False)
    runtime_url: str = field(repr=False)
    role: str


@contextmanager
def isolated_database(admin_url):
    values = validate_db_url(admin_url, local_only=True)
    name = 'darwin_test_' + uuid.uuid4().hex
    role = name + '_app'
    database_url = make_conninfo(**{**values, 'dbname': name})
    password = secrets.token_urlsafe(24)
    runtime_url = make_conninfo(**{**values, 'dbname': name, 'user': role, 'password': password})
    created_role = False
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        try:
            with psycopg.connect(database_url, autocommit=True) as db:
                for migration in sorted((Path(__file__).resolve().parents[1] / 'supabase/migrations').glob('*.sql')):
                    db.execute(migration.read_text())
                db.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS INHERIT')
                           .format(sql.Identifier(role), sql.Literal(password)))
                created_role = True
                db.execute(sql.SQL('GRANT darwin_runtime TO {}').format(sql.Identifier(role)))
            yield TestDatabase(database_url, runtime_url, role)
        finally:
            admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
            if created_role:
                admin.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(role)))
