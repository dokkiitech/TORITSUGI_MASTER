<p align="center">
  <img src="brand/app-icon.svg" width="96" height="96" alt="Toritsugi Master">
</p>

<h1 align="center">Toritsugi Master</h1>

<p align="center">
  Busy-block sync across your Google calendars, running in your own AWS account.<br>
  <sub>取次マスター · <i>toritsugi</i> (取次) means passing something on between two parties.</sub>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2f5bd3"></a>
  <a href="https://github.com/dokkiitech/TORITSUGI_MASTER/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/dokkiitech/TORITSUGI_MASTER?label=release&color=e8553d"></a>
</p>

https://github.com/user-attachments/assets/525ef62c-326c-44f5-bda8-80b5a5b0bfed

<p align="center">
  <img src="docs/screenshots/demo.gif" alt="An event on the Work calendar appears as a Busy block on the Personal and Club calendars, and follows when it moves" width="820">
</p>

## Why

You have a personal calendar, a work calendar, maybe one for a club or a side project. Each one only knows about its own events, so people double-book you. Toritsugi Master copies every event to your other calendars as a plain **Busy** block, both ways, and keeps them in step when events move or get cancelled. Titles, descriptions, attendees and meeting links stay where they were.

<p align="center">
  <img src="docs/screenshots/overview.png" alt="The overview screen: last sync, busy blocks, account health and recent activity" width="820">
</p>

## Features

