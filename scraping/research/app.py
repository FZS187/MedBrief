import asyncio

import grpc
import streamlit as st

from grpc_api.client import analyze_document
from scraping.research.adapter import search_query
from scraping.research.analysis import DOCUMENT_TYPES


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


def main() -> None:
    """Search public sources and count the selected result rows."""

    st.set_page_config(page_title="MedBrief research", layout="wide")
    st.title("MedBrief research")
    st.caption("Search public sources and select links for later export.")

    st.subheader("Analiza dokumenta")
    with st.form("document_analysis"):
        document_type = st.selectbox("Vrsta dokumenta", DOCUMENT_TYPES)
        document_text = st.text_area(
            "Besedilo dokumenta",
            help="Prilepite besedilo po pretvorbi dokumenta.",
            height=200,
        )
        analyze_clicked = st.form_submit_button("Analiziraj")

    st.session_state.setdefault("document_analysis_result", None)
    st.session_state.setdefault("document_analysis_input", None)
    current_input = (document_type, document_text)
    if st.session_state["document_analysis_input"] != current_input:
        st.session_state["document_analysis_result"] = None
    if analyze_clicked:
        st.session_state["document_analysis_result"] = None
        try:
            with st.spinner("Analiziram dokument..."):
                result = analyze_document(document_text, document_type)
        except grpc.RpcError as error:
            st.error(f"{error.code().name}: {error.details()}")
        else:
            st.session_state["document_analysis_result"] = result
            st.session_state["document_analysis_input"] = current_input

    analysis = st.session_state["document_analysis_result"]
    if analysis is not None:
        st.caption(f"Vrsta: {analysis.document_type}")
        st.subheader("Povzetek")
        st.text(analysis.summary)
        st.subheader("Manjkajoči podatki")
        if analysis.missing_fields:
            for field in analysis.missing_fields:
                st.text(f"• {field}")
        else:
            st.success("Ni manjkajočih podatkov.")

    # Initialize once; checkbox clicks must not erase the saved search.
    if "research_index" not in st.session_state:
        st.session_state["research_index"] = None
        st.session_state["research_table_version"] = 0

    query = st.text_input("Search query", key="research_query")
    # Validate only when Search is clicked, not when the table selection changes.
    if st.button("Search"):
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
    results = index["results"] if index is not None else []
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


if __name__ == "__main__":
    main()
