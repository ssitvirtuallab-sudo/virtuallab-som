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
# PRE-TEST & POST-TEST QUIZ BANK (5 MCQs EACH)
# ==========================================

QUIZZES = {
    "tension": {
        "pre": [
            {"q": "Which law states that stress is proportional to strain within the elastic limit?", "options": ["Hooke's Law", "Pascal's Law", "Newton's Law", "Bernoulli's Law"], "answer": 0},
            {"q": "What is the SI unit of stress?", "options": ["N", "N/m² (Pa)", "J", "N·m"], "answer": 1},
            {"q": "Which machine is commonly used for conducting a tensile test?", "options": ["Rockwell Tester", "Universal Testing Machine (UTM)", "Pendulum Impact Machine", "Torsion Machine"], "answer": 1},
            {"q": "Percentage elongation measures a material's:", "options": ["Hardness", "Ductility", "Density", "Toughness"], "answer": 1},
            {"q": "Strain is defined as the ratio of:", "options": ["Change in length to original length", "Load to area", "Stress to load", "Original length to final length"], "answer": 0},
        ],
        "post": [
            {"q": "In a ductile tensile test, necking begins immediately after the:", "options": ["Proportional limit", "Yield point", "Ultimate tensile stress (UTS)", "Fracture point"], "answer": 2},
            {"q": "The fracture surface of a ductile mild steel rod under tension typically looks like:", "options": ["Flat 90° plane", "Cup and cone", "45° shear spiral", "Splintered fibers"], "answer": 1},
            {"q": "Young's Modulus (E) is given by the slope of the stress-strain curve in the:", "options": ["Plastic region", "Strain hardening region", "Linear elastic region", "Necking region"], "answer": 2},
            {"q": "Reduction in cross-sectional area at fracture is expressed as:", "options": ["(A₀ − A_f) / A₀ × 100%", "A_f / A₀ × 100%", "(L_f − L₀) / L₀ × 100%", "P / A₀"], "answer": 0},
            {"q": "True stress compared to engineering stress after necking is:", "options": ["Always smaller", "Always larger", "Equal", "Zero"], "answer": 1},
        ],
    },
    "compression": {
        "pre": [
            {"q": "Compressive stress is caused by forces acting:", "options": ["Away from each other", "Towards each other", "Perpendicular to axis", "In a twisting couple"], "answer": 1},
            {"q": "Which material is significantly stronger in compression than in tension?", "options": ["Mild steel", "Cast iron", "Copper", "Aluminium"], "answer": 1},
            {"q": "Shortening of a specimen under axial compression is denoted as:", "options": ["ΔL (negative)", "θ", "δ", "τ"], "answer": 0},
            {"q": "Which property opposes shortening under compressive load?", "options": ["Bulk modulus", "Compressive modulus (E)", "Toughness", "Malleability"], "answer": 1},
            {"q": "What is the formula for axial compressive stress?", "options": ["P / A", "P × A", "A / P", "P × L"], "answer": 0},
        ],
        "post": [
            {"q": "A ductile specimen under compression typically undergoes:", "options": ["Necking", "Barreling", "Sudden shatter", "Twisting"], "answer": 1},
            {"q": "Barreling occurs primarily due to:", "options": ["Gravity", "Friction between platen and specimen ends", "High temperature", "Lack of load"], "answer": 1},
            {"q": "Brittle cast iron in compression usually fails along a plane inclined at:", "options": ["0°", "30°", "45° to the axis", "90°"], "answer": 2},
            {"q": "As load increases in compression, the cross-sectional area of a ductile cylinder:", "options": ["Decreases", "Increases", "Remains constant", "Becomes zero"], "answer": 1},
            {"q": "Compressive strain is calculated as:", "options": ["(L₀ − L) / L₀", "P / A", "L / ΔL", "ΔL × A"], "answer": 0},
        ],
    },
    "shear": {
        "pre": [
            {"q": "Shear stress acts in which direction to the resisting area?", "options": ["Normal", "Tangential (parallel)", "Radial", "Axial"], "answer": 1},
            {"q": "In single shear, how many cross-sections resist the shearing force?", "options": ["1", "2", "3", "4"], "answer": 0},
            {"q": "In double shear, how many cross-sections resist the shearing force?", "options": ["1", "2", "3", "4"], "answer": 1},
            {"q": "The symbol commonly used for shear stress is:", "options": ["σ", "τ", "ε", "δ"], "answer": 1},
            {"q": "Shear stress in single shear for a rod of area A and load P is:", "options": ["P / A", "P / (2A)", "2P / A", "P × A"], "answer": 0},
        ],
        "post": [
            {"q": "Shear stress in double shear for a circular pin of diameter d is:", "options": ["4P / πd²", "2P / πd²", "P / πd²", "8P / πd²"], "answer": 1},
            {"q": "The ratio of shear stress to shear strain within the elastic limit is:", "options": ["Young's modulus (E)", "Bulk modulus (K)", "Modulus of rigidity (G)", "Poisson's ratio"], "answer": 2},
            {"q": "For the same load P, double shear stress is ____ single shear stress.", "options": ["Twice", "Half", "Equal to", "Four times"], "answer": 1},
            {"q": "Which real-world fastener commonly experiences double shear?", "options": ["Clevis pin in a fork joint", "Hanging cable", "Column base", "Cantilever hook"], "answer": 0},
            {"q": "Shear strain is measured in:", "options": ["N/mm²", "Radians", "mm", "kg"], "answer": 1},
        ],
    },
    "izod": {
        "pre": [
            {"q": "What mechanical property does the Izod test measure?", "options": ["Hardness", "Impact toughness", "Creep", "Fatigue"], "answer": 1},
            {"q": "In the Izod test, the specimen is clamped as a:", "options": ["Simply supported beam", "Vertical cantilever", "Fixed-fixed bar", "Horizontal shaft"], "answer": 1},
            {"q": "The V-notch in the Izod specimen faces:", "options": ["Towards the hammer", "Away from the hammer", "Downward", "Sideways"], "answer": 0},
            {"q": "What is the SI unit of impact energy absorbed?", "options": ["N/mm²", "Joules (J)", "Watts (W)", "MPa"], "answer": 1},
            {"q": "Which type of load is applied in an impact test?", "options": ["Gradual static load", "Sudden dynamic blow", "Cyclic fatigue load", "Thermal load"], "answer": 1},
        ],
        "post": [
            {"q": "Impact strength is calculated as:", "options": ["Energy absorbed / Cross-sectional area at notch", "Energy × Length", "Force / Area", "Height × Width"], "answer": 0},
            {"q": "A brittle material in the Izod test absorbs ____ energy than a ductile material.", "options": ["More", "Less", "Equal", "Infinite"], "answer": 1},
            {"q": "Why is a V-notch machined into the impact specimen?", "options": ["To reduce weight", "To create stress concentration for fracture", "To hold the scale", "To prevent rust"], "answer": 1},
            {"q": "The standard angle of the V-notch in Izod testing is:", "options": ["30°", "45°", "60°", "90°"], "answer": 1},
            {"q": "Before testing, the initial friction loss of the pendulum is found by:", "options": ["Running an empty swing", "Heating the hammer", "Changing the notch", "Weighing the base"], "answer": 0},
        ],
    },
    "charpy": {
        "pre": [
            {"q": "In the Charpy test, the specimen is supported as a:", "options": ["Vertical cantilever", "Horizontal simply supported beam", "Fixed column", "Rotating shaft"], "answer": 1},
            {"q": "In the Charpy test, the hammer strikes:", "options": ["On the notch", "Opposite to the notch", "At the support", "Vertically downward"], "answer": 1},
            {"q": "Impact energy is absorbed from the pendulum's:", "options": ["Kinetic/potential energy", "Electrical energy", "Thermal energy", "Magnetic energy"], "answer": 0},
            {"q": "What is the SI unit of absorbed impact energy?", "options": ["Pa", "Joules (J)", "N·m/s", "mm"], "answer": 1},
            {"q": "Standard Charpy specimens are typically tested with a:", "options": ["V-notch or U-notch", "Threaded hole", "Smooth finish only", "Ball indent"], "answer": 0},
        ],
        "post": [
            {"q": "The difference between initial height and final swing height gives:", "options": ["Hardness", "Energy absorbed by fracture", "Yield strength", "Deflection"], "answer": 1},
            {"q": "Charpy testing is widely used to determine a steel's:", "options": ["Ductile-to-brittle transition temperature", "Melting point", "Conductivity", "Elastic limit"], "answer": 0},
            {"q": "If the pointer reads high absorbed energy, the material is:", "options": ["Very brittle", "Tough", "Soft", "Weak"], "answer": 1},
            {"q": "Which test is preferred for low-temperature impact testing?", "options": ["Izod", "Charpy", "Brinell", "Rockwell"], "answer": 1},
            {"q": "In Charpy impact strength calculation, the area used is the:", "options": ["Gross area", "Net cross-sectional area at the notch", "Surface area", "Side face area"], "answer": 1},
        ],
    },
    "brinell": {
        "pre": [
            {"q": "Brinell Hardness Test uses what type of indentor?", "options": ["Diamond cone", "Hardened steel/WC ball", "Flat punch", "Knife edge"], "answer": 1},
            {"q": "What does BHN stand for?", "options": ["Brinell Hardness Number", "Bending Hardness Node", "Bulk Hardness Norm", "Basic Hardness Number"], "answer": 0},
            {"q": "For steel and cast iron, the standard P/D² ratio is:", "options": ["5", "10", "30", "100"], "answer": 2},
            {"q": "Which instrument measures the indentation diameter d?", "options": ["Vernier caliper", "Brinell microscope", "Dial gauge", "Micrometer screw"], "answer": 1},
            {"q": "Harder materials produce a ____ indentation diameter.", "options": ["Larger", "Smaller", "Same", "Square"], "answer": 1},
        ],
        "post": [
            {"q": "BHN is equal to the load P divided by the:", "options": ["Projected area", "Curved surface area of indentation", "Diameter d", "Depth t"], "answer": 1},
            {"q": "For non-ferrous soft metals like brass/bronze, P/D² is usually:", "options": ["5 or 10", "30", "50", "100"], "answer": 0},
            {"q": "Why are two perpendicular diameters (d₁, d₂) measured?", "options": ["To average out non-circularity", "To double the BHN", "To find load", "To check depth"], "answer": 0},
            {"q": "What is the standard dwell time for steel in Brinell testing?", "options": ["1 sec", "10–15 sec", "2 min", "5 min"], "answer": 1},
            {"q": "Brinell test is generally not recommended for:", "options": ["Cast iron", "Mild steel", "Very thin sheets or ultra-hard tool steel", "Aluminium blocks"], "answer": 2},
        ],
    },
    "rockwell": {
        "pre": [
            {"q": "Rockwell Hardness Number is read directly from:", "options": ["Indentation diameter", "Permanent depth of indentation", "Surface area", "Weight loss"], "answer": 1},
            {"q": "What is the minor load applied in the regular Rockwell test?", "options": ["5 kgf", "10 kgf", "60 kgf", "100 kgf"], "answer": 1},
            {"q": "Which indentor is used on the Rockwell C scale (HRC)?", "options": ["1/16\" steel ball", "120° diamond cone (Brale)", "10 mm ball", "Vickers pyramid"], "answer": 1},
            {"q": "Which indentor is used on the Rockwell B scale (HRB)?", "options": ["1/16\" steel ball", "120° diamond cone", "5 mm ball", "Flat pin"], "answer": 0},
            {"q": "What is the total major load for Rockwell Scale C?", "options": ["60 kgf", "100 kgf", "150 kgf", "200 kgf"], "answer": 2},
        ],
        "post": [
            {"q": "What is the total major load for Rockwell Scale B?", "options": ["60 kgf", "100 kgf", "150 kgf", "300 kgf"], "answer": 1},
            {"q": "A major advantage of Rockwell over Brinell is:", "options": ["No optical microscope needed (direct dial reading)", "Requires no load", "Only works on wood", "Always leaves a giant hole"], "answer": 0},
            {"q": "Which Rockwell scale is suited for hardened tool steels?", "options": ["HRB", "HRC", "HRA only", "HRE"], "answer": 1},
            {"q": "Why is the minor load applied first?", "options": ["To seat the indentor and eliminate surface irregularities", "To break the specimen", "To heat the ball", "To measure diameter"], "answer": 0},
            {"q": "The hardness reading is taken after:", "options": ["Removing the major load (leaving minor load)", "Removing both loads completely", "Before applying any load", "During vibration"], "answer": 0},
        ],
    },
    "bending": {
        "pre": [
            {"q": "In a simply supported beam with central point load W, max bending moment occurs at:", "options": ["Left support", "Right support", "Mid-span", "Quarter span"], "answer": 2},
            {"q": "Where is bending stress equal to zero across the cross-section?", "options": ["Top fiber", "Bottom fiber", "Neutral axis", "Supports"], "answer": 2},
            {"q": "What is the flexural formula?", "options": ["M/I = σ/y = E/R", "T/J = τ/R = Gθ/L", "σ = P/A", "δ = PL/AE"], "answer": 0},
            {"q": "Deflection of the beam is measured using a:", "options": ["Dial gauge", "Protractor", "Microscope", "Thermometer"], "answer": 0},
            {"q": "Moment of inertia (I) for a rectangular beam (b × d) is:", "options": ["bd³/12", "bd²/6", "πd⁴/64", "bd/2"], "answer": 0},
        ],
        "post": [
            {"q": "Max deflection δ for a simply supported beam with central load W is:", "options": ["WL³/3EI", "WL³/48EI", "WL²/16EI", "WL/4EI"], "answer": 1},
            {"q": "The slope of the Load (W) vs Deflection (δ) graph helps calculate:", "options": ["Young's modulus (E)", "Hardness", "Toughness", "Shear modulus"], "answer": 0},
            {"q": "For a simply supported beam bending downward, the top fibers experience:", "options": ["Tension", "Compression", "Zero stress", "Pure torsion"], "answer": 1},
            {"q": "The bottom fibers of the same downward-bending beam experience:", "options": ["Tension", "Compression", "Shear only", "No strain"], "answer": 0},
            {"q": "Modulus of rupture represents the:", "options": ["Flexural strength at failure", "Surface hardness", "Elastic limit in shear", "Density"], "answer": 0},
        ],
    },
    "torsion": {
        "pre": [
            {"q": "What is the polar moment of inertia (J) of a solid circular shaft?", "options": ["πd⁴/64", "πd⁴/32", "πd³/16", "πd²/4"], "answer": 1},
            {"q": "What is the SI unit of twisting moment (Torque T)?", "options": ["N", "N·m", "N/m²", "J/s"], "answer": 1},
            {"q": "The torsion equation is:", "options": ["T/J = τ/R = Gθ/L", "M/I = σ/y = E/R", "σ = P/A", "BHN = P/A"], "answer": 0},
            {"q": "Angle of twist (θ) is converted into ____ before using the torsion formula.", "options": ["Degrees", "Radians", "Revolutions", "Minutes"], "answer": 1},
            {"q": "Torsion test primarily determines:", "options": ["Modulus of rigidity (G)", "Brinell hardness", "Impact energy", "Young's modulus"], "answer": 0},
        ],
        "post": [
            {"q": "In a solid shaft under torsion, shear stress is maximum at the:", "options": ["Center axis", "Outer surface", "Half radius", "Supports only"], "answer": 1},
            {"q": "At the exact center of a solid shaft under torsion, shear stress is:", "options": ["Maximum", "Zero", "Half max", "Infinite"], "answer": 1},
            {"q": "The slope of the Torque (T) vs Angle of twist (θ) graph gives:", "options": ["GJ / L (Torsional stiffness)", "EI", "P / A", "BHN"], "answer": 0},
            {"q": "A brittle cast iron shaft under torsion typically fails along a:", "options": ["90° flat plane", "45° helical plane", "Longitudinal crack", "Cup and cone"], "answer": 1},
            {"q": "A ductile mild steel shaft under torsion typically fails along a:", "options": ["90° transverse plane", "45° spiral", "30° cone", "Axial split"], "answer": 0},
        ],
    },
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
        cur.execute("ALTER TABLE completed_experiments ADD COLUMN IF NOT EXISTS pre_score INTEGER DEFAULT NULL")
        cur.execute("ALTER TABLE completed_experiments ADD COLUMN IF NOT EXISTS pre_total INTEGER DEFAULT NULL")
        cur.execute("ALTER TABLE completed_experiments ADD COLUMN IF NOT EXISTS post_score INTEGER DEFAULT NULL")
        cur.execute("ALTER TABLE completed_experiments ADD COLUMN IF NOT EXISTS post_total INTEGER DEFAULT NULL")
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
            "ALTER TABLE completed_experiments ADD COLUMN pre_score INTEGER DEFAULT NULL",
            "ALTER TABLE completed_experiments ADD COLUMN pre_total INTEGER DEFAULT NULL",
            "ALTER TABLE completed_experiments ADD COLUMN post_score INTEGER DEFAULT NULL",
            "ALTER TABLE completed_experiments ADD COLUMN post_total INTEGER DEFAULT NULL",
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


def get_experiment_progress(user_id: int) -> dict:
    if not user_id:
        return {}
    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"""
            SELECT experiment_slug, completed_at, pre_score, pre_total, post_score, post_total
            FROM completed_experiments
            WHERE user_id = {ph}
            """,
            (user_id,),
        )
        progress = {}
        for slug, completed_at, pre_score, pre_total, post_score, post_total in cur.fetchall():
            progress[slug] = {
                "completed_at": completed_at,
                "pre_score": pre_score,
                "pre_total": pre_total,
                "post_score": post_score,
                "post_total": post_total,
            }
        return progress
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
# AUTHENTICATION ROUTES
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
    progress_map = get_experiment_progress(session["user_id"])
    completed_slugs = set(progress_map.keys())
    total = len(EXPERIMENTS)
    done = len(completed_slugs)
    percent = round((done / total) * 100) if total else 0

    pre_scored = sum(
        v["pre_score"] for v in progress_map.values() if v.get("pre_score") is not None
    )
    post_scored = sum(
        v["post_score"] for v in progress_map.values() if v.get("post_score") is not None
    )

    quiz_summary = {
        "pre_scored": pre_scored,
        "pre_count": sum(1 for v in progress_map.values() if v.get("pre_score") is not None),
        "post_scored": post_scored,
        "post_count": sum(1 for v in progress_map.values() if v.get("post_score") is not None),
        "total_scored": pre_scored + post_scored,
        "total_possible": total * 10,
    }

    return render_template(
        "profile.html",
        experiments=EXPERIMENTS,
        completed_slugs=completed_slugs,
        progress_map=progress_map,
        completed_count=done,
        total_count=total,
        progress_percent=percent,
        quiz_summary=quiz_summary,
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


# ==========================================
# ADMIN RESET & DELETE STUDENT ROUTES
# ==========================================

@app.route("/admin/reset/<usn>")
@admin_required
def admin_reset_by_usn(usn: str):
    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT id FROM users WHERE usn = {ph}",
            (usn.strip().upper(),),
        )
        row = cur.fetchone()
        if not row:
            flash(f"No student found with USN {usn.upper()}.", "error")
            return redirect(url_for("admin_dashboard"))
        cur.execute(
            f"DELETE FROM completed_experiments WHERE user_id = {ph}",
            (row[0],),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    flash(f"Reset progress, quiz marks, and attempts for {usn.upper()}.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/reset-student/<int:user_id>", methods=["POST"])
@admin_required
def admin_reset_student(user_id: int):
    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"DELETE FROM completed_experiments WHERE user_id = {ph}",
            (user_id,),
        )
        conn.commit()
    finally:
        cur.close()
        conn.close()

    flash("Student progress, quiz marks, and attempts have been reset.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/delete/<usn>")
