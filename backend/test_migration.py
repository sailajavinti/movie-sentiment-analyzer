"""SQLite -> PostgreSQL copy. Needs a disposable database in TEST_DATABASE_URL."""

import os
import unittest

from werkzeug.security import generate_password_hash

from backend import database
from backend.test_auth_flow import AuthFlowTestCase
from scripts.migrate_sqlite_to_postgres import migrate


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "no PostgreSQL configured")
class MigrationTests(AuthFlowTestCase):
    def test_copy_keeps_ids_passwords_and_dates(self):
        postgres = os.environ["DATABASE_URL"]
        os.environ["DATABASE_URL"] = ""  # build the SQLite source
        database.create_tables()
        source = database.get_connection()
        source.execute("INSERT INTO users VALUES (7, 'Old', 'old@example.com', ?, "
                       "'2026-01-02 03:04:05')", (generate_password_hash("password123"),))
        source.execute("INSERT INTO reviews VALUES (9, 7, 'rrr', 'RRR', 5, 'Great', "
                       "'2026-01-03 03:04:05')")
        source.commit()
        source.close()
        os.environ["DATABASE_URL"] = postgres

        self.assertEqual(migrate(), {"users": 1, "reviews": 1})
        self.assertEqual(self.login(email="old@example.com").status_code, 200)
        review = self.client.get("/api/movies/rrr/reviews").get_json()["data"]["reviews"][0]
        self.assertEqual((review["id"], review["created_at"]), (9, "2026-01-03 03:04:05"))
        self.assertEqual(self.register().status_code, 201)  # IDs continue after 7
        with self.assertRaises(SystemExit):
            migrate()  # never copies twice


del AuthFlowTestCase
