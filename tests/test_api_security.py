from fastapi.testclient import TestClient

from backend.auth import create_access_token
from backend.main import app

client = TestClient(app)


def test_delete_routes_require_login():
    assert client.delete("/quizzes/123").status_code == 401
    assert client.delete("/courses/123").status_code == 401
    assert client.delete("/documents/123").status_code == 401


def test_user_cannot_delete_another_users_quiz(monkeypatch):
    monkeypatch.setattr(
        "backend.main.get_quiz_by_id",
        lambda quiz_id: {"id": quiz_id, "owner_id": "alice@example.com"},
    )
    monkeypatch.setattr("backend.main.delete_quiz", lambda quiz_id: True)

    bob_token = create_access_token("u2", "bob@example.com", "Bob")
    res = client.delete(
        "/quizzes/quiz123",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert res.status_code == 403


def test_owner_can_delete_own_quiz(monkeypatch):
    monkeypatch.setattr(
        "backend.main.get_quiz_by_id",
        lambda quiz_id: {"id": quiz_id, "owner_id": "alice@example.com"},
    )
    monkeypatch.setattr("backend.main.delete_quiz", lambda quiz_id: True)

    alice_token = create_access_token("u1", "alice@example.com", "Alice")
    res = client.delete(
        "/quizzes/quiz123",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert res.status_code == 200
    assert res.json() == {"deleted": True}


def test_user_cannot_access_another_users_private_pdf(monkeypatch):
    monkeypatch.setattr(
        "backend.main.get_document_by_id",
        lambda doc_id: {"id": doc_id, "title": "Secret Notes", "owner_id": "alice@example.com"},
    )

    bob_token = create_access_token("u2", "bob@example.com", "Bob")
    res = client.post(
        "/documents/doc123/generate-quiz",
        headers={"Authorization": f"Bearer {bob_token}"},
        json={"focus_topic": "math", "num_questions": 3, "difficulty": "Beginner"},
    )
    assert res.status_code == 403


def test_two_guests_get_separate_progress_ids(monkeypatch):
    seen_ids = []

    def fake_attempts(learner_id, limit=100):
        seen_ids.append(learner_id)
        return []

    monkeypatch.setattr("backend.main.get_attempts_by_learner", fake_attempts)
    monkeypatch.setattr("backend.main.get_bandit_state", lambda lid: None)

    res1 = client.get("/progress/guest", headers={"X-Guest-Id": "browser-1111"})
    res2 = client.get("/progress/guest", headers={"X-Guest-Id": "browser-2222"})

    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res1.json()["learner_id"] == "guest:browser-1111"
    assert res2.json()["learner_id"] == "guest:browser-2222"
    assert seen_ids == ["guest:browser-1111", "guest:browser-2222"]