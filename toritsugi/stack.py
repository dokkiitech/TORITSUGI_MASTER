from __future__ import annotations

from . import release

RUNNING = "_IN_PROGRESS"
RELEASE_PACKAGE = ("CodeUrl", "CodeSha256")


class StackError(Exception):
    def __init__(self, code, message=""):
        super().__init__(code)
        self.code, self.message = code, message or code


class Stack:
    def __init__(self, stack_id, role_arn, templates_url, client=None):
        self.stack_id, self.role_arn = stack_id, role_arn
        self.templates_url = templates_url.rstrip("/")
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import boto3
            self._client = boto3.client("cloudformation")
        return self._client

    def template_url(self, version):
        if release.parse(version) is None:
            raise StackError("invalid_version")
        return f"{self.templates_url}/{version}/template.yaml"

    def status(self):
        stack = self.call("describe_stacks", StackName=self.stack_id)["Stacks"][0]
        updated = stack.get("LastUpdatedTime") or stack.get("CreationTime")
        return {"status": stack["StackStatus"], "reason": stack.get("StackStatusReason"),
                "running": stack["StackStatus"].endswith(RUNNING),
                "updated_at": updated.isoformat() if hasattr(updated, "isoformat") else updated}

    def update(self, version):
        url = self.template_url(version)
        current = self.call("describe_stacks", StackName=self.stack_id)["Stacks"][0]
        if current["StackStatus"].endswith(RUNNING):
            raise StackError("update_running")
        wanted = {p["ParameterKey"] for p in self.call("get_template_summary", TemplateURL=url)["Parameters"]}
        kept = [{"ParameterKey": key, "ParameterValue": ""} if key in RELEASE_PACKAGE
                else {"ParameterKey": key, "UsePreviousValue": True}
                for key in (p["ParameterKey"] for p in current.get("Parameters", [])) if key in wanted]
        self.call("update_stack", StackName=self.stack_id, TemplateURL=url, Parameters=kept,
                  Capabilities=["CAPABILITY_IAM"], RoleARN=self.role_arn)
        return self.status()

    def call(self, name, **kwargs):
        try:
            return getattr(self.client, name)(**kwargs)
        except Exception as exc:
            error = getattr(exc, "response", {}).get("Error", {}) if hasattr(exc, "response") else {}
            if not error:
                raise
            message = error.get("Message", "")
            if "No updates are to be performed" in message:
                raise StackError("up_to_date", message) from None
            raise StackError("update_failed", message[:300]) from None
