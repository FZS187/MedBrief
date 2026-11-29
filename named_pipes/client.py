# Send a laboratory report and receive its completeness results over a named pipe.
# The MedBrief coursework page uses this client to reach a separate process.

import json
from concurrent.futures import ThreadPoolExecutor
from multiprocessing.connection import Client
from time import monotonic

from named_pipes import MAX_MESSAGE_BYTES, PIPE_ADDRESS


# A busy pipe can keep Windows waiting after the page's deadline has passed.
_worker = ThreadPoolExecutor(max_workers=1)


def _exchange(message: bytes, deadline: float) -> dict:
    if monotonic() >= deadline:
        raise TimeoutError

    with Client(PIPE_ADDRESS, family="AF_PIPE") as pipe:
        # Skip sending if the page already gave up waiting for the connection.
        if monotonic() >= deadline:
            raise TimeoutError
        pipe.send_bytes(message)
        if not pipe.poll(max(0.0, deadline - monotonic())):
            raise TimeoutError
        response = json.loads(pipe.recv_bytes(MAX_MESSAGE_BYTES))

    if not isinstance(response, dict):
        raise ValueError("The server returned an invalid response.")
    if "error" not in response and (
        type(response.get("checked_count")) is not int
        or not isinstance(response.get("issues"), list)
    ):
        raise ValueError("The server returned an invalid result.")
    return response


def check_report(report_id: str, measurements: list[dict]) -> dict:
    """Return the server's check or raise an error within a short deadline."""
    message = json.dumps({"report_id": report_id, "measurements": measurements}).encode("utf-8")
    if len(message) > MAX_MESSAGE_BYTES:
        raise ValueError("The report is too large for this demo.")

    timeout = 2.0
    pending = _worker.submit(_exchange, message, monotonic() + timeout)
    try:
        return pending.result(timeout=timeout)
    except TimeoutError:
        # A queued request can be cancelled before the worker starts it.
        pending.cancel()
        raise TimeoutError("The server did not respond in time. Try again.") from None
    except (OSError, EOFError):
        raise ConnectionError("Could not communicate with the server. Start it and try again.") from None
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("The server returned an invalid response.") from None
