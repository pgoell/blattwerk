# Sign in

A teacher signs in with email and password on the start page and lands on `Meine Blätter`.

## Sub-features

- `login-ok` the right login opens `Meine Blätter`.

## How to get to it (user POV)

- Open `/` signed out: the form `Anmelden` stands on the right.

## Driving it with teacher:page

Preconditions: the baseline; the login is in `/tmp/blattwerk-verify/login.txt`.

- **Email.** `t click "E-Mail"`, then `t type "teacher@verify.invalid"`.
- **Password.** `t click "Passwort"`, then `t type "<the Passwort line of login.txt>"`.
- **Send.** `t click "Anmelden"` takes the button, not the heading.
- **Proof.** `t where "Meine Blätter"` finds the heading; `t screenshot home` shows `Noch kein Blatt. Leg dein erstes an.` and the button `Neues Blatt`.

## Gotchas

- `last.png` of the click still shows the form: the page changes after it. Take the proof with a later `where` or `screenshot`.
