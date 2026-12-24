# Contributing to Toritsugi Master

Thanks for taking the time to help. Bug reports, translations, documentation fixes and code are all welcome.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Security problems go through [SECURITY.md](SECURITY.md), not public issues.

## Before you start

- **Bugs**: open an issue with the bug report template. Say what you did, what you expected and what happened, and attach the relevant lines from CloudWatch Logs (`/aws/lambda/<stack>-web` or `<stack>-worker`). Remove email addresses, event titles and webhook URLs first.
- **Features**: open an issue to talk it through before writing a large change. Toritsugi Master stays small on purpose: one owner, Google calendars, AWS only, close to free to run.
- **Small fixes** (typos, docs, obvious bugs): a pull request on its own is fine.

## Setting up

You need Python 3.12 or newer and Node.js 22.

```sh
git clone https://github.com/dokkiitech/TORITSUGI_MASTER.git
cd TORITSUGI_MASTER
git switch development
python3 -m unittest discover -s tests          # backend tests
cd web && npm ci && npm run build && cd ..     # web UI
python3 -m toritsugi serve                     # http://127.0.0.1:8787, signed in as a dev user
```

`cd web && VITE_MOCK=1 npm run dev` runs the web UI against an in-browser mock, without the backend. The README's Development section describes the layout of the repository.

## Branches

- `development` is where work happens. Branch from it and open pull requests against it. A maintainer reviews and approves every pull request before it is merged.
- `main` holds released code. Only the maintainer opens pull requests into it, from `development`, and every merge into `main` is released automatically. A pull request opened against `main` by anyone else is moved to `development`.

Both branches are protected: changes go through pull requests, CI has to pass, and a code owner has to approve.

## Branch names and pull request titles

Both start with the type of change, as in [Conventional Commits](https://www.conventionalcommits.org/). CI checks them on every pull request.

| Type | For |
|---|---|
| `feat` | A new feature |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `style` | Formatting, no change in behaviour |
| `refactor` | Code changes that neither fix a bug nor add a feature |
| `perf` | Performance |
| `test` | Tests only |
| `build` | The build, packaging or dependencies |
| `ci` | GitHub Actions |
| `chore` | Anything else that does not touch the app |
| `revert` | Reverting an earlier change |

- **Branch**: `<type>/<short-description>`, lower case, digits and hyphens: `fix/oauth-callback`, `feat/slack-threads`
- **Pull request title**: `<type>(<scope>): <description>`, the scope is optional: `fix(auth): bind the Google callback to the owner's flow`. Add `!` after the type or scope for a change that existing deployments have to act on: `feat(template)!: …`

The release pull request from `development` into `main` and Dependabot's branches are exempt from the branch rule.

## Making a change

1. Fork the repository and branch from `development`, naming the branch as above.
2. Keep the change focused. One pull request should do one thing.
3. Add or update tests for behaviour you change. Backend tests live in `tests/` and use only `unittest`.
4. Run everything before you push:
   ```sh
   python3 -m unittest discover -s tests
   cd web && npx tsc -b && npx eslint src --ignore-pattern 'src/components/liquid-glass/**' && npm run build
   ```
5. Open a pull request against `development` with a title as above, and fill in the template.

## Conventions

- **Backend**: Python standard library only. `boto3` is imported lazily and comes from the Lambda runtime; do not add dependencies to the Lambda package.
- **No code comments.** Name things so the code explains itself. The vendored Liquid Glass UI keeps its own comments.
- **`web/src/components/liquid-glass/` is vendored** from [Liquid Glass UI](https://github.com/bilalgursen/liquid-glass) and is not edited here. Fix problems upstream, or work around them in our own components.
- **Text in the web UI** lives in `web/src/locales/`. English (`en.json`) is the reference; add every new key to `ja.json` as well. Emails are English only.
- **What's new**: when a change is worth telling the owner about, add one short sentence under a new key at the top of `news` in `en.json` and `ja.json`. After an update, the overview lists the keys the previous version did not have, so never rename one.
- **Responsive layout**: check new or changed screens at 375 px wide. The page must never scroll sideways.
- **CloudFormation**: the rendered template has to stay under 51,200 bytes, and the inline setup function may use only the standard library and `boto3`. `tests/test_template.py` checks both.
- **Security**: secrets (refresh tokens, client secrets, webhook URLs) never go back to the browser, into logs or into URLs. Every state-changing API call needs the `X-Toritsugi: 1` header.
- **Commits**: write the subject in the imperative and keep it short ("Queue one extra sync while a sync runs"). Explain the why in the body when it is not obvious.

## Translations

Toritsugi Master speaks English and Japanese so far. Help with another language, or a better wording in an existing one, is very welcome. You do not need to write code:

- **Fix a translation**: edit the text in `web/src/locales/<code>.json` and open a pull request, or open an issue quoting the screen and the better wording.
- **Add a language**:
  1. Copy `web/src/locales/en.json` to `<code>.json` (for example `fr.json`) and translate the values. Keep the keys and every `{placeholder}`.
  2. Translate the few texts that go to calendars and notifications in `toritsugi/sync.py` and `toritsugi/notify.py`.
  3. Register the language in `web/src/i18n.ts` and add its code to `LANGUAGES` in `toritsugi/state.py`.
  4. Open a pull request. If steps 2 and 3 are too much, send step 1 alone and say so; a maintainer will finish the rest.

See [web/src/locales/README.md](web/src/locales/README.md) for the details.

## Releases

Maintainers release by merging `development` into `main` through a pull request. The merge tags `main` with the date in Japan time, `vYYYYMMDD` (`vYYYYMMDD.2` for a second release on the same day), and the Release workflow builds the package, publishes the GitHub release and updates the template behind the Launch Stack buttons.

## License

Toritsugi Master is released under the [MIT License](LICENSE). By contributing, you agree that your contributions are licensed under it too.
