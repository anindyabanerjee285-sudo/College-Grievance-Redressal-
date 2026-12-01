import os, sqlite3, uuid, csv, io
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory, make_response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.environ.get("CGRS_DATABASE_PATH", os.path.join(BASE_DIR, "cgrs.db"))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("CGRS_SECRET_KEY", "change-this-secret-key-for-local-demo")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR

CATEGORIES = ["Academic", "Examination", "Fees", "Infrastructure", "Hostel", "Library", "Harassment / Safety", "Other"]
DEPARTMENTS = ["Academic Office", "Examination Cell", "Accounts Department", "Infrastructure", "Hostel Office", "Library", "Student Welfare", "Other"]
STATUSES = ["Submitted", "Under Review", "Assigned", "In Progress", "Resolved", "Rejected"]
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "doc", "docx", "txt"}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            roll_number TEXT NOT NULL UNIQUE COLLATE NOCASE,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            phone TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id TEXT NOT NULL UNIQUE COLLATE NOCASE,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS grievances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            grievance_id TEXT NOT NULL UNIQUE,
            student_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            subject TEXT NOT NULL,
            description TEXT NOT NULL,
            attachment TEXT,
            status TEXT NOT NULL DEFAULT 'Submitted',
            department TEXT,
            authority TEXT,
            remarks TEXT,
            resolution TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(student_id) REFERENCES students(id)
        );
        CREATE TABLE IF NOT EXISTS status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            grievance_id TEXT NOT NULL,
            status TEXT NOT NULL,
            remarks TEXT,
            changed_by TEXT NOT NULL,
            changed_at TEXT NOT NULL
        );
        """)
        existing = con.execute("SELECT id FROM admins WHERE admin_id = ?", ("admin",)).fetchone()
        if not existing:
            con.execute("INSERT INTO admins (admin_id, name, password_hash) VALUES (?, ?, ?)",
                        ("admin", "System Administrator", generate_password_hash("Admin@123")))

def login_required(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please log in to continue.", "error")
                return redirect(url_for("index"))
            if role and session.get("role") != role:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@app.template_filter("pretty_date")
def pretty_date(value):
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return value

@app.route("/health")
def health():
    """Simple health check to verify that the Flask app can reach SQLite."""
    try:
        with db() as con:
            con.execute("SELECT 1").fetchone()
        return {"status": "ok", "application": "CGRS", "database": "connected"}, 200
    except sqlite3.Error:
        app.logger.exception("Database health check failed")
        return {"status": "error", "application": "CGRS", "database": "unavailable"}, 503

@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll = request.form.get("roll_number", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        if not all([name, roll, email, phone, password]):
            flash("Please fill in every required field.", "error")
            return render_template("register.html")
        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("register.html")
        if "@" not in email or len(phone) < 7:
            flash("Enter a valid email address and phone number.", "error")
            return render_template("register.html")
        try:
            with db() as con:
                con.execute("""INSERT INTO students(name, roll_number, email, phone, password_hash, created_at)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (name, roll, email, phone, generate_password_hash(password), datetime.now().isoformat(timespec="seconds")))
            flash("Student account created successfully. You can now log in.", "success")
            return redirect(url_for("index"))
        except sqlite3.IntegrityError:
            flash("That email or roll number is already registered.", "error")
    return render_template("register.html")

@app.route("/login", methods=["POST"])
def student_login():
    identity = request.form.get("identity", "").strip()
    password = request.form.get("password", "")
    with db() as con:
        student = con.execute("SELECT * FROM students WHERE email = ? OR roll_number = ?", (identity, identity)).fetchone()
    if not student or not check_password_hash(student["password_hash"], password):
        flash("Invalid student login credentials.", "error")
        return redirect(url_for("index"))
    session.clear()
    session.update(user_id=student["id"], role="student", display_name=student["name"])
    return redirect(url_for("dashboard"))

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        admin_id = request.form.get("admin_id", "").strip()
        password = request.form.get("password", "")
        with db() as con:
            admin = con.execute("SELECT * FROM admins WHERE admin_id = ?", (admin_id,)).fetchone()
        if not admin or not check_password_hash(admin["password_hash"], password):
            flash("Unauthorized or invalid admin credentials.", "error")
            return render_template("admin_login.html")
        session.clear()
        session.update(user_id=admin["id"], role="admin", display_name=admin["name"])
        return redirect(url_for("dashboard"))
    return render_template("admin_login.html")

