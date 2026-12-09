import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import json
import build_data as build


class JsonRetryTests(unittest.TestCase):
    def run_request(self, responses):
        with patch.object(build, "_get", side_effect=responses) as fetch, \
                patch.object(build.time, "sleep") as sleep:
            result = build._get_json("https://example.test/weather")
        return result, fetch.call_count, sleep.call_count

    def test_invalid_json_then_success(self):
        result, calls, sleeps = self.run_request([b"", b"<html>down</html>", b'{"daily": {}}'])
        self.assertEqual(result, {"daily": {}})
        self.assertEqual((calls, sleeps), (3, 2))

    def test_transient_network_and_rate_limit(self):
        result, calls, sleeps = self.run_request([
            URLError("timeout"), HTTPError("url", 429, "rate limit", {}, None), b"[]"])
        self.assertEqual(result, [])
        self.assertEqual((calls, sleeps), (3, 2))

    def test_persistent_failure_is_not_hidden(self):
        with patch.object(build, "_get", return_value=b"") as fetch, \
                patch.object(build.time, "sleep"):
            with self.assertRaises(json.JSONDecodeError):
                build._get_json("https://example.test/weather")
            self.assertEqual(fetch.call_count, 5)

    def test_bad_request_is_not_retried(self):
        with patch.object(build, "_get", side_effect=HTTPError("url", 400, "bad request", {}, None)) as fetch:
            with self.assertRaises(HTTPError):
                build._get_json("https://example.test/weather")
            self.assertEqual(fetch.call_count, 1)


class OpenMeteoFallbackTests(unittest.TestCase):
    def run_main(self, pubblicati):
        scritti = {}
        with patch.object(build, "scrape_meteofunghi", side_effect=RuntimeError("giu'")),                 patch.object(build, "scrape_stazione", side_effect=RuntimeError("giu'")),                 patch.object(build, "build_spots", side_effect=HTTPError("url", 429, "rate limit", {}, None)),                 patch.object(build, "spot_pubblicati", return_value=pubblicati),                 patch.object(build, "fetch_orario", side_effect=RuntimeError("giu'")),                 patch.object(build, "fetch_pioggia_prev", side_effect=RuntimeError("giu'")),                 patch.object(build, "build_webcam", side_effect=RuntimeError("giu'")),                 patch.object(build, "_write", side_effect=lambda n, o: scritti.__setitem__(n, o)),                 patch.dict(build.os.environ, {"WINDY_KEY": ""}):
            return build.main(), scritti

    def test_outage_reuses_published_spots(self):
        vecchi = {"giorno": "2026-12-08", "spots": [{"id": "livata"}]}
        rc, scritti = self.run_main(vecchi)
        self.assertEqual(rc, 0)
        self.assertEqual(scritti["spots.json"], vecchi)
        self.assertEqual(scritti["meta.json"]["sorgenti"]["openmeteo"]["stato"], "errore")

    def test_outage_without_published_copy_fails(self):
        rc, scritti = self.run_main(None)
        self.assertEqual(rc, 1)
        self.assertNotIn("spots.json", scritti)


if __name__ == "__main__":
    unittest.main()
