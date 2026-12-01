---
type: How-to
title: "Nachbarzahlen"
description: A heading, a name line, and eight Nachbarzahlen tasks bis 1000 in two tables, where the pupil writes the Vorgänger and the Nachfolger of each number, with crossings such as 399 and 400.
tags: [nachbarzahlen, vorgänger, nachfolger, nachbarzehner, zahlen, klasse-3]
covers: [text, name, nachbarzahlen]
generated: { by: "human:pgoell", at: 2026-12-01T15:45:13Z }
---

# Nachbarzahlen

When a teacher asks for: "Ein Arbeitsblatt zu Vorgänger und Nachfolger bis 1000, auch mit Zahlen am Übergang wie 399."

* The heading is a text block at 20 pt. The name line is a name block for the pupil.
* In the editor the block is the button "Nachbarzahlen" in the menu "Mathe-Blöcke" in the insert bar.
* A Nachbarzahlen block draws tables of three columns: left neighbour, number, right neighbour. Each task is a row.
* `count` is the number of rows (1 to 24, default 8) and `columns` how many tables stand side by side (1 to 3, default 2).
* `max` is the Zahlenraum: 1000 (default), 100 or 10000.
* `kind` is "one" (Vorgänger und Nachfolger, the default), "ten" (Nachbarzehner), "hundred" (Nachbarhunderter) or "mixed".
* `given` is "middle" (the number shows, the default), "side" (a neighbour shows; only for Vorgänger und Nachfolger) or "mixed".
* `edge` true puts a number at a crossing (399, 400, 990) in every second row. Teachers want this: children make most mistakes there.
* `whole` true lets Nachbarzehner and Nachbarhunderter take a full ten or hundred: the Nachbarzehner of 340 are 330 and 350.
* `seed` gives the rows. The same seed gives the same rows. Change the seed to change them.
* See [nachbarzahlen](../blocks/nachbarzahlen.md) for the other props.

The answer key ("Lösungen zeigen") writes every missing number. The Varianten B to D draw new rows.

# Doc

Pass this to `replace_doc` (after `create_sheet`), or build it block by block with `add_block`. Change the seed for new rows.

```json
{
  "pages": [
    {
      "blocks": [
        {
          "id": "4c1d8e20-6b3a-4f7e-9a25-1d0e7b3c9f01",
          "type": "text",
          "x": 15,
          "y": 15,
          "w": 180,
          "h": 14,
          "z": 1,
          "locked": false,
          "props": {
            "text": "Vorgänger und Nachfolger",
            "size": 20,
            "align": "left"
          }
        },
        {
          "id": "4c1d8e20-6b3a-4f7e-9a25-1d0e7b3c9f02",
          "type": "name",
          "x": 15,
          "y": 35,
          "w": 180,
          "h": 18,
          "z": 2,
          "locked": false,
          "props": {}
        },
        {
          "id": "4c1d8e20-6b3a-4f7e-9a25-1d0e7b3c9f03",
          "type": "nachbarzahlen",
          "x": 15,
          "y": 60,
          "w": 180,
          "h": 44,
          "z": 3,
          "locked": false,
          "props": {
            "count": 8,
            "columns": 2,
            "max": 1000,
            "kind": "one",
            "given": "middle",
            "edge": true,
            "seed": 7
          }
        }
      ]
    }
  ],
  "guides": {
    "x": [],
    "y": []
  },
  "grid": 0
}
```
