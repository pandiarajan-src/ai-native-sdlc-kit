# Security tests

The goal is to show that this change opens no door. This is not a full penetration test; say so in the report.

## 1. Where can somebody get in?

List what the change adds or touches: endpoints, forms, files that are uploaded, messages, commands, links that the server opens. For each one: who may use it, and what is the worst thing they could do?

## 2. Turn the doors into tests

| Question | Test |
| --- | --- |
| May everybody do this? | Call it without a login, with a normal user, and with the user of **another customer** and a known ID. All must be refused, and nothing may change |
| Can input become a command? | Quotes, script tags, `../`, a template and a very long text in every field that reaches a query, a page, a path or a shell |
| Does it say too much? | Cause errors. No stack trace, no secret, and no hint whether a user exists |
| Can it be overrun? | Very large, very deep, very many. It must refuse and stay alive |
| Can it be repeated or skipped? | Send the same request twice, and leave out a step in the middle |
| Where does the data go? | Look for passwords, tokens and personal data in logs, addresses, answers and caches |

The first row finds the most: missing permission checks lead the OWASP Top 10. A refused request is a test like any other, so keep these tests in the suite.

## 3. Scan

Use what the repository or the machine already has:

- **Dependencies:** the audit command of the package manager, such as `npm audit`. For each hit, check whether our code reaches it.
- **Secrets:** look through the change and the new files. Report the place, never the value. A secret that was ever committed must be replaced; deleting the line is not enough.
- **Code:** the static checker that the CI uses.

A scanner gives hints. A finding needs a case: who does what, and what do they get?

## 4. Limits

- Only on your own test machine, with test accounts and invented data.
- No attack that others could notice: no flooding, no guessing of passwords, no attempts at real systems.
- Something serious in a system that is already live: tell the person directly. Do not write the details into a public ticket or repository.
