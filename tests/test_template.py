import sys
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import render_template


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

    def test_version_output_stays_a_string(self):
        text = render_template.render("20261211.2", "https://e", "b" * 64)
        self.assertIn('  Version:\n    Value: "20261211.2"\n', text)


if __name__ == "__main__":
    unittest.main()
