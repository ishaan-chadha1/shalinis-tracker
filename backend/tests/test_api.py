from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import api, auth
from app.db import session
from app.main import app
from app.models import Attendance, Payment, Student


@pytest.fixture
def client(engine, monkeypatch):
    def db():
        with session(engine) as s:
            yield s

    app.dependency_overrides[api.db] = db
    auth._fails.clear()
    with session(engine) as s:
        auth.set_login(s, "Shalini", "maths-rocks-42")
    c = TestClient(app)
    token = c.post(
        "/api/v1/login", json={"username": "shalini", "password": "maths-rocks-42"}
    ).json()["token"]
    c.headers["Authorization"] = f"Bearer {token}"
    yield c
    app.dependency_overrides.clear()


def add(c, **kw):
    body = {"name": "Riya Sharma", "fee_per_class": 500, **kw}
    r = c.post("/api/v1/students", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_sign_in_rules(client, engine):
    anon = TestClient(app)
    assert anon.get("/api/v1/overview").status_code == 401
    bad = anon.post("/api/v1/login", json={"username": "shalini", "password": "nope"})
    assert bad.status_code == 401 and bad.json()["detail"] == "Wrong username or password."
    for _ in range(4):
        anon.post("/api/v1/login", json={"username": "shalini", "password": "nope"})
    assert (
        anon.post(
            "/api/v1/login", json={"username": "shalini", "password": "maths-rocks-42"}
        ).status_code
        == 429
    )
    assert client.get("/api/v1/me").json() == {"username": "shalini"}
    with session(engine) as s:  # a new password signs every device out
        auth.set_login(s, "shalini", "another-pass-9")
    assert client.get("/api/v1/me").status_code == 401
    with pytest.raises(ValueError), session(engine) as s:
        auth.set_login(s, "shalini", "short")


def test_add_student_simple_and_full(client, engine):
    sid = add(client)
    full = add(
        client,
        name="Aarav Mehta",
        grade="10 ICSE",
        parent_name="Mr Mehta",
        phone="+91 98765-43210",
        mode="batch",
        batch="MWF 5pm",
    )
    r = client.post("/api/v1/students", json={"name": "Riya Sharma", "fee_per_class": 300})
    assert "2 students called Riya Sharma" in r.json()["warning"]
    assert (
        client.post("/api/v1/students", json={"name": "X", "fee_per_class": 1}).status_code == 422
    )
    bad = client.post(
        "/api/v1/students", json={"name": "Kabir", "fee_per_class": 400, "phone": "12"}
    )
    assert bad.status_code == 422 and "phone" in bad.json()["detail"]
    rows = client.get("/api/v1/students").json()
    assert [r["name"] for r in rows] == ["Aarav Mehta", "Riya Sharma", "Riya Sharma"]
    d = client.get(f"/api/v1/students/{full}").json()
    assert d["phone"] == "+919876543210" and d["batch"] == "MWF 5pm" and d["grade"] == "10 ICSE"
    assert client.get(f"/api/v1/students/{sid}").json()["phone"] is None


def test_edit_and_archive(client):
    sid = add(client, phone="9876543210")
    r = client.patch(
        f"/api/v1/students/{sid}", json={"fee_per_class": 600, "phone": "", "grade": "9"}
    )
    assert (
        r.json()["fee_per_class"] == 600 and not r.json()["has_phone"] and r.json()["grade"] == "9"
    )
    client.patch(f"/api/v1/students/{sid}", json={"active": False})
    assert client.get("/api/v1/students").json() == []
    assert [x["id"] for x in client.get("/api/v1/students?archived=true").json()] == [sid]


def test_class_payments_marks_and_corrections(client, engine):
    riya, kabir = add(client), add(client, name="Kabir Rao", fee_per_class=400)
    today = date.today()
    r = client.post(
        "/api/v1/classes",
        json={"held_on": today.isoformat(), "attendance": {riya: "present", kabir: "absent"}},
    )
    assert r.status_code == 201
    assert (
        client.post(
            "/api/v1/classes",
            json={
                "held_on": (today + timedelta(days=1)).isoformat(),
                "attendance": {riya: "present"},
            },
        ).status_code
        == 422
    )
    d = client.get(f"/api/v1/students/{kabir}").json()
    assert d["due"] == 0 and d["classes"][0]["status"] == "absent"
    # Kabir was actually there: a correcting row, the old one is kept
    aid = d["classes"][0]["id"]
    assert client.post(f"/api/v1/attendance/{aid}", json={"status": "present"}).status_code == 200
    assert client.post(f"/api/v1/attendance/{aid}", json={"status": "present"}).status_code == 409
    d = client.get(f"/api/v1/students/{kabir}").json()
    assert d["due"] == 400 and len(d["classes"]) == 1 and d["classes"][0]["status"] == "present"
    with session(engine) as s:
        assert len(list(s.scalars(select(Attendance)))) == 3
    # a payment, then remove it
    r = client.post(f"/api/v1/students/{riya}/payments", json={"amount": 500, "note": "cash"})
    assert r.status_code == 201
    d = client.get(f"/api/v1/students/{riya}").json()
    assert d["due"] == 0 and d["payments"][0]["note"] == "cash" and d["paid"] == 500
    pid = d["payments"][0]["id"]
    assert client.post(f"/api/v1/payments/{pid}/cancel").json() == {"ok": True}
    assert client.post(f"/api/v1/payments/{pid}/cancel").status_code == 409
    d = client.get(f"/api/v1/students/{riya}").json()
    assert d["due"] == 500 and d["payments"] == []
    with session(engine) as s:
        assert len(list(s.scalars(select(Payment)))) == 2
    # marks
    assert (
        client.post(f"/api/v1/students/{riya}/marks", json={"score": 30, "out_of": 25}).status_code
        == 422
    )
    client.post(
        f"/api/v1/students/{riya}/marks", json={"score": 21, "out_of": 25, "label": "Unit test"}
    )
    d = client.get(f"/api/v1/students/{riya}").json()
    assert d["marks"][0]["score"] == 21 and d["marks"][0]["label"] == "Unit test"
    client.post(f"/api/v1/marks/{d['marks'][0]['id']}/cancel")
    assert client.get(f"/api/v1/students/{riya}").json()["marks"] == []


def test_attendance_grid_and_overview(client):
    riya, kabir = add(client, phone="9876543210"), add(client, name="Kabir Rao", fee_per_class=400)
    today = date.today()
    client.post(
        "/api/v1/classes",
        json={"held_on": today.isoformat(), "attendance": {riya: "present", kabir: "absent"}},
    )
    client.post(f"/api/v1/students/{riya}/next", json={"date": today.isoformat(), "time": "17:30"})
    g = client.get("/api/v1/attendance").json()
    assert g["days"] == [today.isoformat()] and g["next"] is None
    by = {x["name"]: x for x in g["students"]}
    assert by["Riya Sharma"]["days"] == {today.isoformat(): "present"}
    assert by["Kabir Rao"]["absent"] == 1
    o = client.get("/api/v1/overview").json()
    assert o["students"] == 2 and o["due_total"] == 500
    assert o["classes_today"][0]["name"] == "Riya Sharma" and "17:30" in o["classes_today"][0]["at"]
    assert o["month"]["classes"] == 1 and o["month"]["present"] == 1
    assert o["recent"][0]["present"] == ["Riya Sharma"] and o["recent"][0]["absent"] == [
        "Kabir Rao"
    ]
    d = client.get(f"/api/v1/students/{riya}").json()
    labels = [x["label"] for x in d["drafts"]]
    assert "Fees reminder" in labels and d["drafts"][0]["url"].startswith("https://wa.me/91")
    f = client.get("/api/v1/fees").json()
    assert f["due_total"] == 500 and f["dues"][0]["name"] == "Riya Sharma"


def test_unknown_ids(client):
    assert client.get("/api/v1/students/nope").status_code == 404
    assert client.post("/api/v1/payments/nope/cancel").status_code == 404
    assert client.post("/api/v1/attendance/nope", json={"status": "present"}).status_code == 404
    _ = Student


def test_a_refused_change_is_an_error_not_a_silent_save(client, engine, monkeypatch):
    """The commit happens after the response; every change must reach the database first."""
    sid = add(client)

    def sneaky(s, student_id, amount, paid_on, note_id=None, note=None):
        p = Payment(student_id=student_id, amount=amount, paid_on=paid_on, cancelled=False)
        s.add(p)
        s.flush()
        p.note = "changed after writing"  # an UPDATE: the database refuses it
        return p

    monkeypatch.setattr(api.fees, "record", sneaky)
    quiet = TestClient(app, raise_server_exceptions=False)  # what the dashboard sees
    quiet.headers["Authorization"] = client.headers["Authorization"]
    r = quiet.post(f"/api/v1/students/{sid}/payments", json={"amount": 100})
    assert r.status_code == 500  # not 201 "saved"
    with session(engine) as s:
        assert s.scalar(select(Payment)) is None