@admin_required
def admin_delete_by_usn(usn: str):
    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT id, name FROM users WHERE usn = {ph}",
            (usn.strip().upper(),),
        )
        row = cur.fetchone()
        if not row:
            flash(f"No student found with USN {usn.upper()}.", "error")
            return redirect(url_for("admin_dashboard"))

        user_id, name = row[0], row[1]
        cur.execute(f"DELETE FROM completed_experiments WHERE user_id = {ph}", (user_id,))
        cur.execute(f"DELETE FROM users WHERE id = {ph}", (user_id,))
        conn.commit()
    finally:
        cur.close()
        conn.close()

    flash(f"Deleted student login for {name} ({usn.upper()}) and all their records.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/delete-student/<int:user_id>", methods=["POST"])
@admin_required
def admin_delete_student(user_id: int):
    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(f"SELECT name, usn FROM users WHERE id = {ph}", (user_id,))
        row = cur.fetchone()
        if not row:
            flash("Student account not found.", "error")
            return redirect(url_for("admin_dashboard"))

        name, usn = row[0], row[1]
        cur.execute(f"DELETE FROM completed_experiments WHERE user_id = {ph}", (user_id,))
        cur.execute(f"DELETE FROM users WHERE id = {ph}", (user_id,))
        conn.commit()
    finally:
        cur.close()
        conn.close()

    flash(f"Deleted student login for {name} ({usn}) and all their records.", "success")
    return redirect(url_for("admin_dashboard"))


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
        cur.execute(
            "SELECT id, name, usn, semester, email, created_at FROM users ORDER BY created_at DESC"
        )
        raw_students = cur.fetchall()

        cur.execute(
            """
            SELECT user_id, experiment_slug, completed_at, pre_score, pre_total, post_score, post_total
            FROM completed_experiments
            """
        )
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
        comp_map.setdefault(uid, {})[r["experiment_slug"]] = {
            "pre_score": r["pre_score"],
            "pre_total": r["pre_total"],
            "post_score": r["post_score"],
            "post_total": r["post_total"],
        }

    total_exps = len(EXPERIMENTS)
    students = []
    for s in raw_students:
        exp_map = comp_map.get(s["id"], {})
        slugs = list(exp_map.keys())
        done = len(slugs)
        pct = round((done / total_exps) * 100) if total_exps else 0

        pre_scored = sum(
            v["pre_score"] for v in exp_map.values() if v.get("pre_score") is not None
        )
        post_scored = sum(
            v["post_score"] for v in exp_map.values() if v.get("post_score") is not None
        )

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
            "pre_scored": pre_scored,
            "post_scored": post_scored,
            "quiz_total_scored": pre_scored + post_scored,
            "quiz_max": total_exps * 10,
            "exp_quiz_map": exp_map,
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
        cur.execute(
            """
            SELECT user_id, experiment_slug, pre_score, pre_total, post_score, post_total
            FROM completed_experiments
            """
        )
        comp_rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    comp_map = {}
    for r in comp_rows:
        comp_map.setdefault(r["user_id"], {})[r["experiment_slug"]] = {
            "pre_score": r["pre_score"],
            "pre_total": r["pre_total"],
            "post_score": r["post_score"],
            "post_total": r["post_total"],
        }

    output = io.StringIO()
    writer = csv.writer(output)
    headers = [
        "USN",
        "Name",
        "Semester",
        "Email",
        "Completed (out of 9)",
        "Progress %",
        "Pre-Test Total (out of 45)",
        "Post-Test Total (out of 45)",
        "Grand Quiz Marks (out of 90)",
    ]
    for e in EXPERIMENTS:
        headers.append(f"{e['code']} Pre")
        headers.append(f"{e['code']} Post")
    writer.writerow(headers)

    for s in students:
        exp_map = comp_map.get(s["id"], {})
        done_count = len(exp_map)
        pct = round((done_count / len(EXPERIMENTS)) * 100) if EXPERIMENTS else 0
        pre_total = sum(v["pre_score"] for v in exp_map.values() if v.get("pre_score") is not None)
        post_total = sum(v["post_score"] for v in exp_map.values() if v.get("post_score") is not None)

        row = [
            s["usn"],
            s["name"],
            s["semester"],
            s["email"],
            done_count,
            f"{pct}%",
            pre_total,
            post_total,
            pre_total + post_total,
        ]
        for e in EXPERIMENTS:
            info = exp_map.get(e["slug"])
            pre_val = f"{info['pre_score']}/{info['pre_total']}" if info and info.get("pre_score") is not None else "Pending"
            post_val = f"{info['post_score']}/{info['post_total']}" if info and info.get("post_score") is not None else "Pending"
            row.extend([pre_val, post_val])
        writer.writerow(row)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=VirtualLab_SOM_Student_Progress_And_Quiz_Marks.csv"},
    )


