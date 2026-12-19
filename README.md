# mui-board

Open software for the **mui Board Gen 2**, the wooden smart-home panel with a Raspberry Pi
CM4 inside. It replaces the stock firmware with Raspberry Pi OS and connects the panel to
**Home Assistant**:

- 🗣 **Voice satellite** for HA Assist (speaker and microphone)
- 🎵 **Music Assistant player** (Sendspin)
- 👆 **Touch on the wood**: 24 gestures as HA events and device triggers
- 🏡 **A calm pixel house** on the 168×32 LED matrix: tap your way to the lights, shutters,
  heating and music of every room

> Not affiliated with mui Lab. Replacing the firmware is at your own risk and may void your
> warranty. Back up the stock eMMC first (step 2) and keep that image private: it holds
> your device's keys and your Wi-Fi password.

## Features

**On the house picture**

| What you see | Comes from |
|---|---|
| Sun, clouds, rain, snow, fog, stars and moon; clock and outside temperature | your weather entity, `sun.sun` |
| Lit windows for rooms with a light on | lights per area |
| Figures in the windows (and the front door, the sauna) when someone is there | occupancy / presence sensors per area |
| A robot vacuum on the lawn while it cleans (with a `!` on errors) | vacuum entity and its current-room sensor |
| Solar panels that light up one by one with the yield; tap them for the power now, today's kWh and a bar per hour | PV power sensor (e.g. evcc) and HA's statistics of it |
| The house battery with its charge and an arrow into it while charging, out of it while discharging; tap it for the numbers | battery sensors (e.g. evcc) |
| Up to two cars in the garage when they're home; a wallbox with a cable when one is plugged in, pulsing while it charges | device trackers, evcc loadpoint |
| The garage door, open, closed or moving; a flash on the closed door while a car charges behind it | garage `cover`, evcc |
| A bin by the shed from the evening before a pickup until noon | a waste collection calendar |
| A washing machine in the bin's spot while it runs, with the time left; its door blinks when it's done (a bin wins the spot) | the washer's operation state and remaining time (e.g. Home Connect) |
| A pet on the garage roof (cat, dog or fish; Easter bunny, Halloween pumpkin and Santa in season). Tap it to talk to the assistant | options |

**Tap your way in**

- **House → floor → room.** A floor shows its rooms, who is there, which light is on and
  where the robot is.
- **Room.** Tap the lamp, the shutter or the music to switch them (on/off, open/close,
  play/pause); long press for the details. Temperature, humidity and heating are shown too.
- **Lamps.** Every lamp of the room; tap switches one, long press dims it.
- **Shutter bar**, **heating** (target −/+, off/auto/manual/boost; a sauna asks twice),
  **music** (title, volume, skip), **garage door** (asks before it moves).
- **5-day forecast** (tap the sky), **bins** (tap the bin), the **house battery** and the **solar roof** (tap them).
- Swipe up goes back a step; after half a minute without touch the house comes back.

**Also**

- **Messages:** type a text in HA, press *Show message*; it stays until someone touches the wood.
- **Quiet hours:** the display is off (a touch or the assistant lights it for a moment).
- **Brightness** follows the room's light sensor.
- **Assistant states** on the display: a line while listening, dots while thinking.
- **Gestures:** tap, double/triple tap, long press and swipes, with 1–3 fingers. Each one
  can run a local action (assistant, volume, stop, brightness) and fires an HA event and
  device trigger.
- **Words in HA's language:** German or English (anything else falls back to English).
- **Everything comes from HA's areas.** Lights, shutters, thermostats, sensors and players
  are found per area automatically; options pages only hold what you change. New areas
  join the house picture by themselves.

## The display

Pictures from `scripts/render_screens.py` (a made-up house), as the LEDs show them.

![House by day](docs/screens/house.png)