- **Two-way busy blocks** between any number of Google accounts' primary calendars. Moves and cancellations follow. Recurring events are expanded instance by instance.
- **A master calendar**, if you want one: it receives full details (title, location, description, Meet link and the source calendar's name) while every other calendar only sees "Busy".
- **Private sources**: events from the calendars you choose arrive on the master as private events.
- **Sensible defaults**: declined invitations, all-day events and working locations are left alone; the same invitation on two accounts is not duplicated; blocks it created are marked so they never echo back.
- **Tomorrow's agenda** in Discord or Slack every evening, per account or as one merged list, at the time you pick.
- **A web UI for everything**: connect accounts, give them nicknames, choose the master, set up notifications, change the sync interval. English and Japanese.
- **Ask Claude or ChatGPT about your schedule**: an MCP server lets AI apps list your events across every account, find time when you are free on all of them, and check the sync. Read-only, and only after you sign in and allow the app. See [Connect an AI app](#connect-an-ai-app).
- **Your account, your data**: it runs in your AWS account. Nothing is sent anywhere else.

<p align="center">
  <img src="docs/screenshots/notifications.png" alt="The notifications screen: Discord and Slack webhooks with format, send time and a message preview" width="820">
</p>

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/architecture-dark.png">
    <img src="docs/architecture.png" alt="Architecture: you and AI apps reach Amazon CloudFront, which forwards to the web Lambda (web UI, API and MCP). The web Lambda signs in through Amazon Cognito and keeps state in Amazon S3. Amazon EventBridge starts the worker Lambda every 5 minutes; it syncs Google Calendar and posts the agenda to Discord and Slack." width="820">
  </picture>
</p>

There are no servers to run and no NAT gateway. Sign-in is handled by an Amazon Cognito user pool with a single user, you.

## Deploy

| Region | | |
|---|---|---|
| Asia Pacific (Tokyo) | `ap-northeast-1` | [![Launch Stack](https://s3.amazonaws.com/cloudformation-examples/cloudformation-launch-stack.png)](https://console.aws.amazon.com/cloudformation/home?region=ap-northeast-1#/stacks/quickcreate?templateURL=https://toritsugi-master-templates.s3.ap-northeast-1.amazonaws.com/latest/template.yaml&stackName=toritsugi) |
| US East (N. Virginia) | `us-east-1` | [![Launch Stack](https://s3.amazonaws.com/cloudformation-examples/cloudformation-launch-stack.png)](https://console.aws.amazon.com/cloudformation/home?region=us-east-1#/stacks/quickcreate?templateURL=https://toritsugi-master-templates.s3.ap-northeast-1.amazonaws.com/latest/template.yaml&stackName=toritsugi) |
| Europe (Ireland) | `eu-west-1` | [![Launch Stack](https://s3.amazonaws.com/cloudformation-examples/cloudformation-launch-stack.png)](https://console.aws.amazon.com/cloudformation/home?region=eu-west-1#/stacks/quickcreate?templateURL=https://toritsugi-master-templates.s3.ap-northeast-1.amazonaws.com/latest/template.yaml&stackName=toritsugi) |

Any other region works too: open a button, then switch the region at the top right of the console before creating the stack.

1. **Launch the stack.** Press a Launch Stack button, enter the email address of the owner, tick the IAM acknowledgement and create the stack. It takes five to ten minutes, mostly for CloudFront.
2. **Check your email.** Cognito sends an invitation with a temporary password and a link to your Toritsugi Master.
3. **Sign in.** Choose your own password, then add a passkey so next time you sign in with Face ID, Touch ID or your device's screen lock.
4. **Finish the setup** in the web UI: choose a language, register a Google OAuth client (the page walks you through it), and connect two or more calendars. Press **Start syncing** and take the short tour.

<p align="center">
  <img src="docs/screenshots/sign-in.png" alt="The sign-in screen with a passkey button and an email and password form" width="640">
</p>

### Google OAuth client

Toritsugi Master needs an OAuth client of your own in Google Cloud. A separate project just for Toritsugi Master keeps things simple.

1. Create a project and enable the **Google Calendar API**.
2. In **Google Auth Platform → Audience**, choose **External** and press **Publish app** so the status is **In production**. You don't need to submit the app for verification.
   - Keep it out of **Testing**: Google expires refresh tokens for calendar scopes after 7 days there, so calendars would disconnect every week.
   - An **Internal** audience only lets accounts of your Google Workspace organization sign in. Anyone else sees `Error 403: org_internal`.
3. Create an OAuth client of type **Web application** and add the redirect URI that the setup page shows.
4. Paste the downloaded JSON into the setup page. Toritsugi Master then checks with Google that the client exists, the redirect URI is registered and the secret matches. Changes in Google Cloud can take a few minutes to apply, so press **Check again** if you just saved them.

When you connect a calendar, Google shows **"Google hasn't verified this app"** because the app is yours and unverified. Choose **Advanced → Go to … (unsafe)** to continue. Unverified apps are limited to 100 users, which is plenty for one person's calendars. If a Google Workspace account is blocked, its admin has to allow the app.

### If the invitation expires

The temporary password works for 7 days. To send a new one, update the stack in the CloudFormation console, keep the current template and change the `ResendInvitation` parameter to any new number. A new invitation is only sent while the owner has never signed in.

### Connect an AI app

Toritsugi Master is an MCP server. Copy the URL from **Settings → Connected apps** (it ends in `/mcp`), then:

- **Claude**: Settings → Connectors → **Add custom connector**, paste the URL and press **Connect**.
- **ChatGPT**: turn on developer mode, then add a custom MCP server with the URL and OAuth sign-in. Which plans and workspaces allow this is up to OpenAI.
- **Hello** (hello.ai): add a connected app and paste the URL as the server URL. Leave the API key empty; the sign-in page opens next.
- **Other MCP apps**: add it as a remote (Streamable HTTP) server with OAuth.

The app opens your Toritsugi Master sign-in page and asks you to allow it; check the address it returns to. It can then use three read-only tools:

- `list_events`: events across every account for up to 31 days, each listed once with the calendar it comes from. Busy blocks are left out. Private events from private sources show only their time.
- `find_free_time`: times you are free on every calendar at once, optionally within working hours and on weekdays.
- `get_sync_status`: each calendar's status and block count, and the last sync and its counts.

Disconnect an app in **Settings → Connected apps**.

### Update and uninstall

- **Update**: when a newer release is out, the overview in the web UI says so (the stack checks GitHub once a day; **Settings → Version → Check for updates** checks right away). Press **Update now** there and confirm; CloudFormation updates the stack in 5 to 15 minutes and rolls back on its own if anything fails. The web UI does this through a role the stack creates for CloudFormation, limited to this stack's own resources and to templates from the official bucket. Stacks from before this feature, or updates by hand: in the CloudFormation console, select the stack, choose **Update stack → Make a direct update → Replace existing template**, and enter `https://toritsugi-master-templates.s3.ap-northeast-1.amazonaws.com/latest/template.yaml`. Keep the parameters as they are; `CodeUrl` and `CodeSha256` stay empty so the stack uses the new release's package.
- **Uninstall**: delete the stack. Busy blocks already on your calendars stay until you remove them. The role CloudFormation uses for updates (`<stack name>-DeployRole-…` in IAM) is kept so the deletion can finish; delete it in the IAM console afterwards.

## Cost

Measured on a real deployment syncing several accounts every 5 minutes (about 8,600 runs a month, 7 seconds each, 128 MB, arm64):

| Service | With the AWS free tier | Without it |
| --- | --- | --- |
| Lambda | $0 | about $0.10 |
| EventBridge Scheduler | $0 | about $0 |
| S3 requests | about $0.045 | about $0.045 |
| CloudWatch Logs | $0 | about $0.003 |
| Cognito (Essentials, 1 user) | $0 | $0 |
| **Total per month** | **about $0.05** | **about $0.15** |

Lambda's and Cognito's free tiers do not expire after 12 months. A longer sync interval costs less.

## Security

- The web UI is behind Cognito sign-in. Passwords follow Cognito's default policy, and passkeys are supported.
- Passkeys are bound to your deployment's URL. If the stack is recreated and the URL changes, add your passkeys again; your password keeps working.
- Session tokens live in `httpOnly`, `Secure`, `SameSite=Strict` cookies and never reach JavaScript. Every API call is checked with Cognito on the server, and every change must carry a custom header that other sites cannot send.
- Connecting a Google account only completes for a flow the signed-in owner started: the OAuth state and PKCE verifier stay on the server for ten minutes, must match the browser that started the flow, and work once.
- Google refresh tokens, webhook URLs and settings are stored encrypted (SSE-S3) in a private S3 bucket in your account. The web UI never shows them back.
- MCP apps sign in with OAuth 2.1 and PKCE through your own Toritsugi Master: the app opens your sign-in page, and nothing is shared until you press **Allow**. Apps get read-only access tokens that last an hour; only their hashes are stored. Disconnect an app in **Settings → Connected apps** and its tokens stop working at once.
- "Forgot your password?" sends a 6-digit code only to the owner's address. Invitations are never sent from the sign-in page.

## Development

```
toritsugi/   the backend (Python 3.12+, standard library only; boto3 comes with the Lambda runtime)
  sync.py      two-way busy blocks           agenda.py   tomorrow's agenda
  notify.py    Discord and Slack messages    worker.py   the scheduled run: sync, notifications, cleanup
  webapp.py    the web UI's API and files    auth.py     sign-in through Cognito
  store.py     state in S3 or a local file   devserver.py  the web UI on your machine
web/         the web UI: Vite, React 19, Tailwind CSS v4, Liquid Glass UI
emails/      Cognito email templates: invite.html ({username}, {####}) and reset-code.html ({####});
             {{url}} becomes your deployment's URL, ending in a slash
brand/       the logo: mark.svg, mark-mono.svg, app-icon.svg, mark.png (for emails)
scripts/     build.sh packs the Lambda zip
tests/       the backend's tests
```

Run the web UI against a local backend (signed in as a development user, state in `.local/state.json`):

```bash
cd web && npm install && npm run build && cd ..
python3 -m toritsugi serve            # http://127.0.0.1:8787
```

Or work on the UI alone with an in-memory backend:

```bash
cd web
VITE_MOCK=1 npm run dev
```

Tests and the Lambda package:

```bash
python3 -m unittest discover -s tests
scripts/build.sh                      # build/toritsugi-<version>.zip and its SHA-256
```

### Releasing

Releases are named after their date. Merging `development` into `main` through a pull request tags `main` with the date in Japan time, `vYYYYMMDD` (`vYYYYMMDD.2` for a second release on the same day), and starts the Release workflow on that tag. It runs the tests, builds the Lambda package with that version, writes its download URL and SHA-256 into `build/template.yaml`, and attaches the package and the template to a GitHub release. When the repository variables `TEMPLATE_BUCKET`, `TEMPLATE_REGION` and `TEMPLATE_ROLE_ARN` are set, it also copies the template to that S3 bucket for the Launch Stack buttons. Pushing a date tag by hand starts the same workflow.

To try a build in your own account before a release, run `VERSION=$(date +%Y%m%d) scripts/build.sh`, upload `build/toritsugi-<version>.zip` somewhere the stack can download it, then create a stack from `build/template.yaml` with `CodeUrl` pointing at it and `CodeSha256` set to its checksum. Clear both again before updating to a release.

### Translations

The UI text lives in `web/src/locales/*.json`, with English as the source. See [web/src/locales/README.md](web/src/locales/README.md) to add a language.

## Contributing

Issues and pull requests are welcome; pull requests go to the `development` branch. Read [CONTRIBUTING.md](CONTRIBUTING.md) first, and report security problems privately as described in [SECURITY.md](SECURITY.md).

## Credits

- Glass controls: [Liquid Glass UI](https://liquidglass.onemorethink.dev) by [bilalgursen](https://github.com/bilalgursen/liquid-glass) (MIT).
- Icons: [Hugeicons](https://hugeicons.com) free set.

The licenses and the works Liquid Glass UI builds on are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE) © 2026 dokkiitech
