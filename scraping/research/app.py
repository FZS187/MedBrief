import asyncio
import json

import streamlit as st

from scraping.research.adapter import search_query
from scraping.research.exports import PROJECT_ROOT, export_folder, make_export_job, publish_export,export_status_path


def validate_query(query: str) -> str:
    """Return the trimmed query if it contains at least two letters."""
    query = query.strip()

    # Count letters rather than all characters, so numbers alone cannot pass.
    letter_count = 0
    for character in query:
        if character.isalpha():
            letter_count += 1

    if letter_count < 2:
        raise ValueError("Enter a search query containing at least two letters.")
    return query


def show_exports(jobs: list[dict], polling: bool) -> None:
    """Display export progress without running another search."""
    for job in reversed(jobs):
        folder = export_folder(job)
        st.subheader(job["query"])
        st.caption(folder.relative_to(PROJECT_ROOT).as_posix())
        try:
            progress = json.loads(export_status_path(job).read_text(encoding="utf-8"))
        except FileNotFoundError:
            st.info("Queued")
            continue
        except (OSError, ValueError):
            st.warning("The export status is temporarily unavailable.")
            continue

        articles = progress["articles"]
        total = len(job["articles"])
        if progress["state"] == "finished":
            job["finished"] = True
            saved = sum(article["status"] == "saved" for article in articles)
            partial = sum(article["status"] == "partial" for article in articles)
            failed = len(articles) - saved - partial
            st.write(f"Finished · {saved} saved, {partial} partial, {failed} failed")
        else:
            st.progress(len(articles) / total, text=f"Exporting · {len(articles)} of {total} processed")

        for article in articles:
            st.text(f"{article['status'].capitalize()} · {article['title']}")
            if article["filename"]:
                st.code((folder / article["filename"]).relative_to(PROJECT_ROOT).as_posix(), language="text")
            if article["reason"]:
                st.text(article["reason"])

    # Rebuild the fragment once to remove its timer after the last active job.
    if polling and all(job.get("finished") for job in jobs):
        st.rerun()


def main() -> None:
    """Search public sources and export selected results in the background."""

    st.set_page_config(page_title="MedBrief research", layout="wide")
    st.title("MedBrief research")
    st.caption("Search public sources and export selected articles to Markdown.")

    # Initialize once; checkbox clicks must not erase the saved search.
    if "research_index" not in st.session_state:
        st.session_state["research_index"] = None
        st.session_state["research_table_version"] = 0

    with st.form("research_search", enter_to_submit=True, border=False):
        query = st.text_input("Search query", key="research_query")
        submitted = st.form_submit_button("Search")

    # Validate only on form submission so table selection does not repeat the search.
    if submitted:
        try:
            cleaned_query = validate_query(query)
        except ValueError as error:
            st.error(str(error))
        else:
            # Replace the old search and reset selection, even for an empty answer.
            st.session_state["research_index"] = None
            st.session_state["research_table_version"] += 1
            try:
                with st.spinner("Searching..."):
                    st.session_state["research_index"] = asyncio.run(search_query(cleaned_query))
            except Exception as error:
                # Keep unexpected search errors visible on subsequent checkbox reruns too.
                st.session_state["research_index"] = {
                    "results": [], "status": "failed", "error": str(error),
                }

    index = st.session_state["research_index"]
    results = index["results"][:15] if index is not None else []
    if index is not None:
        if index["status"] == "failed":
            st.error(index["error"] or "Search failed.")
        elif index["status"] == "partial":
            st.warning(index["error"] or "Some search sources failed. Results may be incomplete.")
        elif index["status"] == "empty":
            st.info("No results found.")

    # Reserve a place above the table; we can fill it after reading the selection.
    count_placeholder = st.empty()
    # Let the table track selection while the article details stay read-only.
    selection_event = st.dataframe(
        results,
        height="content",
        hide_index=True,
        key=f"research_row_selection_{st.session_state['research_table_version']}",
        on_select="rerun",
        selection_mode="multi-row",
        alt="Public research results with row selection and source links.",
        column_config={
            "id": "ID",
            "title": "Title",
            "url": st.column_config.LinkColumn("Source", display_text="Open source"),
            "snippet": "Description",
        },
    )

    # The table returns selected row positions; the list length is our count.
    selected_rows = selection_event["selection"]["rows"]
    count = len(selected_rows)
    count_placeholder.write(f"Selected: {count}")

    if st.button("Export selected", disabled=not selected_rows):
        job = make_export_job(index["query"], results, selected_rows)
        try:
            publish_export(job)
        except (ConnectionError, ValueError) as error:
            st.error(str(error))
        else:
            st.session_state.setdefault("research_exports", []).append(job)

    jobs = st.session_state.get("research_exports", [])
    if jobs:
        st.header("Exports")
        polling = any(not job.get("finished") for job in jobs)
        st.fragment(show_exports, run_every=2 if polling else None)(jobs, polling)


if __name__ == "__main__":
    main()
