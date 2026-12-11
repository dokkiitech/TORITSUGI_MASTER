import unittest

from toritsugi.stack import Stack, StackError

ROLE = "arn:aws:iam::123456789012:role/toritsugi-DeployRole-ABC"
STACK = "arn:aws:cloudformation:ap-northeast-1:123456789012:stack/toritsugi/1b54"
BASE = "https://templates.example.com"


class ClientError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.response = {"Error": {"Code": "ValidationError", "Message": message}}


class FakeCloudFormation:
    def __init__(self, status="UPDATE_COMPLETE", summary=("OwnerEmail", "ResendInvitation", "CodeUrl", "CodeSha256")):
        self.stack_status, self.summary, self.calls, self.fail = status, summary, [], None

    def describe_stacks(self, StackName):
        self.calls.append(("describe_stacks", StackName))
        return {"Stacks": [{"StackStatus": self.stack_status, "LastUpdatedTime": "2026-12-11T06:30:00Z",
                            "Parameters": [{"ParameterKey": k, "ParameterValue": "x"}
                                           for k in ("OwnerEmail", "ResendInvitation", "CodeUrl", "CodeSha256", "Old")]}]}

    def get_template_summary(self, TemplateURL):
        self.calls.append(("get_template_summary", TemplateURL))
        return {"Parameters": [{"ParameterKey": k} for k in self.summary]}

    def update_stack(self, **kwargs):
        self.calls.append(("update_stack", kwargs))
        if self.fail:
            raise ClientError(self.fail)
        self.stack_status = "UPDATE_IN_PROGRESS"


class StackTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeCloudFormation()
        self.stack = Stack(STACK, ROLE, BASE + "/", client=self.client)

    def test_updates_to_the_release_template_with_the_deploy_role(self):
        status = self.stack.update("20261212")
        update = next(kw for name, kw in self.client.calls if name == "update_stack")
        self.assertEqual(update["TemplateURL"], BASE + "/20261212/template.yaml")
        self.assertEqual(update["RoleARN"], ROLE)
        self.assertEqual(update["Capabilities"], ["CAPABILITY_IAM"])
        self.assertEqual(update["StackName"], STACK)
        self.assertEqual(update["Parameters"], [{"ParameterKey": "OwnerEmail", "UsePreviousValue": True},
                                                {"ParameterKey": "ResendInvitation", "UsePreviousValue": True},
                                                {"ParameterKey": "CodeUrl", "ParameterValue": ""},
                                                {"ParameterKey": "CodeSha256", "ParameterValue": ""}])
        self.assertTrue(status["running"])

    def test_only_release_versions_make_a_url(self):
        for bad in ("../evil", "latest", "20261212/x", ""):
            with self.assertRaises(StackError):
                self.stack.update(bad)
        self.assertNotIn("update_stack", [c[0] for c in self.client.calls])

    def test_waits_for_a_running_update(self):
        self.client.stack_status = "UPDATE_IN_PROGRESS"
        with self.assertRaises(StackError) as caught:
            self.stack.update("20261212")
        self.assertEqual(caught.exception.code, "update_running")

    def test_reports_cloudformation_errors(self):
        self.client.fail = "No updates are to be performed."
        with self.assertRaises(StackError) as caught:
            self.stack.update("20261212")
        self.assertEqual(caught.exception.code, "up_to_date")
        self.client.fail = "User is not authorized"
        with self.assertRaises(StackError) as caught:
            self.stack.update("20261212")
        self.assertEqual((caught.exception.code, caught.exception.message), ("update_failed", "User is not authorized"))

    def test_status(self):
        self.client.stack_status = "UPDATE_ROLLBACK_COMPLETE"
        self.assertEqual(self.stack.status(), {"status": "UPDATE_ROLLBACK_COMPLETE", "reason": None, "running": False,
                                               "updated_at": "2026-12-11T06:30:00Z"})


if __name__ == "__main__":
    unittest.main()
