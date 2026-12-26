import csv
import io
import json
import os
import secrets
import sqlite3
import urllib.request
from datetime import datetime
from functools import wraps

import psycopg2
from psycopg2.extras import RealDictCursor
from werkzeug.security import check_password_hash, generate_password_hash
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

app = Flask(__name__)

app.config["SECRET_KEY"] = (
    os.environ.get("SECRET_KEY")
    or secrets.token_hex(32)
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_POSTGRES = bool(DATABASE_URL)

DB_PATH = os.environ.get(
    "DB_PATH",
    os.path.join(BASE_DIR, "som_lab.db")
)

SITE_URL = "https://virtuallab-som.onrender.com"

LAB_MAIL_TO = os.environ.get(
    "LAB_MAIL_TO",
    "sshreenidhid@gmail.com"
)

FORMSPREE_URL = os.environ.get(
    "FORMSPREE_URL",
    "https://formspree.io/f/xyejjoaj"
)

ADMIN_SETUP_CODE = os.environ.get("ADMIN_SETUP_CODE", "SSIT-SOM-ADMIN")


# ==========================================
# EXPERIMENT DATA
# ==========================================

EXPERIMENTS = [
    {
        "exp_no": 1,
        "slug": "tension",
        "code": "EXP-01",
        "title": "Tension Test",
        "manual_page": "Pages 1–4",
        "template": "tension.html",
        "description": "Determine tensile strength, Young's modulus, fracture strength & ductility under uni-axial tensile load.",
    },
    {
        "exp_no": 2,
        "slug": "compression",
        "code": "EXP-02",
        "title": "Compression Test",
        "manual_page": "Pages 6–7",
        "template": "compression.html",
        "description": "Determine compressive strength, Young's modulus, and shortening/barreling under axial load.",
    },
    {
        "exp_no": 3,
        "slug": "shear",
        "code": "EXP-03",
        "title": "Shear Test",
        "manual_page": "Pages 10–11",
        "template": "shear.html",
        "description": "Determine shear strength of a standard specimen under single shear and double shear.",
    },
    {
        "exp_no": 4,
        "slug": "izod",
        "code": "EXP-04",
        "title": "Izod Impact Test",
        "manual_page": "Pages 13–14",
        "template": "izod.html",
        "description": "Determine impact strength of a V-notched specimen clamped upright in a vice under sudden blow.",
    },
    {
        "exp_no": 5,
        "slug": "charpy",
        "code": "EXP-05",
        "title": "Charpy Impact Test",
        "manual_page": "Pages 15–16",
        "template": "charpy.html",
        "description": "Determine impact strength of a notched specimen using Charpy pendulum impact energy.",
    },
    {
        "exp_no": 6,
        "slug": "brinell",
        "code": "EXP-06",
        "title": "Brinell Hardness Test",
        "manual_page": "Pages 17–19",
        "template": "brinell.html",
        "description": "Determine Brinell Hardness Number (BHN) using ball indentor, P/D² ratio, and mean indentation diameter.",
    },
    {
        "exp_no": 7,
        "slug": "rockwell",
        "code": "EXP-07",
        "title": "Rockwell Hardness Test",
        "manual_page": "Page 21",
        "template": "rockwell.html",
        "description": "Determine Rockwell Hardness Number (RHN) using minor and major loads on Scale B or Scale C.",
    },
    {
        "exp_no": 8,
        "slug": "bending",
        "code": "EXP-08",
        "title": "Bending Test",
        "manual_page": "Pages 23–25",
        "template": "bending.html",
        "description": "Find Young's modulus and modulus of rupture from Load (W) vs. deflection (δ) graph.",
    },
    {
        "exp_no": 9,
        "slug": "torsion",
        "code": "EXP-09",
        "title": "Torsion Test",
        "manual_page": "Pages 27–28",
        "template": "torsion.html",
        "description": "Determine modulus of rigidity and torsional shear stress from Twisting Moment (T) vs. angle of twist (θ).",
    },
]

EXPERIMENTS_BY_SLUG = {
    exp["slug"]: exp for exp in EXPERIMENTS
}


# ==========================================
# VIVA QUIZ QUESTION BANK (3 MCQs PER EXP)
# ==========================================

QUIZZES = {
    "tension": [
        {
            "q": "Within the elastic limit, stress is directly proportional to strain. This law is called:",
            "options": ["Hooke's Law", "Pascal's Law", "Mohr's Law", "Castigliano's Theorem"],
            "answer": 0,
        },
        {
            "q": "Percentage elongation of a tensile specimen is a measure of its:",
            "options": ["Hardness", "Ductility", "Brittleness", "Impact strength"],
            "answer": 1,
        },
        {
            "q": "Young's modulus (E) is defined as the ratio of:",
            "options": ["Shear stress to shear strain", "Longitudinal stress to longitudinal strain", "Lateral strain to longitudinal strain", "Load to original area"],
            "answer": 1,
        },
    ],
    "compression": [
        {
            "q": "During a compression test, a ductile specimen typically exhibits:",
            "options": ["Necking", "Barreling", "45° brittle split", "No deformation"],
            "answer": 1,
        },
        {
            "q": "Which material is stronger in compression than in tension?",
            "options": ["Mild steel", "Aluminium", "Cast iron", "Copper"],
            "answer": 2,
        },
        {
            "q": "Compressive stress is calculated as:",
            "options": ["Load / Original cross-sectional area", "Load × Original length", "Change in length / Original length", "Load / Final length"],
            "answer": 0,
        },
    ],
    "shear": [
        {
            "q": "In a double shear test, the shear resisting area for a circular rod of diameter d is:",
            "options": ["πd² / 4", "2 × (πd² / 4)", "πd²", "πd"],
            "answer": 1,
        },
        {
            "q": "Shear stress acts in which direction relative to the cross-sectional plane?",
            "options": ["Perpendicular (normal)", "Tangential (parallel)", "At 45° only", "Radially outward"],
            "answer": 1,
        },
        {
            "q": "The ratio of shear stress to shear strain within the elastic limit is:",
            "options": ["Young's modulus (E)", "Bulk modulus (K)", "Modulus of rigidity (G)", "Poisson's ratio (μ)"],
            "answer": 2,
        },
    ],
    "izod": [
        {
            "q": "In the Izod impact test, how is the specimen held in the vice?",
            "options": ["Simply supported horizontally", "Clamped vertically as a cantilever", "Clamped at both ends", "Held at 45° angle"],
            "answer": 1,
        },
        {
            "q": "In the Izod test, the V-notch faces:",
            "options": ["Away from the pendulum hammer", "Towards the pendulum hammer", "Downward", "Upward"],
            "answer": 1,
        },
        {
            "q": "Impact energy absorbed by the specimen is expressed in:",
            "options": ["N/mm²", "Joules (J)", "Pa·s", "Degrees"],
            "answer": 1,
        },
    ],
    "charpy": [
        {
            "q": "In the Charpy impact test, how is the notched specimen positioned?",
            "options": ["Vertical cantilever", "Horizontal simply supported beam", "Fixed-fixed vertical bar", "Under pure torsion"],
            "answer": 1,
        },
        {
            "q": "In the Charpy test, the pendulum hammer strikes the specimen:",
            "options": ["Directly on the notch", "On the face opposite to the notch", "At the clamped end", "Along the longitudinal axis"],
            "answer": 1,
        },
        {
            "q": "The impact test primarily evaluates a material's:",
            "options": ["Toughness under sudden load", "Surface hardness", "Creep resistance", "Thermal conductivity"],
            "answer": 0,
        },
    ],
    "brinell": [
        {
            "q": "What type of indentor is used in the standard Brinell Hardness Test?",
            "options": ["120° diamond cone", "Hardened steel or tungsten carbide ball", "Vickers pyramid", "Cylindrical flat punch"],
            "answer": 1,
        },
        {
            "q": "For steel and cast iron, the standard P/D² ratio in the Brinell test is:",
            "options": ["5", "10", "30", "100"],
            "answer": 2,
        },
        {
            "q": "Brinell Hardness Number (BHN) is calculated from the applied load P and:",
            "options": ["Depth of indentation", "Surface area of the spherical indentation", "Angle of twist", "Ultimate tensile load"],
            "answer": 1,
        },
    ],
    "rockwell": [
        {
            "q": "Rockwell Hardness Number (RHN) is determined directly by measuring the:",
            "options": ["Diameter of indentation", "Permanent depth of indentation", "Area of fracture", "Energy absorbed"],
            "answer": 1,
        },
        {
            "q": "Which indentor is used on the Rockwell C scale (HRC)?",
            "options": ["1/16 inch steel ball", "120° diamond cone (Brale)", "10 mm steel ball", "Flat chisel"],
            "answer": 1,
        },
        {
            "q": "What is the standard minor load applied in the regular Rockwell test?",
            "options": ["10 kgf", "60 kgf", "100 kgf", "150 kgf"],
            "answer": 0,
        },
    ],
    "bending": [
        {
            "q": "For a simply supported beam of span L carrying a central point load W, the maximum deflection δ is:",
            "options": ["WL³ / (3EI)", "WL³ / (48EI)", "WL² / (16EI)", "WL / (4EI)"],
            "answer": 1,
        },
        {
            "q": "Where is the bending stress zero across the cross-section of a beam?",
            "options": ["Top fiber", "Bottom fiber", "Neutral axis", "At the supports only"],
            "answer": 2,
        },
        {
            "q": "The flexural formula relating bending moment M, moment of inertia I, and stress σ is:",
            "options": ["M/I = σ/y = E/R", "T/J = τ/R = Gθ/L", "σ = P/A", "τ = VQ/It"],
            "answer": 0,
        },
    ],
    "torsion": [
        {
            "q": "What is the polar moment of inertia (J) for a solid circular shaft of diameter d?",
            "options": ["πd⁴ / 64", "πd⁴ / 32", "πd³ / 16", "πd² / 4"],
            "answer": 1,
        },
        {
            "q": "The torsion equation for a circular shaft is:",
            "options": ["T/J = τ/R = Gθ/L", "M/I = σ/y = E/R", "δ = PL / AE", "BHN = P / (πDt)"],
            "answer": 0,
        },
        {
            "q": "In a solid circular shaft under torsion, shear stress is maximum at the:",
            "options": ["Center axis", "Outer surface", "Half-radius only", "Neutral plane"],
            "answer": 1,
        },
    ],
}


# ==========================================
# DATABASE HELPERS (NEON POSTGRES + SQLITE FALLBACK)
# ==========================================

def get_db_connection():
    if USE_POSTGRES:
        url = DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        return psycopg2.connect(url)

    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    if USE_POSTGRES:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                usn TEXT UNIQUE NOT NULL,
                semester TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS completed_experiments (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                experiment_slug TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                UNIQUE(user_id, experiment_slug)
            )
            """
        )
        cur.execute("ALTER TABLE completed_experiments ADD COLUMN IF NOT EXISTS quiz_score INTEGER DEFAULT NULL")
        cur.execute("ALTER TABLE completed_experiments ADD COLUMN IF NOT EXISTS quiz_total INTEGER DEFAULT NULL")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback_entries (
                id SERIAL PRIMARY KEY,
                created_at TEXT NOT NULL,
                student_name TEXT,
                sender_email TEXT,
                experiment_ref TEXT,
                category TEXT,
                rating INTEGER,
                message TEXT NOT NULL,
                email_sent INTEGER DEFAULT 0
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                faculty_id TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
    else:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                usn TEXT UNIQUE NOT NULL,
                semester TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS completed_experiments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                experiment_slug TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                UNIQUE(user_id, experiment_slug)
            )
            """
        )
        for col_sql in [
            "ALTER TABLE completed_experiments ADD COLUMN quiz_score INTEGER DEFAULT NULL",
            "ALTER TABLE completed_experiments ADD COLUMN quiz_total INTEGER DEFAULT NULL",
        ]:
            try:
                cur.execute(col_sql)
            except Exception:
                pass
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                student_name TEXT,
                sender_email TEXT,
                experiment_ref TEXT,
                category TEXT,
                rating INTEGER,
                message TEXT NOT NULL,
                email_sent INTEGER DEFAULT 0
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                faculty_id TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

    conn.commit()
    cur.close()
    conn.close()


