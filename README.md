# College Grievance Redressal System (CGRS)

A local, integrated college project using **HTML, CSS, JavaScript, Python Flask, and SQLite**. The frontend forms submit to Flask routes; Flask validates requests, reads/writes SQLite records, and returns rendered pages. No separate database server or Firebase account is required.

## Included functionality

- Student registration with unique roll number and email, validation, and hashed passwords
- Student login with email or roll number
- Grievance submission with category, subject, description, optional attachment, and generated grievance ID
- Student dashboard, grievance list, detail view, status tracking, and status history
- Admin login and dashboard with totals/status counts
- Assignment to a department and responsible authority
- Status updates, remarks, and resolution details (resolution is required)
- Reports filtered by date, category, and status; CSV export
- SQLite schema and automatic table creation
- `/health` endpoint to check that the app and database connection are working
- Basic integration tests for database connectivity, registration/login, grievance submission, and admin reports

## Requirements

- Python 3.10 or newer
- Internet connection for the first `pip install` only

## Run on macOS using normal Terminal

1. Download and extract `CGRS_Prototype.zip`.
2. Open Terminal and change into the extracted project folder. If it is in Downloads:

   ```bash
   cd ~/Downloads/CGRS_Prototype
   ```

3. Create and activate a virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

4. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

5. Start the backend server:

   ```bash
   python3 app.py
   ```

6. Open **http://127.0.0.1:5000** in your browser. Keep Terminal open while using the site.
7. To verify database connectivity, open **http://127.0.0.1:5000/health**. A working setup returns JSON similar to `{"status":"ok","application":"CGRS","database":"connected"}`.

## Demo admin account

- Admin ID: `admin`
- Password: `Admin@123`

Register a student account from the home page, log in, submit a grievance, and check its status. Then log out and log in as the demo admin to assign/update/resolve grievances and view reports.

## Backend and database details

- `app.py` — Flask backend, routing, validation, authentication, file handling, report generation, and database operations
- `cgrs.db` — SQLite database created automatically on first start
- `schema.sql` — readable SQL schema for the database tables
- `templates/` — HTML pages rendered by Flask
- `static/` — CSS and JavaScript
- `uploads/` — uploaded supporting documents; created automatically
- `.env.example` — optional environment variable examples
- `test_app.py` — basic backend/database integration tests

The database contains `students`, `admins`, `grievances`, and `status_history` tables. Passwords are stored as hashes, not plain text. SQLite is stored locally, so submitted data persists between app restarts unless `cgrs.db` is deleted.

### Run the integration tests

With the virtual environment activated and dependencies installed:

```bash
python3 -m unittest -v test_app.py
```

### Optional configuration

The app works without an `.env` package. Environment variables can be set directly in Terminal before starting the app, for example:

```bash
export CGRS_SECRET_KEY="replace-with-a-long-random-secret"
export CGRS_DEBUG=false
python3 app.py
```

`CGRS_DATABASE_PATH` can optionally point to a different SQLite file. `PORT` can change the server port. The app defaults to debug mode **off**.

## Troubleshooting

- **`cd: no such file or directory`** — confirm where the ZIP was extracted; type `ls ~/Downloads` to view the folder name.
- **`python3: command not found`** — install Python 3 and reopen Terminal.
- **`No module named flask`** — activate the virtual environment and run `pip install -r requirements.txt`.
- **Port 5000 is already in use** — stop the other local app or run `export PORT=5001` before `python3 app.py`, then visit `http://127.0.0.1:5001`.
- **Reset demo database** — stop the server with `Control + C`, then delete `cgrs.db`. It will be recreated at next start. This permanently deletes the stored demo records. Remove uploaded files from `uploads/` separately if you also want to clear attachments.

## Important security note

This is a classroom prototype, not a production-ready system. Before real institutional use, configure a strong secret key, add CSRF protection, enforce HTTPS, add rate limiting and password-reset workflows, review uploaded-file scanning and access controls, and follow the institution's privacy and data-retention policies. Change the demo admin password before any shared demonstration.
