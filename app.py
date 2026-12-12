from flask import Flask, request, jsonify, session, render_template
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import mysql.connector, os, json, threading
from datetime import datetime

app = Flask(__name__, static_folder="static")
app.secret_key = os.environ.get("SECRET_KEY", "replace-this-secret-before-production")
TRAINER_PHONE = "8623836283"
TRAINER_NAME = "Pratik Mane"

_schema_ready = False
_schema_lock = threading.Lock()

def _connect():
    required = ["DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME"]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError("Missing database environment variables: " + ", ".join(missing))
    config = {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ.get("DB_PORT", "4000")),
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "database": os.environ["DB_NAME"],
        "connection_timeout": 15,
        "autocommit": False,
        "ssl_verify_cert": True,
        "ssl_verify_identity": True,
    }
    ca_path = os.environ.get("DB_SSL_CA")
    if ca_path:
        config["ssl_ca"] = ca_path
    return mysql.connector.connect(**config)

class DBSession:
    def __init__(self, connection):
        self.connection = connection
        self.cursor = connection.cursor(dictionary=True)
    def execute(self, sql, params=None):
        self.cursor.execute(sql.replace("?", "%s"), params or ())
        return self.cursor
    def __enter__(self):
        return self
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type:
                self.connection.rollback()
            else:
                self.connection.commit()
        finally:
            self.cursor.close()
            self.connection.close()
        return False

def init_db():
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        connection = _connect()
        cursor = connection.cursor()
        try:
            statements = [
                """CREATE TABLE IF NOT EXISTS users (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    name VARCHAR(255) NOT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    password VARCHAR(255) NOT NULL,
                    role VARCHAR(30) NOT NULL DEFAULT 'member',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS members (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    user_id BIGINT NULL,
                    name VARCHAR(255) NOT NULL,
                    age INT NULL,
                    gender VARCHAR(40) NULL,
                    height DOUBLE NULL,
                    weight DOUBLE NULL,
                    target_weight DOUBLE NULL,
                    goal VARCHAR(100) NULL,
                    activity VARCHAR(100) NULL,
                    workout_days INT DEFAULT 3,
                    phone VARCHAR(40) NULL,
                    email VARCHAR(255) NULL,
                    experience VARCHAR(100) NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_members_user_id (user_id),
                    CONSTRAINT fk_members_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS workouts (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    member_id BIGINT NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    plan_json LONGTEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_workouts_member_id (member_id)
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS diets (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    member_id BIGINT NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    plan_json LONGTEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_diets_member_id (member_id)
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS progress (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    member_id BIGINT NOT NULL,
                    weight DOUBLE NOT NULL,
                    note TEXT,
                    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_progress_member_id (member_id)
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS public_plans (
                    plan_key VARCHAR(40) PRIMARY KEY,
                    title VARCHAR(255) NOT NULL,
                    content LONGTEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS trainer_public_plans (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    plan_type VARCHAR(20) NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    content LONGTEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_trainer_public_plans_type (plan_type)
                ) ENGINE=InnoDB""",
                """CREATE TABLE IF NOT EXISTS trainer_resources (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    resource_type VARCHAR(40) NOT NULL,
                    title VARCHAR(255) NOT NULL,
                    content LONGTEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_trainer_resources_type (resource_type)
                ) ENGINE=InnoDB""",
            ]
            for statement in statements:
                cursor.execute(statement)
            connection.commit()
            admin_email = os.environ.get("TRAINER_EMAIL", "trainer@pratikmanefitness.in").lower()
            admin_pass = os.environ.get("TRAINER_PASSWORD", "ChangeMe123!")
            cursor.execute("SELECT id FROM users WHERE email=%s", (admin_email,))
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO users(name,email,password,role) VALUES(%s,%s,%s,%s)",
                    (TRAINER_NAME, admin_email, generate_password_hash(admin_pass), "trainer")
                )
            connection.commit()
            _schema_ready = True
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()

def db():
    init_db()
    return DBSession(_connect())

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
    try:
        with db() as c:
            c.execute("SELECT 1").fetchone()
        return jsonify(ok=True, database="connected", engine="TiDB MySQL", app="Pratik Mane Fitness")
    except Exception as exc:
        app.logger.exception("Database health check failed")
        return jsonify(ok=False, database="disconnected", error=str(exc)), 503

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
    except mysql.connector.IntegrityError: return jsonify(error="Email already registered"),409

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
    except mysql.connector.IntegrityError: return jsonify(error="Could not add member"),400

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


