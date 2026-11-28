# Convert one PDF to Markdown text.
# MedBrief uses the text to check how faithfully Docling reads reports.

from io import BytesIO

from docling.datamodel.base_models import ConversionStatus, DocumentStream, InputFormat
from docling.document_converter import DocumentConverter

# Reuse Docling's loaded models across PDF conversions.
PDF_CONVERTER = DocumentConverter(allowed_formats=[InputFormat.PDF])

def pdf_to_markdown(pdf_bytes: bytes) -> str:

    with BytesIO(pdf_bytes) as stream:
        source = DocumentStream(name="document.pdf", stream=stream)
        result = PDF_CONVERTER.convert(source, raises_on_error=False)

    # A partial conversion can hide rows we need to check.
    if result.status != ConversionStatus.SUCCESS:
        raise ValueError(f"PDF conversion did not complete ({result.status.value}).")

    markdown = result.document.export_to_markdown()
    if not markdown.strip():
        raise ValueError("The PDF conversion returned empty Markdown.")

    return markdown