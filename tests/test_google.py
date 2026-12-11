import base64
import unittest
from unittest import mock

from toritsugi import google

CLIENT = {"client_id": "id.apps.googleusercontent.com", "client_secret": "secret"}
REDIRECT = "https://example.cloudfront.net/oauth/callback"


def error_location(code):
    message = b"The OAuth client was deleted."
    blob = b"\x0a" + bytes([len(code)]) + code.encode() + b"\x12" + bytes([len(message)]) + message
    raw = base64.b64encode(blob).decode().rstrip("=")
    return "https://accounts.google.com/signin/oauth/error?authError=" + raw + "&client_id=x"


def token_error(reason):
    return google.ApiError(400, '{"error": "%s"}' % reason)


class CheckClientTest(unittest.TestCase):
    def run_check(self, location, token):
        with mock.patch.object(google, "probe_authorization", return_value=location), \
                mock.patch.object(google, "request_json", side_effect=token):
            return {c["id"]: (c["status"], c["code"]) for c in google.check_client(CLIENT, REDIRECT)}

    def test_real_google_error_is_decoded(self):
        raw = "Cg5kZWxldGVkX2NsaWVudBIdVGhlIE9BdXRoIGNsaWVudCB3YXMgZGVsZXRlZC4gkQM"
        self.assertEqual(google.auth_error("https://accounts.google.com/signin/oauth/error?authError=" + raw), "deleted_client")
        self.assertIsNone(google.auth_error("https://accounts.google.com/v3/signin/identifier?continue=x"))

    def test_everything_right(self):
        result = self.run_check("https://accounts.google.com/v3/signin/identifier?x=1", token_error("invalid_grant"))
        self.assertEqual(result, {"client": ("ok", None), "redirect": ("ok", None), "secret": ("ok", None)})

    def test_deleted_client(self):
        result = self.run_check(error_location("deleted_client"), token_error("deleted_client"))
        self.assertEqual(result["client"], ("fail", "deleted_client"))
        self.assertEqual(result["secret"][0], "unknown")

    def test_deleted_client_seen_only_by_the_token_endpoint(self):
        result = self.run_check("https://accounts.google.com/v3/signin/identifier", token_error("deleted_client"))
        self.assertEqual((result["client"], result["secret"][0]), (("fail", "deleted_client"), "unknown"))

    def test_redirect_not_registered(self):
        result = self.run_check(error_location("redirect_uri_mismatch"), token_error("invalid_grant"))
        self.assertEqual(result, {"client": ("ok", None), "redirect": ("fail", "redirect_uri_mismatch"), "secret": ("ok", None)})

    def test_wrong_secret(self):
        result = self.run_check("https://accounts.google.com/v3/signin/identifier", token_error("invalid_client"))
        self.assertEqual(result["secret"], ("fail", "invalid_client"))

    def test_no_redirect_is_unknown(self):
        result = self.run_check("", token_error("invalid_grant"))
        self.assertEqual((result["client"][0], result["redirect"][0]), ("unknown", "unknown"))

    def test_unreachable_is_unknown(self):
        with mock.patch.object(google, "probe_authorization", side_effect=OSError("down")), \
                mock.patch.object(google, "request_json", side_effect=OSError("down")):
            result = {c["id"]: c["status"] for c in google.check_client(CLIENT, REDIRECT)}
        self.assertEqual(result, {"client": "unknown", "redirect": "unknown", "secret": "unknown"})


if __name__ == "__main__":
    unittest.main()
