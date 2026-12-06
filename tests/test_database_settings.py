import unittest

from django.core.exceptions import ImproperlyConfigured

from config.database import database_config


class DatabaseSettingsTests(unittest.TestCase):
    def test_parses_postgres_url_and_decodes_credentials(self):
        config = database_config(
            {
                "DATABASE_URL": "postgresql://casino%40app:p%40ss%2Fword@db.example.test:5433/casino%20prod?sslmode=require",
                "DB_CONN_MAX_AGE": "12",
            }
        )

        self.assertEqual(config["NAME"], "casino prod")
        self.assertEqual(config["USER"], "casino@app")
        self.assertEqual(config["PASSWORD"], "p@ss/word")
        self.assertEqual(config["HOST"], "db.example.test")
        self.assertEqual(config["PORT"], 5433)
        self.assertEqual(config["OPTIONS"], {"sslmode": "require"})
        self.assertEqual(config["CONN_MAX_AGE"], 12)

    def test_supports_vercel_postgres_url_with_tls_and_short_connections(self):
        config = database_config(
            {
                "POSTGRES_URL": "postgres://user:password@db.example.test/casino",
                "VERCEL": "1",
            }
        )

        self.assertEqual(config["OPTIONS"], {"sslmode": "require"})
        self.assertEqual(config["CONN_MAX_AGE"], 0)

    def test_rejects_invalid_database_url(self):
        with self.assertRaises(ImproperlyConfigured):
            database_config({"DATABASE_URL": "mysql://user:password@host/db"})

    def test_falls_back_to_compose_database_fields(self):
        config = database_config(
            {
                "POSTGRES_DB": "casino",
                "POSTGRES_USER": "casino_app",
                "POSTGRES_PASSWORD": "secret",
                "DB_HOST": "db",
                "DB_PORT": "5432",
            }
        )

        self.assertEqual(config["HOST"], "db")
        self.assertEqual(config["PASSWORD"], "secret")
        self.assertEqual(config["OPTIONS"], {})


if __name__ == "__main__":
    unittest.main()