# Create tables automatically when the app starts
try:
    init_db()
except Exception as exc:
    print("Database init warning:", exc)


def get_completed_slugs(user_id: int) -> set:
    if not user_id:
        return set()
    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT experiment_slug FROM completed_experiments WHERE user_id = {ph}",
            (user_id,),
        )
        return {row[0] for row in cur.fetchall()}
    finally:
        cur.close()
        conn.close()


# ==========================================
# LOGIN REQUIRED DECORATORS
# ==========================================

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access the VirtualLab-SOM experiments.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "admin_id" not in session:
            flash("Please log in as an admin to access the Faculty Dashboard.", "error")
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapped


# ==========================================
# FORMSPREE EMAIL INTEGRATION
# ==========================================

def send_feedback_via_formspree(entry: dict) -> bool:
    endpoint = (FORMSPREE_URL or "").strip()

    if not endpoint:
        return False

    payload = {
        "name": entry["student_name"] or "Anonymous",
        "experiment": entry["experiment_ref"] or "General Lab",
        "category": entry["category"],
        "rating": f"{entry['rating']} / 5",
        "submitted_at": entry["created_at"],
        "message": entry["message"],
        "_subject": (
            f"[VirtualLab-SOM] "
            f"{entry['category']} — "
            f"{entry['experiment_ref']} "
            f"({entry['rating']}/5)"
        ),
    }

    email = entry["sender_email"] or LAB_MAIL_TO

    if email:
        payload["email"] = email

    if entry.get("sender_email"):
        payload["_replyto"] = entry["sender_email"]

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "VirtualLab-SOM/1.0",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=10) as resp:
        return 200 <= resp.status < 300


