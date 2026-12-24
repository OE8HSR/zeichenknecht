# Zeichenknecht

[English](README.md) · **Deutsch**

Steuere einen AxiDraw-Stiftplotter mit jedem Browser in deinem Heimnetz. Zeichenknecht läuft auf einem Raspberry Pi neben dem Plotter: SVG-Datei hochladen, Blatt und Stifte wählen, „Plotten“ drücken, Browser schließen. Der Plot läuft auf dem Pi weiter. Der Knecht zeichnet, während du etwas anderes machst.

![Zeichenknecht während eines Plots](docs/images/de/plotting.webp)

## Was es kann

- **Mehrere Stifte und Ebenen.** Ebenen aus Inkscape oder die Farben der Linien werden zu Stiften. Du kannst auch einen Teil der Zeichnung einkreisen und ihm einen eigenen Stift geben. Ein Passkreuz hilft, den nächsten Stift auf 0,1 mm auszurichten.
- **Alles vorher sehen.** Vorschau aller Wege, Simulation mit der echten Dauer und ein Bild, wie das Blatt in den Plotter gehört.
- **Anhalten und weitermachen.** Pause, Stift tauschen, weiter. Nach einem Stopp oder Stromausfall geht es bei derselben Linie weiter.
- **Ebenen mehrmals zeichnen.** Für dünne Stifte und raues Papier: Die ganze Ebene wird gezeichnet und dann genau darüber wiederholt, 1- bis 10-mal.
- **Computer, Tablet und Handy.** Die Seite erkennt Bildschirmgröße und Fingerbedienung und ordnet sich passend an. Hell und dunkel.
- **Deutsch und Englisch.** Jede weitere Sprache ist eine Textdatei.
- **Ruhiger Lauf.** Die Motorsteuerung ist ein eigener Prozess mit hoher Priorität. Hochladen oder Berechnen stört den Plot nicht.
- **Keine Cloud.** Nur Python und numpy. Kein Konto, im Betrieb kein Internet nötig.

| Handy | Tablet, dunkel |
|---|---|
| <img src="docs/images/de/phone.webp" width="230" alt="Zeichenknecht am Handy"> | <img src="docs/images/tablet-dark.webp" width="560" alt="Zeichenknecht am Tablet, dunkel"> |

## Auf dem Raspberry Pi installieren

```bash
git clone https://github.com/OE8HSR/zeichenknecht.git
cd zeichenknecht
./install.sh
```

Danach `http://raspberrypi.local` öffnen (oder den Namen, den du deinem Pi gegeben hast). Alle Schritte ab der leeren SD-Karte: **[Installation](docs/install.de.md)**. So bedienst du es: **[Anleitung](docs/manual.de.md)**.

## Ohne Plotter ausprobieren

Auf jedem Mac oder Linux-Computer mit Python 3.9 oder neuer:

```bash
python3 -m venv .venv && .venv/bin/pip install numpy
./demo.sh
```

Das startet Zeichenknecht mit einem nachgebauten AxiDraw unter <http://localhost:8000> und lädt die Beispielzeichnungen. Mit `./demo.sh 8000 20` läuft alles 20-mal so schnell.

## Bitte vorher lesen

- **Es gibt keine Anmeldung.** Jeder in deinem Netz kann die Seite öffnen und den Plotter bewegen. Nur im Heimnetz verwenden und nie aus dem Internet erreichbar machen.
- **Getestete Geräte:** bisher ein AxiDraw V3/A3 mit normalem Stiftheber an einem Raspberry Pi 3.
- **Nicht am echten Gerät getestet:** alle anderen Modelle und der bürstenlose Stiftheber. Ihre Fahrbereiche stammen aus den Angaben des Herstellers und sind mit einem nachgebauten Plotter getestet. Bitte mit Schmierpapier und ohne Stift beginnen, wie in der [Anleitung](docs/manual.de.md#der-erste-plot) beschrieben.
- Der Plotter hat keine Endschalter. Er weiß nur, wo er steht, weil du den Wagen zuerst in die Ecke schiebst.

## Aufbau

![Aufbau](docs/images/de/architecture.svg)

| Datei | Aufgabe |
|---|---|
| `zeichenknecht/web.py` | Webseite, Hochladen, Einstellungen. Darf jederzeit neu starten, ohne den Plot zu stören |
| `zeichenknecht/planner.py`, `svgread.py` | Machen aus einer SVG-Datei einen fertigen Fahrplan mit Tempo für jede Linie |
| `zeichenknecht/motor.py` | Spricht mit dem Plotter und fährt den Plan ab |
| `zeichenknecht/static/` | Die Seite selbst, einfaches JavaScript ohne Framework |
| `zeichenknecht/static/locales/` | Alle Texte, eine Datei je Sprache |

### Tests

```bash
.venv/bin/pip install -r tests/requirements.txt
.venv/bin/python tests/run.py
```

Die Tests plotten auf einer nachgebauten Steuerplatine und vergleichen das Ergebnis mit der SVG-Datei: auf 0,12 mm genau, auch nach Pausen, Abstürzen und Stromausfällen, für jedes Modell. Auf GitHub wird Zeichenknecht zusätzlich wirklich auf Ubuntu und Debian installiert.

### Weitere Sprache

1. `zeichenknecht/static/locales/en.json` zum Beispiel als `fr.json` kopieren und die Texte übersetzen.
2. `fr` bei `LANGUAGES` in `zeichenknecht/config.py` ergänzen und `fr: "fr-FR"` bei `LANGUAGE_TAG` in `zeichenknecht/static/core.js`.
3. `"language.fr": "Français"` in allen Sprachdateien ergänzen.
4. `tests/run.py texts` meldet, wenn etwas fehlt.

## Andere Programme

[saxi](https://github.com/nornagon/saxi) ist ein weiterer guter Weg, einen AxiDraw vom Browser aus zu steuern. Ist es installiert, kann Zeichenknecht ihm den Plotter über das Menü übergeben, siehe [Installation](docs/install.de.md#saxi-als-zweites-programm).

## Hinweise

- **Mit KI geschrieben.** Programm, Tests und Anleitungen wurden mit einer KI geschrieben (Claude von Anthropic). Es kann Fehler geben, die noch niemand bemerkt hat.
- **Auf eigene Gefahr.** Es gibt keine Garantie und keine Haftung, zum Beispiel für Schäden an Plotter, Stiften, Papier oder anderen Dingen. Die Einzelheiten stehen in der [Lizenz](LICENSE).
- **In der Nähe bleiben.** Lass den Plotter nicht unbeaufsichtigt laufen und halte Finger, Haare und Kabel vom bewegten Arm fern. Im Notfall den Stecker des Plotters ziehen.
- **Nicht vom Hersteller.** Zeichenknecht ist ein unabhängiges, privates Projekt. Es wird vom Hersteller des AxiDraw weder gemacht noch geprüft oder unterstützt. AxiDraw ist eine Marke ihres Inhabers. Bitte wende dich bei Problemen mit Zeichenknecht nicht an den Hersteller.
- **Kein Anspruch auf Hilfe.** Das ist ein Hobbyprojekt. Fehlermeldungen sind unter Issues willkommen, aber es gibt vielleicht nicht immer eine Antwort oder eine Lösung.

## Lizenz

[MIT](LICENSE)
