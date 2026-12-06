from unittest.mock import MagicMock, patch

from django.db import OperationalError
from django.test import SimpleTestCase
from django.urls import reverse


class HealthEndpointTests(SimpleTestCase):
    @patch("config.urls.connection")
    def test_health_reports_ready_when_database_answers(self, database):
        cursor_context = MagicMock()
        cursor_context.__enter__.return_value = MagicMock()
        database.cursor.return_value = cursor_context

        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ok", "database": "ok"})
        database.cursor.assert_called_once_with()

    @patch("config.urls.connection")
    def test_health_reports_unavailable_when_database_fails(self, database):
        database.cursor.side_effect = OperationalError("database unavailable")
        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, 503)
        self.assertJSONEqual(
            response.content,
            {"status": "error", "database": "unavailable"},
        )

