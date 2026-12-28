# Security audit, 28 December 2026

What was checked, what was changed, and what is still open. Server addresses, AWS ids and names are left out on purpose.

**State of the fixes:** the code changes were published on 28 December 2026, and the AWS changes are live.

**Stack:** FastAPI and SQLAlchemy (Python 3.12), Next.js 15 and React 19, Postgres 16, Traccar 6, Caddy 2, all in Docker
Compose on one EC2 server. Own sign-in with Argon2 passwords, 15-minute access tokens and single-use refresh tokens. The
AWS set-up is not managed as code, so AWS changes were made in the console and the old values were saved first.

## The 20 issues

| # | Issue | Before | After | Evidence and fix |
| --- | --- | --- | --- | --- |
| 1 | HTTP/2 Rapid Reset | SAFE | SAFE | Only Caddy 2.11.9 faces the internet; it includes the fix |
| 2 | Long-username bcrypt bypass | N/A | N/A | Argon2id, no bcrypt, no cache keys made from names |
| 3 | SAML bypass | N/A | N/A | No SAML |
| 4 | nOAuth | N/A | N/A | No sign-in through other services |
| 5 | GraphQL aliases | N/A | N/A | No GraphQL |
| 6 | 2FA replay | N/A (no 2FA) | SAFE | Two-step sign-in was added for Intrafleet admins. Each code works once, and wrong codes are limited to 5 in 5 minutes from one address and 10 an hour for one account: `core/two_step.py`, `test_two_step.py` |
| 7 | ReDoS | SAFE | SAFE | The few patterns used on input are simple, without nested repeats |
| 8 | JWT algorithm confusion | VULNERABLE (low) | FIXED | The algorithm was already fixed to HS256. Tokens must now also carry expiry, issue time, user, issuer and audience: `backend/app/core/security.py`, `test_tokens.py` |
| 9 | Request smuggling | SAFE | SAFE | Current Caddy, h11 and httptools; a malformed `Transfer-Encoding` was refused. No full attack test on the live site |
| 10 | Cache poisoning | SAFE | SAFE | No shared cache in front of the app |
| 11 | Spoofed IP headers | SAFE | SAFE | Caddy replaces `X-Forwarded-For`; the API and database ports are closed from outside |
| 12 | Views bypassing row security | N/A | N/A | No views and no row-level security; access is checked in the API |
| 13 | Weak random numbers | SAFE | SAFE | Tokens come from Python's `secrets` |
| 14 | Timing attacks | VULNERABLE | FIXED | An unknown email answered in 16 ms, a real one in 130 ms. Locally they now take 64 and 65 ms: `test_sign_in_timing.py` |
| 15 | Padding oracle | N/A | N/A | The app encrypts nothing itself |
| 16 | Prototype pollution | SAFE | SAFE | No unsafe merges; packages checked against OSV |
| 17 | Template injection | SAFE | SAFE | No templates made from input |
| 18 | XXE | N/A | N/A | No XML and no uploads |
| 19 | WebSocket hijacking | N/A | N/A | No WebSockets in the app |
| 20 | Unicode usernames | SAFE | SAFE | Emails are normalised and compared in lower case |

## Other findings in the app

| Issue | Before | After | Fix and test |
| --- | --- | --- | --- |
| Password guessing | VULNERABLE: 40 accounts could be tried from one address; changing a password had no limit | FIXED | 5 wrong passwords for one account from one address and 30 from one address in 5 minutes, 20 for one account from everywhere in 15 minutes, 5 when changing a password. `test_sign_in_limits.py`, `test_throttle.py` |
| Sessions after a password change | VULNERABLE: other browsers stayed signed in | FIXED | All other sessions end. `core/sessions.py`, `test_sessions.py` |
| Copied session cookie | VULNERABLE: reuse went unnoticed | FIXED | A used token that comes back later ends that session and is written to the audit log |
| Admin accounts protected by a password alone | VULNERABLE: they can see every client | FIXED | An admin can do nothing until an authenticator app is connected. An invitation can't be used to skip the code. `test_two_step.py` |
| Forgotten passwords | Only replaceable on the server | ADDED | One-time links, stored only as hashes. The answer never tells whether an account exists, one inbox gets at most 3 an hour, and an Intrafleet admin still needs their code. `test_password_reset.py` |
| Sign-in codes by email | Not offered | ADDED on request | Less safe than the app, so: the password comes first, a code works once for 10 minutes, at most 5 an hour are sent, and none right after a password reset by email. An inbox alone never opens an admin account. `test_email_code.py` |
| Changing two-step sign-in inside the app | Only with the app or a recovery code | EXTENDED on request | Also with the password and an emailed code. The password is asked for again, codes for signing in and for changes don't work for each other, and the owner gets an email when a phone is connected. `test_two_step_changes.py` |
| Huge requests | VULNERABLE: a 30 MB sign-in was read and sent back | FIXED | Over 1 MB is refused by Caddy and by the API; error answers no longer repeat what was sent. `test_request_limits.py` |
| Security headers | VULNERABLE: none | FIXED | Content Security Policy, no framing, nosniff, referrer policy, HSTS. `frontend/tests/headers.test.mjs` |
| Example secrets | VULNERABLE: the database password had a default | FIXED | No default, and the API refuses to start in production with an example or short secret. `test_production_settings.py` |
| Vulnerable packages | VULNERABLE: MapLibre 4.7.1 (GHSA-jrc7-96c5-q579) | FIXED | MapLibre 5.24.2, Next.js 15.5.31, PostCSS 8.5.35; unused packages removed; `npm audit` finds none |
| Unpinned versions, website as root | VULNERABLE (low) | FIXED | Exact package and image versions; the website container uses an ordinary account |
| One client seeing another's data | SAFE | SAFE | All 70 API routes checked, plus `test_tenant_isolation.py` |
| Secrets in the code | SAFE | SAFE | None found in the history up to this audit |
| API signs in as the database owner | VULNERABLE (low) | OPEN | Needs a change to the live database |

