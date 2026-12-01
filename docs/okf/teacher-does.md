---
type: Explanation
title: What the teacher does herself
description: What the teacher does herself, such as printing, PDFs, PowerPoint and Word files, the answer key, variants and locked blocks.
tags: [editor, print, pdf, answers, variants, locked]
covers: [text, selbstkontrolle, stellenwertbild, stellenwerttafel, zahlzerlegung, nachbarzahlen]
generated: { by: "human:pgoell", at: 2026-12-01T15:45:13Z }
---

# What the teacher does herself

Claude makes and changes sheets. Claude never prints and never downloads a PDF, a PowerPoint or a Word file. When the teacher needs one of these, tell her which button to press.

## Print and PDF

The teacher prints the sheet herself.

The button "Herunterladen" saves the sheet as a PDF at once. The plain PDF has no answers.

The arrow beside it, "Weitere Formate und Optionen", opens the download window. It shows a preview on the left and the choices on the right: "Format" (PDF, Word or PowerPoint), "Varianten" 1 to 4, "Buchstabe auf jedem Blatt", "Mit Lösungen" and "Dateiname". Its button "Herunterladen" saves what the preview shows. With "Mit Lösungen" on, the file holds the answers and its name ends in " Lösungen".

Word (.docx) and PowerPoint (.pptx): the window says "In Word und PowerPoint bleibt Text bearbeitbar. Aufgaben und Tabellen werden Bilder." There a plain text is a text box the teacher can type in, and every other block is a picture she can move, size and delete. A text box keeps the sheet's look only where its font (Andika, Fibel Nord or Fibel Sued) is installed on her computer.

## The answers on screen

The switch "Lösungen zeigen" in the bar shows the answers on the sheet. It changes only what the screen shows: a download has the answers only when "Mit Lösungen" is on in the download window. Switch it off to hide them.

The answers show: maths results, filled gaps, Zahlenmauer and Rechendreieck numbers (in red), Zahlenstrahl boxes, Uhr times, Suchsel words ringed and table cells. A text gap shows its word. A pupil sees a line there. A Textaufgabe fills a blank Frage, Rechnung or Antwort in red.

## Varianten

In the download window ("Weitere Formate und Optionen", the arrow beside "Herunterladen") the teacher picks under "Varianten" how many variants the PDF holds, letters A to D, so neighbours cannot copy. Only a PDF comes in variants. The answers carry the letter: "Die Lösungen tragen den Buchstaben immer." Nothing is stored.

Variant A is the stored sheet. Letters B to D draw new content from each block's own seed and the letter. The same letter gives the same content on every run.

* Changes: maths (new exercises), suchsel, zahlenmauer, zahlenhaus, zahlenkette, pfeilbild, operatorfeld, rechenrad, rechentabelle, magischesquadrat, malquadrat, zerlegungsfeld, halbschriftlich, zehnerfeld, stellenwertbild, stellenwerttafel, zahlzerlegung, nachbarzahlen, textaufgabe, rechendreieck, zahlenstrahl, hunderterfeld, uhr, selbstkontrolle (their seed), text and shape (mix, bank, holeSeed), and table (bank).
* Stays: a block without a seed prints the same on every letter. Give every block that should change a whole-number seed: `seed` on the seeded blocks; `mix`, `bank` or `holeSeed` on a text or shape; `bank` on a table.
* Numbers the teacher typed into stones or fields (`typed`) and operators typed onto a Pfeilbild's arrows (`typedOps`) are dropped in B to D. A Zehnerfeld drops its typed numbers too, and the dots set by hand (`marks`) stay. A Stellenwert-Bild and a Stellenwerttafel drop their typed numbers in B to D. A Zahlzerlegung drops its typed numbers in B to D. A Textaufgabe drops the four parts the teacher wrote (`written`).

If a variant cannot fill a maths block, the dialog names the block and its page and asks for a new roll, looser limits or fewer variants. Then give that block a new seed with `update_block`, loosen its limits, or tell the teacher to print fewer variants.

## Locked blocks

A block with `locked: true` belongs to the teacher. The tools refuse to move, change or delete it ([the text](tools/errors-and-limits.md)). Leave it where it is. Work around it on the rest of the sheet.

See [text](blocks/text.md) and [selbstkontrolle](blocks/selbstkontrolle.md) for the blocks that carry answers and seeds.
