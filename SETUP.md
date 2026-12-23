# Setup

## 1. Deploy

Import this repository at [vercel.com/new](https://vercel.com/new) and deploy it. The pages work straight away. Badges start working after step 3.

## 2. Register the GitHub App

At [github.com/settings/apps/new](https://github.com/settings/apps/new), replacing `DOMAIN` with your Vercel address:

| Setting | Value |
|---|---|
| Homepage URL | `https://DOMAIN` |
| Callback URL | `https://DOMAIN/callback` |
| Setup URL | `https://DOMAIN/installed` |
| Webhook URL | `https://DOMAIN/webhook` |
| Webhook secret | a long random password |
| Permissions | Repository, **Metadata: Read-only**. For the one-button badge, also **Single file: Read and write** with the path `README.md`. Nothing else. |
| Where can it be installed | Any account |

Then create a private key under **Private keys**. Never commit it or paste it into a chat.

## 3. Add the settings to Vercel

Under **Settings > Environment Variables**, add these and redeploy:

| Name | Value |
|---|---|
| `GITHUB_APP_ID` | App ID from the app's page |
| `GITHUB_PRIVATE_KEY` | Whole contents of the `.pem` file |
| `GITHUB_WEBHOOK_SECRET` | The secret from step 2 |
| `GITHUB_APP_SLUG` | The part after `github.com/apps/` |
| `GITHUB_CLIENT_ID` | Client ID from the app's page |
| `GITHUB_CLIENT_SECRET` | A client secret from the app's Credentials page. Turns on "Sign in with GitHub". |
| `EXCLUDE_REPOS` | Optional. Repositories to never read, such as `owner/name` |

`https://DOMAIN/health` shows `ok` when the required settings are in place.

## 4. List it on the Marketplace

The text is in [listing/LISTING.md](listing/LISTING.md). In the draft listing, open **Webhook** and use the same webhook URL with content type `application/json`. Give it a new random secret and add that to Vercel as `MARKETPLACE_WEBHOOK_SECRET`.
