import os
import re
import secrets
from datetime import timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, jsonify, redirect, request,
                   send_from_directory, session)
from werkzeug.exceptions import HTTPException

from backend.database import create_tables, database_url, get_connection
from backend.auth import register_user, login_user
from backend.movie_api import (
    search_movies,
    get_movie_details,
    MovieAPIError
)
from ml_model.predict import (
    InvalidReviewError,
    ModelUnavailableError,
    predict_sentiment,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
INSTANCE_DIR = BASE_DIR / "instance"

# Input limits shared by registration and login.
MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 254
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Only these kinds of files are served from the frontend folder.
STATIC_SUFFIXES = {".html", ".css", ".js", ".png", ".jpg", ".jpeg", ".svg",
                   ".ico", ".webp", ".woff2"}

# Browsers on these origins may call the API with the login cookie, for
# example a frontend opened with VS Code Live Server. Add more origins with
# the CORS_ORIGINS environment variable (comma separated).
LOCAL_ORIGIN = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?$")
EXTRA_ORIGINS = {origin.strip()
                 for origin in os.environ.get("CORS_ORIGINS", "").split(",")
                 if origin.strip()}


def load_secret_key():
    """Return the key used to sign login cookies.

    Uses the SECRET_KEY environment variable if set. Otherwise a random key
    is created once and saved in instance/secret_key (ignored by Git), so
    logins survive a server restart.
    """
    key = os.environ.get("SECRET_KEY")
    if key:
        return key

    key_file = INSTANCE_DIR / "secret_key"
    try:
        if key_file.exists() and key_file.read_text().strip():
            return key_file.read_text().strip()
        INSTANCE_DIR.mkdir(exist_ok=True)
        key = secrets.token_hex(32)
        key_file.write_text(key)
        try:
            key_file.chmod(0o600)
        except OSError:
            pass
        return key
    except OSError:
        # Read-only disk: use a temporary key. Logins end when the server stops.
        return secrets.token_hex(32)


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_NAME="cinesense_session",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # Set COOKIE_SECURE=1 when the site is served over HTTPS.
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=24),
    MAX_CONTENT_LENGTH=256 * 1024,  # reject very large request bodies
)

# Local SQLite sets itself up. PostgreSQL tables already exist, and waiting on
# the database here would stop the server from answering health checks.
if not database_url():
    create_tables()


def origin_is_allowed(origin):
    return bool(origin) and (bool(LOCAL_ORIGIN.match(origin))
                             or origin in EXTRA_ORIGINS)


@app.after_request
def add_response_headers(response):
    origin = request.headers.get("Origin")
    if origin_is_allowed(origin):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers.add("Vary", "Origin")

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"

    # Never cache account data or the dashboard, so "Back" after logout
    # cannot show a stale private page.
    if request.path.startswith("/api/") or request.path == "/dashboard.html":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(HTTPException)
def handle_http_error(error):
    """Return JSON for API errors, and never show stack traces."""
    if request.path.startswith("/api/"):
        messages = {
            404: "Not found.",
            405: "Method not allowed.",
            413: "The request is too large.",
            500: "Something went wrong on the server.",
        }
        message = messages.get(error.code, error.name)
        return jsonify({"success": False, "message": message}), error.code
    return error


def error_response(message, status):
    return jsonify({"success": False, "message": message}), status


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return error_response("Please log in to continue.", 401)
        return view(*args, **kwargs)
    return wrapper


@app.route("/api/status")
def status():
    return jsonify({
        "message": "Welcome to CineSense Backend!",
        "status": "Running successfully"
    })


@app.route("/api/movies/search", methods=["GET"])
def movie_search():
    query = request.args.get("q", "").strip()
    language = request.args.get("language", "all").strip().casefold()

    allowed_languages = {
        "all", "telugu", "hindi", "tamil",
        "malayalam", "kannada", "english"
    }

    try:
        if not query:
            raise ValueError("Please enter a movie name.")

        if language not in allowed_languages:
            raise ValueError("Please select a valid movie language.")

        results = search_movies(query, limit=20)
        items = results.get("items", [])

        if language != "all":
            items = [
                movie for movie in items
                if language in [
                    str(lang).casefold()
                    for lang in movie.get("languages", [])
                ]
            ]

        normalized_query = query.casefold()

        def search_rank(movie):
            title = movie.get("title", "").casefold()
            aliases = [
                str(alias).casefold()
                for alias in movie.get("aliases", [])
            ]

            if title == normalized_query:
                return 0
            if normalized_query in aliases:
                return 1
            if normalized_query in title:
                return 2
            return 3

        items.sort(key=search_rank)

        results["items"] = items[:1]
        results["total"] = len(items)

        return jsonify({
            "success": True,
            "data": results
        }), 200

    except ValueError as error:
        return jsonify({
            "success": False,
            "message": str(error)
        }), 400

    except MovieAPIError as error:
        return jsonify({
            "success": False,
            "message": str(error)
        }), 502



