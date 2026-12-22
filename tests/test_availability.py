"""Créneaux libres : M3 -> M4 -> M1 (lecture seule)."""

from unittest.mock import patch

import requests
from django.test import SimpleTestCase, override_settings


SLOT = {
    "doctor_day_id": 13,
    "date": "2026-12-30",
    "day_start_time": "09:00",
    "start": "2026-12-30T11:00:00+00:00",
    "end": "2026-12-30T11:30:00+00:00",
    "doctor": "Dr Demo 01",
    "specialty": "Cardiologie",
    "order_number": 5,
}


@override_settings(INTERNAL_TOKEN="incoming", M1_INTERNAL_TOKEN="first", M1_BASE_URL="http://m1:8001")
class Availability(SimpleTestCase):
    def get(self, query="date_from=2026-12-30&date_to=2026-12-30&specialty=Cardiologie", token="incoming"):
        headers = {"HTTP_X_INTERNAL_TOKEN": token} if token else {}
        return self.client.get("/v1/availability?" + query, HTTP_X_REQUEST_ID="req-dispo-01", **headers)

    @patch("orchestrator.clients.requests.get")
    def test_creneaux_libres_projetes(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"status": "success", "request_id": "req-dispo-01",
                                              "data": {"slots": [SLOT]}}
        r = self.get()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["X-Request-ID"], "req-dispo-01")
        self.assertEqual(r.json(), {"status": "success", "request_id": "req-dispo-01", "data": {"slots": [{
            "date": "2026-12-30", "start": "2026-12-30T11:00:00+00:00", "end": "2026-12-30T11:30:00+00:00",
            "doctor": "Dr Demo 01", "specialty": "Cardiologie"}]}})
        self.assertEqual(get.call_args.args[0], "http://m1:8001/v1/appointments/availability")
        self.assertEqual(get.call_args.kwargs["params"],
                         {"date_from": "2026-12-30", "date_to": "2026-12-30", "limit": 50, "specialty": "Cardiologie"})
        headers = get.call_args.kwargs["headers"]
        self.assertEqual(headers["X-Internal-Token"], "first")
        self.assertEqual(headers["X-Request-ID"], "req-dispo-01")

    @patch("orchestrator.clients.requests.get")
    def test_jeton_requis(self, get):
        for token in ("", "wrong"):
            with self.subTest(token=token):
                self.assertEqual(self.get(token=token).status_code, 401)
        get.assert_not_called()

    @patch("orchestrator.clients.requests.get")
    def test_recherche_invalide_refusee_sans_appel(self, get):
        for query in ("", "date_from=2026-12-30", "date_from=30/12/2026&date_to=2026-12-30",
                      "date_from=2026-12-31&date_to=2026-12-30", "date_from=2026-12-01&date_to=2027-01-31",
                      "date_from=2026-12-30&date_to=2026-12-30&limit=0",
                      "date_from=2026-12-30&date_to=2026-12-30&limit=abc",
                      "date_from=2026-12-30&date_to=2026-12-30&doctor=" + "x" * 151,
                      "date_from=2026-12-30&date_to=2026-12-30&patient=1"):
            with self.subTest(query=query):
                r = self.get(query)
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.json()["error"]["code"], "INVALID_REQUEST")
        get.assert_not_called()

    @patch("orchestrator.clients.requests.get")
    def test_m1_indisponible_un_seul_nouvel_essai(self, get):
        get.side_effect = requests.ConnectionError
        r = self.get()
        self.assertEqual(r.status_code, 503)
        self.assertTrue(r.json()["error"]["retryable"])
        self.assertEqual(get.call_count, 2)

    @patch("orchestrator.clients.requests.get")
    def test_reponse_m1_invalide(self, get):
        get.return_value.status_code = 200
        for body in ({"status": "error"}, {"status": "success", "data": {"slots": [{"start": 1}]}},
                     {"status": "success", "data": {"slots": "x"}}):
            with self.subTest(body=body):
                get.return_value.json.return_value = body
                self.assertEqual(self.get().status_code, 502)
