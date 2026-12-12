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
        rows = c.execute("SELECT plan_key,title,content,updated_at FROM public_plans ORDER BY plan_key").fetchall()
    return jsonify(plans={row["plan_key"]: {"title": row["title"], "content": row["content"], "updated_at": str(row["updated_at"])} for row in rows})

@app.post("/api/public-plans")
@trainer_required
def save_public_plan():
    d = request.get_json() or {}
    key = (d.get("key") or "").strip()
    title = (d.get("title") or "").strip()
    content = (d.get("content") or "").strip()
    if key not in ("workout", "diet") or not title or not content:
        return jsonify(error="Choose a plan type and enter a title and plan details."), 400
    with db() as c:
        c.execute(
            "INSERT INTO public_plans(plan_key,title,content) VALUES(?,?,?) ON DUPLICATE KEY UPDATE title=VALUES(title),content=VALUES(content),updated_at=CURRENT_TIMESTAMP",
            (key, title, content)
        )
    return jsonify(ok=True, message="Public plan updated.")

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

@app.get("/api/trainer")
def trainer(): return jsonify(name=TRAINER_NAME,phone=TRAINER_PHONE,whatsapp="https://wa.me/91"+TRAINER_PHONE)

if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
