# Clinic Appointment Management System (CAMS)

SCD course project by Farhan Ali (2K24/SWE/57), University of Sindh. Instructor: Engr. Aamir Mal.

A clinic website (Flask + SQLite) for managing patients, doctors and appointments, with automatic
double-booking prevention and role-based access (admin / receptionist). A console version is included too.

![Booking page](docs/screenshots/4_book.png)

## Run locally
```bash
pip install -r requirements.txt
python run_web.py          # open http://127.0.0.1:5000   (login: admin / admin123)
python main.py             # console version
python -m unittest discover -s tests -v    # 38 tests
```

## Architecture (layered)
`clinic/web/` (Flask) or `clinic/cli.py` -> `clinic/services.py` (business rules) -> `clinic/repositories.py` (SQL) -> SQLite.
`models.py`, `exceptions.py`, `validators.py` are shared; `app.py` wires everything together.

## Deploying
GitHub Pages cannot run Flask. Use a Python host (Render, PythonAnywhere, ...): build `pip install -r requirements.txt`,
start `gunicorn run_web:app --workers 1 --threads 1` (see `Procfile`) and set the environment variables
`SECRET_KEY` and `CLINIC_ADMIN_PASSWORD`. Free hosts reset local files, so the SQLite data may not persist.

## Docs
`docs/SCD_Project_Report.docx` (full report) and `docs/diagrams/` (use case, class, activity, sequence, DFD 0/1, ERD; sources included).
