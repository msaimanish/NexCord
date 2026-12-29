"""Every read endpoint answers, for ids that exist and ids that do not."""

import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)
READS = sorted(path for path, methods in app.openapi()["paths"].items() if "get" in methods)
QUERY = {
    "room_id": 1,
    "requested_quantity": 1,
    "required_capacity": 1,
    "start_time": "2026-10-10T09:00:00+05:30",
    "end_time": "2026-10-10T10:00:00+05:30",
}


@pytest.mark.parametrize("path", READS)
@pytest.mark.parametrize("number", ["1", "9999"])
def test_reads_never_crash(path, number):
    url = path
    for name in ("event_id", "incident_id", "room_id", "person_id", "vendor_id", "equipment_id", "reservation_id",
                 "plan_id", "execution_id"):  # fmt: skip
        url = url.replace("{" + name + "}", number)
    assert "{" not in url, "teach this test about the new parameter"
    status = client.get(url, params=QUERY).status_code
    assert status < 500
    if number == "1" or url == path:
        assert status == 200, status