@app.get("/api/public-plans")
def public_plans():
    with db() as c:
        rows = c.execute("SELECT id,plan_type,title,content,created_at,updated_at FROM trainer_public_plans ORDER BY plan_type,id DESC").fetchall()
        legacy = c.execute("SELECT plan_key,title,content,updated_at FROM public_plans ORDER BY plan_key").fetchall()
    plans = [{"id": row["id"], "type": row["plan_type"], "title": row["title"], "content": row["content"],
              "created_at": str(row["created_at"]), "updated_at": str(row["updated_at"])} for row in rows]
    existing = {(p["type"], p["title"]) for p in plans}
    for row in legacy:
        if (row["plan_key"], row["title"]) not in existing:
            plans.append({"id": None, "type": row["plan_key"], "title": row["title"], "content": row["content"],
                          "created_at": None, "updated_at": str(row["updated_at"]), "legacy": True})
    return jsonify(plans=plans)


@app.post("/api/public-plans")
@trainer_required
def create_public_plan():
    d = request.get_json() or {}
    kind = (d.get("type") or "").strip().lower()
    title = (d.get("title") or "").strip()
    content = (d.get("content") or "").strip()
    plan_id = d.get("id")
    if kind not in ("workout", "diet") or not title or not content:
        return jsonify(error="Choose workout or diet, then enter a plan name and details."), 400
    if len(title) > 255:
        return jsonify(error="Plan name must be 255 characters or fewer."), 400
    with db() as c:
        if plan_id:
            row = c.execute("SELECT id FROM trainer_public_plans WHERE id=?", (plan_id,)).fetchone()
            if not row:
                return jsonify(error="Plan not found. Refresh and try again."), 404
            c.execute("UPDATE trainer_public_plans SET plan_type=?,title=?,content=? WHERE id=?",
                      (kind, title, content, plan_id))
            message = "Plan updated and saved permanently."
        else:
            cur = c.execute("INSERT INTO trainer_public_plans(plan_type,title,content) VALUES(?,?,?)",
                            (kind, title, content))
            plan_id = cur.lastrowid
            message = "New plan saved permanently."
    return jsonify(ok=True, id=plan_id, message=message)


@app.delete("/api/public-plans/<int:plan_id>")
@trainer_required
def delete_public_plan(plan_id):
    with db() as c:
        cur = c.execute("DELETE FROM trainer_public_plans WHERE id=?", (plan_id,))
        if cur.rowcount == 0:
            return jsonify(error="Plan not found."), 404
    return jsonify(ok=True, message="Plan deleted.")


@app.get("/api/resources")
def list_resources():
    with db() as c:
        rows = c.execute("SELECT id,resource_type,title,content,created_at,updated_at FROM trainer_resources ORDER BY updated_at DESC,id DESC").fetchall()
    return jsonify(resources=[{**dict(row), "created_at": str(row["created_at"]), "updated_at": str(row["updated_at"])} for row in rows])

@app.post("/api/resources")
@trainer_required
def create_resource():
    d = request.get_json() or {}
    kind = (d.get("type") or "").strip().lower()
    title = (d.get("title") or "").strip()
    content = (d.get("content") or "").strip()
    if kind not in ("exercise", "announcement", "service") or not title or not content:
        return jsonify(error="Choose a resource type and enter a title and details."), 400
    with db() as c:
        cur = c.execute("INSERT INTO trainer_resources(resource_type,title,content) VALUES(?,?,?)", (kind,title,content))
        resource_id = cur.lastrowid
    return jsonify(ok=True,id=resource_id,message="Saved permanently to the fitness website.")

@app.put("/api/resources/<int:resource_id>")
@trainer_required
def update_resource(resource_id):
    d = request.get_json() or {}
    kind = (d.get("type") or "").strip().lower()
    title = (d.get("title") or "").strip()
    content = (d.get("content") or "").strip()
    if kind not in ("exercise", "announcement", "service") or not title or not content:
        return jsonify(error="Choose a resource type and enter a title and details."), 400
    with db() as c:
        exists = c.execute("SELECT id FROM trainer_resources WHERE id=?", (resource_id,)).fetchone()
        if not exists:
            return jsonify(error="Resource not found"),404
        c.execute("UPDATE trainer_resources SET resource_type=?,title=?,content=? WHERE id=?", (kind,title,content,resource_id))
    return jsonify(ok=True,message="Resource updated.")

@app.delete("/api/resources/<int:resource_id>")
@trainer_required
def delete_resource(resource_id):
    with db() as c:
        cur = c.execute("DELETE FROM trainer_resources WHERE id=?", (resource_id,))
        if cur.rowcount == 0:
            return jsonify(error="Resource not found"),404
    return jsonify(ok=True,message="Resource deleted.")


def _number(data, key, label, minimum, maximum):
    try:
        value = float(data.get(key))
    except (TypeError, ValueError):
        raise ValueError(label + " must be a number.")
    if not minimum <= value <= maximum:
        raise ValueError(f"{label} must be between {minimum} and {maximum}.")
    return value

