# Security

This is a research prototype. **Never put real patient data in it.**

Please report a problem privately through the contact details on [the author's GitHub profile](https://github.com/noumxan), not in a public issue.

## What is in place

Every row has a test in `backend/tests/test_security.py` or `test_workspaces.py`, run on every push.

| Risk | Protection |
|---|---|
| One team reading another's records | Every record belongs to a workspace and every lookup checks it. A test fails if a new route skips the check or the sign-in |
| Guessed passwords | argon2 hashing. 8 tries for each account from one address, 60 tries in all from one address, 100 for each account from everywhere, every 15 minutes |
| Locking someone else out | Wrong tries count against the guesser's address first |
| Copied sign-in token | Signing out ends the session on the server. Tokens last 8 hours at most |
| Image bombs | The size is read from the header first. Anything over 25 megapixels is refused unopened |
| Running up the server | Model runs, demo workspaces and all other requests are counted in the database, so limits hold across servers |
| Filling the database | 30 MB of photos for each demo workspace, 300 MB for all of them |
| Input that crashes the server | Dates, numbers, ids and hidden characters are checked. Errors never repeat what was sent |
| Leaked photo links | Links are signed and expire within 20 minutes |
| Records left in a browser or proxy | API answers are marked `no-store` |
| Injected scripts and framing | Only the site's own scripts run, and no other site can frame it |
| Hidden edits | Audit entries form a hash chain that the admin page verifies |
| Location in photos | Photos are re-encoded, which removes GPS and other camera data |
| Lost or borrowed glasses | A one-time code opens one visit for 30 minutes. Guesses are limited. The glasses never hold the nurse's login |
| Known demo passwords | The seed script refuses to run against a public database |

Addresses are stored only as keyed hashes, and are deleted once a counter runs out.

## Known limits

- A large attack from many addresses can still use up the shared demo limits or the host's free quota. That needs a firewall in front.
- The audit chain shows edits, but someone who controls the whole database could rebuild it. Compare its `head` with a copy kept elsewhere.
- Pillow has one advisory with no fix, CVE-2026-137940. The app does not use the affected part.
- This was tested by the author's own tools. No outside tester has looked at it.

## Needed before real use

Single sign-on, multi-factor login, encryption keys held outside the database, a penetration test, a data protection impact assessment, the NHS Data Security and Protection Toolkit, DCB0129 clinical safety work, and UKCA assessment.
