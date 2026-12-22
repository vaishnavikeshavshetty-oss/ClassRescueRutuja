# ClassRescue — AIgnite 2026

A lightweight Flask + SQLite timetable rescue website based on the supplied AIgnite 2026 problem statement.

## Features
- Dashboard and today's timetable using the exact four sample sessions.
- Natural-language disruption reporting with clarification for unclear input.
- Automatic affected-class detection.
- Available teacher/room suggestions with reasons.
- Confirmation step before persistent timetable updates.
- Independent Python validation for teacher, class and room clashes.
- Sequential disruption handling against the latest saved timetable.
- Student notice generation and copy action.
- SQLite timetable and activity log; data persists across restarts.
- Resource availability shown in the UI using the exact free periods in the PDF.

## Run on Windows
1. Install Python 3.10+ and enable **Add Python to PATH**.
2. Extract the ZIP and open this folder.
3. Double-click `run.bat` (or `START_CLASSRESCUE.bat`).
4. The script creates `.venv`, installs Flask from `requirements.txt`, and starts the server.
5. Open http://127.0.0.1:5000.

## Test
After dependencies are installed, run:

```bash
python -m unittest discover -s tests -v
```

## Competition sample checks
- `Patil sir is on leave after 11` → SY-B DSA, 11–12, Patil is replaced by Deshmukh.
- `Lab 2 PCs are down today` after confirming the first issue → SY-A DBMS Lab moves from Lab 2 at 11–12 to Lab 1 at 12–1; Kulkarni remains available.

The parser is lightweight, explainable rule-based NLP; no paid AI service or API key is required. All replacement proposals are checked by deterministic Python validation, not trusted to the language parser.
