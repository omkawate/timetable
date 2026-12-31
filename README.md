# SmartSched for Windows x64

[Download the full portable app with the academic database](https://raw.githubusercontent.com/omkawate/timetable/smartsched-professor-download/SmartSched-Professor-Win64.zip)

Extract all files and run SmartSched.exe. Qwen weights are optional and downloaded separately.

[Existing installation update](https://raw.githubusercontent.com/omkawate/timetable/smartsched-professor-download/SmartSched-Professor-Update.zip) · [Source code](https://github.com/omkawate/timetable/tree/smartsched-professor)

Includes Smart Import faculty selection by division and batch, coordinated generation and the local classifier. The training folder contains 1,000 synthetic examples and a Qwen training script. No fine-tuned Qwen weights are included.

Open **Planning desk** in the sidebar for term copying, readiness checks, what-if analysis, substitutions, sign-off, export design and access settings. [Read the guide](https://github.com/omkawate/timetable/blob/smartsched-professor/PLANNING_DESK.txt). Use the update ZIP for existing installations. Keep the full package separate from your current data folder.

[Download Python source](https://raw.githubusercontent.com/omkawate/timetable/smartsched-professor-download/SmartSched-Python-Source.zip)

For source installs run start_windows.bat in a new folder. Standard 64-bit CPython 3.10–3.14 works directly. On a Python 3.15-only Windows machine the launcher uses uv to provide isolated Python 3.14 for OR-Tools. Internet is required for first setup. The portable download still includes Python 3.12.
