import os
from flask import Flask, request, jsonify, render_template, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone

from models import db, User, Task

# ── App Setup ────────────────────────────────────────────────────────────────
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "studysync-secret-key-change-in-prod")
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{os.path.join(BASE_DIR, 'database.db')}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True

CORS(app, supports_credentials=True)
db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = None  # We handle 401 manually via JSON


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({"error": "Unauthorized. Please log in."}), 401


# ── Init DB ──────────────────────────────────────────────────────────────────
with app.app_context():
    db.create_all()


# ── Pages ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


# ── Auth Routes ──────────────────────────────────────────────────────────────
@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not name or not email or not password:
        return jsonify({"error": "Name, email and password are required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "An account with this email already exists."}), 409

    user = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password),
    )
    db.session.add(user)
    db.session.commit()

    login_user(user, remember=True)
    return jsonify({"message": "Account created!", "user": user.to_dict()}), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    user = User.query.filter_by(email=email).first()

    if not user:
        return jsonify({"error": "no_account", "message": f"No account found for {email}."}), 404

    if not check_password_hash(user.password_hash, password):
        return jsonify({"error": "wrong_password", "message": "Incorrect password. Please try again."}), 401

    login_user(user, remember=True)
    return jsonify({"message": "Logged in!", "user": user.to_dict()}), 200


@app.route("/api/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return jsonify({"message": "Logged out."}), 200


@app.route("/api/me", methods=["GET"])
@login_required
def me():
    return jsonify({"user": current_user.to_dict()}), 200


# ── Task Routes ───────────────────────────────────────────────────────────────
@app.route("/api/tasks", methods=["GET"])
@login_required
def get_tasks():
    tasks = Task.query.filter_by(user_id=current_user.id).order_by(Task.created_at.desc()).all()
    return jsonify({"tasks": [t.to_dict() for t in tasks]}), 200


@app.route("/api/tasks", methods=["POST"])
@login_required
def create_task():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    subject = (data.get("subject") or "").strip()
    priority = data.get("priority") or "Medium"
    deadline = data.get("deadline") or ""
    status = data.get("status") or "pending"
    description = (data.get("description") or "").strip()

    if not title or not subject or not deadline:
        return jsonify({"error": "Title, subject and deadline are required."}), 400
    if priority not in ("High", "Medium", "Low"):
        return jsonify({"error": "Priority must be High, Medium or Low."}), 400

    task = Task(
        user_id=current_user.id,
        title=title,
        subject=subject,
        priority=priority,
        deadline=deadline,
        status=status,
        description=description,
        created_at=datetime.now(timezone.utc),
    )
    db.session.add(task)
    db.session.commit()
    return jsonify({"task": task.to_dict()}), 201


@app.route("/api/tasks/<int:task_id>", methods=["PUT"])
@login_required
def update_task(task_id):
    task = Task.query.filter_by(id=task_id, user_id=current_user.id).first_or_404()
    data = request.get_json(silent=True) or {}

    task.title = (data.get("title") or task.title).strip()
    task.subject = (data.get("subject") or task.subject).strip()
    task.priority = data.get("priority") or task.priority
    task.deadline = data.get("deadline") or task.deadline
    task.status = data.get("status") or task.status
    task.description = (data.get("description") or "").strip()

    db.session.commit()
    return jsonify({"task": task.to_dict()}), 200


@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
@login_required
def delete_task(task_id):
    task = Task.query.filter_by(id=task_id, user_id=current_user.id).first_or_404()
    db.session.delete(task)
    db.session.commit()
    return jsonify({"message": "Task deleted."}), 200


@app.route("/api/tasks/<int:task_id>/toggle", methods=["PATCH"])
@login_required
def toggle_task(task_id):
    task = Task.query.filter_by(id=task_id, user_id=current_user.id).first_or_404()
    task.status = "pending" if task.status == "completed" else "completed"
    db.session.commit()
    return jsonify({"task": task.to_dict()}), 200


# ── Run ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, port=5000)
