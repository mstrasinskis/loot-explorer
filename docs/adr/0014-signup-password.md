# ADR-0014: A shared password closes sign-up

**Status:** Accepted · 2026-09-29

This ADR amends [ADR-0006](0006-token-accounts.md) on one point: a server may ask for a password before it creates an account. The account itself stays a token, with no password of its own.

## Context

- Since Stage 3a, `POST /api/accounts` creates an account for any request that carries the client header. On the author's machine, only the author reaches it, because the backend binds to `127.0.0.1`.
- [Stage 7](../roadmap.md#stages) prepared public URLs on Render ([ADR-0013](0013-render-and-supabase.md)). Anyone who finds them could create accounts, store photos and spend the server's OpenRouter credits, so the abuse and spending limits blocked going live ([backlog.md](../backlog.md#abuse-and-spending-limits)).
- The author wants a personal instance. They create their catalog from their phone, and they give access to a few people of their choosing, such as the course's reviewers. Strangers need no sign-up.
- The alternatives:
  - **Closed sign-up:** accounts only from a command in Render's shell. Nothing public to guess at, but each new person needs the author at a terminal, and the start screen's **Create a new catalog** stops working.
  - **An invite code per person,** kept in the database and spent on use. It can be revoked per person, but it needs a table, a migration, a way to issue the codes and a screen for it.
  - **Rate limits per IP address.** They slow abuse without stopping it, and one instance would keep their state in memory or in the database.

## Decision

- **`SIGNUP_PASSWORD`,** a backend setting.
  - Unset, sign-up is open, as before: on the author's machine and in the tests.
  - Set, `POST /api/accounts` creates an account only when its body carries the password, as `{"signupPassword": "…"}`. A request without it, or with another, gets 403 `invalid_signup_password`, and nothing is created.
- **The password is a secret,** with the rules of the OpenRouter key. It lives only in the backend's environment. It travels only in the request body, never in a URL, and no log line or error message holds it.
- **The comparison takes as long for any guess:** the backend compares the SHA-256 digests of the two with `hmac.compare_digest`.
- **It must be long:** 16 to 128 characters, without whitespace at either end, or the backend does not start. Nothing limits the guesses, so its length and randomness are what protect it.
- **In the cloud, Render generates it.** `render.yaml` marks it `generateValue: true`, so Render sets a random 256-bit value, in base64, when the variable does not exist yet, and never replaces it on a later sync. The cloud cannot start with an open sign-up by mistake. The author reads the value in Render's dashboard, and may replace it with one of their own.
- **The frontend asks only when the server does.** **Create a new catalog** first sends no password. On `invalid_signup_password`, the start screen shows a sign-up password field, and sends what the user enters, trimmed. On an open server, the field never appears.
- **The password opens sign-up, nothing else.** It reaches no catalog, and changing it leaves every account as it was.

## Consequences

- **One password for everyone.** It cannot be revoked per person. A new value stops new sign-ups with the old one, but never an account made with it: accounts hold no names, so not even the operator can tell whose an account is.
- **Everyone who has the password can spend the key's credits,** with no daily limit of their own, at the pace of 20 requests that call a model a minute. The credit limit of the cloud's own key stays the only cap, and the daily limit per account waits in the [backlog](../backlog.md#a-daily-limit-per-account). The abuse and spending limits now block only a sign-up open to people the author does not know ([backlog.md](../backlog.md#abuse-and-spending-limits)).
- **Guesses show in the logs.** Each refusal is a request log line with `"error_code": "invalid_signup_password"`, and without the password.
- **A guess costs one request.** A generated value, such as Render's or one from `openssl rand -base64 24`, is out of reach. A common phrase is not, even at 16 characters.
- **The seed command needs no password,** because it creates its account through the service functions, not through the API.
