from flask import Flask, request, jsonify, session, render_template
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3, os, json
from datetime import datetime

app = Flask(__name__, static_folder="static")
app.secret_key = os.environ.get("SECRET_KEY", "replace-this-secret-before-production")
DB = os.environ.get("DATABASE_PATH", "gym.db")
TRAINER_PHONE = "8623836283"
TRAINER_NAME = "Pratik Mane"

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'member', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS members(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT NOT NULL, age INTEGER, gender TEXT, height REAL, weight REAL, target_weight REAL, goal TEXT, activity TEXT, workout_days INTEGER DEFAULT 3, phone TEXT, email TEXT, experience TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS workouts(id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER NOT NULL, title TEXT NOT NULL, plan_json TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS diets(id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER NOT NULL, title TEXT NOT NULL, plan_json TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER NOT NULL, weight REAL NOT NULL, note TEXT DEFAULT '', recorded_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        admin_email = os.environ.get("TRAINER_EMAIL", "trainer@pratikmanefitness.in").lower()
        admin_pass = os.environ.get("TRAINER_PASSWORD", "ChangeMe123!")
        row = c.execute("SELECT id FROM users WHERE email=?", (admin_email,)).fetchone()
        if not row:
            c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                      (TRAINER_NAME, admin_email, generate_password_hash(admin_pass), "trainer"))

init_db()

def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("user_id"): return jsonify({"error":"Please log in"}), 401
        return fn(*a, **kw)
    return wrapper

def trainer_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*a, **kw):
        if session.get("role") != "trainer": return jsonify({"error":"Trainer access only"}), 403
        return fn(*a, **kw)
    return wrapper

@app.get("/")
def home():
    return app.send_static_file("index.html")

@app.get("/api/health")
def health():
    return jsonify(ok=True, database="connected", app="Pratik Mane Fitness")

@app.post("/api/register")
def register():
    d=request.get_json() or {}
    name=(d.get("name") or "").strip(); email=(d.get("email") or "").strip().lower(); password=d.get("password") or ""
    if not name or not email or len(password)<8: return jsonify(error="Enter name, email and a password of at least 8 characters"),400
    try:
        with db() as c:
            cur=c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'member')",(name,email,generate_password_hash(password)))
            uid=cur.lastrowid
            c.execute("INSERT INTO members(user_id,name,email) VALUES(?,?,?)",(uid,name,email))
        return jsonify(ok=True)
    except sqlite3.IntegrityError: return jsonify(error="Email already registered"),409

@app.post("/api/login")
def login():
    d=request.get_json() or {}; email=(d.get("email") or "").lower().strip()
    with db() as c: u=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
    if not u or not check_password_hash(u["password"],d.get("password") or ""): return jsonify(error="Invalid email or password"),401
    session.clear(); session["user_id"]=u["id"]; session["role"]=u["role"]; session["name"]=u["name"]
    return jsonify(ok=True,user={"id":u["id"],"name":u["name"],"email":u["email"],"role":u["role"]})

@app.post("/api/logout")
def logout(): session.clear(); return jsonify(ok=True)

@app.get("/api/me")
@login_required
def me(): return jsonify(user={"id":session["user_id"],"name":session["name"],"role":session["role"]})

@app.get("/api/members")
@trainer_required
def members():
    with db() as c: rows=c.execute("SELECT * FROM members ORDER BY id DESC").fetchall()
    return jsonify(members=[dict(x) for x in rows])

