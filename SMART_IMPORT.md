# Smart Import

Use the sidebar in SmartSched. Select the academic year and semester in Academic setup before opening Smart Import. Verify the destination shown above the text box. The active term determines the semester. The AI cannot switch terms.

## Local model

Open SmartSched.exe and accept the one-time Qwen2.5 1.5B download on the first computer. The bundled llama.cpp engine starts locally on demand. Once the verified GGUF file is in AI, transfer the full folder to work offline. See START_HERE.txt for manual setup and troubleshooting.

## Review an import

1. Paste a small section or load a .docx, .xlsx or UTF-8 .txt file. Check the extracted text. Word tables can lose column alignment. Excel uses saved values across sheets. Scanned pages need transcription first. The file limit is 4 MB, with up to 8,000 characters and 150 rows per import.
2. Choose **Read with Qwen**. For example, try the following on a test database.

       Second Year, Division A
       Operating Systems (OS204) theory, RVB, 3 lectures per week
       Operating Systems Lab (OSL204), A1, KJ, 1 practical per week

3. Compare the preview with the original. The model may omit or misinterpret lines. Correct or remove rows and enter missing official subject codes. Use existing faculty, divisions and batches. Include one row per practical batch. Counts are weekly sessions. Missing counts default to three lectures or one other session. Set projects in blocks, e.g. three four-hour blocks for 12 hours. Leave faculty blank for independent projects. Use a separate timing row with 24-hour times for shared faculty availability.
4. Click **Validate rows**. Review every assignment and shared change. Existing assignments cannot be overwritten here. Use Academic setup for replacements, new faculty, elective combinations and room preferences.
5. Tick the confirmation box and click **Back up & import**. The app backs up the SQLite database in the adjacent backups folder, then saves the reviewed changes. Timing edits affect all terms. Saved timetable snapshots remain unchanged. Generate a new timetable separately to apply new data.

## Without Qwen

Select **Structured rows** to paste pipe-separated or tab-separated data. Follow the template on screen and omit the header. Example rows below are illustrative.

    SE|A||lecture|Operating Systems|OS204|RVB|3
    SE|A|A1|lab|Operating Systems Lab|OSL204|KJ|1
    |||timing|||RVB||09:45|17:45

AI Chat also offers optional Qwen explanations alongside the existing local checks. Chat is read-only. Verify any generated explanation against the checks.
