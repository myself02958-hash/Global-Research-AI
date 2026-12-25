from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.core.paths import database_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, topic TEXT NOT NULL,
 aim TEXT NOT NULL DEFAULT '', objectives TEXT NOT NULL DEFAULT '',
 keywords TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS papers (
 id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
 source TEXT NOT NULL, source_id TEXT NOT NULL, title TEXT NOT NULL,
 authors TEXT DEFAULT '', journal TEXT DEFAULT '', pub_year TEXT DEFAULT '',
 doi TEXT DEFAULT '', abstract TEXT DEFAULT '', article_type TEXT DEFAULT '',
 landing_url TEXT DEFAULT '', pdf_url TEXT DEFAULT '', is_open_access INTEGER DEFAULT 0,
 retrieved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(project_id, source, source_id),
 FOREIGN KEY(project_id) REFERENCES projects(id)
);
"""

def initialize_database():
    with sqlite3.connect(database_path()) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(SCHEMA)

        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(papers)")
        }

        if "license" not in columns:
            conn.execute(
                "ALTER TABLE papers ADD COLUMN license TEXT DEFAULT ''"
            )

        if "license_verified" not in columns:
            conn.execute(
                "ALTER TABLE papers ADD COLUMN license_verified INTEGER DEFAULT 0"
            )

        if "relevance_category" not in columns:
            conn.execute(
                "ALTER TABLE papers ADD COLUMN relevance_category TEXT DEFAULT 'Unclassified'"
            )

        if "relevance_score" not in columns:
            conn.execute(
                "ALTER TABLE papers ADD COLUMN relevance_score INTEGER DEFAULT 0"
            )

        if "relevance_priority" not in columns:
            conn.execute(
                "ALTER TABLE papers ADD COLUMN relevance_priority TEXT DEFAULT 'Low'"
            )

        conn.commit()

@contextmanager
def get_connection():
    conn = sqlite3.connect(database_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def create_project(title, topic, aim, objectives, keywords):
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO projects(title,topic,aim,objectives,keywords) VALUES(?,?,?,?,?)",
            (title.strip(), topic.strip(), aim.strip(), objectives.strip(), keywords.strip()))
        return int(cur.lastrowid)

def list_projects():
    with get_connection() as conn:
        return conn.execute("SELECT id,title,topic,created_at FROM projects ORDER BY id DESC").fetchall()


def get_project(project_id):
    """Return the complete research context for one project."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT id,title,topic,aim,objectives,keywords,created_at "
            "FROM projects WHERE id=?",
            (int(project_id),)
        ).fetchone()

def save_papers(project_id, papers):
    count = 0
    with get_connection() as conn:
        for p in papers:
            cur = conn.execute("""
              INSERT OR IGNORE INTO papers
              (project_id,source,source_id,title,authors,journal,pub_year,doi,abstract,
               article_type,landing_url,pdf_url,is_open_access,license,license_verified,
               relevance_category,relevance_score,relevance_priority)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (project_id,p.get("source",""),p.get("source_id",""),p.get("title",""),
                  p.get("authors",""),p.get("journal",""),p.get("year",""),p.get("doi",""),
                  p.get("abstract",""),p.get("article_type",""),p.get("landing_url",""),
                  p.get("pdf_url",""),int(bool(p.get("open_access"))),
                  p.get("license",""),int(bool(p.get("license_verified",False))),
                  p.get("relevance_category","Unclassified"),
                  int(p.get("relevance_score",0) or 0),
                  p.get("relevance_priority","Low")))
            count += cur.rowcount

            # Refresh the category for an existing record in this project.
            conn.execute(
                """
                UPDATE papers
                SET relevance_category=?, relevance_score=?, relevance_priority=?
                WHERE project_id=? AND source=? AND source_id=?
                """,
                (
                    p.get("relevance_category", "Unclassified"),
                    int(p.get("relevance_score", 0) or 0),
                    p.get("relevance_priority", "Low"),
                    int(project_id),
                    p.get("source", ""),
                    p.get("source_id", "")
                )
            )
    return count



def update_paper_metadata(project_id, paper):
    """Update metadata of an existing paper without creating duplicates."""
    source_name = paper.get("source", "")
    source_id = paper.get("source_id", "")
    doi = paper.get("doi", "")

    with get_connection() as conn:
        cur = conn.execute(
            """
            UPDATE papers
            SET license=CASE WHEN ? != '' THEN ? ELSE license END,
                license_verified=CASE WHEN ? != '' THEN ? ELSE license_verified END,
                is_open_access=?,
                pdf_url=CASE WHEN ? != '' THEN ? ELSE pdf_url END,
                landing_url=CASE WHEN ? != '' THEN ? ELSE landing_url END
            WHERE project_id=?
              AND (
                (source=? AND source_id=?)
                OR (? != '' AND lower(doi)=lower(?))
              )
            """,
            (
                paper.get("license", ""),
                paper.get("license", ""),
                paper.get("license", ""),
                int(bool(paper.get("license_verified", False))),
                int(bool(paper.get("open_access", False))),
                paper.get("pdf_url", ""),
                paper.get("pdf_url", ""),
                paper.get("landing_url", ""),
                paper.get("landing_url", ""),
                int(project_id),
                source_name,
                source_id,
                doi,
                doi,
            ),
        )
        return cur.rowcount

def list_papers(project_id):
    with get_connection() as conn:
        return conn.execute("SELECT * FROM papers WHERE project_id=? ORDER BY pub_year DESC,title",
                            (project_id,)).fetchall()
