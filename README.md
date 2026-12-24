# Verified Activity App

![Verified Activity: a score out of 100 with the checks behind it](public/banner.png)

[Install Verified Activity](https://github.com/apps/verified-activity) · [Open the app](https://verified-activity-app.vercel.app)

A GitHub App that checks whether your own commit history looks natural and gives you a badge for your profile README. Install it, sign in, and press one button. There's no workflow file to add.

It uses the scoring from [Verified Activity](https://github.com/HackerDLJ/verified-activity), the GitHub Action.

## How it works

1. You install the app and choose which repositories to share.
2. You sign in and see your private report.
3. If you want to share it, press the button to put the badge on your profile. The badge links to your report.
4. The badge follows your score by itself, usually within minutes of someone viewing it, and matches GitHub's light and dark mode.

If your profile already shows a Verified Activity badge, for example from the Action, the button switches it in place, so you never end up with two. If you have no profile README at all, the app can write a first one for you.

## Privacy by design

- **Never touches code.** It reads repository metadata. The only file it can write is `README.md`, and it only edits the one on your profile, when you press the button.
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
