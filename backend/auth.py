
from werkzeug.security import generate_password_hash, check_password_hash
from backend.database import INTEGRITY_ERRORS, get_connection


def register_user(full_name, email, password):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        hashed_password = generate_password_hash(password)

        cursor.execute("""
            INSERT INTO users (full_name, email, password)
            VALUES (?, ?, ?)
        """, (full_name, email, hashed_password))

        connection.commit()
        return {"success": True, "message": "Registration successful!"}

    except INTEGRITY_ERRORS:
        # The only rule an already validated sign-up can break is a used email.
        return {"success": False, "message": "Email already registered."}

    except Exception:
        return {"success": False, "message": "Registration failed."}

    finally:
        connection.close()


def login_user(email, password):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM users WHERE email = ?",
        (email,)
    )

    user = cursor.fetchone()
    connection.close()

    if user and check_password_hash(user["password"], password):
        return {
            "success": True,
            "message": "Login successful!",
            "user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"]
            }
        }

    return {"success": False, "message": "Invalid email or password."}
