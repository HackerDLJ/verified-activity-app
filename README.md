# Verified Activity App

![Verified Activity: a score out of 100 with the checks behind it](public/banner.png)

[Install Verified Activity](https://github.com/apps/verified-activity) · [Open the app](https://verified-activity-app.vercel.app)

A GitHub App that checks whether your own commit history looks natural and gives you a badge for your profile README. Install it once and paste one line. There's no workflow file to add.

It uses the scoring from [Verified Activity](https://github.com/HackerDLJ/verified-activity), the GitHub Action.

## How it works

1. You install the app and choose which repositories to share.
2. Your badge is served at `/badge/YOUR_NAME.svg`, with an explanation of every check at `/report/YOUR_NAME`.
3. Shared results are cached and refresh about every hour.

## Privacy by design

- **Read-only.** It asks for the Metadata permission and nothing else, and it never reads code.
- **Private by default.** Only you can see your report, until you add the badge to your profile README.
- **Opt-in.** Accounts that haven't installed it are never checked.
- **Public work only.** Private repositories and forks are skipped.
- **No database.** Commit data is discarded after scoring. Only shared badges and reports are cached.

The score is a signal, not proof. This is an independent project, not made or endorsed by GitHub.

## Run it yourself

```bash
pip install -r requirements.txt
python -m unittest discover -s tests
flask --app app run
```

[SETUP.md](SETUP.md) covers deploying it and registering the GitHub App. The code is under the [MIT License](LICENSE).
