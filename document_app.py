import streamlit as st
from requests.exceptions import HTTPError, RequestException, Timeout

from scraping.research.analysis import DOCUMENT_TYPES, analyze_document


st.set_page_config(page_title="MedBrief · Document analysis")
st.title("Document analysis")
st.caption("Use synthetic data for testing. Gemini receives the text and the selected PDF.")

with st.form("document_analysis"):
    document_type = st.selectbox("Document type", DOCUMENT_TYPES)
    document_text = st.text_area("Document text", height=200)
    document_pdf = st.file_uploader("PDF document", type=["pdf"], max_upload_size=10)
    submitted = st.form_submit_button("Analyze")

if submitted:
    try:
        with st.spinner("Analyzing document..."):
            result = analyze_document(
                document_text, document_type,
                pdf_bytes=document_pdf.getvalue() if document_pdf is not None else None,
            )
    except RuntimeError:
        st.error("Set GEMINI_API_KEY in the .env file in the project root.")
    except ValueError as error:
        st.error(str(error))
    except Timeout:
        st.error("The Gemini request timed out.")
    except HTTPError as error:
        status = error.response.status_code
        if status == 429:
            st.error("Gemini's rate limit or quota was exceeded.")
        elif status == 503:
            st.error("Gemini is temporarily unavailable (HTTP 503). Try again in a few minutes.")
        else:
            st.error(f"Gemini rejected the request (HTTP {status}). Check the API key and selected model.")
    except RequestException:
        st.error("Could not connect to the Gemini API.")
    else:
        st.subheader("Summary")
        st.text(result.summary)
        st.subheader("Missing information")
        for field in result.missing_fields:
            st.text(f"• {field}")
        if not result.missing_fields:
            st.write("Gemini did not identify any missing information.")
        with st.expander("JSON"):
            st.json(result.model_dump())
