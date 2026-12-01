---
type: Reference
title: "Block: nachbarzahlen"
description: "The Nachbarzahlen: tables of left neighbour, number and right neighbour, one row per task: Vorgänger and Nachfolger, Nachbarzehner or Nachbarhunderter, the number or a neighbour given, with crossings (399, 400) and full tens on request."
tags: [block, nachbarzahlen]
covers: [nachbarzahlen]
generated: { by: "process:frontend/okf.mjs", at: 2026-12-01T15:44:35Z }
---

# nachbarzahlen

The Nachbarzahlen: tables of left neighbour, number and right neighbour, one row per task: Vorgänger and Nachfolger, Nachbarzehner or Nachbarhunderter, the number or a neighbour given, with crossings (399, 400) and full tens on request.

Every block has the box fields of the [page model](../page-model.md). This page lists the rest.

# Schema

## Block fields

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| id | string | yes | Unique id of the block on its sheet. |
| x | number | yes | Distance in mm from the left edge of the page to the left edge of the block, before any turn. The page is 210 mm wide upright. |
| y | number | yes | Distance in mm from the top edge of the page to the top edge of the block, before any turn. The page is 297 mm tall upright. |
| w | number | yes | Width of the block in mm, before any turn. |
| h | number | yes | Height of the block in mm, before any turn. |
| z | number | yes | Stacking order on the page: a block with a higher z lies over one with a lower z. |
| locked | boolean | yes | True when the block is locked, so the editor does not move, resize or turn it. Absent means not locked. |
| mark | string | no | Numbering printed before the block on paper, such as "1.", "a)" or "(1)", or a symbol's code. Absent means none. |
| group | list of string | no | The ids of the groups the block belongs to, the outermost group first. Absent when the block is in no group. |
| angle | number | no | Turn of the block about its centre, in degrees clockwise. 0 is upright, 90 a quarter turn. Absent means 0. |
| flipX | boolean | no | True mirrors the block from left to right inside its box, so a picture or a symbol faces the other way. Absent means not mirrored. |
| flipY | boolean | no | True mirrors the block from top to bottom inside its box. Absent means not mirrored. |
| keep | boolean | no | True keeps the width in proportion to the height when the block is resized, as PowerPoint's Lock aspect ratio does. Absent means off. |

## Props

| Prop | Type | Values | Required | Description |
| --- | --- | --- | --- | --- |
| count | number | 1 to 24 | yes | Number of tasks, one row each, over the tables side by side. Default 8. |
| columns | number | 1 to 3 | yes | Number of tables side by side; the rows are shared out among them. Default 2. |
| max | number |  | yes | The Zahlenraum: 100, 1000 or 10000. Every number of a row lies in 0 to max. Any other value gives 1000. Default 1000. |
| kind | string | `one`, `ten`, `hundred`, `mixed` | yes | Which neighbours: "one" Vorgänger and Nachfolger (399 \| 400 \| 401), "ten" Nachbarzehner (330 \| 336 \| 340), "hundred" Nachbarhunderter (300 \| 336 \| 400), "mixed" each row one of them, named at its left. "hundred" needs max 1000 or more, else it gives "ten". Default "one". |
| given | string | `middle`, `side`, `mixed` | yes | What shows: "middle" the number (the pupil writes both neighbours), "side" one neighbour (the pupil writes the number and the other neighbour; only for Vorgänger and Nachfolger, a row of Nachbarzehner or Nachbarhunderter shows its number), "mixed" each row one of the two. The answer key fills every gap. Default "middle". |
| edge | boolean |  | no | Übergänge: every second row takes a number whose neighbours cross a ten, a hundred or a thousand (399, 400, 990; Nachbarzehner of 395; Nachbarhunderter of 950). Default false. |
| whole | boolean |  | no | Volle Zehner und Hunderter: a row of Nachbarzehner or Nachbarhunderter may take a full ten or hundred; its neighbours are the ten or hundred below and above it (Nachbarzehner of 340: 330 and 350). Without it such a number never comes. Default false. |
| seed | number |  | yes | Seed for the random numbers. The same seed always gives the same rows. |

# Examples

An empty block of this type as `add_block` takes it:

```json
{"type": "nachbarzahlen", "props": {}}
```
