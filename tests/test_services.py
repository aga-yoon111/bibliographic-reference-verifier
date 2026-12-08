import unittest
from unittest.mock import Mock, patch

import requests

from services import common


class TestRequestFailures(unittest.TestCase):
    def setUp(self):
        self.cache = patch.object(common, "USE_CACHE", False)
        self.cache.start()
        self.addCleanup(self.cache.stop)

    def test_missing_record_returns_none(self):
        response = Mock(status_code=404)
        with patch.object(common, "_get_session") as session:
            session.return_value.get.return_value = response
            self.assertIsNone(common.http_get_json("https://example.org/works/missing"))

    def test_authentication_failure_is_not_an_empty_result(self):
        with patch.object(common, "_get_session") as session, self.assertLogs("services", level="ERROR"):
            session.return_value.get.return_value = Mock(status_code=401)
            with self.assertRaisesRegex(common.ServiceError, "HTTP 401"):
                common.http_get_json("https://example.org/works")

    def test_connection_failure_raises_after_retries(self):
        with patch.object(common, "_get_session") as session, \
             patch.object(common, "MAX_RETRIES", 2), patch.object(common.time, "sleep"), \
             self.assertLogs("services"):
            session.return_value.get.side_effect = requests.Timeout()
            with self.assertRaises(common.ServiceError):
                common.http_get_json("https://example.org/works")
            self.assertEqual(session.return_value.get.call_count, 2)

    def test_invalid_json_is_a_provider_failure(self):
        with patch.object(common, "_get_session") as session, self.assertLogs("services", level="ERROR"):
            response = Mock(status_code=200)
            response.json.side_effect = ValueError()
            session.return_value.get.return_value = response
            with self.assertRaisesRegex(common.ServiceError, "invalid JSON"):
                common.http_get_json("https://example.org/works")

    def test_rate_limit_with_non_numeric_retry_header_does_not_crash(self):
        with patch.object(common, "_get_session") as session, \
             patch.object(common, "MAX_RETRIES", 1), self.assertLogs("services"):
            session.return_value.get.return_value = Mock(status_code=429, headers={"Retry-After": "a date"})
            with self.assertRaisesRegex(common.ServiceError, "HTTP 429"):
                common.http_get_json("https://example.org/works")


if __name__ == "__main__":
    unittest.main()
