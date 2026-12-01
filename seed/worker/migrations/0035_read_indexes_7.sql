-- READ-BUDGET-12 (2026-12-01): the webhook cleanup read every event and every delivery on each pass (1,666 rows a call, 13,328 rows in the 16:00
-- hour on ultrastable-org). The cleanup now asks for events past a cutoff that have no delivery; these two indexes answer both halves by key.
CREATE INDEX IF NOT EXISTS webhook_events_created ON webhook_events(created_at);
CREATE INDEX IF NOT EXISTS webhook_deliveries_event ON webhook_deliveries(event_id);
