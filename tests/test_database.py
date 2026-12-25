import app.core.database as db


def setup_test_database(tmp_path, monkeypatch):
    test_db = tmp_path / "test_database.sqlite3"
    monkeypatch.setattr(db, "database_path", lambda: test_db)
    db.initialize_database()
    return test_db


def test_database_initialization(tmp_path, monkeypatch):
    test_db = setup_test_database(tmp_path, monkeypatch)

    import sqlite3
    with sqlite3.connect(test_db) as conn:
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(papers)")
        }

    assert "license" in columns
    assert "license_verified" in columns
    assert "relevance_score" in columns
    assert "relevance_priority" in columns


def test_project_create_list_get(tmp_path, monkeypatch):
    setup_test_database(tmp_path, monkeypatch)

    project_id = db.create_project(
        "Test Project", "Drug Analysis", "Aim",
        "Objectives", "Keywords"
    )

    project = db.get_project(project_id)
    projects = db.list_projects()

    assert project["title"] == "Test Project"
    assert project["topic"] == "Drug Analysis"
    assert len(projects) == 1


def test_save_papers_prevents_duplicates(tmp_path, monkeypatch):
    setup_test_database(tmp_path, monkeypatch)

    project_id = db.create_project(
        "Test Project", "Research", "", "", ""
    )

    paper = {
        "source": "Europe PMC",
        "source_id": "TEST123",
        "title": "Test Research Paper",
        "doi": "10.1234/test",
        "relevance_score": 80,
        "relevance_priority": "High",
    }

    first_count = db.save_papers(project_id, [paper])
    second_count = db.save_papers(project_id, [paper])

    papers = db.list_papers(project_id)

    assert first_count == 1
    assert second_count == 0
    assert len(papers) == 1
    assert papers[0]["relevance_score"] == 80


def test_update_paper_metadata(tmp_path, monkeypatch):
    setup_test_database(tmp_path, monkeypatch)

    project_id = db.create_project(
        "Test Project", "Research", "", "", ""
    )

    paper = {
        "source": "Europe PMC",
        "source_id": "TEST456",
        "title": "Metadata Test Paper",
        "doi": "10.1234/metadata",
    }

    db.save_papers(project_id, [paper])

    updated = db.update_paper_metadata(project_id, {
        "source": "Europe PMC",
        "source_id": "TEST456",
        "license": "CC BY 4.0",
        "license_verified": True,
        "open_access": True,
        "pdf_url": "https://example.org/test.pdf",
    })

    saved = db.list_papers(project_id)[0]

    assert updated == 1
    assert saved["license"] == "CC BY 4.0"
    assert saved["license_verified"] == 1
    assert saved["is_open_access"] == 1
    assert saved["pdf_url"] == "https://example.org/test.pdf"