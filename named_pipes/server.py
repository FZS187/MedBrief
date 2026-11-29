# Receive laboratory reports and return completeness results over a Windows named pipe.
# This MedBrief coursework process reuses the existing XML completeness rule.

import json
import sys
from multiprocessing.connection import Listener

from named_pipes import MAX_MESSAGE_BYTES, PIPE_ADDRESS
from py_xml.reading_xml import filter_incomplete


def check_measurements(request: dict) -> dict:
    """Validate the report and describe the incomplete rows."""
    if not isinstance(request, dict):
        raise ValueError("Expected a report object.")
    report_id = request.get("report_id")
    measurements = request.get("measurements")
    if not isinstance(report_id, str) or not report_id.strip():
        raise ValueError("Report ID is required.")
    if not isinstance(measurements, list) or not measurements:
        raise ValueError("Provide at least one measurement.")

    records = []
    for row in measurements:
        if not isinstance(row, dict) or any(
            not isinstance(row.get(field), str) for field in ("id", "name", "value", "unit", "page")
        ):
            raise ValueError("Each measurement must include an ID, name, value, unit, and page as text.")

        # The existing XML rule expects its original field names.
        records.append({**row, "vrednost": row["value"], "enota": row["unit"]})

    issues = []
    for row in filter_incomplete(records):
        missing_fields = [field for field in ("value", "unit") if not row[field]]
        issues.append({"id": row["id"], "name": row["name"], "page": row["page"],
                       "missing_fields": missing_fields})

    return {"report_id": report_id, "checked_count": len(records), "issues": issues}


def serve() -> None:
    if sys.platform != "win32":
        raise SystemExit("Run the named-pipe server on Windows.")

    try:
        with Listener(PIPE_ADDRESS, family="AF_PIPE") as listener:
            print(f"Listening on {PIPE_ADDRESS}", flush=True)
            while True:
                connection = listener.accept()
                try:
                    with connection as pipe:
                        # A connected client that sends nothing should not hold the server open.
                        if not pipe.poll(2.0):
                            continue
                        message = pipe.recv_bytes(MAX_MESSAGE_BYTES)
                        try:
                            response = check_measurements(json.loads(message))
                        except (UnicodeError, json.JSONDecodeError):
                            response = {"error": "The request must be valid JSON."}
                        except ValueError as error:
                            response = {"error": str(error)}
                        payload = json.dumps(response).encode("utf-8")
                        if len(payload) > MAX_MESSAGE_BYTES:
                            payload = b'{"error":"The result is too large for this demo."}'
                        pipe.send_bytes(payload)
                except (EOFError, OSError) as error:
                    # A client can close its connection while the server is replying.
                    print(f"Pipe connection closed: {error}", flush=True)
    except KeyboardInterrupt:
        print("Named-pipe server stopped.", flush=True)


if __name__ == "__main__":
    serve()
