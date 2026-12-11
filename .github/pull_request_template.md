## Summary

What does this pull request change, and why?

## Related issue

Closes #

## Type of change

- [ ] Bug fix (a change that fixes an issue without changing behaviour elsewhere)
- [ ] New feature (a change that adds functionality)
- [ ] Breaking change (existing deployments need to do something when they update)
- [ ] Documentation
- [ ] Translation
- [ ] Refactoring or maintenance (no change in behaviour)

## How has this been tested?

Describe what you ran and what you checked by hand, including the AWS region if you deployed it.

- [ ] `python3 -m unittest discover -s tests`
- [ ] `npx tsc -b`, `npx eslint src --ignore-pattern 'src/components/liquid-glass/**'` and `npm run build` in `web/`
- [ ] Deployed to my own AWS account and tried it (if the template, sign-in or sync changed)

## Screenshots

If the web UI changed, add before and after screenshots, including one at 375 px wide.

## Checklist

- [ ] This pull request targets the `development` branch
- [ ] The branch is `<type>/<short-description>` and the title is `<type>(<scope>): <description>`
- [ ] I have read [CONTRIBUTING.md](../blob/development/CONTRIBUTING.md) and followed its conventions
- [ ] I added or updated tests for the behaviour I changed
- [ ] New or changed UI text is in both `en.json` and `ja.json`
- [ ] I updated the README or other documentation where needed
- [ ] No secrets, personal data or real calendar content in the code, tests, logs or screenshots
- [ ] I agree that my contribution is licensed under the MIT License
