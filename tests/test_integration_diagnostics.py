"""Read-only live integration diagnostics; never send messages or create events."""
import json
import unittest
from unittest.mock import MagicMock, patch

import integrations
import google_integrations as google


class GoogleLiveDiagnosticTests(unittest.TestCase):
    def test_gmail_verification_calls_profile_read_endpoint(self):
        execute = MagicMock(return_value={"emailAddress":"owner@example.com"})
        request = MagicMock()
        request.execute = execute
        users = MagicMock()
        users.getProfile.return_value = request
        service = MagicMock()
        service.users.return_value = users
        with patch.object(google, "_google_service", return_value=service):
            self.assertEqual(google.verify_google_connection("gmail"), "authenticated")
        users.getProfile.assert_called_once_with(userId="me")

    def test_calendar_verification_calls_primary_calendar_read_endpoint(self):
        execute = MagicMock(return_value={"id":"primary"})
        request = MagicMock()
        request.execute = execute
        events = MagicMock()
        events.list.return_value = request
        service = MagicMock()
        service.events.return_value = events
        with patch.object(google, "_google_service", return_value=service):
            self.assertEqual(google.verify_google_connection("calendar"), "authenticated")
        events.list.assert_called_once_with(calendarId="primary", maxResults=1, singleEvents=True)

    def test_google_verification_rejects_unknown_service(self):
        with self.assertRaises(ValueError):
            google.verify_google_connection("drive")


class WhatsAppLiveDiagnosticTests(unittest.TestCase):
    def test_whatsapp_verification_uses_read_only_phone_number_endpoint(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps({"id":"12345"}).encode()
        with patch.dict("os.environ", {
            "WHATSAPP_ACCESS_TOKEN":"test-token",
            "WHATSAPP_PHONE_NUMBER_ID":"12345",
            "WHATSAPP_API_VERSION":"v23.0",
        }), patch("integrations.urllib.request.urlopen", return_value=response) as open_url:
            self.assertEqual(integrations.verify_whatsapp_connection(), "authenticated")
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertIn("/v23.0/12345", request.full_url)

    def test_whatsapp_verification_reports_missing_configuration_without_network(self):
        with patch.dict("os.environ", {}, clear=True), patch(
            "integrations.urllib.request.urlopen"
        ) as open_url:
            self.assertEqual(integrations.verify_whatsapp_connection(), "not configured")
        open_url.assert_not_called()

    def test_whatsapp_verification_does_not_expose_api_error_body(self):
        error = __import__("urllib.error").error.HTTPError(
            "https://graph.facebook.com", 401, "Unauthorized", {}, None
        )
        with patch.dict("os.environ", {
            "WHATSAPP_ACCESS_TOKEN":"test-token",
            "WHATSAPP_PHONE_NUMBER_ID":"12345",
        }), patch("integrations.urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "authentication failed") as raised:
                integrations.verify_whatsapp_connection()
            self.assertNotIn("test-token", str(raised.exception))


class IntegrationDiagnosticSummaryTests(unittest.TestCase):
    def test_summary_checks_all_external_integrations_without_side_effects(self):
        with patch("google_integrations.verify_google_connection", return_value="authenticated") as google_check, patch(
            "integrations.verify_whatsapp_connection", return_value="authenticated"
        ) as whatsapp_check:
            result = integrations.verify_external_integrations()
        self.assertEqual(result, {
            "gmail":"authenticated", "calendar":"authenticated", "whatsapp":"authenticated"
        })
        self.assertEqual(google_check.call_count, 2)
        whatsapp_check.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
