# PDF

A teacher downloads the sheet as a PDF that holds what the editor shows.

## Sub-features

- `pdf-plain` the bar's `Herunterladen` saves the sheet.
- `pdf-options` the arrow `Weitere Formate und Optionen` opens a window with `Mit Lösungen` and `Varianten`.

## How to get to it (user POV)

- The green button at the top right of the editor, and the arrow beside it.

## Driving it with teacher:page

Preconditions: a sheet open with a known text ([blatt-anlegen](blatt-anlegen.md)).

- **Download.** `t pdf` prints the path, such as `/tmp/blattwerk-verify/evidence/Rechenblatt Klasse 1.pdf`.
- **Read it.** `pdftotext "<path>" - | grep "Übung macht den Meister"` finds the words; `pdfinfo "<path>"` gives the page count.
- **Look at it.** `pdftoppm -r 80 -png "<path>" /tmp/blattwerk-verify/evidence/pdf` and read the PNG.
- **With answers.** `t click "Weitere Formate und Optionen"`, `t click "Mit Lösungen"`, then `t pdf` saves the answer key.

## Gotchas

- The file name has spaces: quote it.
- While the bar `Dieses Blatt wurde in einem anderen Fenster oder auf einem anderen Gerät geändert` waits, `pdf` says so at once; see `docs/teacher-run/rules.md`.
- `teacher:page -- tidy` deletes every PDF in the evidence folder.
