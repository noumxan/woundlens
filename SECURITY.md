# Security

This is a research prototype. **Never put real patient data in it.**

Report a problem privately with GitHub's "Report a vulnerability" button on the Security tab. Please do not open a public issue.

## What is in place

| Risk | Protection |
|---|---|
| One team reading another's records | Every record belongs to a workspace and every lookup checks it. A test fails if a new route skips the check |
| Guessed passwords | argon2 hashing, and a 15 minute lock after 8 wrong tries |
| Leaked photo links | Links are signed and expire after 10 minutes |
| Hidden edits | Audit entries form a hash chain that the admin page verifies |
| Location in photos | Photos are re-encoded, which removes GPS and other camera data |
| Lost or borrowed glasses | A one-time code opens one visit for 30 minutes. The glasses never hold the nurse's login |
| Public demo abuse | Private workspaces of fictional patients, limited per hour and deleted after a day |

## Needed before real use

Single sign-on, multi-factor login, encryption keys held outside the database, a penetration test, a data protection impact assessment, the NHS Data Security and Protection Toolkit, DCB0129 clinical safety work, and UKCA assessment.
