from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 51200
TEMPLATES_URL = "https://toritsugi-master-templates.s3.ap-northeast-1.amazonaws.com"


def indent_block(text, marker, html):
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if marker in line:
            pad = line[: len(line) - len(line.lstrip())]
            body = html.replace("{{url}}", "${Url}").strip("\n").split("\n")
            lines[index] = "\n".join(pad + row if row else "" for row in body)
            return "\n".join(lines)
    raise ValueError(f"{marker} not found in the template")


def render(version, code_url, code_sha, templates_url=TEMPLATES_URL):
    text = (ROOT / "cloudformation" / "template.yaml").read_text(encoding="utf-8")
    text = indent_block(text, "__INVITE_HTML__", (ROOT / "emails" / "invite.html").read_text(encoding="utf-8"))
    text = indent_block(text, "__RESET_HTML__", (ROOT / "emails" / "reset-code.html").read_text(encoding="utf-8"))
    text = text.replace("__VERSION__", version).replace("__CODE_URL__", code_url).replace("__CODE_SHA256__", code_sha)
    text = text.replace("__TEMPLATES_URL__", templates_url.rstrip("/"))
    left = re.findall(r"__[A-Z0-9_]+__", text)
    if left:
        raise ValueError(f"unfilled markers: {left}")
    if len(text.encode()) > LIMIT:
        raise ValueError(f"template is {len(text.encode())} bytes; CloudFormation allows {LIMIT} in a request")
    return text


def main():
    parser = argparse.ArgumentParser(description="Fill the CloudFormation template for a release")
    parser.add_argument("--version", required=True)
    parser.add_argument("--code-url", required=True)
    parser.add_argument("--code-sha256", required=True)
    parser.add_argument("--templates-url", default=TEMPLATES_URL)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "template.yaml")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(args.version, args.code_url, args.code_sha256, args.templates_url), encoding="utf-8")
    print(args.out, file=sys.stderr)


if __name__ == "__main__":
    main()