## AWS

| Setting | Before | After | Checked by |
| --- | --- | --- | --- |
| Root account MFA | Off | On (set by the owner) | IAM dashboard; no root access keys |
| Containers could get the server's AWS credentials | Yes, hop limit 2 | No, hop limit 1 | Tried from inside a container; site still worked |
| Termination protection | Off | On | Instance page |
| New disks encrypted | No | Yes | Settings page |
| Public snapshot sharing | Allowed | Blocked | AWS confirmed the request |
| Public S3 access, whole account | Allowed | Blocked | Settings page |
| Activity log (CloudTrail) | None | All regions, tamper check on | First log file arrived |
| Disk snapshots | None | Daily, kept 7 days | Schedule is enabled; the first snapshot had not been made yet |
| Firewall | SAFE | unchanged | Only web and tracker ports are public; SSH only from AWS's own connection service |
| IAM user and server role | SAFE | unchanged | The user can only open the tunnel to this server |
| IMDSv2, TLS | SAFE | unchanged | IMDSv2 required; TLS 1.2 and 1.3 only |
| Current disk encrypted | No | OPEN | Needs downtime |
| GuardDuty | Off | OPEN | The cost after the free trial is not confirmed |
| Load balancer, CloudFront, WAF | N/A | N/A | Not used |

## How it was verified

- 451 backend tests and 4 header tests pass, run on the exact package versions that will be installed. The new tests were
  seen failing before their fix.
- The original attacks were repeated on a local copy: 40 accounts from one address are cut off, the sixth wrong password
  in a password change is refused, and a 30 MB sign-in gets a 33-byte refusal.
- Chrome opened the main pages and all three maps on a local copy with the new headers, without blocked content.
- The Chrome test caught a mistake in the new session code (a quick reload signed people out). It was fixed and tested
  before publishing.
- On the live site: the security headers arrive, a 3 MB request is refused, a refused form does not repeat what was sent,
  the internal ports are closed, the home page map loads in Chrome, and ten API pages answer correctly over a read-only
  connection. Existing sign-ins were kept, and no errors were logged.

- Two-step sign-in was tried from start to finish in Chrome on a local copy: set-up, wrong code, signing in, recovery code,
  new phone, reset by another admin, and a client user, who isn't asked for a code.
- Password links were tried the same way, with the emails written to a file: forgot password, a link from a company admin
  and one between Intrafleet admins. So were sign-in codes by email.
- One Intrafleet admin set up two-step sign-in with a real phone on the live site.

## Not verified

- Phones filling in the sign-in code. The box is marked the way phones and password managers look for.
- The password limits and the ending of sessions on the live site itself. They were tested on a local copy, because
  testing them live would lock out or sign out real people.
- A full request smuggling test, on purpose, because it could disturb the live site.
- AWS regions other than London, apart from services that cover the whole account.
- Whether the leftover test web function is public.

## Good to know

- If strangers guess one person's password from many addresses, that person can't sign in from a *new* address for up to
  15 minutes. Browsers already signed in, and addresses they have signed in from since the last restart, still work.
- After a password change, another browser's current access token can still work for up to 15 minutes.
- The limits are kept in memory, so restarting the API clears them.
- Until an admin connects an app, someone who has their password could connect theirs first. Every admin should do it
  soon.
- With a code by email, someone who has both an admin's password and their inbox can sign in without the phone, and connect their own.
- Password links go by email, so whoever can read a client user's email can take over that account.
- The authenticator secrets are readable in the database and its backups, so keep the backups private.
- The Content Security Policy still allows inline scripts, because Next.js needs them without a larger change.
- Trackers are recognised only by their IMEI. That is how their protocol works.

## Still open

1. Every Intrafleet admin connects an authenticator app and saves the recovery codes.
2. Update Caddy when a new image comes out: the current one (2.11.9) is built with Go 1.27.3, and Go 1.27.5 has security
   fixes.
3. Give the API its own limited database login.
4. Decide about the leftover AWS test resources: an empty Aurora cluster that allows internet access, two test functions,
   a bucket and two roles. Deleting them can't be undone.
5. Encrypt the current disk (15 to 30 minutes offline, low priority).
6. Check for package updates every month or so, now that versions are fixed.
