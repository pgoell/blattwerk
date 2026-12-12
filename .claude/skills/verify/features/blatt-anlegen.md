# New sheet and a block

A teacher makes a sheet from a template, adds a text block, and finds it again after leaving the sheet.

## Sub-features

- `new-template` `Neues Blatt` opens the template picker; a template opens the editor at `/blatt/N`.
- `add-text` the left panel's `Text` adds a text block that takes typed words.
- `persist` the words are still there after `Meine Blätter` and back.

## How to get to it (user POV)

- `Meine Blätter`, button `Neues Blatt`, then a template (tabs `Alle`, `Mathe`, `Deutsch`, `Meine Vorlagen`).
- In the editor, the left panel `Blöcke`, group `Einfügen`, button `Text`.

## Driving it with teacher:page

Preconditions: signed in ([anmelden](anmelden.md)), on `Meine Blätter`.

- **Pick a template.** `t click "Neues Blatt"`, then `t click "Rechenblatt Klasse 1"`. The last line says `The page is /blatt/1`.
- **Close the tour.** A card `Schritt 1 von 5` opens on a first sheet: `t click "Beenden"`.
- **Add text.** `t click "Text"`, `t type "Übung macht den Meister"`, then `t key Escape` twice to leave the text and drop the choice.
- **Saved.** `t where "Gespeichert"` beside the title.
- **Second view.** `t open /` must end with `The page is /`: where it does not, a box about unsaved work said no and the change is not saved. Then `t open /blatt/1`, then `t where "Übung macht den Meister"` prints its place on the sheet.
- **Proof.** `t screenshot sheet` with the new text under the triangles.

## Gotchas

- `Gespeichert` can still show the save before your change, since a change waits 2 s. Only the reopened sheet proves the save.
- The tour card covers the zoom bar until `Beenden`.
- `Text` with a text block picked takes the left panel's button; the right panel has a heading of the same name.
