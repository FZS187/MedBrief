# Show the completeness results for a synthetic laboratory report in Streamlit.
# This MedBrief coursework page sends the selected report to the named-pipe server.

import sys

import streamlit as st

from named_pipes.client import check_report
from py_xml.reading_xml import DOCUMENTS_PATH, MEASUREMENTS_PATH, load_documents, load_measurements


st.set_page_config(page_title="Laboratory report completeness")
st.title("Laboratory report completeness")
st.caption("Choose a synthetic report to check for missing measurement values and units.")

if sys.platform != "win32":
    st.info("Run this demo on Windows.")
    st.stop()

documents = load_documents(DOCUMENTS_PATH)
measurements = load_measurements(MEASUREMENTS_PATH)
reports_with_measurements = {row["dokumentId"] for row in measurements}
report_ids = [
    document["id"] for document in documents
    if document["vrsta"] == "Laboratorij" and document["id"] in reports_with_measurements
]

with st.form("lab_check"):
    report_id = st.selectbox("Report ID", report_ids, key="lab_report")
    submitted = st.form_submit_button("Check completeness")

if submitted:
    # Send only the report fields needed for the check, without patient details.
    rows = [
        {
            "id": row["id"], "name": row["naziv"], "value": row["vrednost"] or "",
            "unit": row["enota"] or "", "page": row["stran"] or "",
        }
        for row in measurements if row["dokumentId"] == report_id
    ]
    try:
        with st.spinner("Checking the report..."):
            result = check_report(report_id, rows)
    except (ConnectionError, TimeoutError, ValueError) as error:
        st.warning(str(error))
    else:
        if "error" in result:
            st.error(result["error"])
        else:
            st.write(f"Checked {result['checked_count']} measurements in **{report_id}**.")
            if result["issues"]:
                st.dataframe(
                    result["issues"],
                    hide_index=True,
                    alt="Measurements with missing values or units.",
                    column_config={
                        "id": "Measurement ID", "name": "Measurement",
                        "page": "Source page", "missing_fields": "Missing fields",
                    },
                )
            else:
                st.success("All measurements have a value and unit.")
