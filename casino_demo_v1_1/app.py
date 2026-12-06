import os, sqlite3, secrets, random
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

APP_SECRET = os.environ.get("APP_SECRET")
if not APP_SECRET:
    # Development convenience only. Set APP_SECRET to a long random value before deployment.
    APP_SECRET = "DEV-ONLY-" + secrets.token_hex(32)
DB_PATH = Path(os.environ.get(
    "DB_PATH", Path(__file__).with_name("casino_demo.sqlite3")
)).expanduser().resolve()
app = Flask(__name__)
app.secret_key = APP_SECRET
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

RED_NUMBERS = {1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36}

def now_iso():
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=5)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
        g.db.execute("PRAGMA busy_timeout=5000")
        g.db.execute("PRAGMA synchronous=FULL")
    return g.db

@app.teardown_appcontext
def close_db(exc):
    conn = g.pop("db", None)
    if conn:
        conn.close()

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=FULL")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      public_id TEXT UNIQUE NOT NULL,
      username TEXT UNIQUE NOT NULL,
      display_name TEXT NOT NULL,
      password_hash TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN ('ceo','admin','player')),
      balance INTEGER NOT NULL DEFAULT 0 CHECK(balance >= 0),
      active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL,
      last_name_change TEXT,
      last_password_change TEXT
    );
    CREATE TABLE IF NOT EXISTS ledger(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id),
      actor_id INTEGER REFERENCES users(id),
      amount INTEGER NOT NULL,
      reason TEXT NOT NULL,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS game_rounds(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id),
      game TEXT NOT NULL,
      bet INTEGER NOT NULL,
      choice TEXT NOT NULL,
      number INTEGER NOT NULL,
      color TEXT NOT NULL,
      payout INTEGER NOT NULL,
      net_change INTEGER NOT NULL,
      created_at TEXT NOT NULL
    );
    """)
    conn.commit()
    conn.close()

init_db()

def current_user():
    if "uid" not in session:
        return None
    return db().execute("SELECT * FROM users WHERE id=?", (session["uid"],)).fetchone()

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]
app.jinja_env.globals["csrf_token"] = csrf_token

@app.before_request
def csrf_protect():
    if request.method == "POST":
        sent = request.form.get("_csrf", "")
        expected = session.get("_csrf", "")
        if not expected or not secrets.compare_digest(sent, expected):
            abort(400, "La sesión del formulario venció. Volvé a cargar la página e intentá nuevamente.")

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        u = current_user()
        if not u or not u["active"]:
            session.clear()
            flash("Iniciá sesión con una cuenta activa.", "error")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def roles(*allowed):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            u = current_user()
            if u["role"] not in allowed:
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return deco

@app.route("/setup", methods=["GET","POST"])
def setup():
    count = db().execute("SELECT COUNT(*) n FROM users WHERE role='ceo'").fetchone()["n"]
    if count:
        return redirect(url_for("login"))
    if request.method == "POST":
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        name = request.form.get("name","CEO").strip() or "CEO"
        if len(username) < 4 or len(password) < 12:
            flash("El usuario debe tener 4 caracteres y la contraseña al menos 12.", "error")
        else:
            try:
                db().execute("""INSERT INTO users(public_id,username,display_name,password_hash,role,created_at)
                    VALUES(?,?,?,?, 'ceo',?)""",
                    ("CEO-"+secrets.token_hex(4).upper(), username, name, generate_password_hash(password), now_iso()))
                db().commit()
                flash("Perfil CEO creado. Ahora iniciá sesión.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("Ese usuario ya existe.", "error")
    return render_template("setup.html")

@app.route("/", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username","").strip()
        password = request.form.get("password","")
        u = db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if u and u["active"] and check_password_hash(u["password_hash"], password):
            session.clear()
            session["uid"] = u["id"]
            csrf_token()
            return redirect(url_for("dashboard"))
        flash("Usuario o contraseña incorrectos, o cuenta desactivada.", "error")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    u = current_user()
    if u["role"] in ("ceo","admin"):
        if u["role"] == "ceo":
            users = db().execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
        else:
            users = db().execute("SELECT * FROM users WHERE role='player' ORDER BY created_at DESC").fetchall()
        return render_template("admin.html", user=u, users=users)
    return render_template("player.html", user=u)

@app.route("/users/create", methods=["POST"])
@roles("ceo","admin")
def create_user():
    actor = current_user()
    role = request.form.get("role","player")
    if actor["role"] == "admin" and role != "player":
        abort(403)
    if actor["role"] == "ceo" and role not in ("admin","player"):
        flash("Rol inválido.", "error")
        return redirect(url_for("dashboard"))
    username = request.form.get("username","").strip()
    password = request.form.get("password","")
    name = request.form.get("name","").strip() or username
    if len(username) < 4 or len(password) < 12:
        flash("Usuario mínimo 4 caracteres y contraseña inicial mínimo 12.", "error")
        return redirect(url_for("dashboard"))
    try:
        db().execute("""INSERT INTO users(public_id,username,display_name,password_hash,role,created_at)
            VALUES(?,?,?,?,?,?)""", (role.upper()+"-"+secrets.token_hex(4).upper(), username, name,
            generate_password_hash(password), role, now_iso()))
        db().commit()
        flash("Cuenta creada correctamente.", "success")
    except sqlite3.IntegrityError:
        flash("Ese nombre de usuario ya existe.", "error")
    return redirect(url_for("dashboard"))

@app.route("/users/<int:uid>/balance", methods=["POST"])
@roles("ceo","admin")
def adjust_balance(uid):
    actor = current_user()
    target = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target or target["role"] != "player":
        abort(404)
    try:
        amount = int(request.form.get("amount","0"))
    except ValueError:
        amount = 0
    reason = request.form.get("reason","Ajuste administrativo").strip()[:120] or "Ajuste administrativo"
    if amount == 0:
        flash("Ingresá una cantidad distinta de cero.", "error")
    else:
        conn = db()
        try:
            conn.execute("BEGIN IMMEDIATE")
            fresh = conn.execute("SELECT balance FROM users WHERE id=?", (uid,)).fetchone()
            new_balance = fresh["balance"] + amount
            if new_balance < 0:
                conn.rollback()
                flash("No se puede dejar el saldo negativo.", "error")
            else:
                conn.execute("UPDATE users SET balance=? WHERE id=?", (new_balance, uid))
                conn.execute("INSERT INTO ledger(user_id,actor_id,amount,reason,created_at) VALUES(?,?,?,?,?)",
                    (uid, actor["id"], amount, reason, now_iso()))
                conn.commit()
                flash("Saldo demo actualizado y movimiento registrado.", "success")
        except Exception:
            conn.rollback()
            raise
    return redirect(url_for("dashboard"))

@app.route("/users/<int:uid>/status", methods=["POST"])
@roles("ceo","admin")
def user_status(uid):
    actor = current_user()
    target = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target or target["role"] == "ceo" or (actor["role"] == "admin" and target["role"] != "player"):
        abort(403)
    db().execute("UPDATE users SET active=? WHERE id=?", (0 if target["active"] else 1, uid))
    db().commit()
    flash("Estado de cuenta actualizado.", "success")
    return redirect(url_for("dashboard"))

@app.route("/profile/name", methods=["POST"])
@roles("player")
def change_name():
    u = current_user()
    now = datetime.utcnow()
    last = datetime.fromisoformat(u["last_name_change"].replace("Z","")) if u["last_name_change"] else None
    if last and now < last + timedelta(days=30):
        flash("Podés cambiar el nombre cada 30 días.", "error")
    else:
        name = request.form.get("name","").strip()[:40]
        if name:
            db().execute("UPDATE users SET display_name=?,last_name_change=? WHERE id=?",
                (name, now_iso(), u["id"]))
            db().commit()
            flash("Nombre actualizado.", "success")
    return redirect(url_for("dashboard"))

@app.route("/profile/password", methods=["POST"])
@login_required
def change_password():
    u = current_user()
    old = request.form.get("old_password","")
    new = request.form.get("new_password","")
    if not check_password_hash(u["password_hash"], old):
        flash("La contraseña actual no coincide.", "error")
    elif len(new) < 12:
        flash("La nueva contraseña debe tener al menos 12 caracteres.", "error")
    else:
        db().execute("UPDATE users SET password_hash=?,last_password_change=? WHERE id=?",
            (generate_password_hash(new), now_iso(), u["id"]))
        db().commit()
        flash("Contraseña actualizada.", "success")
    return redirect(url_for("dashboard"))

@app.route("/games")
@roles("player")
def games():
    return render_template("games.html", user=current_user())

@app.route("/roulette", methods=["GET","POST"])
@roles("player")
def roulette():
    u = current_user()
    outcome = None
    if request.method == "POST":
        try:
            bet = int(request.form.get("bet","0"))
        except ValueError:
            bet = 0
        choice = request.form.get("choice","")
        if bet < 1 or bet > u["balance"] or choice not in ("red","black","green"):
            flash("Apuesta inválida. Revisá el monto, tu saldo y el color.", "error")
        else:
            n = random.SystemRandom().randint(0,36)
            color = "green" if n == 0 else ("red" if n in RED_NUMBERS else "black")
            won = color == choice
            # European single-zero roulette: red/black pays 1:1 net; zero pays 35:1 net.
            gross_payout = bet * (36 if choice == "green" else 2) if won else 0
            net_change = gross_payout - bet
            conn = db()
            try:
                conn.execute("BEGIN IMMEDIATE")
                fresh = conn.execute("SELECT balance,active FROM users WHERE id=?", (u["id"],)).fetchone()
                if not fresh or not fresh["active"] or bet > fresh["balance"]:
                    conn.rollback()
                    flash("El saldo cambió o la cuenta no está activa. Volvé a intentar.", "error")
                else:
                    new_balance = fresh["balance"] + net_change
                    if new_balance < 0:
                        conn.rollback()
                        flash("Saldo insuficiente.", "error")
                    else:
                        conn.execute("UPDATE users SET balance=? WHERE id=?", (new_balance,u["id"]))
                        conn.execute("""INSERT INTO ledger(user_id,actor_id,amount,reason,created_at)
                            VALUES(?,?,?,?,?)""", (u["id"],u["id"],net_change,
                            f"Ruleta demo: {n} {color}; apuesta {bet}",now_iso()))
                        conn.execute("""INSERT INTO game_rounds(user_id,game,bet,choice,number,color,payout,net_change,created_at)
                            VALUES(?,?,?,?,?,?,?,?,?)""", (u["id"],"roulette",bet,choice,n,color,gross_payout,net_change,now_iso()))
                        conn.commit()
                        outcome = {"number":n,"color":color,"won":won,"payout":gross_payout,"net_change":net_change,"bet":bet}
                        u = current_user()
            except Exception:
                conn.rollback()
                raise
    recent = db().execute("SELECT * FROM game_rounds WHERE user_id=? ORDER BY id DESC LIMIT 8",(u["id"],)).fetchall()
    return render_template("roulette.html", user=u, outcome=outcome, recent=recent)

@app.route("/history")
@login_required
def history():
    u = current_user()
    if u["role"] == "player":
        rows = db().execute("SELECT * FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 100",(u["id"],)).fetchall()
    elif u["role"] == "ceo":
        rows = db().execute("""SELECT ledger.*, users.public_id, users.username FROM ledger
            JOIN users ON users.id=ledger.user_id ORDER BY ledger.id DESC LIMIT 200""").fetchall()
    else:
        rows = db().execute("""SELECT ledger.*, users.public_id, users.username FROM ledger
            JOIN users ON users.id=ledger.user_id WHERE users.role='player' ORDER BY ledger.id DESC LIMIT 200""").fetchall()
    return render_template("history.html", rows=rows, user=u)

@app.route("/withdraw")
@roles("player")
def withdraw():
    return render_template("withdraw.html", user=current_user())

@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, message="No tenés permiso para entrar acá."), 403

@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="No encontramos esa página o cuenta."), 404

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
