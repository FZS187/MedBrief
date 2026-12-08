# Consume export requests and write Markdown files with per-article progress.
# This worker handles public article downloads for the MedBrief research app.

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from hashlib import sha256
from .indexes import canonical_url
import pika

from .adapter import open_article_runtime, read_article
from .exports import EXPORT_QUEUE, connect_to_broker, export_folder, filename_slug,export_status_path


def decode_job(body: bytes) -> dict:
    """Reject malformed messages before creating output folders."""
    job = json.loads(body)
    if not isinstance(job, dict) or not isinstance(job.get("query"), str) or not job["query"].strip():
        raise ValueError("An export requires a search query.")
    if "job_id" not in job:
        raise ValueError("An export requires a job ID.")
    export_folder(job)

    articles = job.get("articles")
    if not isinstance(articles, list) or not 1 <= len(articles) <= 20:
        raise ValueError("An export requires between 1 and 20 articles.")
    seen = set()
    for article in articles:
        if not isinstance(article, dict) or type(article.get("id")) is not int:
            raise ValueError("Each article needs a numeric result ID.")
        if article["id"] < 1 or article["id"] in seen:
            raise ValueError("Result IDs must be positive and unique within the export.")
        if not isinstance(article.get("title"), str) or not isinstance(article.get("url"), str):
            raise ValueError("Each article needs a title and URL.")
        seen.add(article["id"])
    return job


def write_atomic(path: Path, text: str) -> None:
    """Publish the file only after writing its entire contents."""
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(text, encoding="utf-8")
    pending.replace(path)


def save_article(folder: Path, query: str, article: dict, result: dict) -> str:
    """Save the extracted body with enough information to trace it to its source."""
    # Result IDs can change between searches, so use the URL to distinguish articles.
    url_hash = sha256(canonical_url(article["url"]).encode("utf-8")).hexdigest()[:12]
    name = f"{filename_slug(article['title'], 'article')}-{url_hash}.md"
    title = " ".join((result["title"] or article["title"]).split())
    retrieved_at = datetime.now(timezone.utc).isoformat()
    lines = [
        f"# {title}", "",
        f"- Original URL: {article['url']}",
        f"- Final URL: {result['final_url'] or article['url']}",
        f"- Query: {query}",
        f"- Result ID: {article['id']}",
        f"- Retrieved (UTC): {retrieved_at}",
        f"- Provider: {result['provider']}",
        f"- Status: {result['status']}",
        f"- Body format: {result['format']}",
    ]
    if result["reason"]:
        lines.append(f"- Note: {result['reason']}")
    lines.extend(["", result["body"], ""])
    write_atomic(folder / name, "\n".join(lines))
    return name


async def export_job(job: dict, connection) -> None:
    """Process each URL independently and preserve completed work on redelivery."""
    folder = export_folder(job)
    status_path = export_status_path(job)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status = {"state": "exporting", "articles": []}
    if status_path.exists():
        previous = json.loads(status_path.read_text(encoding="utf-8"))
        # A recorded failure is also a completed attempt. Reprocess missing files.
        status["articles"] = [
            item for item in previous["articles"]
            if not item["filename"] or (folder / item["filename"]).is_file()
        ]

    articles = status["articles"]
    completed = {item["id"] for item in articles}
    remaining = [article for article in job["articles"] if article["id"] not in completed]
    if remaining:
        write_atomic(status_path, json.dumps(status, indent=2))
        async with open_article_runtime() as web:
            for article in remaining:
                try:
                    result = await read_article(web, article["url"])
                except ValueError as error:
                    result = {"status": "failed", "reason": str(error)}

                filename = None
                if result["status"] in {"saved", "partial"}:
                    filename = save_article(folder, job["query"], article, result)
                articles.append({
                    "id": article["id"], "title": article["title"], "url": article["url"],
                    "status": result["status"], "reason": result["reason"], "filename": filename,
                })
                write_atomic(status_path, json.dumps(status, indent=2))
                # Service AMQP heartbeats between the bounded article reads.
                connection.process_data_events(time_limit=0)

    status["state"] = "finished"
    write_atomic(status_path, json.dumps(status, indent=2))


def main() -> None:
    """Process one queued batch at a time until the terminal is stopped."""
    try:
        with connect_to_broker() as connection:
            channel = connection.channel()
            channel.queue_declare(queue=EXPORT_QUEUE, durable=True)
            print(f"Waiting for export jobs on {EXPORT_QUEUE}.", flush=True)
            while True:
                delivery, _, body = channel.basic_get(queue=EXPORT_QUEUE, auto_ack=False)
                if delivery is None:
                    connection.sleep(1)
                    continue

                try:
                    job = decode_job(body)
                except ValueError as error:
                    print(f"Rejected invalid export request: {error}", flush=True)
                    channel.basic_reject(delivery.delivery_tag, requeue=False)
                    continue

                asyncio.run(export_job(job, connection))
                channel.basic_ack(delivery.delivery_tag)
                print(f"Finished export {export_folder(job).name}.", flush=True)
    except KeyboardInterrupt:
        print("Export worker stopped.")
    except (pika.exceptions.AMQPError, OSError, ValueError) as error:
        raise SystemExit(f"Export worker stopped: {error}") from error


if __name__ == "__main__":
    main()
