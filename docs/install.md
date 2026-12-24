# Installation

**English** · [Deutsch](install.de.md) · [Back to the overview](../README.md)

You need:

- an AxiDraw with its own power supply (USB alone does not move the motors)
- a Raspberry Pi 3 or newer with its power supply and an SD card with at least 8 GB
- a USB cable from the Pi to the AxiDraw
- a computer to prepare the SD card

The script changes only what is listed [below](#what-the-script-sets-up), and it can be undone.

## 1. Prepare the SD card

If your Pi is already running with Raspberry Pi OS 11 or newer, go to step 2.

1. Install the [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on your computer and start it.
2. Choose your Pi, then **Raspberry Pi OS Lite (64-bit)** and your SD card.
3. Edit the settings when asked:
   - Hostname, for example `plotter`. The page will then be at `http://plotter.local`
   - User name and password
   - Your Wi-Fi, unless the Pi is connected by cable
   - Under "Services": **enable SSH** with password
4. Write the card, put it into the Pi, switch the Pi on and wait about two minutes.

## 2. Connect to the Pi

Open a terminal (Windows: "PowerShell") and use your user name and host name:

```bash
ssh USER@plotter.local
```

Confirm the question with `yes` and enter the password. You do not see anything while typing it.

## 3. Install Zeichenknecht

```bash
sudo apt-get update && sudo apt-get install -y git
```

```bash
git clone https://github.com/OE8HSR/zeichenknecht.git
```

```bash
cd zeichenknecht && ./install.sh
```

At the end the script shows the address of the page, for example:

```
Zeichenknecht is running. Open one of these addresses in a browser in your home network:
  http://plotter.local
  http://192.0.2.10
```

If the name does not work (some Android phones and routers), use the address with the numbers.

## 4. First start

1. Connect the AxiDraw to the Pi by USB and plug in its power supply.
2. Open the page. At the top left it should say "Home position missing". That is right for the first start: the plotter is connected but does not know yet where it is. If it says "Plotter not connected", check the USB cable.
3. Zeichenknecht asks for your **model**. Choose it under **Settings**, the size of the travel depends on it.
4. Go on with [the first plot](manual.md#the-first-plot).

![Settings](images/en/settings.webp)

## Options

| Command | Result |
|---|---|
| `./install.sh` | Page on port 80, address without a number at the end |
| `./install.sh --port 8000` | Page on another port, here `http://plotter.local:8000` |
| `./install.sh --saxi /usr/bin/saxi` | Adds saxi to the menu, see below |
| `./uninstall.sh` | Removes the services, keeps your drawings |

An update keeps drawings and settings. Give the same `--port` as the first time:

```bash
cd ~/zeichenknecht && git pull && ./install.sh
```

Installing, updating and removing are refused while a plot is running.

## saxi as a second program

If [saxi](https://github.com/nornagon/saxi) is already installed, Zeichenknecht can switch to it: menu **⋯**, "Switch to saxi". Only one program can control the plotter at a time, so Zeichenknecht lets go of it as long as saxi is running at port 8080. Set the home position again afterwards.

```bash
./install.sh --saxi "$(command -v saxi)"
```

If saxi has been set up to start by itself, switch that off first, otherwise both want the plotter.

## What the script sets up

- the package `python3-numpy`, if it is missing
- the services `zeichenknecht-motor` and `zeichenknecht-web`, which start together with the Pi and run as your user, not as root
- the file `/etc/sudoers.d/zeichenknecht`, so that the page may shut down and restart the Pi (and switch to saxi), nothing else
- the folder `~/zeichenknecht-data` for drawings and settings

## If something does not work

| Problem | Solution |
|---|---|
| The page does not open | Try the address with the numbers. Is your phone or computer in the same network, not in the guest network? |
| "another program is using port 80" | A web server is already running on the Pi. Use `./install.sh --port 8000` |
| "Plotter not connected" | Check the USB cable. Close other programs that use the plotter (saxi, Inkscape) |
| "The plotter has no motor power" or nothing moves | Plug in the power supply of the AxiDraw |
| "firmware is too old" | Update the firmware of the AxiDraw with the tools of the manufacturer (2.6.2 or newer is needed) |

What the programs report:

```bash
journalctl -u zeichenknecht-motor -u zeichenknecht-web -n 50
```
