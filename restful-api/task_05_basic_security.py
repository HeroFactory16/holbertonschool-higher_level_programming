import os
from datetime import timedelta
from functools import wraps

from flask import Flask, jsonify, request
from flask_httpauth import HTTPBasicAuth
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
    verify_jwt_in_request,
)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)

app.config["JWT_SECRET_KEY"] = os.environ.get(
    "JWT_SECRET_KEY", "dev-only-change-me-use-a-long-random-string"
)
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=1)

jwt = JWTManager(app)
auth = HTTPBasicAuth()

users = {}

auth_users = {
    "admin": {
        "password_hash": generate_password_hash("adminpass"),
        "role": "admin",
    },
    "alice": {
        "password_hash": generate_password_hash("alicepass"),
        "role": "user",
    },
}


# ---------- Basic Auth ----------

@auth.verify_password
def verify_password(username, password):
    user = auth_users.get(username)
    if user and check_password_hash(user["password_hash"], password):
        return username
    return None


@auth.get_user_roles
def get_user_roles(username):
    return auth_users[username]["role"]


@app.route("/basic-protected")
@auth.login_required
def basic_protected():
    return jsonify({"message": f"Basic Auth: Access granted to {auth.current_user()}"})


# ---------- JWT Auth ----------

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    username = data.get("username")
    password = data.get("password")
    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400

    user = auth_users.get(username)
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid credentials"}), 401

    # Identity must be a string; the role goes in as an additional claim.
    token = create_access_token(
        identity=username, additional_claims={"role": user["role"]}
    )
    return jsonify({"access_token": token})


@app.route("/jwt-protected")
@jwt_required()
def jwt_protected():
    return jsonify({"message": f"JWT Auth: Access granted to {get_jwt_identity()}"})


# ---------- Role-based Access Control ----------

def role_required(required_role):
    """Decorator: requires a valid JWT whose 'role' claim matches required_role."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            if get_jwt().get("role") != required_role:
                return jsonify({"error": "Forbidden: insufficient permissions"}), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


@app.route("/admin-only")
@role_required("admin")
def admin_only():
    return jsonify({"message": "Welcome, admin!"})


@app.route("/user-only")
@role_required("user")
def user_only():
    return jsonify({"message": "Welcome, user!"})


# Role-based access with Basic Auth (Flask-HTTPAuth has this built in)
@app.route("/basic-admin")
@auth.login_required(role="admin")
def basic_admin():
    return jsonify({"message": "Basic Auth: Welcome, admin!"})


# ---------- Consistent JSON errors for JWT problems ----------

@jwt.unauthorized_loader
def missing_token(reason):
    return jsonify({"error": "Missing or malformed Authorization header"}), 401


@jwt.invalid_token_loader
def invalid_token(reason):
    return jsonify({"error": "Invalid token"}), 401


@jwt.expired_token_loader
def expired_token(jwt_header, jwt_payload):
    return jsonify({"error": "Token has expired"}), 401


# ---------- Existing public routes ----------

@app.route("/")
def home():
    return "Welcome to the Flask API!"


@app.route("/status")
def status():
    return "OK"


@app.route("/data")
def get_data():
    return jsonify(list(users.keys()))


@app.route("/users/<username>")
def get_user(username):
    user = users.get(username)
    if user is None:
        return jsonify({"error": "User not found"}), 404
    return jsonify(user)


@app.route("/add_user", methods=["POST"])
def add_user():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    username = data.get("username")
    if not username:
        return jsonify({"error": "Username is required"}), 400

    if username in users:
        return jsonify({"error": "Username already exists"}), 409

    users[username] = data
    return jsonify({"message": "User added", "user": data}), 201


if __name__ == "__main__":
    app.run()