# ==========================================
# GLOBAL TEMPLATE VARIABLES
# ==========================================

@app.context_processor
def inject_globals():
    user_info = None
    if "user_id" in session:
        user_info = {
            "name": session.get("user_name"),
            "usn": session.get("user_usn"),
            "semester": session.get("user_semester"),
            "email": session.get("user_email"),
        }
    return {
        "all_experiments": EXPERIMENTS,
        "current_user": user_info,
    }


# ==========================================
# AUTHENTICATION ROUTES (REGISTER / LOGIN / LOGOUT)
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        usn = request.form.get("usn", "").strip().upper()
        semester = request.form.get("semester", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([name, usn, semester, email, password]):
            flash("Please fill in all required fields.", "error")
            return render_template("register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "error")
            return render_template("register.html")

        password_hash = generate_password_hash(password)
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ph = "%s" if USE_POSTGRES else "?"

        conn = get_db_connection()
        cur = conn.cursor()

        try:
            cur.execute(
                f"SELECT id FROM users WHERE usn = {ph} OR email = {ph}",
                (usn, email),
            )
            if cur.fetchone():
                flash("An account with this USN or Email already exists.", "error")
                return render_template("register.html")

            cur.execute(
                f"""
                INSERT INTO users (name, usn, semester, email, password_hash, created_at)
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph})
                """,
                (name, usn, semester, email, password_hash, created_at),
            )
            conn.commit()
        finally:
            cur.close()
            conn.close()

        flash("Registration successful! You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identifier = (
            request.form.get("identifier")
            or request.form.get("usn")
            or ""
        ).strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter your USN/Email and password.", "error")
            return render_template("login.html")

        usn_check = identifier.upper()
        email_check = identifier.lower()
        ph = "%s" if USE_POSTGRES else "?"

        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor) if USE_POSTGRES else conn.cursor()

        try:
            cur.execute(
                f"SELECT * FROM users WHERE usn = {ph} OR email = {ph}",
                (usn_check, email_check),
            )
            user = cur.fetchone()
        finally:
            cur.close()
            conn.close()

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid USN/Email or password.", "error")
            return render_template("login.html")

        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        session["user_usn"] = user["usn"]
        session["user_semester"] = user["semester"]
        session["user_email"] = user["email"]

        flash(f"Welcome back, {user['name']} ({user['usn']})!", "success")
        return redirect(url_for("experiments_list"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ==========================================
# PROFILE & EXPERIMENT PROGRESS ROUTES
# ==========================================

@app.route("/profile")
@login_required
def profile():
    completed_slugs = get_completed_slugs(session["user_id"])
    total = len(EXPERIMENTS)
    done = len(completed_slugs)
    percent = round((done / total) * 100) if total else 0

    return render_template(
        "profile.html",
        experiments=EXPERIMENTS,
        completed_slugs=completed_slugs,
        completed_count=done,
        total_count=total,
        progress_percent=percent,
    )


@app.route("/api/experiment/<slug>/complete", methods=["POST"])
@login_required
def mark_experiment_complete(slug: str):
    if slug not in EXPERIMENTS_BY_SLUG:
        return {"ok": False, "error": "Experiment not found."}, 404

    data = request.get_json(silent=True) or {}
    trials = int(data.get("trials", 0) or 0)
    unmounted = bool(data.get("unmounted", False))
    machine_off = bool(data.get("machine_off", False))

    # Reject if the student did not actually complete the lab workflow
    if trials < 1 or not unmounted or not machine_off:
        return {
            "ok": False,
            "error": "Complete at least 1 trial, unmount specimen, and turn off the machine first.",
        }, 400

    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if USE_POSTGRES:
            cur.execute(
                f"""
                INSERT INTO completed_experiments (user_id, experiment_slug, completed_at)
                VALUES ({ph}, {ph}, {ph})
                ON CONFLICT (user_id, experiment_slug) DO NOTHING
                """,
                (session["user_id"], slug, now_str),
            )
        else:
            cur.execute(
                f"""
                INSERT OR IGNORE INTO completed_experiments (user_id, experiment_slug, completed_at)
                VALUES ({ph}, {ph}, {ph})
                """,
                (session["user_id"], slug, now_str),
            )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    completed_slugs = get_completed_slugs(session["user_id"])
    return {
        "ok": True,
        "slug": slug,
        "completed_count": len(completed_slugs),
        "total_count": len(EXPERIMENTS),
    }, 200


@app.route("/admin/reset-my-progress")
@login_required
def reset_my_progress():
    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"DELETE FROM completed_experiments WHERE user_id = {ph}",
            (session["user_id"],),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    flash("Your experiment progress has been reset to 0 / 9.", "info")
    return redirect(url_for("profile"))


# ==========================================
# ADMIN AUTH & DASHBOARD ROUTES
# ==========================================

@app.route("/admin/register", methods=["GET", "POST"])
def admin_register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        faculty_id = request.form.get("faculty_id", "").strip().upper()
        email = request.form.get("email", "").strip().lower()
        invite_code = request.form.get("invite_code", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([name, faculty_id, email, invite_code, password]):
            flash("Please fill in all required fields.", "error")
            return render_template("admin_register.html")

        if invite_code != ADMIN_SETUP_CODE:
            flash("Invalid Admin Invite Code.", "error")
            return render_template("admin_register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("admin_register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "error")
            return render_template("admin_register.html")

        password_hash = generate_password_hash(password)
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ph = "%s" if USE_POSTGRES else "?"

        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                f"SELECT id FROM admins WHERE faculty_id = {ph} OR email = {ph}",
                (faculty_id, email),
            )
            if cur.fetchone():
                flash("An admin account with this Faculty ID or Email already exists.", "error")
                return render_template("admin_register.html")

            cur.execute(
                f"""
                INSERT INTO admins (name, faculty_id, email, password_hash, created_at)
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
                """,
                (name, faculty_id, email, password_hash, created_at),
            )
            conn.commit()
        finally:
            cur.close()
            conn.close()

        flash("Admin registration successful! You can now log in.", "success")
        return redirect(url_for("admin_login"))

    return render_template("admin_register.html")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        identifier = (request.form.get("identifier") or "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter your Faculty ID/Email and password.", "error")
            return render_template("admin_login.html")

        ph = "%s" if USE_POSTGRES else "?"
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor) if USE_POSTGRES else conn.cursor()
        try:
            cur.execute(
                f"SELECT * FROM admins WHERE faculty_id = {ph} OR email = {ph}",
                (identifier.upper(), identifier.lower()),
            )
            admin = cur.fetchone()
        finally:
            cur.close()
            conn.close()

        if not admin or not check_password_hash(admin["password_hash"], password):
            flash("Invalid Faculty ID/Email or password.", "error")
            return render_template("admin_login.html")

        session["admin_id"] = admin["id"]
        session["admin_name"] = admin["name"]
        session["admin_faculty_id"] = admin["faculty_id"]
        session["admin_email"] = admin["email"]

        flash(f"Welcome, {admin['name']}!", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    for key in ["admin_id", "admin_name", "admin_faculty_id", "admin_email"]:
        session.pop(key, None)
    flash("Logged out of Admin Dashboard.", "info")
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor) if USE_POSTGRES else conn.cursor()
    try:
        cur.execute("SELECT id, name, usn, semester, email, created_at FROM users ORDER BY created_at DESC")
        raw_students = cur.fetchall()

        cur.execute("SELECT user_id, experiment_slug, completed_at FROM completed_experiments")
        comp_rows = cur.fetchall()

        cur.execute(
            "SELECT created_at, student_name, sender_email, experiment_ref, category, rating, message "
            "FROM feedback_entries ORDER BY id DESC LIMIT 50"
        )
        feedbacks = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    comp_map = {}
    for r in comp_rows:
        uid = r["user_id"]
        comp_map.setdefault(uid, []).append(r["experiment_slug"])

    total_exps = len(EXPERIMENTS)
    students = []
    for s in raw_students:
        slugs = comp_map.get(s["id"], [])
        done = len(slugs)
        pct = round((done / total_exps) * 100) if total_exps else 0
        students.append({
            "id": s["id"],
            "name": s["name"],
            "usn": s["usn"],
            "semester": s["semester"],
            "email": s["email"],
            "created_at": s["created_at"],
            "completed_count": done,
            "progress_percent": pct,
            "completed_slugs": slugs,
        })

    return render_template(
        "admin_dashboard.html",
        students=students,
        feedbacks=feedbacks,
        total_exps=total_exps,
        total_students=len(students),
        total_feedbacks=len(feedbacks),
        avg_completion=round(
            sum(st["progress_percent"] for st in students) / len(students)
        ) if students else 0,
    )


@app.route("/admin/export-csv")
@admin_required
def admin_export_csv():
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor) if USE_POSTGRES else conn.cursor()
    try:
        cur.execute("SELECT id, name, usn, semester, email, created_at FROM users ORDER BY usn ASC")
        students = cur.fetchall()
        cur.execute("SELECT user_id, experiment_slug FROM completed_experiments")
        comp_rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    comp_map = {}
    for r in comp_rows:
        comp_map.setdefault(r["user_id"], set()).add(r["experiment_slug"])

    output = io.StringIO()
    writer = csv.writer(output)
    headers = ["USN", "Name", "Semester", "Email", "Completed (out of 9)", "Progress %"] + [
        e["code"] for e in EXPERIMENTS
    ]
    writer.writerow(headers)

    for s in students:
        done_set = comp_map.get(s["id"], set())
        done_count = len(done_set)
        pct = round((done_count / len(EXPERIMENTS)) * 100) if EXPERIMENTS else 0
        row = [s["usn"], s["name"], s["semester"], s["email"], done_count, f"{pct}%"] + [
            "Done" if e["slug"] in done_set else "Pending" for e in EXPERIMENTS
        ]
        writer.writerow(row)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=VirtualLab_SOM_Student_Progress.csv"},
    )


