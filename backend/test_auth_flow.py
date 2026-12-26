"""Tests for login sessions, the dashboard guard and the served website.

Run from the project root:  python -m unittest backend.test_auth_flow -v
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import backend.database as database
from backend.app import app

USER = {"full_name": "Asha Rao", "email": "asha@example.com",
        "password": "password123"}


class AuthFlowTestCase(unittest.TestCase):
    def setUp(self):
        # A temporary database keeps the real one untouched.
        self.folder = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(database, "DATABASE_PATH",
                                    Path(self.folder.name) / "test.db")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.folder.cleanup)
        # Tests never use DATABASE_URL (which may be the live database).
        # TEST_DATABASE_URL runs them on a disposable PostgreSQL instead.
        url = os.environ.get("TEST_DATABASE_URL", "")
        env = mock.patch.dict(os.environ, {"DATABASE_URL": url})
        env.start()
        self.addCleanup(env.stop)
        database.create_tables()
        if url:
            connection = database.get_connection()
            connection.execute("TRUNCATE reviews, users RESTART IDENTITY")
            connection.commit()
            connection.close()
        self.client = app.test_client()

    def register(self, **changes):
        return self.client.post("/api/register", json={**USER, **changes})

    def login(self, **changes):
        body = {"email": USER["email"], "password": USER["password"], **changes}
        return self.client.post("/api/login", json=body)


class RegistrationTests(AuthFlowTestCase):
    def test_register_and_duplicate_email(self):
        self.assertEqual(self.register().status_code, 201)
        duplicate = self.register(email="ASHA@Example.com")  # same, other case
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.get_json()["message"], "Email already registered.")

    def test_invalid_input_is_rejected(self):
        cases = {
            "missing name": {"full_name": ""},
            "blank name": {"full_name": "   "},
            "missing email": {"email": ""},
            "bad email": {"email": "not-an-email"},
            "short password": {"password": "short"},
            "very long password": {"password": "x" * 129},
            "very long name": {"full_name": "n" * 101},
            "name is a number": {"full_name": 123},
            "password is a list": {"password": ["password123"]},
        }
        for label, change in cases.items():
            with self.subTest(label):
                response = self.register(**change)
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.get_json()["success"])

    def test_bad_bodies(self):
        for body in ({}, [], "text", None):
            with self.subTest(body=body):
                response = self.client.post("/api/register", json=body)
                self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/register", data="x", content_type="text/plain")
        self.assertEqual(response.status_code, 400)


class SessionTests(AuthFlowTestCase):
    def test_me_requires_login(self):
        response = self.client.get("/api/me")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(response.get_json()["success"])

    def test_login_me_logout(self):
        self.register()
        response = self.login()
        self.assertEqual(response.status_code, 200)

        me = self.client.get("/api/me")
        self.assertEqual(me.status_code, 200)
        user = me.get_json()["user"]
        self.assertEqual(user["full_name"], "Asha Rao")
        self.assertEqual(user["email"], "asha@example.com")

        self.assertEqual(self.client.post("/api/logout").status_code, 200)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_wrong_password_does_not_log_in(self):
        self.register()
        response = self.login(password="wrong-password")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["message"], "Invalid email or password.")
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_unknown_user_gets_same_message(self):
        response = self.login(email="nobody@example.com")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["message"], "Invalid email or password.")

    def test_login_input_validation(self):
        self.assertEqual(self.login(email="").status_code, 400)
        self.assertEqual(self.login(password="").status_code, 400)
        self.assertEqual(self.login(email=5).status_code, 400)
        self.assertEqual(self.login(password="x" * 500).status_code, 401)

    def test_responses_never_contain_password_data(self):
        self.register()
        texts = [self.login().get_data(as_text=True),
                 self.client.get("/api/me").get_data(as_text=True)]
        for text in texts:
            self.assertNotIn("password", text.lower().replace('"message"', ""))
            self.assertNotIn("scrypt", text)
            self.assertNotIn("pbkdf2", text)

    def test_cookie_flags(self):
        self.register()
        cookie = self.login().headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertNotIn("password", cookie.lower())

    def test_second_user_does_not_inherit_first_session(self):
        self.register()
        self.register(full_name="Second", email="second@example.com")
        self.login()
        self.login(email="second@example.com")
        self.assertEqual(self.client.get("/api/me").get_json()["user"]["full_name"], "Second")


class WebsiteTests(AuthFlowTestCase):
    def test_dashboard_redirects_when_logged_out(self):
        response = self.client.get("/dashboard.html")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/login.html"))

    def test_dashboard_served_when_logged_in(self):
        self.register()
        self.login()
        response = self.client.get("/dashboard.html")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"dashboard.js", response.data)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        response.close()

        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/dashboard.html").status_code, 302)

    def test_public_pages_and_assets(self):
        for path in ["/", "/index.html", "/login.html", "/register.html",
                     "/style.css", "/api.js", "/auth.js", "/script.js", "/dashboard.js"]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                response.close()

    def test_private_and_unknown_files_are_not_served(self):
        for path in ["/.gitignore", "/../backend/app.py", "/..%2Fbackend%2Fapp.py",
                     "/backend/app.py", "/nothing.html", "/instance/secret_key",
                     "/%2e%2e/requirements.txt", "/requirements.txt"]:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_api_errors_are_json_without_details(self):
        missing = self.client.get("/api/does-not-exist")
        self.assertEqual(missing.status_code, 404)
        self.assertFalse(missing.get_json()["success"])
        self.assertEqual(self.client.get("/api/predict").status_code, 405)
        self.assertEqual(self.client.get("/api/login").status_code, 405)
        self.assertEqual(self.client.get("/api/status").status_code, 200)

    def test_oversized_request_is_rejected(self):
        response = self.client.post("/api/predict", json={"review": "a" * 300000})
        self.assertEqual(response.status_code, 413)
        self.assertFalse(response.get_json()["success"])

    def test_security_headers(self):
        response = self.client.get("/login.html")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        response.close()


class CorsTests(AuthFlowTestCase):
    def test_local_origins_get_credentialed_cors(self):
        for origin in ["http://localhost:5500", "http://127.0.0.1:5500",
                       "http://127.0.0.1:5000"]:
            with self.subTest(origin=origin):
                response = self.client.get("/api/me", headers={"Origin": origin})
                self.assertEqual(response.headers["Access-Control-Allow-Origin"], origin)
                self.assertEqual(response.headers["Access-Control-Allow-Credentials"], "true")

    def test_other_origins_get_no_cors_headers(self):
        for origin in ["https://evil.example", "http://localhost.evil.com",
                       "http://127.0.0.1.evil.com:5000", "null"]:
            with self.subTest(origin=origin):
                response = self.client.get("/api/me", headers={"Origin": origin})
                self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_wildcard_is_never_used(self):
        response = self.client.options("/api/login", headers={"Origin": "http://localhost:5500"})
        self.assertNotEqual(response.headers["Access-Control-Allow-Origin"], "*")


if __name__ == "__main__":
    unittest.main()