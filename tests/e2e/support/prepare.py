"""Creates an empty end-to-end database, applies the migrations and adds the plans."""

import os
import subprocess
import sys

import psycopg
from psycopg import sql

url = os.environ["DD_DATABASE_URL"]
base, name = url.rsplit("/", 1)
if not name.endswith("_e2e"):
    sys.exit("The end-to-end database name must end in _e2e, because it is dropped on every run")
with psycopg.connect(f"{base}/postgres", autocommit=True) as conn:
    conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
    conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
subprocess.run([sys.executable, "-m", "dealerdefense.cli", "seed"], check=True)