@app.route("/dashboard")
@login_required()
def dashboard():
    if session["role"] == "admin":
        with db() as con:
            counts = {row["status"]: row["n"] for row in con.execute("SELECT status, COUNT(*) n FROM grievances GROUP BY status")}
            recent = con.execute("""SELECT g.*, s.name student_name, s.roll_number FROM grievances g
                                    JOIN students s ON s.id=g.student_id ORDER BY g.created_at DESC LIMIT 8""").fetchall()
            total = con.execute("SELECT COUNT(*) n FROM grievances").fetchone()["n"]
            students = con.execute("SELECT COUNT(*) n FROM students").fetchone()["n"]
        return render_template("admin_dashboard.html", counts=counts, recent=recent, total=total, students=students)
    with db() as con:
        items = con.execute("SELECT * FROM grievances WHERE student_id=? ORDER BY created_at DESC", (session["user_id"],)).fetchall()
    return render_template("student_dashboard.html", grievances=items)

@app.route("/grievance/new", methods=["GET", "POST"])
@login_required("student")
def new_grievance():
    if request.method == "POST":
        category = request.form.get("category", "")
        subject = request.form.get("subject", "").strip()
        description = request.form.get("description", "").strip()
        if not category or category not in CATEGORIES or not subject or not description:
            flash("Category, subject and description are required.", "error")
            return render_template("new_grievance.html", categories=CATEGORIES)
        attachment_name = None
        file = request.files.get("attachment")
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Unsupported attachment type. Allowed: PDF, PNG, JPG, DOC, DOCX and TXT.", "error")
                return render_template("new_grievance.html", categories=CATEGORIES)
            ext = secure_filename(file.filename).rsplit(".", 1)[1].lower()
            attachment_name = f"{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(UPLOAD_DIR, attachment_name))
        gid = "CGRS-" + datetime.now().strftime("%y%m%d") + "-" + uuid.uuid4().hex[:6].upper()
        now = datetime.now().isoformat(timespec="seconds")
        with db() as con:
            con.execute("""INSERT INTO grievances(grievance_id, student_id, category, subject, description, attachment, status, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, 'Submitted', ?, ?)""",
                        (gid, session["user_id"], category, subject, description, attachment_name, now, now))
            con.execute("INSERT INTO status_history(grievance_id, status, remarks, changed_by, changed_at) VALUES (?, ?, ?, ?, ?)",
                        (gid, "Submitted", "Grievance received by the system.", session["display_name"], now))
        flash(f"Grievance submitted successfully. Your ID is {gid}.", "success")
        return redirect(url_for("grievance_detail", gid=gid))
    return render_template("new_grievance.html", categories=CATEGORIES)

@app.route("/grievances")
@login_required()
def grievances():
    with db() as con:
        if session["role"] == "admin":
            items = con.execute("""SELECT g.*, s.name student_name, s.roll_number FROM grievances g
                                   JOIN students s ON s.id=g.student_id ORDER BY g.created_at DESC""").fetchall()
        else:
            items = con.execute("SELECT * FROM grievances WHERE student_id=? ORDER BY created_at DESC", (session["user_id"],)).fetchall()
    return render_template("grievances.html", grievances=items)

@app.route("/grievance/<gid>")
@login_required()
def grievance_detail(gid):
    with db() as con:
        item = con.execute("""SELECT g.*, s.name student_name, s.roll_number, s.email student_email
                              FROM grievances g JOIN students s ON s.id=g.student_id WHERE g.grievance_id=?""", (gid,)).fetchone()
        if not item or (session["role"] != "admin" and item["student_id"] != session["user_id"]):
            flash("Grievance not found or you do not have access to it.", "error")
            return redirect(url_for("grievances"))
        history = con.execute("SELECT * FROM status_history WHERE grievance_id=? ORDER BY changed_at DESC", (gid,)).fetchall()
    return render_template("grievance_detail.html", g=item, history=history, departments=DEPARTMENTS, statuses=STATUSES)

@app.route("/uploads/<filename>")
@login_required()
def uploaded_file(filename):
    with db() as con:
        row = con.execute("SELECT student_id FROM grievances WHERE attachment=?", (filename,)).fetchone()
    if not row or (session["role"] != "admin" and row["student_id"] != session["user_id"]):
        flash("Attachment not found or access denied.", "error")
        return redirect(url_for("grievances"))
    return send_from_directory(UPLOAD_DIR, filename, as_attachment=True)

@app.route("/grievance/<gid>/assign", methods=["POST"])
@login_required("admin")
def assign_grievance(gid):
    department = request.form.get("department", "")
    authority = request.form.get("authority", "").strip()
    if department not in DEPARTMENTS or not authority:
        flash("Select a valid department and enter the concerned authority.", "error")
        return redirect(url_for("grievance_detail", gid=gid))
    now = datetime.now().isoformat(timespec="seconds")
    with db() as con:
        item = con.execute("SELECT grievance_id FROM grievances WHERE grievance_id=?", (gid,)).fetchone()
        if not item:
            flash("Invalid grievance ID.", "error")
            return redirect(url_for("grievances"))
        con.execute("UPDATE grievances SET department=?, authority=?, status='Assigned', updated_at=? WHERE grievance_id=?",
                    (department, authority, now, gid))
        con.execute("INSERT INTO status_history(grievance_id, status, remarks, changed_by, changed_at) VALUES (?, 'Assigned', ?, ?, ?)",
                    (gid, f"Assigned to {department} — {authority}", session["display_name"], now))
    flash("Grievance assigned successfully.", "success")
    return redirect(url_for("grievance_detail", gid=gid))