# ==========================================
# WELCOME PAGE
# ==========================================

@app.route("/")
def index():
    return render_template(
        "welcome.html",
        experiments=EXPERIMENTS
    )


# ==========================================
# ABOUT PAGE
# ==========================================

@app.route("/about")
def about():
    return render_template(
        "about.html",
        experiments=EXPERIMENTS
    )


# ==========================================
# FEEDBACK PAGE
# ==========================================

@app.route("/feedback", methods=["GET", "POST"])
def feedback():
    init_db()

    prefill_exp = request.args.get("exp", "").strip()

    if request.method == "POST":
        student_name = request.form.get("name", "").strip()
        sender_email = request.form.get("email", "").strip()
        experiment_ref = request.form.get("experiment", "").strip() or "General Lab"
        category = request.form.get("category", "General Suggestion").strip()

        try:
            rating = max(
                1,
                min(5, int(request.form.get("rating", "5") or 5))
            )
        except ValueError:
            rating = 5

        message = (
            request.form.get("feedback")
            or request.form.get("message")
            or ""
        ).strip()

        if not message:
            flash("Please enter your feedback before submitting.", "error")
            return render_template(
                "feedback.html",
                experiments=EXPERIMENTS,
                prefill_exp=experiment_ref,
                lab_mail_to=LAB_MAIL_TO,
            )

        entry = {
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "student_name": student_name,
            "sender_email": sender_email,
            "experiment_ref": experiment_ref,
            "category": category,
            "rating": rating,
            "message": message,
        }

        sent = False
        try:
            sent = send_feedback_via_formspree(entry)
        except Exception as exc:
            print("Formspree send error:", exc)
            sent = False

        ph = "%s" if USE_POSTGRES else "?"
        conn = get_db_connection()
        cur = conn.cursor()

        try:
            cur.execute(
                f"""
                INSERT INTO feedback_entries (
                    created_at,
                    student_name,
                    sender_email,
                    experiment_ref,
                    category,
                    rating,
                    message,
                    email_sent
                )
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})
                """,
                (
                    entry["created_at"],
                    student_name,
                    sender_email,
                    experiment_ref,
                    category,
                    rating,
                    message,
                    1 if sent else 0,
                ),
            )
            conn.commit()
        finally:
            cur.close()
            conn.close()

        if sent:
            flash(
                "Thank you! Your feedback was emailed via Formspree and saved to the lab log.",
                "success"
            )
        else:
            flash(
                "Your feedback was saved to the lab database.",
                "info"
            )

        return redirect(url_for("feedback", exp=experiment_ref))

    return render_template(
        "feedback.html",
        experiments=EXPERIMENTS,
        prefill_exp=prefill_exp,
        lab_mail_to=LAB_MAIL_TO,
    )


