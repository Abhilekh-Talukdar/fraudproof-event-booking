from sqlalchemy import event as sqlalchemy_event

from app import db
from app.models import Event, Inventory


def test_event_list_loads_inventory_in_one_query(client, app, event_factory):
    first_event_id = event_factory(capacity=7)
    second_event_id = event_factory(capacity=3)

    with app.app_context():
        second_inventory = db.session.get(Inventory, second_event_id)
        db.session.delete(second_inventory)
        db.session.commit()
        engine = db.engine

    statements = []

    def record_selects(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    sqlalchemy_event.listen(engine, "before_cursor_execute", record_selects)
    try:
        response = client.get("/api/events")
    finally:
        sqlalchemy_event.remove(engine, "before_cursor_execute", record_selects)

    assert response.status_code == 200
    events = {event["id"]: event for event in response.json}
    assert events[first_event_id]["availability"] == 7
    assert events[second_event_id]["availability"] == 0
    assert len(statements) == 1


def test_event_detail_returns_zero_when_inventory_is_missing(client, app, event_factory):
    event_id = event_factory(capacity=5)

    with app.app_context():
        inventory = db.session.get(Inventory, event_id)
        db.session.delete(inventory)
        db.session.commit()

    response = client.get(f"/api/events/{event_id}")

    assert response.status_code == 200
    assert response.json["id"] == event_id
    assert response.json["availability"] == 0


def test_event_detail_does_not_expose_unpublished_events(client, app, event_factory):
    event_id = event_factory()

    with app.app_context():
        event = db.session.get(Event, event_id)
        event.status = "DRAFT"
        db.session.commit()

    response = client.get(f"/api/events/{event_id}")

    assert response.status_code == 404