| | |
|---|---|
| ![Floor](docs/screens/floor.png) | ![Room](docs/screens/room.png) |
| **A floor**: rooms, who is there, lights, the robot | **A room**: lamp, shutter, music, temperature, humidity, heating |
| ![Lamps](docs/screens/lamps.png) | ![Dimmer](docs/screens/dimmer.png) |
| **Lamps** of the room: tap switches one | **Dimmer**: long press a dimmable lamp |
| ![Heating](docs/screens/heat.png) | ![Music](docs/screens/media.png) |
| **Heating**: target and mode | **Music**: play/pause, skip, volume |
| ![Shutter](docs/screens/shutter.png) | ![Forecast](docs/screens/forecast.png) |
| **Shutter**: tap where it should stop | **Forecast**: tap the sky |
| ![Bins](docs/screens/bins.png) | ![Message](docs/screens/message.png) |
| **Bins** and their next pickup | **A message** sent from Home Assistant |
| ![Battery](docs/screens/battery.png) | ![Solar](docs/screens/solar.png) |
| **House battery**: tap it for its charge and power | **Solar**: tap the roof for today, hour by hour |
| ![House at night](docs/screens/house-night.png) | |
| **At night** | |

## What you need

- A mui Board Gen 2
- A CM4 carrier board with a BOOT switch and USB (e.g. Waveshare CM4-NANO-A) to flash the
  module's eMMC, and [`rpiboot`](https://github.com/raspberrypi/usbboot)
- A computer with `ssh`, `rsync`, `dtc` (device-tree compiler, `brew install dtc` /
  `apt install device-tree-compiler`) and Python 3.11+ (macOS or Linux)
- Home Assistant 2025.x or later; optional: Music Assistant, evcc, a robot vacuum integration

## Setup, step by step

### 1. Get the compute module out

Open the Board and take out the Raspberry Pi CM4. Put it on the carrier board, set BOOT
to on and connect the carrier to your computer by USB.

### 2. Back up the stock firmware

Expose the eMMC as a USB drive and copy all of it:

```bash
sudo rpiboot -d mass-storage-gadget64       # from the usbboot repo
sudo dd if=/dev/<the eMMC disk> of=mui-board-stock.img bs=4M status=progress
```

Keep `mui-board-stock.img` somewhere safe and private. Writing it back restores the stock
firmware.

### 3. Install Raspberry Pi OS

With the eMMC still showing up as a drive, use Raspberry Pi Imager:

- **OS:** Raspberry Pi OS Lite (64-bit)
- **Hostname:** e.g. `mui-board`; **user:** `pi` (the scripts expect it)
- **Wi-Fi:** your network; **SSH:** on, with your public key

Put the module back into the Board and power it up. After a minute it should answer:

```bash
ssh pi@mui-board.local
```

Give `pi` passwordless sudo if Imager didn't (the scripts use `sudo` over ssh).

### 4. Get this repo

```bash
git clone https://github.com/gerritb/mui-board.git && cd mui-board
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest                                 # no hardware needed
```

If your Board isn't `mui-board.local`, tell the scripts once:

```bash
echo 'MUI_HOST=pi@<hostname>.local' > .board.env
```

### 5. Hardware support (overlays and boot config)

```bash
./scripts/deploy.sh --boot
ssh pi@mui-board.local sudo reboot
```

This installs the device-tree overlays for touch and audio and appends the hardware section
to `/boot/firmware/config.txt` (a backup copy is made). Check that everything answers:

```bash
./scripts/deploy.sh && ssh pi@mui-board.local 'cd /opt/muiboard && sudo python3 tools/selftest.py --touch'
```

### 6. Voice satellite and music player

```bash
./scripts/install-voice.sh
ssh pi@mui-board.local sudo reboot
```

