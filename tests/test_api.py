import json

from api.db import Session, Transaction
from fraud.model import FraudModel
from worker.consumer import handle

RISKY = {"txn_id": "risky-1", "user_id": "U1", "amount": 50000, "user_avg_amount": 500,
         "hour": 2, "new_device": True, "new_payee": True, "txns_last_hour": 4}


def count():
    with Session() as s:
        return s.query(Transaction).count()


def test_authentication_and_roles(client, admin, analyst):
    assert client.post("/score", json=RISKY).status_code == 401
    assert client.get("/transactions", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.post("/score", json=RISKY, headers=analyst).status_code == 403
    assert client.get("/audit", headers=analyst).status_code == 403
    bad = client.post("/auth/token", data={"username": "admin", "password": "nope"})
    assert bad.status_code == 401
    assert "login_failed" in [a["action"] for a in client.get("/audit", headers=admin).json()]


def test_score_is_stored_once_and_searchable(client, admin, analyst):
    first = client.post("/score", json=RISKY, headers=admin).json()
    assert first["risk"] == "High" and first["explanation"] and first["contributions"]
    assert client.post("/score", json=RISKY, headers=admin).status_code == 200
    assert count() == 1
    changed = {**RISKY, "amount": 10}
    assert client.post("/score", json=changed, headers=admin).status_code == 409
    found = client.get("/transactions?risk=High&q=risky&min_amount=100", headers=analyst).json()
    assert found["total"] == 1
    assert client.get("/transactions?q=%25", headers=analyst).json()["total"] == 0
    assert client.get("/stats", headers=analyst).json()["flagged"] == 1


def test_labels_and_monitoring(client, admin, analyst):
    client.post("/score", json=RISKY, headers=admin)
    r = client.patch("/transactions/risky-1/label", json={"confirmed_fraud": True}, headers=analyst)
    assert r.status_code == 200
    m = client.get("/monitoring", headers=admin).json()
    assert m["reviewed_precision"] == 1.0 and m["latency_ms_p95"] > 0


def test_sensitive_fields_are_rejected_and_not_echoed(client, admin):
    r = client.post("/score", json={**RISKY, "upi_pin": "4321"}, headers=admin)
    assert r.status_code == 422 and "4321" not in r.text
    assert count() == 0


def test_stream_handler(client):
    model, sent = FraudModel(), []
    body = json.dumps(RISKY).encode()
    assert handle(model, body, sent.append) == "ack"
    assert count() == 1 and json.loads(sent[0])["txn_id"] == "risky-1"
    assert handle(model, b"not json", sent.append) == "ack" and count() == 1

    def broken(_):
        raise ConnectionError

    assert handle(model, body, broken) == "nack"  # redelivered, stored only once
    assert count() == 1


def test_alert_history_is_admin_only_and_status_is_audited(client, admin, analyst):
    from worker.alert_service import store_alert

    payload = {"txn_id": "alert-1", "amount": 25000, "score": 0.97,
               "explanation": "Unusual amount and new payee"}
    assert store_alert(payload) is True
    assert store_alert(payload) is False
    assert client.get("/alerts", headers=analyst).status_code == 403
    assert client.get("/alerts", headers=admin).json()[0]["txn_id"] == "alert-1"
    updated = client.patch("/alerts/alert-1/status?status=REVIEWED", headers=admin)
    assert updated.status_code == 200
    assert client.get("/alerts", headers=admin).json()[0]["status"] == "REVIEWED"
    assert any(a["action"] == "alert_status" for a in client.get("/audit", headers=admin).json())
