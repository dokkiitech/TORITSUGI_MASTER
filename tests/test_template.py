import json
import re
import shutil
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import render_template
from toritsugi import connect


class TemplateTests(unittest.TestCase):
    def test_release_template_is_filled_and_fits(self):
        text = render_template.render("1.2.3", "https://example.com/t.zip", "a" * 64)
        self.assertNotIn("__", text.replace("__init__", ""))
        self.assertIn("!If [OwnPackage, !Ref CodeUrl, https://example.com/t.zip]", text)
        self.assertIn("!If [OwnPackage, !Ref CodeSha256, " + "a" * 64 + "]", text)
        self.assertIn('CodeUrl:\n    Type: String\n    Default: ""', text)
        self.assertIn('src="${Url}brand/mark.png"', text)
        self.assertNotIn("{{url}}", text)
        self.assertLess(len(text.encode()), render_template.LIMIT)

    def test_inline_setup_function_compiles_without_extra_modules(self):
        text = render_template.render("1", "https://e", "b" * 64)
        block = text[text.index("ZipFile: |") + len("ZipFile: |\n"):text.index("  Code:\n    Type: Custom")]
        source = textwrap.dedent(block)
        compile(source, "index.py", "exec")
        imported = {name.strip() for line in source.splitlines() if line.startswith("import ") for name in line[7:].split(",")}
        self.assertLessEqual(imported, {"hashlib", "json", "urllib.request", "boto3"})

    def test_inline_setup_function_fits_cloudformation(self):
        text = render_template.render("1", "https://e", "b" * 64)
        inline = text[text.index("ZipFile: |"):text.index("  Code:\n    Type: Custom")]
        self.assertLess(len(inline), 4096)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_mcp_challenge_asks_apps_without_a_token_to_sign_in(self):
        block = resource_blocks(render_template.render("1", "https://e", "b" * 64))["McpChallenge"]
        source = textwrap.dedent(block[block.index("FunctionCode: |\n") + len("FunctionCode: |\n"):])

        def run(method, headers):
            event = {"context": {"distributionDomainName": "abc.cloudfront.net"},
                     "request": {"method": method, "uri": "/mcp", "headers": headers}}
            script = f"{source}\nconsole.log(JSON.stringify(handler({json.dumps(event)})))"
            return json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout)
        refused = run("POST", {})
        self.assertEqual(refused["statusCode"], 401)
        self.assertEqual(refused["headers"]["www-authenticate"]["value"],
                         'Bearer resource_metadata="https://abc.cloudfront.net/.well-known/oauth-protected-resource", '
                         f'scope="{connect.SCOPE}"')
        self.assertEqual(run("POST", {"authorization": {"value": "Bearer x"}})["uri"], "/mcp")
        self.assertEqual(run("OPTIONS", {})["uri"], "/mcp")

    def test_version_output_stays_a_string(self):
        text = render_template.render("20261211.2", "https://e", "b" * 64)
        self.assertIn('  Version:\n    Value: "20261211.2"\n', text)

    def test_every_resource_waits_for_the_deploy_role(self):
        resources = resource_blocks(render_template.render("1", "https://e", "b" * 64))
        needs = {name: {other for other in resources if other != name and re.search(
            r"(!Ref |!GetAtt |\$\{|DependsOn: \[?[^\n]*)" + other + r"\b", block)} for name, block in resources.items()}

        def reaches(name, seen=()):
            return "DeployRole" in needs[name] or any(reaches(n, seen + (name,)) for n in needs[name] - set(seen))
        self.assertEqual([name for name in resources if name != "DeployRole" and not reaches(name)], [])
        self.assertEqual(needs["DeployRole"], set())

    def test_deploy_role_is_kept_and_the_web_role_is_narrow(self):
        text = render_template.render("1", "https://e", "b" * 64, "https://templates.example.com/")
        resources = resource_blocks(text)
        self.assertIn("DeletionPolicy: Retain", resources["DeployRole"])
        self.assertIn("UpdateReplacePolicy: Retain", resources["DeployRole"])
        self.assertNotIn("Action: \"*\"", resources["DeployRole"])
        self.assertNotIn(":*\n", resources["DeployRole"].replace("log-group", ""))
        web = resources["WebRole"]
        self.assertIn('cloudformation:TemplateUrl: "https://templates.example.com/*"', web)
        self.assertIn("cloudformation:RoleArn: !GetAtt DeployRole.Arn", web)
        self.assertIn("TEMPLATES_URL: https://templates.example.com\n", resources["WebFunction"])


def resource_blocks(text):
    body = text[text.index("\nResources:\n"):text.index("\nOutputs:\n")]
    parts = re.split(r"\n  (\w+):\n(?=    )", body)
    return dict(zip(parts[1::2], parts[2::2]))


if __name__ == "__main__":
    unittest.main()