# ==========================================
# EXPERIMENTS LIST
# ==========================================

@app.route("/experiments")
@login_required
def experiments_list():
    return render_template(
        "experiments_list.html",
        experiments=EXPERIMENTS
    )


# ==========================================
# INDIVIDUAL EXPERIMENT PAGE
# ==========================================

@app.route("/experiment/<slug>")
@login_required
def open_experiment(slug: str):
    exp = EXPERIMENTS_BY_SLUG.get(slug)

    if not exp:
        flash("Experiment not found.", "error")
        return redirect(url_for("experiments_list"))

    return render_template(
        exp["template"],
        exp=exp
    )


# ==========================================
# EXPERIMENT GRAPH PAGE
# ==========================================

@app.route("/experiment/<slug>/graph")
@login_required
def open_experiment_graph(slug: str):
    exp = EXPERIMENTS_BY_SLUG.get(slug)

    if not exp:
        flash("Experiment not found.", "error")
        return redirect(url_for("experiments_list"))

    return render_template(
        "experiment_graph.html",
        exp=exp
    )


# ==========================================
# EXPERIMENT VIVA QUIZ ROUTE
# ==========================================

@app.route("/experiment/<slug>/quiz", methods=["GET", "POST"])
@login_required
def experiment_quiz(slug: str):
    exp = EXPERIMENTS_BY_SLUG.get(slug)
    questions = QUIZZES.get(slug, [])

    if not exp or not questions:
        flash("Quiz not found for this experiment.", "error")
        return redirect(url_for("experiments_list"))

    score = None
    total = len(questions)
    submitted = False
    user_answers = []

    if request.method == "POST":
        submitted = True
        score = 0
        for idx, item in enumerate(questions):
            chosen = request.form.get(f"q_{idx}")
            chosen_int = int(chosen) if chosen is not None and chosen.isdigit() else -1
            user_answers.append(chosen_int)
            if chosen_int == item["answer"]:
                score += 1

        ph = "%s" if USE_POSTGRES else "?"
        conn = get_db_connection()
        cur = conn.cursor()
        try:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if USE_POSTGRES:
                cur.execute(
                    f"""
                    INSERT INTO completed_experiments (user_id, experiment_slug, completed_at, quiz_score, quiz_total)
                    VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
                    ON CONFLICT (user_id, experiment_slug)
                    DO UPDATE SET quiz_score = EXCLUDED.quiz_score, quiz_total = EXCLUDED.quiz_total
                    """,
                    (session["user_id"], slug, now_str, score, total),
                )
            else:
                cur.execute(
                    f"""
                    INSERT INTO completed_experiments (user_id, experiment_slug, completed_at, quiz_score, quiz_total)
                    VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
                    ON CONFLICT(user_id, experiment_slug)
                    DO UPDATE SET quiz_score = excluded.quiz_score, quiz_total = excluded.quiz_total
                    """,
                    (session["user_id"], slug, now_str, score, total),
                )
            conn.commit()
        finally:
            cur.close()
            conn.close()

        flash(f"Quiz submitted! You scored {score} / {total} on {exp['title']}.", "success")

    return render_template(
        "quiz.html",
        exp=exp,
        questions=questions,
        submitted=submitted,
        score=score,
        total=total,
        user_answers=user_answers,
    )