@app.post("/api/tools/nutrition")
def tool_nutrition():
    d = request.get_json() or {}
    try:
        gender = (d.get("gender") or "").strip().title()
        if gender not in ("Male", "Female"):
            raise ValueError("Choose Male or Female for this BMR equation.")
        age = _number(d, "age", "Age", 15, 100)
        height = _number(d, "height", "Height", 100, 250)
        weight = _number(d, "weight", "Weight", 25, 300)
        activity = d.get("activity")
        multipliers = {"Sedentary":1.2,"Light Activity":1.375,"Moderate Activity":1.55,"Very Active":1.725,"Extra Active":1.9}
        if activity not in multipliers:
            raise ValueError("Choose a valid activity level.")
        goal = d.get("goal", "Maintain")
        if goal not in ("Maintain", "Muscle Gain", "Weight Loss", "Fat Loss + Muscle Gain"):
            raise ValueError("Choose a valid fitness goal.")
        bmr = 10*weight + 6.25*height - 5*age + (5 if gender == "Male" else -161)
        tdee = bmr * multipliers[activity]
        adjustment = 250 if goal == "Muscle Gain" else -350 if goal in ("Weight Loss", "Fat Loss + Muscle Gain") else 0
        calories = max(1200, tdee + adjustment)
        protein_factor = 1.8 if goal in ("Muscle Gain", "Fat Loss + Muscle Gain") else 1.6 if goal == "Weight Loss" else 1.4
        protein = weight * protein_factor
        fat = weight * 0.8
        carbs = max(0, (calories - protein*4 - fat*9) / 4)
        fibre = max(25 if gender == "Male" else 21, 14*calories/1000)
        return jsonify(ok=True, result={"bmr":round(bmr),"tdee":round(tdee),"calories":round(calories),"protein":round(protein),"carbs":round(carbs),"fat":round(fat),"fibre":round(fibre),"activity_multiplier":multipliers[activity],"calorie_adjustment":adjustment,"goal":goal},
            explanation="BMR uses Mifflin–St Jeor. TDEE = BMR × activity multiplier. Goal calories adjust TDEE by +250 kcal for muscle gain, −350 kcal for weight loss/recomposition, or 0 for maintenance. Protein, fat and carbs are planning estimates.")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

@app.post("/api/tools/bmi")
def tool_bmi():
    d = request.get_json() or {}
    try:
        height = _number(d, "height", "Height", 100, 250) / 100
        weight = _number(d, "weight", "Weight", 25, 300)
        bmi = weight / (height * height)
        category = "Underweight" if bmi < 18.5 else "Healthy range" if bmi < 25 else "Overweight" if bmi < 30 else "Obesity range"
        return jsonify(ok=True, result={"bmi":round(bmi,1),"category":category}, explanation="BMI = weight in kilograms ÷ height in metres squared. Adult screening categories: below 18.5, 18.5–24.9, 25–29.9, and 30 or above. BMI is not a diagnosis and does not distinguish muscle from fat.")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

@app.post("/api/tools/water")
def tool_water():
    d = request.get_json() or {}
    try:
        weight = _number(d, "weight", "Weight", 25, 300)
        litres = weight * 0.035
        return jsonify(ok=True, result={"litres":round(litres,1),"millilitres":round(litres*1000)}, explanation="This simple baseline estimate uses 35 mL per kg of body weight. Heat, exercise, sweating, pregnancy and medical conditions can change fluid needs. Do not force fluids; follow clinician advice where applicable.")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

@app.post("/api/tools/body-fat")
def tool_body_fat():
    d = request.get_json() or {}
    try:
        gender = (d.get("gender") or "").strip().title()
        if gender not in ("Male", "Female"):
            raise ValueError("Choose Male or Female for the US Navy equation.")
        height = _number(d, "height", "Height", 100, 250)
        waist = _number(d, "waist", "Waist", 30, 200)
        neck = _number(d, "neck", "Neck", 20, 80)
        to_inches = lambda cm: cm / 2.54
        if gender == "Male":
            if waist <= neck:
                raise ValueError("Waist measurement must be greater than neck measurement.")
            value = 86.010*__import__("math").log10(to_inches(waist-neck))-70.041*__import__("math").log10(to_inches(height))+36.76
        else:
            hip = _number(d, "hip", "Hip", 40, 220)
            if waist + hip <= neck:
                raise ValueError("Please check waist, hip and neck measurements.")
            value = 163.205*__import__("math").log10(to_inches(waist+hip-neck))-97.684*__import__("math").log10(to_inches(height))-78.387
        return jsonify(ok=True, result={"body_fat":round(max(2,min(60,value)),1)}, explanation="Uses the US Navy circumference equation with measurements in centimetres converted to inches. Measure consistently; this is a rough estimate, not a clinical body-composition test.")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

@app.get("/api/trainer")
def trainer(): return jsonify(name=TRAINER_NAME,phone=TRAINER_PHONE,whatsapp="https://wa.me/91"+TRAINER_PHONE)

if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