# ==========================================
# WELCOME, ABOUT & FEEDBACK PAGES
# ==========================================

@app.route("/")
def index():
    return render_template("welcome.html", experiments=EXPERIMENTS)


@app.route("/about")
def about():
    return render_template("about.html", experiments=EXPERIMENTS)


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
            rating = max(1, min(5, int(request.form.get("rating", "5") or 5)))
        except ValueError:
            rating = 5

        message = (request.form.get("feedback") or request.form.get("message") or "").strip()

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
                    created_at, student_name, sender_email, experiment_ref,
                    category, rating, message, email_sent
                )
                VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})
                """,
                (
                    entry["created_at"], student_name, sender_email, experiment_ref,
                    category, rating, message, 1 if sent else 0,
                ),
            )
            conn.commit()
        finally:
            cur.close()
            conn.close()

        if sent:
            flash("Thank you! Your feedback was emailed via Formspree and saved to the lab log.", "success")
        else:
            flash("Your feedback was saved to the lab database.", "info")

        return redirect(url_for("feedback", exp=experiment_ref))

    return render_template(
        "feedback.html",
        experiments=EXPERIMENTS,
        prefill_exp=prefill_exp,
        lab_mail_to=LAB_MAIL_TO,
    )


# ==========================================
# EXPERIMENTS LIST, LAB & GRAPH ROUTES
# ==========================================

@app.route("/experiments")
@login_required
def experiments_list():
    progress_map = get_experiment_progress(session["user_id"])
    return render_template(
        "experiments_list.html",
        experiments=EXPERIMENTS,
        progress_map=progress_map,
    )


@app.route("/experiment/<slug>")
@login_required
def open_experiment(slug: str):
    exp = EXPERIMENTS_BY_SLUG.get(slug)
    if not exp:
        flash("Experiment not found.", "error")
        return redirect(url_for("experiments_list"))
    return render_template(exp["template"], exp=exp)


@app.route("/experiment/<slug>/graph")
@login_required
def open_experiment_graph(slug: str):
    exp = EXPERIMENTS_BY_SLUG.get(slug)
    if not exp:
        flash("Experiment not found.", "error")
        return redirect(url_for("experiments_list"))
    return render_template("experiment_graph.html", exp=exp)


# ==========================================
# PRE-TEST & POST-TEST QUIZ ROUTE (1 ATTEMPT ONLY)
# ==========================================

@app.route("/experiment/<slug>/quiz/<quiz_type>", methods=["GET", "POST"])
@login_required
def experiment_quiz(slug: str, quiz_type: str):
    if quiz_type not in ("pre", "post"):
        flash("Invalid quiz type.", "error")
        return redirect(url_for("experiments_list"))

    exp = EXPERIMENTS_BY_SLUG.get(slug)
    questions = QUIZZES.get(slug, {}).get(quiz_type, [])

    if not exp or not questions:
        flash("Quiz not found for this experiment.", "error")
        return redirect(url_for("experiments_list"))

    score_col = "pre_score" if quiz_type == "pre" else "post_score"
    total_col = "pre_total" if quiz_type == "pre" else "post_total"
    label = "Pre-Test" if quiz_type == "pre" else "Post-Test"

    ph = "%s" if USE_POSTGRES else "?"
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT {score_col}, {total_col} FROM completed_experiments WHERE user_id = {ph} AND experiment_slug = {ph}",
            (session["user_id"], slug),
        )
        row = cur.fetchone()
    finally:
        cur.close()
        conn.close()

    already_taken = row is not None and row[0] is not None
    existing_score = row[0] if already_taken else None
    existing_total = row[1] if already_taken else len(questions)

    if already_taken:
        if request.method == "POST":
            flash(f"You have already completed the {label} Quiz. Only 1 attempt is allowed.", "error")
        return render_template(
            "quiz.html",
            exp=exp,
            quiz_type=quiz_type,
            label=label,
            questions=questions,
            submitted=True,
            locked=True,
            score=existing_score,
            total=existing_total,
            user_answers=[],
        )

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

        conn = get_db_connection()
        cur = conn.cursor()
        try:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if USE_POSTGRES:
                cur.execute(
                    f"""
                    INSERT INTO completed_experiments (user_id, experiment_slug, completed_at, {score_col}, {total_col})
                    VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
                    ON CONFLICT (user_id, experiment_slug)
                    DO UPDATE SET
                        {score_col} = COALESCE(completed_experiments.{score_col}, EXCLUDED.{score_col}),
                        {total_col} = COALESCE(completed_experiments.{total_col}, EXCLUDED.{total_col})
                    """,
                    (session["user_id"], slug, now_str, score, total),
                )
            else:
                cur.execute(
                    f"""
                    INSERT INTO completed_experiments (user_id, experiment_slug, completed_at, {score_col}, {total_col})
                    VALUES ({ph}, {ph}, {ph}, {ph}, {ph})
                    ON CONFLICT(user_id, experiment_slug)
                    DO UPDATE SET
                        {score_col} = COALESCE(completed_experiments.{score_col}, excluded.{score_col}),
                        {total_col} = COALESCE(completed_experiments.{total_col}, excluded.{total_col})
                    """,
                    (session["user_id"], slug, now_str, score, total),
                )
            conn.commit()
        finally:
            cur.close()
            conn.close()

        flash(f"{label} Quiz submitted and locked! You scored {score} / {total}.", "success")

    return render_template(
        "quiz.html",
        exp=exp,
        quiz_type=quiz_type,
        label=label,
        questions=questions,
        submitted=submitted,
        locked=False,
        score=score,
        total=total,
        user_answers=user_answers,
    )


# ==========================================
# SEO, SITEMAP & HEALTH CHECK
# ==========================================

@app.route("/googlea03ee0e6436cdf02.html")
def google_verification():
    return Response("google-site-verification: googlea03ee0e6436cdf02.html", mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap():
    pages = ["/", "/about", "/login", "/register"]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for page in pages:
        xml.append(f"    <url><loc>{SITE_URL}{page}</loc></url>")
    xml.append("</urlset>")
    return Response("\n".join(xml), mimetype="application/xml")


@app.route("/robots.txt")
def robots():
    return Response(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", mimetype="text/plain")


@app.route("/health")
def health():
    return {
        "status": "healthy",
        "application": "VirtualLab-SOM",
        "database": "postgresql" if USE_POSTGRES else "sqlite",
    }, 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
