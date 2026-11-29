# Blattomat verification map

The flows a change must not break, each with the exact `teacher:page` calls that drive it and what proves it works. Read the matching file before you drive.

## Baseline

- `.claude/skills/verify/app.sh up` has run and `app.sh doctor` says `ok`.
- Every call has `TEACHER_PAGE_URL=http://127.0.0.1:8230` and `TEACHER_PAGE_DIR=/tmp/blattwerk-verify/evidence` set.
- `mise run -q teacher:page -- start` opened the window, signed out.
- The teacher owns no sheet: the data folder is new on each `up`.

## Conventions

- One verb per shell call, written `t VERB ARGS` below for `mise run -q teacher:page -- VERB ARGS`.
- Names are the German words on screen, quoted whole. Where two match, the tool lists both with `x,y`: use the pixels.
- After an action, `where` the state you expect before the next verb.
- A screenshot of the result goes with every claim; a save needs a second view.

## Features

- [Sign in](anmelden.md)
- [New sheet and a block](blatt-anlegen.md)
- [PDF](pdf.md)
- [Answers](loesungen.md)
