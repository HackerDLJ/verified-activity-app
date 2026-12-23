# Security

Please report problems privately by email to [lukejebasundar@gmail.com](mailto:lukejebasundar@gmail.com). Don't open a public issue.

What protects people who use the app:

- It reads repository metadata only, and narrows every token to that. The one exception is the badge button, which uses a token limited to `README.md` in your profile repository. It never replaces a README you already have.
- Reports are private until their owner puts the badge on their own profile.
- Sign-in uses GitHub with a one-time state value and PKCE. The token is cancelled once the username is known.
- The session cookie is signed, limited to this site, hidden from scripts and expires within 12 hours.
- Pages refuse inline scripts, outside scripts and framing by other sites. Profile READMEs are shown in a locked frame where nothing can run.
- Webhooks without a valid signature are rejected.
- There is no database.
