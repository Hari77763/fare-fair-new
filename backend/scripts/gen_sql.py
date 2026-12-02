import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable
import app.models  # noqa: F401
from app.core.db import Base

out = ["-- FareFair 001_init.sql (PostgreSQL). Generated from the SQLAlchemy models.", "BEGIN;"]
for t in Base.metadata.sorted_tables:
    out.append(str(CreateTable(t).compile(dialect=postgresql.dialect())).strip() + ";")
    out += [str(CreateIndex(ix).compile(dialect=postgresql.dialect())) + ";" for ix in t.indexes]
out.append("COMMIT;")
Path(__file__).resolve().parents[2].joinpath("database/migrations/001_init.sql").write_text("\n\n".join(out) + "\n")