@app.route("/api/movies/<movie_id>", methods=["GET"])
def movie_details(movie_id):
    try:
        movie = get_movie_details(movie_id)

        return jsonify({
            "success": True,
            "data": movie
        }), 200

    except ValueError as error:
        return jsonify({
            "success": False,
            "message": str(error)
        }), 400

    except MovieAPIError as error:
        return jsonify({
            "success": False,
            "message": str(error)
        }), 502

@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True)

    if not isinstance(data, dict) or not data:
        return error_response("Invalid request data.", 400)

    full_name = data.get("full_name")
    email = data.get("email")
    password = data.get("password")

    if any(value is not None and not isinstance(value, str)
           for value in (full_name, email, password)):
        return error_response("Invalid request data.", 400)

    full_name = (full_name or "").strip()
    email = (email or "").strip().lower()
    password = password or ""

    if not full_name or not email or not password:
        return error_response("All fields are required.", 400)

    if len(full_name) > MAX_NAME_LENGTH:
        return error_response(
            f"Name must be at most {MAX_NAME_LENGTH} characters.", 400)

    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.match(email):
        return error_response("Please enter a valid email address.", 400)

    if len(password) < MIN_PASSWORD_LENGTH:
        return error_response(
            "Password must contain at least 8 characters.", 400)

    if len(password) > MAX_PASSWORD_LENGTH:
        return error_response(
            f"Password must be at most {MAX_PASSWORD_LENGTH} characters.", 400)

    result = register_user(full_name, email, password)
    status_code = 201 if result["success"] else 409

    return jsonify(result), status_code


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict) or not data:
        return error_response("Invalid request data.", 400)

    email = data.get("email")
    password = data.get("password")

    if any(value is not None and not isinstance(value, str)
           for value in (email, password)):
        return error_response("Invalid request data.", 400)

    email = (email or "").strip().lower()
    password = password or ""

    if not email or not password:
        return error_response("Email and password are required.", 400)

    if len(email) > MAX_EMAIL_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
        return error_response("Invalid email or password.", 401)

    result = login_user(email, password)

    if result["success"]:
        # Start a fresh session so an old one can never be reused.
        user = result["user"]
        session.clear()
        session.permanent = True
        session["user_id"] = user["id"]
        session["full_name"] = user["full_name"]
        session["email"] = user["email"]

    return jsonify(result), (200 if result["success"] else 401)


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True, "message": "Logged out."})


@app.route("/api/me")
@login_required
def current_user():
    return jsonify({
        "success": True,
        "user": {
            "id": session["user_id"],
            "full_name": session["full_name"],
            "email": session["email"],
        }
    })


@app.route("/api/reviews", methods=["POST"])
@login_required
def submit_review():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return error_response("Invalid request data.", 400)

    movie_id = data.get("movie_id")
    movie_title = data.get("movie_title")
    rating = data.get("rating")
    review_text = data.get("review_text")

    if not isinstance(movie_id, str) or not isinstance(movie_title, str):
        return error_response("Invalid movie information.", 400)

    if not isinstance(review_text, str):
        return error_response("Please enter your review.", 400)

    movie_id = movie_id.strip()
    movie_title = movie_title.strip()
    review_text = review_text.strip()

    if not movie_id or not movie_title:
        return error_response("Movie information is required.", 400)

    if not review_text:
        return error_response("Review cannot be empty.", 400)

    if len(review_text) > 2000:
        return error_response("Review must be under 2000 characters.", 400)

    if isinstance(rating, bool) or not isinstance(rating, int):
        return error_response("Rating must be a number from 1 to 5.", 400)

    if rating < 1 or rating > 5:
        return error_response("Rating must be between 1 and 5.", 400)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO reviews
            (user_id, movie_id, movie_title, rating, review_text)
            VALUES (?, ?, ?, ?, ?)
            RETURNING id
        """, (
            session["user_id"],
            movie_id,
            movie_title,
            rating,
            review_text
        ))

        review_id = cursor.fetchone()["id"]
        connection.commit()

        return jsonify({
            "success": True,
            "message": "Review submitted successfully!",
            "review_id": review_id
        }), 201

    finally:
        connection.close()


@app.route("/api/movies/<movie_id>/reviews", methods=["GET"])
def get_movie_reviews(movie_id):
    if not movie_id or len(movie_id) > 100:
        return error_response("Invalid movie ID.", 400)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                reviews.id,
                reviews.movie_id,
                reviews.movie_title,
                reviews.rating,
                reviews.review_text,
                reviews.created_at,
                users.full_name
            FROM reviews
            JOIN users ON reviews.user_id = users.id
            WHERE reviews.movie_id = ?
            ORDER BY reviews.created_at DESC
        """, (movie_id,))

        reviews = [dict(row) for row in cursor.fetchall()]

        average_rating = (
            round(sum(r["rating"] for r in reviews) / len(reviews), 1)
            if reviews else 0
        )

        return jsonify({
            "success": True,
            "data": {
                "reviews": reviews,
                "total_reviews": len(reviews),
                "average_rating": average_rating
            }
        }), 200

    finally:
        connection.close()