@app.route("/grievance/<gid>/update", methods=["POST"])
@login_required("admin")
def update_status(gid):
    status = request.form.get("status", "")
    remarks = request.form.get("remarks", "").strip()
    if status not in STATUSES:
        flash("Invalid grievance status.", "error")
        return redirect(url_for("grievance_detail", gid=gid))
    if status == "Resolved":
        flash("Use the Resolve Grievance form to provide resolution details.", "error")
        return redirect(url_for("grievance_detail", gid=gid))
    now = datetime.now().isoformat(timespec="seconds")
    with db() as con:
        item = con.execute("SELECT grievance_id FROM grievances WHERE grievance_id=?", (gid,)).fetchone()
        if not item:
            flash("Invalid grievance ID.", "error")
            return redirect(url_for("grievances"))
        con.execute("UPDATE grievances SET status=?, remarks=?, updated_at=? WHERE grievance_id=?", (status, remarks, now, gid))
        con.execute("INSERT INTO status_history(grievance_id, status, remarks, changed_by, changed_at) VALUES (?, ?, ?, ?, ?)",
                    (gid, status, remarks, session["display_name"], now))
    flash("Grievance status updated.", "success")
    return redirect(url_for("grievance_detail", gid=gid))

@app.route("/grievance/<gid>/resolve", methods=["POST"])
@login_required("admin")
def resolve_grievance(gid):
    resolution = request.form.get("resolution", "").strip()
    if not resolution:
        flash("Resolution details cannot be empty.", "error")
        return redirect(url_for("grievance_detail", gid=gid))
    now = datetime.now().isoformat(timespec="seconds")
    with db() as con:
        item = con.execute("SELECT grievance_id FROM grievances WHERE grievance_id=?", (gid,)).fetchone()
        if not item:
            flash("Invalid grievance ID.", "error")
            return redirect(url_for("grievances"))
        con.execute("UPDATE grievances SET status='Resolved', resolution=?, remarks=?, updated_at=? WHERE grievance_id=?",
                    (resolution, resolution, now, gid))
        con.execute("INSERT INTO status_history(grievance_id, status, remarks, changed_by, changed_at) VALUES (?, 'Resolved', ?, ?, ?)",
                    (gid, resolution, session["display_name"], now))
    flash("Grievance marked as resolved.", "success")
    return redirect(url_for("grievance_detail", gid=gid))

@app.route("/reports", methods=["GET"])
@login_required("admin")
def reports():
    date = request.args.get("date", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()
    query = """SELECT g.*, s.name student_name, s.roll_number FROM grievances g
               JOIN students s ON s.id=g.student_id WHERE 1=1"""
    params = []
    if date:
        query += " AND date(g.created_at)=?"
        params.append(date)
    if category and category in CATEGORIES:
        query += " AND g.category=?"
        params.append(category)
    if status and status in STATUSES:
        query += " AND g.status=?"
        params.append(status)
    query += " ORDER BY g.created_at DESC"
    with db() as con:
        items = con.execute(query, params).fetchall()
    return render_template("reports.html", grievances=items, categories=CATEGORIES, statuses=STATUSES, date=date, category=category, status=status, searched=bool(date or category or status))

@app.route("/reports/export")
@login_required("admin")
def export_report():
    date = request.args.get("date", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()
    query = """SELECT g.grievance_id, s.name, s.roll_number, g.category, g.subject, g.status, g.department, g.authority, g.created_at, g.updated_at, g.resolution
               FROM grievances g JOIN students s ON s.id=g.student_id WHERE 1=1"""
    params = []
    if date:
        query += " AND date(g.created_at)=?"
        params.append(date)
    if category in CATEGORIES:
        query += " AND g.category=?"
        params.append(category)
    if status in STATUSES:
        query += " AND g.status=?"
        params.append(status)
    query += " ORDER BY g.created_at DESC"
    with db() as con:
        rows = con.execute(query, params).fetchall()
    if not rows:
        flash("No records found for the selected criteria.", "error")
        return redirect(url_for("reports", date=date, category=category, status=status))
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(rows[0].keys())
    for row in rows:
        writer.writerow([row[key] for key in row.keys()])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=cgrs_grievance_report.csv"
    return response

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))

@app.errorhandler(413)
def too_large(_):
    flash("Attachment is too large. Maximum file size is 5 MB.", "error")
    return redirect(request.referrer or url_for("dashboard"))

init_db()

if __name__ == "__main__":
    debug_mode = os.environ.get("CGRS_DEBUG", "false").strip().lower() in {"1", "true", "yes"}
    app.run(debug=debug_mode, host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
