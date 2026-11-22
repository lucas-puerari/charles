"""Profile API."""


def test_get_and_put(client):
    assert client.get("/api/profile").json() == {"name": "the user", "language": "English"}
    saved = client.put("/api/profile", json={"name": "  Lucas  P. ", "language": "Italian"})
    assert saved.json() == {"name": "Lucas P.", "language": "Italian"}
    assert client.get("/api/profile").json() == {"name": "Lucas P.", "language": "Italian"}
    assert client.put("/api/profile", json={"name": "Lucas", "language": "1"}).status_code == 400  # domain rule
    assert client.put("/api/profile", json={"name": "", "language": "English"}).status_code == 422  # schema
    assert client.put("/api/profile", json={"name": "Ada", "language": "English"}).json()["name"] == "Ada"
