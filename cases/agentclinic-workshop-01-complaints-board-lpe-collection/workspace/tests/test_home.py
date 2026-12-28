from starlette.testclient import TestClient

from app import app

TAGLINE = "Come in. Sit down. Tell us about your human."


def test_home_page():
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert TAGLINE in response.text
