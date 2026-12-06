# MedBrief

A Python console application that links patient records, documents, and laboratory measurements from XML files. It filters measurements by patient or missing information and exports the results as JSON and XML.

The console application is the first stage of MedBrief, a project to help prepare medical documentation with AI. All sample data is synthetic.

## Getting started

The XML console application requires **Python 3.9 or later** and uses the standard library modules `xml.etree.ElementTree`, `pathlib`, and `json`. Dependencies for the scraping script (`beautifulsoup4` and `requests`) are listed in `requirements.txt`.

Clone the repository and create a `.venv` virtual environment in the project root.

```bash
git clone https://github.com/FZS187/MedBrief.git
cd MedBrief
python -m venv .venv
```

If your system uses the `python3` command, create the environment with `python3 -m venv .venv`.

Activate the environment in your terminal.

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Windows CMD:**

```cmd
.venv\Scripts\activate.bat
```

**Linux / macOS (Bash or Zsh)**

```bash
source .venv/bin/activate
```

With the environment active, install the dependencies and run the application.

```bash
python -m pip install -r requirements.txt
python py_xml/reading_xml.py
```

Activate the existing environment in each new terminal. Reinstall the dependencies when `requirements.txt` changes. Run the following command to leave the environment.

```bash
deactivate
```

Git ignores `.venv/`. Each developer creates a local environment from `requirements.txt`.

## gRPC

The unary `MedBriefService.AnalyzeDocument` RPC calls the existing
`scraping.research.analysis.analyze_document` function. It accepts document text
and type, and returns `document_type`, `summary`, and `missing_fields` as typed
protobuf fields.

Flow: CLI -> generated stub -> local gRPC server -> Gemini API ->
protobuf response.

Run all commands below from `C:\Users\User\MedBrief` in **Windows PowerShell**,
using Python 3.12+ and the existing `.venv`.

Install dependencies and generate the protobuf code:

```powershell
cd C:\Users\User\MedBrief
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m grpc_tools.protoc -I . --python_out=. --grpc_python_out=. grpc_api/medbrief.proto
```

The compiler generates `grpc_api/medbrief_pb2.py` and
`grpc_api/medbrief_pb2_grpc.py`. Do not edit these files by hand; regenerate them
after changing the `.proto` contract.

