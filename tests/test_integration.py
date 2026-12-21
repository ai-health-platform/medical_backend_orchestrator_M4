from unittest.mock import patch
from django.test import SimpleTestCase, override_settings
from orchestrator.clients import call_service
from orchestrator.errors import ApiError


@override_settings(INTERNAL_TOKEN="incoming", M1_INTERNAL_TOKEN="first", M2_INTERNAL_TOKEN="second")
class Links(SimpleTestCase):
    @patch("orchestrator.clients.requests.post")
    def test_separate_links(self, post):
        post.return_value.status_code = 400
        post.return_value.json.return_value = {"error": {"details": {"reason": "INVALID_STATE"}}}
        for target, token in [("M1", "first"), ("M2", "second")]:
            with self.subTest(target=target), self.assertRaises(ApiError) as err:
                call_service(target, "/v1/diagnosis/steps", {}, "req-01234567", 10)
            headers = post.call_args.kwargs["headers"]
            self.assertEqual(headers.get("X-Internal-Token"), token)
            self.assertNotIn("Authorization", headers)
            if target == "M2":
                self.assertEqual(err.exception.details, {"reason": "INVALID_STATE"})

    def test_generated_id(self):
        r = self.client.post("/v1/orchestrate", {"intent":"unknown","message":"test"},
                             content_type="application/json", HTTP_X_INTERNAL_TOKEN="incoming")
        self.assertEqual(r.status_code, 422)
        self.assertRegex(r["X-Request-ID"], "^req-[0-9a-f]{8}$")
        self.assertEqual(r.json()["request_id"], r["X-Request-ID"])
