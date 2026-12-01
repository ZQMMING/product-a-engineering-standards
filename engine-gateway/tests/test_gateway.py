"""Gateway tests.  Run with the engines venv:

    PYTHONPATH=... py -m unittest discover -s tests
"""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request

from engine_gateway.errors import ApiError
from engine_gateway.server import make_server
from engine_gateway.service import compute

LONDON_BIRTH = {
    "birth": {
        "date": "1988-06-15",
        "time": "08:30",
        "time_accuracy": "exact",
        "label": "London",
        "timezone": "Europe/London",
        "calendar": "solar",
    },
    "gender": "female",
}


class GoldenChartTest(unittest.TestCase):
    """Golden plate: 1988-06-15 08:30 London, female."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = dict(LONDON_BIRTH)
        cls.payload["year"] = 2027
        cls.result = compute(cls.payload)

    def test_four_pillars(self) -> None:
        pillars = {p["key"]: p["combined"] for p in self.result["systems"]["bazi"]["result"]["pillars"]}
        self.assertEqual(pillars, {"year": "戊辰", "month": "戊午", "day": "辛丑", "hour": "壬辰"})

    def test_true_solar_time_applied(self) -> None:
        canonical = self.result["canonical_input"]
        self.assertEqual(canonical["effective_date"], "1988-06-15")
        self.assertEqual(canonical["timezone"], "Europe/London")
        # London in June (BST, UTC+1) + longitude/EoT correction.
        self.assertLess(canonical["effective_time"], "08:30")
        self.assertIn("corrections", canonical)
        self.assertEqual(canonical["location"]["id"], "UK_LONDON")

    def test_three_systems_available(self) -> None:
        systems = self.result["systems"]
        self.assertEqual(systems["bazi"]["availability"], "AVAILABLE")
        self.assertEqual(systems["ziwei"]["availability"], "AVAILABLE")
        self.assertEqual(systems["heluo"]["availability"], "AVAILABLE")

    def test_ziwei_palaces(self) -> None:
        palaces = self.result["systems"]["ziwei"]["result"]["palaces"]
        self.assertEqual(len(palaces), 12)
        names = {p["name"] for p in palaces}
        self.assertIn("命宫", names)

    def test_heluo_annual_year(self) -> None:
        result = self.result["systems"]["heluo"]["result"]
        self.assertEqual(result["year"], 2027)
        self.assertIsNotNone(result["annual"], "2027 annual hexagram must exist")
        self.assertEqual(result["postnatal"]["lines"], [-1, 1, 1, 1, -1, -1])
        self.assertEqual(len(result["prenatal"]["lines"]), 6, "pre-heaven lines must be derivable for the UI")

    def test_deterministic(self) -> None:
        again = compute(dict(self.payload))
        self.assertEqual(
            again["systems"]["bazi"]["result"]["pillars"],
            self.result["systems"]["bazi"]["result"]["pillars"],
        )


class ValidationTest(unittest.TestCase):
    def _error(self, payload: dict) -> ApiError:
        with self.assertRaises(ApiError) as ctx:
            compute(payload)
        return ctx.exception

    def test_gender_required(self) -> None:
        payload = json.loads(json.dumps(LONDON_BIRTH))
        del payload["gender"]
        self.assertEqual(self._error(payload).code, "invalid_gender")

    def test_calendar_rejected(self) -> None:
        payload = json.loads(json.dumps(LONDON_BIRTH))
        payload["birth"]["calendar"] = "lunar"
        self.assertEqual(self._error(payload).code, "unsupported_calendar")

    def test_unknown_location(self) -> None:
        payload = json.loads(json.dumps(LONDON_BIRTH))
        payload["birth"]["label"] = "Atlantis"
        self.assertEqual(self._error(payload).code, "unknown_location")

    def test_location_with_country_suffix(self) -> None:
        payload = json.loads(json.dumps(LONDON_BIRTH))
        payload["birth"]["label"] = "London, United Kingdom"
        payload["systems"] = ["bazi"]
        result = compute(payload)
        self.assertEqual(result["canonical_input"]["location"]["id"], "UK_LONDON")

    def test_unknown_time_warns(self) -> None:
        payload = json.loads(json.dumps(LONDON_BIRTH))
        payload["birth"]["time_accuracy"] = "unknown"
        payload["birth"].pop("time")
        payload["systems"] = ["bazi"]
        result = compute(payload)
        warnings = result["canonical_input"]["warnings"]
        self.assertTrue(any("noon" in w for w in warnings))
        # 12:00 local civil time is assumed; apparent solar time shifts it.
        self.assertIn("T12:00:00", result["canonical_input"]["civil_time"])


class HttpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = make_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _post(self, path: str, body: str, ctype: str = "application/json"):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body.encode("utf-8"),
            headers={"Content-Type": ctype},
            method="POST",
        )
        return urllib.request.urlopen(req)

    def test_health(self) -> None:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/healthz") as resp:
            self.assertEqual(resp.status, 200)

    def test_bazi_endpoint(self) -> None:
        payload = dict(LONDON_BIRTH)
        with self._post("/v1/compute/bazi", json.dumps(payload)) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read())
        self.assertEqual(set(body["systems"]), {"bazi"})
        self.assertEqual(body["systems"]["bazi"]["result"]["pillars"][0]["combined"], "戊辰")

    def test_bad_json(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/v1/compute/bazi", "{")
        self.assertEqual(ctx.exception.code, 400)
        payload = json.loads(ctx.exception.read())
        self.assertEqual(payload["code"], "invalid_json")
        self.assertIn("correlation_id", payload)

    def test_wrong_media_type(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/v1/compute/bazi", json.dumps(LONDON_BIRTH), ctype="text/plain")
        self.assertEqual(ctx.exception.code, 415)


if __name__ == "__main__":
    unittest.main()
