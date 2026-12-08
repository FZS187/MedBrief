# Publish research export jobs and locate their output folders.
# This module shares the export request contract between MedBrief and its worker.

import json
import os
import re
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPORT_ROOT = PROJECT_ROOT / "research" / "exports"
EXPORT_QUEUE = "research.exports"


def filename_slug(text: str, fallback: str) -> str:
    """Keep names short and safe on the shared Windows filesystem."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].rstrip("-") or fallback


def export_folder(job: dict) -> Path:
    """Return the shared folder for repeated exports of this search."""
    job_id = job["job_id"]
    if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Invalid export job ID.")

    query = " ".join(job["query"].lower().split())
    slug = filename_slug(job["query"], "search")
    if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", slug):
        slug = f"search-{slug}"
    return EXPORT_ROOT / slug


def export_status_path(job: dict) -> Path:
    """Give each export its own progress file inside the shared search folder."""
    return export_folder(job) / ".jobs" / f"{job['job_id']}.json"

def make_export_job(query: str, results: list[dict], selected_rows: list[int]) -> dict:
    """Copy the selected results before another search can replace the table."""
    articles = []
    for position in selected_rows:
        result = results[position]
        articles.append({"id": result["id"], "title": result["title"], "url": result["url"]})
    return {"job_id": uuid4().hex, "query": query, "articles": articles}


def connect_to_broker():
    """Open a local RabbitMQ connection with a short startup timeout."""
    import pika

    load_dotenv(PROJECT_ROOT / ".env", encoding="utf-8-sig", override=False)
    password = os.getenv("RABBITMQ_PASSWORD")
    if not password:
        raise ValueError("Set RABBITMQ_PASSWORD in the project .env file.")
    return pika.BlockingConnection(pika.ConnectionParameters(
        host="127.0.0.1",
        credentials=pika.PlainCredentials(os.getenv("RABBITMQ_USER") or "medbrief", password),
        socket_timeout=2,
        stack_timeout=4,
        blocked_connection_timeout=4,
        heartbeat=120,
    ))


def publish_export(job: dict) -> None:
    """Return once RabbitMQ confirms it accepted the persistent message."""
    import pika

    try:
        with connect_to_broker() as connection:
            channel = connection.channel()
            channel.queue_declare(queue=EXPORT_QUEUE, durable=True)
            channel.confirm_delivery()
            channel.basic_publish(
                exchange="", routing_key=EXPORT_QUEUE, mandatory=True,
                body=json.dumps(job).encode("utf-8"),
                properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
            )
    except (pika.exceptions.AMQPError, OSError) as error:
        raise ConnectionError(
            "Could not confirm the export. Check RabbitMQ and the project .env credentials."
        ) from error
