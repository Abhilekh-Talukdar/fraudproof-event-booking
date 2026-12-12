from sqlalchemy import event as sqlalchemy_event

from app import db


def test_healthz_is_a_liveness_probe(client):
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json == {"status": "ok"}


def test_readyz_reports_database_availability(client):
    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json == {
        "status": "ready",
        "checks": {"database": "ok"},
    }


def test_readyz_returns_503_without_leaking_database_error(client, app):
    with app.app_context():
        engine = db.engine

    def fail_readiness_query(connection, cursor, statement, parameters, context, executemany):
        if statement.strip().upper() == "SELECT 1":
            raise RuntimeError("simulated database outage details")

    sqlalchemy_event.listen(engine, "before_cursor_execute", fail_readiness_query)
    try:
        response = client.get("/readyz")
    finally:
        sqlalchemy_event.remove(engine, "before_cursor_execute", fail_readiness_query)

    assert response.status_code == 503
    assert response.json == {
        "status": "not_ready",
        "checks": {"database": "unavailable"},
    }
    assert "simulated database outage details" not in response.get_data(as_text=True)

    # The failed probe rolls its session back, so the next probe can recover.
    recovered = client.get("/readyz")
    assert recovered.status_code == 200
    assert recovered.json["status"] == "ready"
