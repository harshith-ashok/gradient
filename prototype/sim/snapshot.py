"""`python -m sim.snapshot` copies the current Postgres data into sim/data/seed.db."""

import os
import shutil
import subprocess

from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import Session

from sim.common import DATA, Base

SEED = DATA / "seed.db"
PG = os.environ.get("SIM_SOURCE_URL", "postgresql+psycopg://gradient:gradient@localhost:5433/gradient")


def open_seed() -> Session:
    return Session(create_engine(f"sqlite:///{SEED}"), expire_on_commit=False)


def main() -> None:
    DATA.mkdir(exist_ok=True)
    SEED.unlink(missing_ok=True)
    source, target = create_engine(PG), create_engine(f"sqlite:///{SEED}")
    Base.metadata.create_all(target)
    with source.connect() as src, target.connect() as dst:
        dst.exec_driver_sql("PRAGMA foreign_keys=OFF")
        for table in Base.metadata.sorted_tables:
            rows = [dict(r) for r in src.execute(select(table)).mappings()]
            for row in rows:  # never copy saved API keys
                if table.name == "settings" and row["key"] == "ai":
                    row["value"] = {**row["value"], "keys": {}}
            if rows:
                dst.execute(insert(table), rows)
            print(f"{table.name:20} {len(rows)}")
        dst.commit()
        dst.exec_driver_sql("PRAGMA journal_mode=DELETE")
    uploads = DATA / "uploads"
    shutil.rmtree(uploads, ignore_errors=True)
    subprocess.run(["docker", "run", "--rm", "-v", "gradient_uploads:/u:ro", "-v", f"{uploads}:/out",
                    "postgres:16-alpine", "cp", "-r", "/u/.", "/out"], check=True)
    from app.models import Course, SyllabusUpload

    with open_seed() as db:
        for code, text in db.execute(select(Course.code, SyllabusUpload.extracted_text)
                                     .join(SyllabusUpload, SyllabusUpload.course_id == Course.id)):
            if text:
                (DATA / f"syllabus-{code.replace(' ', '')}.txt").write_text(text)


if __name__ == "__main__":
    main()
