# Named-pipe lab completeness demo

This coursework demo checks synthetic laboratory reports from MedBrief's XML
data. The Streamlit process sends the report ID and measurement IDs, names,
values, units, and source pages as JSON over the Windows named pipe
`\\.\pipe\medbrief_lab_check`. A separate Python process runs MedBrief's
existing completeness check and returns the number of rows checked and any
missing fields. The page displays the response.

Run both commands from the project root in Windows PowerShell, using the
project's `.venv` with Streamlit installed.

**Terminal 1**

```powershell
.\.venv\Scripts\python.exe -m named_pipes.server
```

**Terminal 2**

```powershell
.\.venv\Scripts\python.exe -m streamlit run named_pipes/app.py --server.address 127.0.0.1
```

Open the address Streamlit prints. Select `D004` and click **Check completeness**.
The issues table should include `M005` with a missing value. Select `D001` to
see the all-complete result.

To demonstrate recovery, stop the server with **Ctrl+C**, then submit again.
The page should show a connection or timeout message and keep the selected
report. Start the server again and submit from the same page.