This installs PipeWire, [Linux Voice Assistant](https://github.com/OHF-Voice/linux-voice-assistant)
and the Sendspin player (`sendspin-cli`) as services. Then in Home Assistant:

- **Voice:** Settings → Devices & services shows a discovered **mui Board** (ESPHome). Add
  it and pick your assistant. The wake word is "Okay Nabu".
- **Music:** Music Assistant finds a **mui Board** player. If it asks for a pairing code:
  `ssh pi@mui-board.local 'sendspin-cli status --control-socket /run/sendspin-cli/control.sock | grep code'`

### 7. The panel service

`./scripts/deploy.sh` (already run in step 5) installs and starts `muiboard.service`:
gestures, the display and the API for Home Assistant (WebSocket on port 6056, announced
over mDNS). Run it again after every update of this repo.

### 8. The Home Assistant integration

**With HACS:** HACS → ⋮ → *Custom repositories* → add `https://github.com/gerritb/mui-board`
as type *Integration*, then download **mui Board** and restart Home Assistant.

**By hand:** copy `custom_components/mui_board` into your HA config folder
(`/config/custom_components/mui_board`) and restart Home Assistant.

It discovers the Board by itself (Settings → Devices & services → Discovered → **mui Board
Panel**), or add it by hand with the host name and port 6056.

Then put the **mui Board Panel** device into the area where the Board hangs. Its light sensor
and the like are taken from that room.

### 9. Fit it to your home

Open the integration's **Configure** menu. Everything starts from your HA areas, so most
homes need only the first page:

| Page | What it sets |
|---|---|
| **House on the display** | Which areas belong to the upper floor, the ground floor, the side wing and the garden; the weather entity; the waste calendar; the pet; seasons on/off |
| **Lamps per room** | The lamps a room switches (add smart plugs, take out lamps) |
| **Thermostats / Thermometers / Humidity / Presence / Music per room** | Which entity each room uses (pre-filled from its area) |
| **Vacuum robot** | The robot, its current-room sensor and which area each of its rooms is |
| **Cars and wallbox** | Up to two cars (tracker, evcc vehicle, sleek or boxy) and the wallbox sensors |
| **Solar and house battery** | PV power and its full scale, battery charge and power |
| **Washing machine** | Its operation state and time left (found by name) |
| **Display** | Quiet hours and the light sensor |
| **Gestures** | What the Board does itself for each gesture |

Changes show up on the Board right away.

## Home Assistant entities

On the device **mui Board Panel**:

- `event.…_gesture`: every gesture, with `x`, `y` and the local action
- Device triggers for all 24 gestures ("2-finger swipe up" ...) for automations
- `number.…_display_brightness` (how bright in daylight) and `number.…_volume`
- `text.…_message` and `button.…_show_message`: a message on the display

Example: show a message from an automation (your entity IDs may carry the area name):

```yaml
- action: text.set_value
  target: {entity_id: text.mui_board_panel_message}
  data: {value: "Dinner is ready!"}
- action: button.press
  target: {entity_id: button.mui_board_panel_show_message}
```

## Repository layout

```
muiboard/          the Board service: display, touch, gestures, pictures (scene.py),
                   navigation (ui.py), words per language (i18n.py), API (service.py)
custom_components/ the Home Assistant integration
os/                boot config and overlays, PipeWire, Sendspin and systemd files
scripts/           deploy.sh [--boot], install-voice.sh, gen_ha_strings.py, render_screens.py,
                   render_icon.py
docs/screens/      the pictures in this README
tools/             tests and checks to run on the Board
```

## Development

```bash
.venv/bin/pytest                                     # everything without hardware
./scripts/deploy.sh                                  # push the Board service and restart it
ssh pi@mui-board.local 'journalctl -u muiboard -f'   # gestures, states, messages
.venv/bin/python scripts/gen_ha_strings.py           # after changing options or labels
.venv/bin/python scripts/render_screens.py           # after changing the pictures
.venv/bin/python scripts/render_icon.py              # the integration's icon (brand/)
```

On the Board:

```bash
cd /opt/muiboard
sudo python3 -m muiboard.display "hello"     # text on the wood (stop muiboard.service first)
sudo python3 tools/touchpaint.py 30          # finger painting for 30 s
sudo python3 tools/gesturecheck.py           # guided gesture check
```

Don't add commands to the display MCU or the EC beyond those in `muiboard/display.py` and
`muiboard/ec.py`: some of theirs write the device's identity.

## License

MIT, see [LICENSE](LICENSE). "mui" and "mui Board" are trademarks of mui Lab; this project is not affiliated with them.
