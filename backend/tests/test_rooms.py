import pytest
from fastapi.testclient import TestClient

from app import main

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "room.sqlite")
    with TestClient(main.app) as running:
        yield running

def headers(session):
    return {"Authorization": "Bearer " + session["token"]}

def post(client, session, action, body):
    if action == "decision" and "revision" not in body:
        body = body | {"revision": read(client, session)["revision"]}
    return client.post(f"/api/rooms/{session['code']}/{action}", headers=headers(session), json=body)

def read(client, session):
    response = client.get(f"/api/rooms/{session['code']}", headers=headers(session))
    assert response.status_code == 200
    return response.json()

def create(client, demo=False):
    response = client.post("/api/rooms", json={"speech": "Create a college reunion in December", "demo": demo})
    assert response.status_code == 201
    return response.json()

def confirm(client, session, text):
    first = post(client, session, "preferences", {"text": text})
    assert first.status_code == 200
    assert post(client, session, "preferences", {"text": "confirm"}).json() == {"message": "Preferences confirmed."}

def select(client, session):
    state = read(client, session)
    assert state["proposals"]
    option = state["proposals"][0]
    assert post(client, session, "plan", {"destination": option["destination"]["id"], "version": state["version"]}).status_code == 200
    return read(client, session)["plan"]

def test_room_join_live_privacy_and_restart(client):
    a = create(client)
    with client.websocket_connect(f"/api/rooms/{a['code']}/live") as socket:
        socket.send_text(a["token"])
        before = socket.receive_json()["version"]
        response = post(client, a, "join", {"name": "Independent traveller"})
        assert response.status_code == 201
        b = response.json()
        assert socket.receive_json()["version"] > before
    assert client.get(f"/api/rooms/{a['code']}").status_code == 401
    assert client.get("/api/health").json()["destinations"] == 12
    confirm(client, a, "Delhi, 5 December 2026 to 7 December 2026. ₹8,765. Mountains.")
    confirm(client, b, "Patna, 5 December 2026 to 7 December 2026. ₹9,500. Cafés.")
    select(client, a)
    assert "8765" not in str(read(client, b))
    assert read(client, a)["me"]["prefs"]["budget"] == 8765
    with TestClient(main.app) as restarted:
        assert read(restarted, b)["me"]["prefs"]["budget"] == 9500

def test_approval_correction_and_finalize(client):
    a = create(client, True)
    others = a["demo_members"]
    assert len(others) == 6
    plan = select(client, a)
    for session in others:
        assert post(client, session, "decision", {"text": "I approve"}).json()["message"] == "Approved"
    assert read(client, a)["final"]
    assert post(client, a, "decision", {"text": "Hotel change kar do"}).json()["message"] == "Changes requested"
    assert not read(client, a)["final"]
    post(client, a, "decision", {"text": "I approve"})
    # Tara arrives earlier. Dev still has the same meals, activities, lodging and estimated cost.
    tara = next(member for member in others if member["name"] == "Tara")
    confirm(client, tara, "I can arrive one day earlier")
    updated = read(client, tara)
    assert updated["plan"]["destination"]["id"] == plan["destination"]["id"]
    assert updated["plan"]["mine"]["arrival"] == plan["start"]
    assert not updated["final"]
    assert next(m for m in updated["members"] if m["name"] == "Tara")["approval"] == "Pending"
    assert updated["plan"]["common_day"] == plan["common_day"]
    assert all(m["approval"] == "Approved" for m in updated["members"] if m["name"] != "Tara")
    assert post(client, tara, "decision", {"text": "I approve", "revision": 1}).status_code == 409
    post(client, tara, "decision", {"text": "I approve"})
    assert read(client, a)["final"]
    assert updated["revision"] == 2