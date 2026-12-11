import unittest

from toritsugi import emails


class EmailTests(unittest.TestCase):
    def test_templates_render_with_the_deployment_url(self):
        for name in emails.TEMPLATES:
            subject, body = emails.render(name, "https://abc.lambda-url.ap-northeast-1.on.aws")
            self.assertTrue(subject)
            self.assertNotIn("{{url}}", body)
            self.assertIn('src="https://abc.lambda-url.ap-northeast-1.on.aws/brand/mark.png"', body)
            self.assertIn("{####}", body)
            self.assertLessEqual(len(body), emails.LIMIT)

    def test_invite_names_the_user(self):
        self.assertIn("{username}", emails.render("invite", "https://x.example/")[1])


if __name__ == "__main__":
    unittest.main()