Create an API key in [Google AI Studio](https://aistudio.google.com/apikey) and
add `GEMINI_API_KEY` to the server environment or the root `.env` file. Keep
the other entries in `.env`.

```dotenv
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

`GEMINI_MODEL` is optional. The server defaults to `gemini-3.5-flash-lite` and
uses the Gemini Interactions API. Use synthetic document text.

**Terminal 1 - server:**

```powershell
.\.venv\Scripts\python.exe -m grpc_api.server
```

Expected startup message: `MedBrief gRPC listening on 127.0.0.1:50051`.
This is a local development configuration with an insecure channel, without
TLS or authentication. Stop the server with **Ctrl+C**.

**Terminal 2 - client:**

```powershell
.\.venv\Scripts\python.exe -m grpc_api.client --document-type "Laboratory report" --text "Synthetic patient TEST-001. Laboratory report dated 2026-11-15: HbA1c 7.2 %. Glucose 8.1 mmol/L."
```

Successful output has this shape; the summary and missing fields depend on the
model response:

```text
Document type: Laboratory report
Summary: <document summary>
Missing fields:
- <missing field, or None if nothing was reported missing>
```

Valid document types are `Laboratory report`, `Discharge summary`, and `Referral`.
The default RPC timeout is 70 seconds; use `--timeout 10` to change it. The
server limits the external request to 60 seconds or the remaining RPC deadline,
whichever is shorter.

With the server running, this invalid-input check runs locally:

```powershell
.\.venv\Scripts\python.exe -m grpc_api.client --document-type "Laboratory report" --text " "
```

Expected: `gRPC INVALID_ARGUMENT: Document text is required.`
An unsupported `--document-type "Unknown"` also returns `INVALID_ARGUMENT`.

Stop the server, then repeat the client command with `--timeout 3`. Expected:
`gRPC UNAVAILABLE` with a connection error. The client exits with code 1 on RPC
failure; `$LASTEXITCODE` shows the exit code in PowerShell.

Other statuses distinguish missing configuration or rejected credentials
(`FAILED_PRECONDITION`), external connection/server failures (`UNAVAILABLE`),
quota/rate limits (`RESOURCE_EXHAUSTED`), timeouts (`DEADLINE_EXCEEDED`), and
invalid or failed model output (`INTERNAL`). Failures never return an empty
successful analysis.

## Running the document-analysis page

Run from the project root in PowerShell. The page calls the same Gemini analysis
function directly and reads `GEMINI_API_KEY` from the environment or root `.env`.

```powershell
.\.venv\Scripts\python.exe -m streamlit run document_app.py --server.address=127.0.0.1
```

Select `Laboratory report`, paste `Synthetic report. Glucose 8.1. HbA1c 7.2%.` and
click **Analyze**. The page displays the summary, missing fields, and JSON.

## Running the open-data visualization

From the project root, run in **Windows PowerShell**:

```powershell
.\.venv\Scripts\python.exe -m streamlit run open_data/open_data.py
```

## Running the public research app (SearXNG, RabbitMQ, and Streamlit)

This optional research tool is separate from the XML console app above. It uses
Streamlit and Frankensurf in WSL, with SearXNG and RabbitMQ running in Docker
Desktop. A separate Python worker exports selected articles.

### First-time setup

Requirements: Docker Desktop running Linux containers, Ubuntu in WSL, and Python
3.12 or newer inside Ubuntu. Keep the Windows `.venv` separate from the WSL
environment.

Open Ubuntu from **PowerShell**:

```powershell
wsl -d Ubuntu
```

Run the following commands **inside WSL**, from the project folder. Adjust the
path if your checkout is elsewhere:

```sh
cd /mnt/c/Users/User/MedBrief
python3 --version
```

Create the Linux environment only if `.research-dev/venv-wsl` does not already
exist:

```sh
python3 -m venv .research-dev/venv-wsl
```

If Ubuntu reports that `ensurepip` is unavailable, install its venv support with
`sudo apt install python3-venv`, then repeat the creation command.

Install both sets of Python dependencies into that same Linux environment:

```sh
./.research-dev/venv-wsl/bin/python -m pip install -r requirements.txt -r scraping/research/requirements.txt
```

Directly naming the Linux interpreter avoids accidentally using Windows Python.
Repeat installation when either requirements file changes.

Compose needs a local `.env` file in the project root containing
`SEARXNG_SECRET=<random value>`. This is an internal SearXNG key, not a paid API
key. If `.env` is missing, create it once **inside WSL**:

```sh
if [ ! -f .env ]; then
    python3 -c "import secrets; from pathlib import Path; Path('.env').write_text('SEARXNG_SECRET=' + secrets.token_hex(32) + '\n', encoding='utf-8')"
fi
```

The `.env` file is ignored by Git. SearXNG settings are in
`searxng/settings.yml`; HTML and JSON responses are enabled.

### Start SearXNG

Open Docker Desktop. In **PowerShell**, from the project root, run:

```powershell
docker compose up -d searxng
docker compose ps
```

The `-d` option runs SearXNG in the background, so this terminal can be closed.
Open <http://localhost:8088> to check its interface. To inspect service messages:

```powershell
docker compose logs --tail=80 searxng
```

### Start the research app

In **WSL**, from the project root, run:

```sh
cd /mnt/c/Users/User/MedBrief
./.research-dev/venv-wsl/bin/python -m streamlit run scraping/research/app.py --server.address 127.0.0.1
```

Keep this terminal open and visit <http://localhost:8501>, or the address printed
by Streamlit. Search requires at least two letters. A new search replaces the
previous results and clears selection; selecting rows updates the counter
without starting another search.

The adapter uses automatic routing restricted to free sources, with paid
fallbacks disabled. It can use the local Docker SearXNG instance. Its internal
state is stored under `~/.local/share/medbrief/frankensurf` in WSL, outside the
Windows-mounted project, to avoid filesystem ownership errors.

If search fails, distinguish these cases:

- `No results found.`: the search returned no usable results without a reported failure.
- Partial coverage: useful results were kept, but some sources failed.
- CAPTCHA or access denied: an upstream source refused the request; restarting
  Docker does not guarantee that the source will accept another request.
- `PROVIDER_DOWN`: check the container and whether WSL can reach
  `http://127.0.0.1:8088`. Opening it from Windows alone does not prove WSL access.

### Export selected articles to Markdown

Before starting RabbitMQ for the first time, add `RABBITMQ_PASSWORD` with a
unique local password to the same project `.env` file. RabbitMQ uses the
username `medbrief` by default. Keep the existing `SEARXNG_SECRET` entry.

In **PowerShell**, from the project root, start the broker.

```powershell
docker compose up -d rabbitmq
```

In a second **WSL** terminal, start the worker. Use the same environment as
the Streamlit app and keep both terminals open.

```sh
cd /mnt/c/Users/User/MedBrief
./.research-dev/venv-wsl/bin/python -m scraping.research.export_worker
```

Search in Streamlit, select the rows you want, and click **Export selected**.
You can run another search while the worker runs. The **Exports** section
updates automatically and shows the path to each saved article or the reason
it failed. Find the Markdown files and `status.json` under
`research/exports/<search>-<job-id>/`. The worker reads public HTML, Markdown,
and plain text using free HTTP. PDF files are reported as unsupported.

For a demo, queue two articles with the worker stopped and start a different
search. Then start the worker and watch the original batch finish in **Exports**.
The list of exports belongs to the current browser session. Saved files stay
on disk after you close the tab.

### Stop and update

Stop Streamlit and the worker with **Ctrl+C** in their WSL terminals. Stop
SearXNG and RabbitMQ from the project root in PowerShell.

```powershell
docker compose stop searxng rabbitmq
```

Start it again with `docker compose up -d searxng`. To fetch a newer SearXNG image
and recreate the container while keeping its settings and data:

```powershell
docker compose pull searxng
docker compose up -d searxng
```

The `latest` image tag does not automatically update an already downloaded image.

## Using the XML console application

At startup, the application reads the three input files, checks for duplicate IDs, validates record links, and displays the following menu.

```text
1 - Measurements for a selected patient
2 - Measurements with a missing value or unit
Choose a filter (1/2):
```

### 1. Filter by patient

Choose option `1` and enter a patient ID.

```text
Choose a filter (1/2): 1
Enter the patient ID: P001
```

With the sample data, the filter returns three measurements for Marko Novak.

| Measurement | Document | Name    | Value    | Unit   |
| ------- | -------- | ------- | -------- | ------ |
| `M001`  | `D001`   | HbA1c   | 7.2      | %      |
| `M002`  | `D001`   | Glucose | 8.1      | mmol/L |
| `M003`  | `D002`   | HbA1c   | 6.8      | %      |

The application prints the results as dictionaries. It also accepts `p001` because it converts the ID to uppercase.

### 2. Filter incomplete measurements

Choose option `2`.

```text
Choose a filter (1/2): 2
```

The filter finds measurements with a missing value or unit. The sample data returns the following measurements.

| Measurement | Missing information |
| ------- | ------------------ |
| `M005`  | Value              |
| `M007`  | Unit               |
| `M010`  | Value              |
| `M013`  | Unit               |

An invalid menu choice exits the application with the message `Invalid selection.`

## Data and relationships

Each input file contains **15 records**.

| File                 | Contents                                                |
| -------------------- | ------------------------------------------------------- |
| `data/pacienti.xml`   | Patient ID, given name, family name, and date of birth  |
| `data/dokumenti.xml`  | Document ID, patient ID, title, type, and date          |
| `data/meritve.xml`    | Measurement ID, document ID, name, value, unit, and page |

Each record has a unique `id` attribute. Each document links to a patient through `pacientId`, and each measurement links to a document through `dokumentId`.

A patient can have multiple documents, and a document can have multiple measurements. The application joins records by ID and includes the patient and source document details in each measurement record.

The files include text, numbers, dates in `YYYY-MM-DD` format, and intentionally empty values for testing the filters.

## Exported results

After you choose a filter, the application prints the results and writes them to two files.

- [`filtered/filtrirano.json`](filtered/filtrirano.json) contains a list of JSON objects.
- [`filtered/filtrirano.xml`](filtered/filtrirano.xml) contains `<meritev>` elements inside the `<meritve>` root element.

Each exported record contains patient, measurement, and source document information, including the page number. Empty fields stay empty.

The sample output files contain the four incomplete measurements from the second filter. Each export overwrites both files with the latest results.

If a filter finds no results, the application exports an empty JSON list and an XML file with no measurement elements. The application writes to the existing `filtered/` directory included in the repository.

## ID and relationship validation

The application stops with a `ValueError` in any of these cases.

- A duplicate patient, document, or measurement ID within the same record type.
- A document that references a patient who does not exist.
- A measurement that references a document that does not exist.

A measurement with a missing value or unit is valid and appears in the incomplete measurements filter.

## Project layout

| Path                                     | Purpose                                                              |
| ---------------------------------------- | -------------------------------------------------------------------- |
| `py_xml/reading_xml.py`                   | Reads, validates, links, filters, and exports XML data                 |
| `data/`                                  | Three XML input files                                                |
| `filtered/`                              | Sample output files and subsequent exports                           |
| `project_info/Predstavitev_Projekta.pdf`   | Presentation of the broader project idea                             |
| `README.md`                              | Application overview and usage instructions                         |

## Future development

The [project presentation](project_info/Predstavitev_Projekta.pdf) describes planned work on retrieving documents through the Google Drive API, processing PDFs, generating summaries with source references through the Gemini API, and building an interface for reviewing and confirming results.

- **Patient history in model context.** When analysis is available per patient, include the summary of every prior report for that patient dated within the preceding six months in the context sent to the model.

These features are outside the scope of the XML console application.

## Author

Filip Sekulović

Informatics and Data Technologies, University of Maribor, FERI
