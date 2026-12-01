# Blocks

Each page lists one block type's props, generated from the sheet's schema by `frontend/okf.mjs`. Do not edit them by hand: run `mise run schema`.

* [text](text.md): The text box's words and look.

* [shape](shape.md): The shape's form, fill and border, and the text it may hold: every field of a text block may stand here too.

* [ruling](ruling.md): The Lineatur's kind and colour, and the words it may show on its rows.

* [name](name.md): The line the pupil writes their name (and date, class) on.

* [points](points.md): A box the teacher writes the points scored in, beside the most there are.

* [symbol](symbol.md): Which symbol (a pictogram such as a pencil or scissors) the block shows, scaled to the box.

* [image](image.md): Which uploaded picture the block shows, and how it is cropped.

* [maths](maths.md): The maths block's limits, layout and exercises.

* [table](table.md): The table's text, layout and lines.

* [suchsel](suchsel.md): The word search's settings: the grid, the words and how they run.

* [zahlenmauer](zahlenmauer.md): The wall block's settings: the stones, the walls and the numbers shown.

* [rechendreieck](rechendreieck.md): The calculation triangles (Rechendreiecke) and which of their fields are given.

* [zahlenhaus](zahlenhaus.md): The number houses (Zahlenhäuser): a roof number and floors of two boxes that add up to it, and which boxes are given.

* [zahlenkette](zahlenkette.md): The number chains (Zahlenketten): rings in a row, each step adding or taking away the same number, and which rings are given.

* [pfeilbild](pfeilbild.md): The arrow pictures (Pfeilbilder): boxes joined by arrows, each arrow labelled with an operator, and which boxes and operators are given.

* [operatorfeld](operatorfeld.md): The operator fields (Operatorfelder): number boxes joined by operators, in a ring or around a centre, and which numbers and operators are given.

* [rechenrad](rechenrad.md): The calculation wheels (Rechenräder): a centre with an operator and a number, and rings of segments where each ring's number worked with the centre gives the next ring's, and which ring or boxes are empty.

* [rechentabelle](rechentabelle.md): The calculation tables (Plus-, Minus-, Mal- and Geteilt-Tabellen): row values down the left, column values along the top, the operator in the corner, and each result cell the row value worked with the column value; which values and cells are given.

* [magischesquadrat](magischesquadrat.md): The magic squares (Magische Quadrate): 3×3 or 5×5 squares where every row, column and both diagonals have the same sum, the Zielzahl; which cells are given, and optionally the Zielzahl above.

* [malquadrat](malquadrat.md): The Malquadrate (Einmaleins-Rätsel): row numbers down the left, column numbers along the top, the products (or sums) inside, the sum of each row and column outside and the total in the corner; which numbers are given.

* [zerlegungsfeld](zerlegungsfeld.md): The Zerlegungsfelder (Zehnerübergang in zwei Schritten): each task a + b with the split of b into the part to the full ten and the rest, then the two steps; which boxes are given.

* [halbschriftlich](halbschriftlich.md): The Halbschriftlich tasks (semi-written addition and subtraction): each task a + b = r and its steps place by place, the highest place first; Karo or plain, place letters, tint, signs of the steps for the pupils.

* [zehnerfeld](zehnerfeld.md): The Zehnerfeld tasks: Plus and Minus on a Zehnerfeld, Zwanzigerfeld or Hunderterfeld of dots, the task line under each field; Aufgabentyp, Zahlenraum, Zehnerübergang, Trennlinien, Farben, dots set by hand.

* [stellenwertbild](stellenwertbild.md): The Stellenwert-Bild tasks: pictures of Hunderterplatten, Zehnerstangen and Einerwürfel with the number to write, or the number with the picture to draw; Zahlenraum, Aufgabentyp, Stellenwerttafel, Stellen mit 0, Bündeln, the numbers typed in.

* [zahlzerlegung](zahlzerlegung.md): The Zahlzerlegung tasks: numbers split into place values (348 = 300 + 40 + 8) or put together from them, in place order, out of order, with H Z E letters, with a gap, with zeros or bundled; Zahlenraum, Aufgabentyp, the numbers typed in.

* [nachbarzahlen](nachbarzahlen.md): The Nachbarzahlen: tables of left neighbour, number and right neighbour, one row per task: Vorgänger and Nachfolger, Nachbarzehner or Nachbarhunderter, the number or a neighbour given, with crossings (399, 400) and full tens on request.

* [stellenwerttafel](stellenwerttafel.md): The Stellenwerttafel tasks: tables of Plättchen (dots) in the columns of H, Z and E (or T, H, Z and E) with the number to write, the number with the dots to lay, or one dot to move to another column with every number that makes; Zahlenraum, Aufgabentyp, Plättchen, Leere Stellen, the numbers typed in.

* [zahlenstrahl](zahlenstrahl.md): The number line (Zahlenstrahl): its range, ticks and the tasks on it.

* [hunderterfeld](hunderterfeld.md): The hundred square (Hunderterfeld or Hundertertafel) and what the pupil fills in.

* [uhr](uhr.md): The clock faces, their times and the task: read the time or draw the hands.

* [selbstkontrolle](selbstkontrolle.md): The self-check (Selbstkontrolle): a key that tells the pupil whether the answers of the linked blocks are right.

* [textaufgabe](textaufgabe.md): Word problems (Textaufgaben): a story, a question, a Rechnung on squared paper and an Antwort line.

* [geobrett](geobrett.md): The geoboard (Geobrett): nails, rubber bands and the geometry task the pupil solves.

* [formula](formula.md): A formula of fractions, mixed numbers, powers and roots, set in the sheet's font.

* [karofeld](karofeld.md): A free squared grid: one digit or sign to a square, for Kopfrechnen, Rechenwege and geometry.

* [diagramm](diagramm.md): A chart (Diagramm) of bars, columns or a pie, drawn from a few values.

* [loesungsfeld](loesungsfeld.md): A blank the pupil writes in.