# ==========================================
# GOOGLE SEARCH CONSOLE VERIFICATION
# ==========================================

@app.route("/googlea03ee0e6436cdf02.html")
def google_verification():
    return Response(
        "google-site-verification: googlea03ee0e6436cdf02.html",
        mimetype="text/plain"
    )


# ==========================================
# GOOGLE XML SITEMAP
# ==========================================

@app.route("/sitemap.xml")
def sitemap():
    pages = [
        "/",
        "/about",
        "/login",
        "/register",
    ]

    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    ]

    for page in pages:
        xml.append("    <url>")
        xml.append(f"        <loc>{SITE_URL}{page}</loc>")
        xml.append("    </url>")

    xml.append("</urlset>")

    return Response(
        "\n".join(xml),
        mimetype="application/xml"
    )


# ==========================================
# ROBOTS.TXT
# ==========================================

@app.route("/robots.txt")
def robots():
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {SITE_URL}/sitemap.xml\n"
    )

    return Response(
        content,
        mimetype="text/plain"
    )


# ==========================================
# RENDER HEALTH CHECK
# ==========================================

@app.route("/health")
def health():
    return {
        "status": "healthy",
        "application": "VirtualLab-SOM",
        "database": "postgresql" if USE_POSTGRES else "sqlite",
    }, 200


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
