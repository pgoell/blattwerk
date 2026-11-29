---
name: verify
description: Run a change in the real Blattomat (this checkout's build, on an empty data folder) and drive the editor with a real mouse and keys, keeping screenshots and PDFs as evidence. Use before every commit that changes behaviour and before opening a pull request.
---

# Verify a change

Passing tests are not this. To verify is to run what you changed the way a teacher will, and to keep what you saw.

## Launch

```sh
.claude/skills/verify/app.sh up
```

It builds the frontend (`mise run build`), starts this checkout's server on `http://127.0.0.1:8230` with `BLATTWERK_DATA_DIR=/tmp/blattwerk-verify/data` (empty, new each time), waits until `/api/me` answers 401 (the database is read), and signs up one teacher with an invite. It prints the URL and the login and writes the login to `/tmp/blattwerk-verify/login.txt`. Ready is when it prints `URL:`. It takes about 10 s with `frontend/node_modules` in place; a fresh worktree first installs it.

One instance runs per machine: port 8230 and `/tmp/blattwerk-verify` are fixed. While another checkout's instance runs, `up` and `down` refuse and name that checkout; leave it to its session.

Never point this at the live site or at `~/.local/share/blattwerk`: the fence hook refuses it, and the stage (`mise run stage:up`) runs the deployed image, not your change.

## Doctor

```sh
.claude/skills/verify/app.sh doctor
```

Read-only. It says `ok` only when the server `up` started still runs, belongs to this checkout, answers `/api/me` with 401, and runs the code you have now: every file git tracks or would track is as it was at `up`. The server does not reload, so after any edit it fails: run `up` again. Run it first whenever a page looks wrong.

## Drive

Drive with `teacher:page`, a Chromium window with a real mouse, held between calls. Set its two variables on every call, so it opens this server and keeps its files with the evidence:

```sh
export TEACHER_PAGE_URL=http://127.0.0.1:8230 TEACHER_PAGE_DIR=/tmp/blattwerk-verify/evidence
mise run -q teacher:page -- start
mise run -q teacher:page -- click "Neues Blatt"
```

`docs/teacher-run/rules.md` lists every verb (`click`, `type`, `key`, `drag`, `where`, `value`, `screenshot`, `pdf`, `open` ...). A target is a visible name in quotes or `X,Y` in window pixels. One verb per shell call; read what it printed before the next. Each verb that acts writes `last.png`: look at it with the Read tool. `where NAME` waits up to 3 s and changes nothing; use it to wait for a state such as `Gespeichert`.

The flows that must always work, each a file in [features/](features/README.md):

- [Sign in](features/anmelden.md): the login from `login.txt` leads to `Meine Blätter`.
- [New sheet and a block](features/blatt-anlegen.md): a template opens at `/blatt/N`, a text block keeps its words after `open /` and `open /blatt/N`.
- [PDF](features/pdf.md): `pdf` saves the sheet, and `pdftotext` finds the new words in it.
- [Answers](features/loesungen.md): `Lösungen zeigen` fills in the maths answers in red.

Drive the flow your change touches as well: name its block, panel or button and reach it the way a teacher does.

## Evidence

Everything lands in `/tmp/blattwerk-verify/evidence/`: `screenshot NAME` writes `NAME.png`, `pdf` writes the sheet's PDF. Keep, for the pull request's Testing section, the verbs you ran with what they printed, a screenshot before and after the action, and for a change to what prints, the PDF checked with `pdftotext` or `pdftoppm -r 80`. A save is proven only by a second view: reopen the sheet and find the change again.

## Cleanup

```sh
mise run -q teacher:page -- stop
.claude/skills/verify/app.sh down
```

`down` stops the server `up` started (by its saved process group, never by name), waits for the port, and deletes the data folder, the logs and the login. The evidence folder stays. Never run `teacher:page -- tidy` with this `TEACHER_PAGE_DIR`: it deletes every PDF there.

## Rules

- Drive the flow your change touches, and the flows that must always work.
- When a check still fails after three attempts at a fix, stop and ask a person. Say what you tried.
- Never make a check pass by skipping it, running it again or adding a sleep. Fix the cause of a flaky check, or delete the check and write down why.