@app.post("/api/members")
@trainer_required
def add_member():
    d=request.get_json() or {}
    required=["name","email"]
    if any(not d.get(k) for k in required): return jsonify(error="Name and email are required"),400
    try:
        with db() as c:
            linked = c.execute("SELECT id FROM users WHERE email=?",((d.get("email") or "").lower().strip(),)).fetchone()
            cur=c.execute("INSERT INTO members(user_id,name,age,gender,height,weight,target_weight,goal,activity,workout_days,phone,email,experience) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ((linked["id"] if linked else None),)+tuple(d.get(k) for k in ["name","age","gender","height","weight","target_weight","goal","activity","workout_days","phone","email","experience"]))
            mid=cur.lastrowid
        return jsonify(ok=True,id=mid)
    except sqlite3.IntegrityError: return jsonify(error="Could not add member"),400

@app.put("/api/members/<int:mid>")
@trainer_required
def update_member(mid):
    d=request.get_json() or {}; fields=["name","age","gender","height","weight","target_weight","goal","activity","workout_days","phone","email","experience"]
    with db() as c:
        if not c.execute("SELECT id FROM members WHERE id=?",(mid,)).fetchone(): return jsonify(error="Member not found"),404
        c.execute("UPDATE members SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",tuple(d.get(k) for k in fields)+(mid,))
    return jsonify(ok=True)

@app.delete("/api/members/<int:mid>")
@trainer_required
def delete_member(mid):
    with db() as c:
        c.execute("DELETE FROM workouts WHERE member_id=?",(mid,)); c.execute("DELETE FROM diets WHERE member_id=?",(mid,)); c.execute("DELETE FROM progress WHERE member_id=?",(mid,)); c.execute("DELETE FROM members WHERE id=?",(mid,))
    return jsonify(ok=True)

def member_for_user(c):
    return c.execute("SELECT * FROM members WHERE user_id=?",(session["user_id"],)).fetchone()

@app.get("/api/member-data")
@login_required
def member_data():
    with db() as c:
        if session["role"]=="trainer": return jsonify(error="Select a member from trainer dashboard"),400
        m=member_for_user(c)
        if not m: return jsonify(member=None,workout=None,diet=None,progress=[])
        mid=m["id"]; w=c.execute("SELECT * FROM workouts WHERE member_id=? ORDER BY id DESC LIMIT 1",(mid,)).fetchone()
        d=c.execute("SELECT * FROM diets WHERE member_id=? ORDER BY id DESC LIMIT 1",(mid,)).fetchone()
        p=c.execute("SELECT * FROM progress WHERE member_id=? ORDER BY id",(mid,)).fetchall()
        return jsonify(member=dict(m),workout=dict(w) if w else None,diet=dict(d) if d else None,progress=[dict(x) for x in p])

@app.route("/api/plans/<kind>/<int:mid>",methods=["GET","POST"])
@trainer_required
def plans(kind,mid):
    if kind not in ("workout","diet"): return jsonify(error="Invalid plan"),404
    table="workouts" if kind=="workout" else "diets"
    with db() as c:
        if request.method=="POST":
            d=request.get_json() or {}; c.execute(f"INSERT INTO {table}(member_id,title,plan_json,updated_at) VALUES(?,?,?,?)",(mid,d.get("title",kind.title()+" Plan"),json.dumps(d.get("plan",{})),datetime.utcnow().isoformat()))
            return jsonify(ok=True)
        row=c.execute(f"SELECT * FROM {table} WHERE member_id=? ORDER BY id DESC LIMIT 1",(mid,)).fetchone()
        return jsonify(plan=dict(row) if row else None)

@app.post("/api/progress/<int:mid>")
@login_required
def add_progress(mid):
    d=request.get_json() or {}
    with db() as c:
        if session["role"]!="trainer":
            m=member_for_user(c)
            if not m or m["id"]!=mid: return jsonify(error="Not allowed"),403
        if not d.get("weight"): return jsonify(error="Weight is required"),400
        c.execute("INSERT INTO progress(member_id,weight,note) VALUES(?,?,?)",(mid,d["weight"],d.get("note","")))
    return jsonify(ok=True)

@app.get("/api/progress/<int:mid>")
@trainer_required
def get_progress(mid):
    with db() as c: p=c.execute("SELECT * FROM progress WHERE member_id=? ORDER BY recorded_at",(mid,)).fetchall()
    return jsonify(progress=[dict(x) for x in p])

@app.get("/api/trainer")
def trainer(): return jsonify(name=TRAINER_NAME,phone=TRAINER_PHONE,whatsapp="https://wa.me/91"+TRAINER_PHONE)

if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