@app.route("/api/movies/<movie_id>/sentiment", methods=["GET"])
def get_movie_sentiment(movie_id):
    if not movie_id or len(movie_id) > 100:
        return error_response("Invalid movie ID.", 400)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT id, review_text
            FROM reviews
            WHERE movie_id = ?
            ORDER BY created_at DESC
        """, (movie_id,))

        reviews = [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()

    positive_count = 0
    negative_count = 0
    analyzed_reviews = []
    skipped_reviews = 0

    try:
        for review in reviews:
            try:
                result = predict_sentiment(review["review_text"])

                sentiment = result["sentiment"]

                if sentiment == "Positive":
                    positive_count += 1
                else:
                    negative_count += 1

                analyzed_reviews.append({
                    "review_id": review["id"],
                    "sentiment": sentiment,
                    "confidence": result["confidence"]
                })

            except InvalidReviewError:
                skipped_reviews += 1

    except ModelUnavailableError:
        app.logger.exception("Sentiment model is unavailable.")
        return jsonify({
            "success": False,
            "message": "Sentiment model is unavailable."
        }), 503

    except Exception:
        app.logger.exception("Unexpected sentiment analysis error.")
        return jsonify({
            "success": False,
            "message": "Unable to analyze community reviews."
        }), 500

    total_analyzed = positive_count + negative_count

    positive_percentage = (
        round((positive_count / total_analyzed) * 100, 1)
        if total_analyzed else 0
    )

    negative_percentage = (
        round((negative_count / total_analyzed) * 100, 1)
        if total_analyzed else 0
    )

    return jsonify({
        "success": True,
        "data": {
            "total_reviews": len(reviews),
            "total_analyzed": total_analyzed,
            "skipped_reviews": skipped_reviews,
            "positive_count": positive_count,
            "negative_count": negative_count,
            "positive_percentage": positive_percentage,
            "negative_percentage": negative_percentage,
            "reviews": analyzed_reviews
        }
    }), 200

@app.route("/api/predict", methods=["POST"])
def predict():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "success": False,
            "message": "Request body must be JSON."
        }), 400

    review = data.get("review")

    if not isinstance(review, str):
        return jsonify({
            "success": False,
            "message": "Please provide the review as text in the 'review' field."
        }), 400

    try:
        result = predict_sentiment(review)
    except InvalidReviewError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    except ModelUnavailableError:
        app.logger.exception("Sentiment model is not available.")
        return jsonify({
            "success": False,
            "message": "The sentiment model is not available. "
                       "Please train the model first."
        }), 503
    except Exception:
        app.logger.exception("Unexpected error during prediction.")
        return jsonify({
            "success": False,
            "message": "Something went wrong while analysing the review."
        }), 500

    return jsonify({"success": True, **result}), 200


@app.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/<path:filename>")
def frontend_file(filename):
    """Serve the website, so pages and API share one origin."""
    path = Path(filename)

    # An API address used with the wrong method is "405", not a missing page.
    if filename.startswith("api/"):
        known = any(rule.rule == "/" + filename for rule in app.url_map.iter_rules())
        abort(405 if known else 404)

    if path.suffix.lower() not in STATIC_SUFFIXES:
        abort(404)
    if any(part.startswith(".") for part in path.parts):
        abort(404)

    # The dashboard is private: send visitors who are not logged in away.
    if filename == "dashboard.html" and "user_id" not in session:
        return redirect("/login.html")

    return send_from_directory(FRONTEND_DIR, filename)


if __name__ == "__main__":
    # The debugger shows stack traces, so it is only on when asked for:
    # set FLASK_DEBUG=1 while developing.
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")