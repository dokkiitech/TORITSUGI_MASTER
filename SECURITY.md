# Security policy

Toritsugi Master holds Google refresh tokens and controls who can sign in to someone's deployment, so we take security reports seriously.

## Reporting a vulnerability

Please do not open a public issue. Report privately through GitHub: **Security → Report a vulnerability** on this repository. If you cannot use that, email info@dokkiitech.com.

Include what you found, how to reproduce it, and the impact you expect. We aim to reply within a week, and to fix confirmed problems in a new release as quickly as we can. We are happy to credit you in the release notes.

## Supported versions

Only the latest release is supported. To update a deployment, update its CloudFormation stack with the latest template (see "Update and uninstall" in the README).

## Scope

In scope: this repository's code, the CloudFormation template and the web UI it serves. Out of scope: the AWS and Google services themselves, and deployments that changed the template or code.
