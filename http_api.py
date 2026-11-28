from pathlib import Path
from typing import Annotated, Literal

from docling.exceptions import ConversionError
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from document_processing.conversion import pdf_to_markdown
from document_processing.markdown_output import save_markdown
from scraping.research.analysis import analyze_document
app = FastAPI()

MAX_PDF_BYTES = 10 * 1024 * 1024

DocumentType = Literal["Laboratory report", "Discharge summary", "Referral"]


@app.post("/api/analyze-document")
async def analyze_document_endpoint(
    background_tasks: BackgroundTasks,
    document_type: Annotated[DocumentType, Form()],
    file: Annotated[UploadFile | None, File()] = None,
    document_text: Annotated[str, Form()] = "",
):
    # Text-only requests have no PDF bytes to forward.
    pdf_bytes = None
    if file is not None:
        pdf_bytes = await file.read(MAX_PDF_BYTES + 1)

        if not pdf_bytes:
            raise HTTPException(status_code=400, detail="The PDF is empty.")

        if len(pdf_bytes) > MAX_PDF_BYTES:
            raise HTTPException(status_code=413, detail="The PDF must be 10 MB or smaller.")

        if b"%PDF-" not in pdf_bytes[:1024]:
            raise HTTPException(status_code=400, detail="The file is missing a PDF header.")

                # Gemini needs the extracted Markdown before analysis can start.
        try:
            document_text = await run_in_threadpool(pdf_to_markdown, pdf_bytes)
        except (ConversionError, ValueError) as error:
            raise HTTPException(
                status_code=422,
                detail="The PDF could not be converted to Markdown.",
            ) from error
    elif not document_text.strip():
        raise HTTPException(status_code=400, detail="Enter document text or attach a PDF.")

    result = await run_in_threadpool(analyze_document, document_text, document_type)

    if file is not None:
        # Save the comparison copy after sending the analysis response.
        background_tasks.add_task(
            save_markdown, document_text, Path(file.filename or "document.pdf"),
        )
    return {
        "status": "ok",
        "file_name": file.filename if file is not None else None,
        "size_bytes": len(pdf_bytes) if pdf_bytes is not None else 0,
        "document_type": document_type,
        "missing_fields": result.missing_fields,
    }