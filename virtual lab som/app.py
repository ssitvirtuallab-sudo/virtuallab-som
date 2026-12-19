
import json
import os
import secrets
import sqlite3
import urllib.request

from datetime import datetime
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
    Response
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
# DATABASE INITIALIZATION
# ==========================================

def init_feedback_table():

    db_dir = os.path.dirname(DB_PATH)

    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:

        conn.execute(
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

        conn.commit()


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

    return {
        "all_experiments": EXPERIMENTS,
    }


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

    init_feedback_table()

    prefill_exp = request.args.get(
        "exp", ""
    ).strip()

    if request.method == "POST":

        student_name = request.form.get(
            "name", ""
        ).strip()

        sender_email = request.form.get(
            "email", ""
        ).strip()

        experiment_ref = request.form.get(
            "experiment", ""
        ).strip() or "General Lab"

        category = request.form.get(
            "category", "General Suggestion"
        ).strip()

        try:
            rating = max(
                1,
                min(
                    5,
                    int(request.form.get("rating", "5") or 5)
                )
            )
        except ValueError:
            rating = 5

        message = (
            request.form.get("feedback")
            or request.form.get("message")
            or ""
        ).strip()

        if not message:

            flash(
                "Please enter your feedback before submitting.",
                "error"
            )

            return render_template(
                "feedback.html",
                experiments=EXPERIMENTS,
                prefill_exp=experiment_ref,
                lab_mail_to=LAB_MAIL_TO,
            )

        entry = {
            "created_at": datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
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

        with sqlite3.connect(DB_PATH) as conn:

            conn.execute(
                """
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
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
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

        return redirect(
            url_for("feedback", exp=experiment_ref)
        )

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
def experiments_list():

    return render_template(
        "experiments_list.html",
        experiments=EXPERIMENTS
    )


# ==========================================
# INDIVIDUAL EXPERIMENT PAGE
# ==========================================

@app.route("/experiment/<slug>")
def open_experiment(slug: str):

    exp = EXPERIMENTS_BY_SLUG.get(slug)

    if not exp:

        flash("Experiment not found.", "error")

        return redirect(
            url_for("experiments_list")
        )

    return render_template(
        exp["template"],
        exp=exp
    )


# ==========================================
# EXPERIMENT GRAPH PAGE
# ==========================================

@app.route("/experiment/<slug>/graph")
def open_experiment_graph(slug: str):

    exp = EXPERIMENTS_BY_SLUG.get(slug)

    if not exp:

        flash("Experiment not found.", "error")

        return redirect(
            url_for("experiments_list")
        )

    return render_template(
        "experiment_graph.html",
        exp=exp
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
        "/experiments",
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
        "application": "VirtualLab-SOM"
    }, 200


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == "__main__":

    port = int(
        os.environ.get("PORT", "5000")
    )

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
