# Installation

[English](install.md) · **Deutsch** · [Zurück zur Übersicht](../README.de.md)

Du brauchst:

- einen AxiDraw mit seinem eigenen Netzteil (USB allein bewegt die Motoren nicht)
- einen Raspberry Pi 3 oder neuer mit Netzteil und einer SD-Karte mit mindestens 8 GB
- ein USB-Kabel vom Pi zum AxiDraw
- einen Computer, um die SD-Karte vorzubereiten

Das Skript ändert nur, was [unten](#was-das-skript-einrichtet) steht, und lässt sich rückgängig machen.

## 1. SD-Karte vorbereiten

Läuft dein Pi schon mit Raspberry Pi OS 11 oder neuer, geh zu Schritt 2.

1. Installiere den [Raspberry Pi Imager](https://www.raspberrypi.com/software/) auf deinem Computer und starte ihn.
2. Wähle deinen Pi, dann **Raspberry Pi OS Lite (64-bit)** und deine SD-Karte.
3. Bearbeite die Einstellungen, wenn du gefragt wirst:
   - Hostname, zum Beispiel `plotter`. Die Seite ist dann unter `http://plotter.local`
   - Benutzername und Passwort
   - dein WLAN, falls der Pi nicht am Kabel hängt
   - unter „Dienste“: **SSH aktivieren** mit Passwort
4. Schreib die Karte, steck sie in den Pi, schalte ihn ein und warte etwa zwei Minuten.

## 2. Mit dem Pi verbinden

Öffne ein Terminal (Windows: „PowerShell“) und setze deinen Benutzernamen und Hostnamen ein:

```bash
ssh BENUTZER@plotter.local
```

Bestätige die Frage mit `yes` und gib das Passwort ein. Beim Tippen siehst du nichts.

## 3. Zeichenknecht installieren

```bash
sudo apt-get update && sudo apt-get install -y git
```

```bash
git clone https://github.com/OE8HSR/zeichenknecht.git
```

```bash
cd zeichenknecht && ./install.sh
```

Am Ende zeigt das Skript die Adresse der Seite, zum Beispiel:

```
Zeichenknecht is running. Open one of these addresses in a browser in your home network:
  http://plotter.local
  http://192.0.2.10
```

Funktioniert der Name nicht (manche Android-Handys und Router), nimm die Adresse mit den Zahlen.

## 4. Erster Start

1. Verbinde den AxiDraw per USB mit dem Pi und steck sein Netzteil ein.
2. Öffne die Seite. Oben links sollte „Grundstellung fehlt“ stehen. Das ist beim ersten Start richtig: Der Plotter ist verbunden, weiß aber noch nicht, wo er steht. Steht dort „Plotter nicht verbunden“, prüfe das USB-Kabel.
3. Zeichenknecht fragt nach deinem **Modell**. Wähle es unter **Einstellungen**, davon hängt der Fahrbereich ab.
4. Weiter geht es mit [dem ersten Plot](manual.de.md#der-erste-plot).

![Einstellungen](images/de/settings.webp)

## Möglichkeiten

| Befehl | Ergebnis |
|---|---|
| `./install.sh` | Seite auf Port 80, Adresse ohne Zahl am Ende |
| `./install.sh --port 8000` | Seite auf einem anderen Port, hier `http://plotter.local:8000` |
| `./install.sh --saxi /usr/bin/saxi` | Nimmt saxi ins Menü auf, siehe unten |
| `./uninstall.sh` | Entfernt die Dienste, behält deine Zeichnungen |

Beim Aktualisieren bleiben Zeichnungen und Einstellungen erhalten. Gib denselben `--port` an wie beim ersten Mal:

```bash
cd ~/zeichenknecht && git pull && ./install.sh
```

Während eines Plots verweigern die Skripte das Installieren, Aktualisieren und Entfernen.

## saxi als zweites Programm

Ist [saxi](https://github.com/nornagon/saxi) schon installiert, kann Zeichenknecht dorthin umschalten: Menü **⋯**, „Zu saxi wechseln“. Es kann immer nur ein Programm den Plotter steuern, deshalb gibt Zeichenknecht ihn frei, solange saxi auf Port 8080 läuft. Danach die Grundstellung neu setzen.

```bash
./install.sh --saxi "$(command -v saxi)"
```

Startet saxi bei dir schon von selbst, schalte das vorher ab, sonst wollen beide den Plotter.

## Was das Skript einrichtet

- das Paket `python3-numpy`, falls es fehlt
- die Dienste `zeichenknecht-motor` und `zeichenknecht-web`, die mit dem Pi starten und unter deinem Benutzer laufen, nicht als root
- die Datei `/etc/sudoers.d/zeichenknecht`, damit die Seite den Pi ausschalten und neu starten darf (und zu saxi umschalten), sonst nichts
- den Ordner `~/zeichenknecht-data` für Zeichnungen und Einstellungen

## Wenn etwas nicht geht

| Problem | Lösung |
|---|---|
| Die Seite öffnet sich nicht | Nimm die Adresse mit den Zahlen. Ist dein Handy oder Computer im selben Netz, nicht im Gastnetz? |
| „another program is using port 80“ | Auf dem Pi läuft schon ein Webserver. Nimm `./install.sh --port 8000` |
| „Plotter nicht verbunden“ | USB-Kabel prüfen. Andere Programme schließen, die den Plotter benutzen (saxi, Inkscape) |
| „Der Plotter hat keinen Motorstrom“, oder nichts bewegt sich | Netzteil des AxiDraw einstecken |
| Die Firmware ist zu alt | Firmware des AxiDraw mit den Werkzeugen des Herstellers aktualisieren (nötig: 2.6.2 oder neuer) |

Was die Programme melden:

```bash
journalctl -u zeichenknecht-motor -u zeichenknecht-web -n 50
```
