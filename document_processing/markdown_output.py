# Save converted documents as Markdown files.
# MedBrief uses these files to compare conversions with the original PDFs.

from pathlib import Path


def save_markdown(markdown: str, pdf_path: Path) -> Path:
    project_dir = Path(__file__).resolve().parents[1]
    output_dir = project_dir / "md_Results"
    output_dir.mkdir(exist_ok=True)

    # Reuse the PDF name so each result is easy to match to its source.
    output_path = output_dir / pdf_path.with_suffix(".md").name
    output_path.write_text(markdown, encoding="utf-8", newline="\n")
    return output_path