"""T-A-08, T-A-09 and T-A-15: documents, sections and life situations."""

import pytest
from fastapi.testclient import TestClient


def test_active_documents_by_type(client: TestClient) -> None:  # T-A-08
    response = client.get("/api/v1/documents")
    assert response.status_code == 200
    found = response.json()["documents"]
    assert [document["doc_key"] for document in found] == ["rpo-2026", "spo-2026"]
    assert found[0] == {
        "doc_key": "rpo-2026",
        "doc_type": "rpo",
        "title": "Voller Titel rpo-2026",
        "short_title": "Kurztitel rpo-2026",
        "version_label": "Fassung vom 14.07.2026",
        "valid_from": "2026-10-01",
        "section_count": 3,
        "source_url": "https://example.org/ordnung.pdf",
        "applies_to": "Alle Studiengänge",
        "transition_section_id": "rpo-2026:§33",
    }


@pytest.mark.parametrize(
    "section_id", ["rpo-2026:§23.1", "rpo-2026:%C2%A723.1", "rpo-2026%3A§23.1"]
)
def test_section(client: TestClient, section_id: str) -> None:  # T-A-09
    response = client.get(f"/api/v1/sections/{section_id}")
    assert response.status_code == 200
    assert response.json() == {
        "section_id": "rpo-2026:§23.1",
        "path": "§23.1",
        "label": "§ 23 Abs. 1",
        "heading_path": "RPO > § 23 Abs. 1",
        "position": 3,
        "page_from": 9,
        "page_to": 10,
        "text": "Text der Ordnung.",
        "char_count": 17,
        "refs": [
            {"path": "§12", "label": "§ 12", "section_id": "rpo-2026:§12.1"},
            {"path": "§12.1", "label": "§ 12 Abs. 1", "section_id": "rpo-2026:§12.1"},
            {"path": "§12.2", "label": "§ 12 Abs. 2", "section_id": "rpo-2026:§12.2~1"},
            {"path": "§99.3", "label": "§ 99 Abs. 3", "section_id": None},
        ],
        "doc_key": "rpo-2026",
        "document_title": "Voller Titel rpo-2026",
        "document_short_title": "Kurztitel rpo-2026",
        "document_is_active": True,
        "version_label": "Fassung vom 14.07.2026",
        "valid_from": "2026-10-01",
        "source_url": "https://example.org/ordnung.pdf",
        "applies_to": "Alle Studiengänge",
    }


def test_section_of_an_old_version(client: TestClient) -> None:  # T-A-09
    body = client.get("/api/v1/sections/rpo-2021:§23.1").json()
    assert (body["document_is_active"], body["refs"]) == (False, [])


def test_unknown_section(client: TestClient) -> None:  # T-A-09
    response = client.get("/api/v1/sections/rpo-2026:§77")
    assert response.status_code == 404
    assert response.json()["type"].endswith("/problems/section_not_found")
    assert client.get("/api/v1/sections/a%00b").status_code == 422


def test_topics_keep_their_order(client: TestClient) -> None:  # T-A-15
    response = client.get("/api/v1/topics")
    assert response.status_code == 200
    assert response.json() == {
        "topics": [
            {
                "key": "sick",
                "title": "Krank am Prüfungstag",
                "description": "Rücktritt, Attest",
                "high_stakes": True,
                "examples": ["Krank?"],
            },
            {
                "key": "failed_exam",
                "title": "Prüfung nicht bestanden",
                "description": "",
                "high_stakes": False,
                "examples": [],
            },
        ]
    }
