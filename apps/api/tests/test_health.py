def test_health() -> None:
    from fastapi.testclient import TestClient

    from halyrd_api.main import app

    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
