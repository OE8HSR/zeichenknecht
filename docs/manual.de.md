# Anleitung

[English](manual.md) · **Deutsch** · [Zurück zur Übersicht](../README.de.md)

Links gehst du fünf Schritte von oben nach unten durch: **Zeichnung, Blatt, Ebenen, Einrichten, Plotten**. Am Handy sind sie unten. Oben sind immer der Schalter **Motoren** und der rote Knopf **Stopp**.

- [Der erste Plot](#der-erste-plot)
- [Zeichnung](#zeichnung) · [Blatt](#blatt) · [Ebenen](#ebenen) · [Einrichten](#einrichten) · [Plotten](#plotten)
- [Mehrere Stifte](#mehrere-stifte)
- [Pause, Abbrechen, Stopp, Motoren](#pause-abbrechen-stopp-motoren)
- [Wenn etwas dazwischenkommt](#wenn-etwas-dazwischenkommt)
- [Handy und Tablet](#handy-und-tablet)

## Der erste Plot

Nimm Schmierpapier und bleib beim Plotter. Halte einen Finger bei **Stopp** bereit.

1. Räum alles aus dem Fahrweg. Steck das Netzteil des AxiDraw ein.
2. **Einstellungen:** Wähle dein Modell.
3. **Einrichten:** Schalte **Motoren** aus, schieb den Wagen von Hand ganz nach hinten links in die Ecke und drück „Wagen steht in der Ecke“.
4. Wähle unter „Von Hand fahren“ 10 mm. Der Pfeil rechts muss den Stifthalter nach rechts bewegen, der Pfeil unten nach vorne zu dir. **Stimmt das nicht, plotte nicht.**
5. Spann noch **keinen** Stift ein. Drück „Stift heben“ und „Stift senken“. Der Halter muss sich heben und senken.
6. Drück „Stift senken“, spann den Stift so ein, dass er das Papier gerade berührt, und verringere dann „Unten“ etwas. Mit „Stift heben“ muss er sich deutlich vom Papier lösen.
7. „Umriss abfahren“: Der gehobene Stift zeigt, wo das Bild hinkommt.
8. **Plotten.**

Für den ersten Versuch eignet sich das Beispiel `three-colors.svg` im Ordner `examples`.

## Zeichnung

![Zeichnung](images/de/drawing.webp)

Wähle eine SVG-Datei oder zieh sie auf die Seite. Sie bleibt auf dem Pi, bis du sie löschst.

- Gezeichnet werden nur Linien. Von gefüllten Flächen wird der Umriss gezeichnet.
- Text musst du vorher in Pfade umwandeln, in Inkscape mit „Pfad > Objekt in Pfad umwandeln“. Zeichenknecht sagt dir, wenn eine Datei Text enthält.
- Bilder (Fotos) in der SVG-Datei lassen sich nicht zeichnen.

Rechts siehst du jeden Weg. Mit ▶ spielst du den Plot als Simulation ab, die Zeit daneben ist die echte Dauer. Stell den Regler auf eine Stelle und drück „Ab hier plotten“, um mittendrin zu beginnen.

## Blatt

![Blatt](images/de/paper.webp)

Wähle das Format. Du siehst nur Formate, die in dein Modell passen. Das Bild zeigt, wie das Blatt in den Plotter gehört: Der rote Punkt ist die Ecke unter dem Stift, wenn der Wagen in seiner Ecke steht.

**Passt das Blatt nur quer, zum Beispiel A3 hoch in einen A3-Plotter, kommt die Oberkante nach links.** Auch das zeigt das Bild, Zeichenknecht dreht die Zeichnung von selbst.

**Mit „Blatt drehen“ legst du das Blatt so ein, wie du willst.** Jeder Druck dreht Blatt und Zeichnung zusammen weiter, die Zeichnung bleibt gleich groß. Der Pfeil im Bild zeigt, wohin ihre Oberkante kommt. Ein Blatt, das nur in einer Richtung in den Plotter passt, lässt sich nur umdrehen. Den Knopf gibt es auch neben der Zeichnung und unter „Einrichten“.

Darunter stellst du Rand, Größe, Lage und Drehung ein. „Wege sortieren“ spart Leerfahrten, „Lücken verbinden“ spart Stifthübe.

## Ebenen

![Ebenen](images/de/layers.webp)

Eine Ebene ist das, was ein Stift zeichnet. Wähle zu jeder Ebene den Stift. Ebenen mit demselben Stift laufen in einem Durchgang.

Ebenen entstehen auf drei Wegen:

- **Aus der Zeichnung.** Ebenen aus Inkscape werden übernommen, sonst zählt jede Linienfarbe als Ebene. Beginnt der Name mit einer Zahl („2-gold“), ist gleich Stift 2 gewählt.
- **Selbst eingekreist.** „Bereich einkreisen“, mit der Maus oder dem Finger um den Teil herumfahren, dann „Neue Ebene“. Das geht auch, wenn die Datei nur eine Ebene hat. Eine Linie wechselt immer als Ganzes. Der Papierkorb an der Ebene macht es rückgängig.
- **Alles zusammen.** Ein Stift zeichnet alles.

Name und Anzeigefarbe kannst du antippen und ändern. Das Auge blendet eine Ebene aus, sie wird dann nicht geplottet.

**1× bis 10×** stellt ein, wie oft die Ebene gezeichnet wird. Der Stift zeichnet zuerst die ganze Ebene und fängt dann von vorn an, genau über den ersten Linien. So kann die Tinte dazwischen antrocknen. Das hilft bei dünnen Stiften und rauem Papier. Beginne mit 2×. Beim Plotten siehst du, welche Runde läuft, zum Beispiel „Runde 2 von 3“. Pausieren, Abbrechen und Fortsetzen gehen in jeder Runde.

## Einrichten

![Einrichten](images/de/setup.webp)

- **Grundstellung:** Der Plotter hat keine Endschalter. Schieb den Wagen bei ausgeschalteten Motoren ganz nach hinten links in die Ecke und bestätige. Das ist nach jedem Start nötig und immer, wenn die Motoren aus waren.
- **Blatt einlegen**, dann „Umriss abfahren“.
- **Stift:** Höhe oben und unten. Jeder Stift behält seine eigenen Werte, unter „Name, Tempo, weitere Stifte“ auch sein eigenes Tempo.
- **Von Hand fahren:** 0,1 bis 50 mm, auch mit den Pfeiltasten.
- **Lage des Blatts:** Liegt das Blatt nicht genau in der Ecke, stell den Stift auf die Blattecke hinten links und drück „Hier ist die Blattecke“.

## Plotten

![Plotten](images/de/plot.webp)

Für jeden Stift gibt es eine Karte, in der Reihenfolge, in der du plotten solltest. **Sorgfältig, Normal, Schnell** ändern das Tempo. Am meisten Zeit kostet das Heben und Senken. Probier „Schnell“ zuerst auf Schmierpapier: Fehlen Linienanfänge, erhöhe unter „Genauer einstellen“ die Zeit zum Senken.

Während des Plots siehst du den Fortschritt, die Restzeit und was schon gezeichnet ist. Das Tempo lässt sich jederzeit ändern. Du darfst den Browser schließen, der Plot läuft auf dem Pi weiter.

## Mehrere Stifte

1. Spann Stift 1 ein und zeichne zuerst den **Nullpunkt**. Das ist ein kleines Kreuz am Blattrand.
2. Plotte Stift 1. Danach fährt der Wagen in die Ecke, die Motoren bleiben an. **Nicht am Wagen schieben.**
3. Drück beim nächsten Stift **Stift wechseln**. Spann ihn ein, drück **Nullpunkt anfahren**, stell ihn mit den Pfeilen (0,1 mm) genau aufs Kreuz, drück **Auf null setzen**, plotten. Das ist alles.
4. Nach dem letzten Stift gehen die Motoren von selbst aus. Das kannst du unter „Danach“ ändern.

![Stift wechseln](images/de/change-pen.webp)

**Das Kreuz ist null.** Genau darüber zeigt das Steuerkreuz 0 / 0. Der Nullpunkt bleibt, wie er ist, außer du setzt ihn neu, und gilt für alle Stifte dieser Zeichnung. Ein neues Blatt und eine andere Zeichnung beginnen ohne Korrektur. Sitzen deine Stifte immer genau gleich im Halter, drück einfach „Ohne Ausrichten plotten“. Mehr als 4 mm neben dem Kreuz wird nicht angenommen, ein Versehen kann die Zeichnung also nicht verschieben.

Für das nächste Blatt derselben Zeichnung: „Neues Blatt“ oder „Mit einem neuen Blatt von vorne beginnen“.

## Pause, Abbrechen, Stopp, Motoren

| Knopf | Was passiert |
|---|---|
| **Pause / Weiter** | Der Stift hebt ab. Du kannst von Hand fahren und den Stift tauschen, danach geht es genau dort weiter |
| **Abbrechen** | Der Stift hebt ab, der Wagen fährt in die Ecke. Du wählst: später weiter oder auf Anfang |
| **Stopp** (auch die Esc-Taste) | Alles hält sofort an. Der Fortschritt bleibt gespeichert |
| **Motoren aus** | Geht jederzeit, auch während eines Plots. Danach weiß der Plotter nicht mehr, wo er steht: vor dem Weiterplotten die Grundstellung neu setzen |

Nach „Abbrechen“ und „Stopp“ hast du die Wahl: **Weiter** an derselben Stelle, **Von vorne**, oder **Plot abbrechen**. Das verwirft den Fortschritt dieses Stifts, danach kannst du ihn neu starten. Blatt und Nullpunkt bleiben. Die Motoren halten, bis du sie ausschaltest. Bewegt sich eine Stunde nichts, gehen die Motoren von selbst aus. Die Zeit änderst du unter „Einstellungen“.

## Wenn etwas dazwischenkommt

- **Stromausfall:** Grundstellung neu setzen, dann „Weiter ab … %“.
- **Browser zu, WLAN weg:** Der Plot läuft weiter.
- **USB-Kabel abgezogen:** Der Plot hält an, der Fortschritt ist gespeichert. Einstecken, Grundstellung neu setzen, weiterplotten.
- **Einstellungen oder Ebenen geändert:** Weiterplotten geht nur mit den Einstellungen, mit denen begonnen wurde.
- **Pi ausschalten:** Menü **⋯** oben rechts, warten, bis die grüne LED ruhig ist, dann den Strom abschalten.

## Handy und Tablet

Öffne dieselbe Adresse. Die Seite erkennt den Bildschirm und ordnet sich passend an: Am Handy ist die Zeichnung oben und die Schritte sind unten, am quer gehaltenen Tablet sieht es aus wie am Computer. Für Finger sind die Knöpfe größer. Die Zeichnung vergrößerst du mit zwei Fingern.

Für den schnellen Zugriff leg die Seite auf den Startbildschirm: am iPhone und iPad mit „Teilen > Zum Home-Bildschirm“, bei Android im Menü des Browsers.

Du kannst die Seite auf mehreren Geräten gleichzeitig öffnen, alle zeigen denselben Stand.
