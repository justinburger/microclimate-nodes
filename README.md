# Microclimate Field Nodes

Battery-powered LoRa sensor nodes for comparing the microclimates around a farm: greenhouses, open ground, under trees, in the soil and in the wind. Four kinds of node share one board, one pair of AA cells, one 22-byte packet, one gateway and one server, so any mix of them reports to the same place.

Each node is a printed ASA enclosure that clamps to a post and is designed to run for years on two lithium AA cells. This repository holds everything needed to build them: the enclosure CAD, the print files' recipe, the node and gateway firmware, and the service that receives and stores the data.

<table>
  <tr>
    <td align="center"><img src="docs/img/node.png" width="250" alt="Weather node: rain funnel on top, light tower, sloped electronics pod, louvred radiation shield underneath"></td>
    <td align="center"><img src="docs/img/th-post.png" width="192" alt="Temperature and humidity node: round pod with a cone roof over a louvred radiation shield"></td>
    <td align="center"><img src="docs/img/soil-post.png" width="178" alt="Soil node on a stake, three sensor cables running down"></td>
    <td align="center"><img src="docs/img/wind-post.png" width="196" alt="Wind node on a stake: three cone cups turning over the round pod"></td>
  </tr>
  <tr>
    <td align="center"><a href="#weather-node">Weather node</a></td>
    <td align="center"><a href="#temperature-and-humidity-node">Temperature and humidity node</a></td>
    <td align="center"><a href="#soil-node">Soil node</a></td>
    <td align="center"><a href="#wind-speed-node">Wind node</a></td>
  </tr>
</table>

| | Weather node | Temperature and humidity node | Soil node | Wind node |
|---|---|---|---|---|
| **Measures** | Air temperature, humidity, sunlight, rain and sprinklers | Air temperature and humidity | Soil water tension at two depths, soil temperature | Mean wind speed and a three-second gust |
| **With** | SHT41, VEML7700, a printed tipping bucket read by a Hall switch | SHT41 | Two Irrometer Watermark 200SS sensors and a thermistor probe | A printed three-cup rotor read by a reed switch |
| **Mounts** | On a post | On a stake or a wooden post, or hung from above | On a post, sensors buried | On a post |
| **Prints as** | Plates 2 and 3: 12.5 h, 302 g | Plate 6 or 7: 7.0 h, 157 g | Plate 8: 4.2 h, 111 g | Plates 9 and 10: 4.8 h, 117 g |
| **Costs about** | $44 | $34 | $125 with two sensors, $79 with one | $30 |

> [!IMPORTANT]
> **Status on 12 Dec 2026: the gateway and the first node are reporting; the rest is designed and sliced.** The gateway has been on WiFi since 9 Dec 2026. The first node, a temperature and humidity node, has reported every five minutes since the evening of 12 Dec 2026, on its battery; put outdoors that night, it settled within about 1 °F of the farm's weather stations in 45 minutes. The four nodes and the gateway box are drawn, checked in CAD and sliced into twelve print plates with no supports. All four node firmware builds and the gateway firmware compile. The receive side passes its 49 tests and runs on Hermes, where a dashboard reads it. Printing of the weather node started on 29 Nov 2026: the first plate printed cleanly; the first try at plate 3 lifted a corner of the lid, and the plate was changed for it (see [Slice the plates](#slice-the-plates)). The other three nodes were added on 5 Dec 2026. See [What is not proven yet](#what-is-not-proven-yet).

## Shared by every node

| | |
|---|---|
| **Board** | Heltec Mesh Node T114 (nRF52840 + SX1262), bare, no display |
| **Radio** | LoRa at 918.0 MHz, every node straight to one gateway (a star, not a mesh) |
| **Power** | 2 x Energizer Ultimate Lithium AA through a diode; about 0.8 mAh a day by estimate for the weather node |
| **Reporting** | One 22-byte packet every 5 minutes; the weather node reports every minute while its bucket is tipping |
| **Enclosure** | White ASA, printed without supports, closed from below by a lid on four screws, clamped to a stake or a T-post with two hose clamps |
| **Receive side** | One gateway on a pole, one ingest service, calibration applied on the server |

## How it works

```mermaid
flowchart TD
    N["Field nodes<br/>Heltec T114, 2 x AA"]
    G["Gateway<br/>Heltec LoRa 32 V3"]
    H["Ingest on Hermes<br/>SQLite"]
    D["Grafana<br/>on Sentinel"]
    N -- "LoRa" --> G
    G -- "WiFi" --> H
    H -- "metrics" --> D
```

A node wakes, reads its sensors, sends one 22-byte packet at 918.0 MHz and goes back to sleep. The gateway listens all the time and forwards every packet over WiFi (an HTTP POST) to the ingest service, which checks it, stores the raw values and applies calibration when the data is read. A metrics exporter, Prometheus and the Grafana dashboard ("Microclimate field nodes") live with the rest of the farm's monitoring, outside this repository.

Nodes send raw sensor values and a running count of bucket tips. Calibration lives on the server, so correcting a node re-scales its whole history, and a lost packet never loses rain.

## The enclosures

### Weather node

| | |
|---|---|
| **Temperature and humidity** | Sensirion SHT41 inside a louvred radiation shield |
| **Sunlight** | VEML7700 under a printed 0.8 mm white ASA window, at funnel-rim height so nothing shades it |
| **Rain and sprinklers** | 100.0 cm² funnel into a printed tipping bucket, about 0.3 mm per tip, counted by a Hall switch through the wall |
| **Cost** | $44.51 per node with filament; about $1,570 for 30 nodes, the gateway and supplies |
| **Printing** | 12.5 hours and 302 g of white ASA per node, two plates, no supports |


<table>
  <tr>
    <td align="center"><img src="docs/img/node-exploded.png" width="250" alt="Exploded view of the seven printed parts"></td>
    <td align="center"><img src="docs/img/node-section.png" width="330" alt="North-south section through the funnel, bucket, pod and shield"></td>
    <td align="center"><img src="docs/img/gateway-exploded.png" width="130" alt="Exploded view of the gateway box"></td>
  </tr>
  <tr>
    <td align="center">Seven printed parts</td>
    <td align="center">Section through the rain chamber and the dry pod</td>
    <td align="center">Gateway box</td>
  </tr>
</table>

| Part | What it does |
|---|---|
| **Screen** | Coarse leaf guard with 6 mm openings. Lifts out. |
| **Funnel** | Exactly 100.0 cm², so 1 mm of rain is 10 mL. Carries the bucket, so the whole rain mechanism lifts out on two screws. |
| **Bucket** | Tipping bucket on a 2 mm stainless pin, one magnet in each end. A printed ridge sets the tip volume. |
| **Body** | Wet rain chamber on one side, dry electronics pod on the other, light tower, and two V-blocks for hose clamps. |
| **Lid** | Closes the pod from below, where water cannot pool on the joint. Carries the board, the AA holder and the light sensor's mast. |
| **Shield** | Roof cone and five louvres around the temperature and humidity sensor. |
| **Carrier** | Hooks into the bottom of the shield and holds the sensor board, which slides into two slotted rails with no tape or screws. Push it up and two sprung hooks click into the shield's windows; it comes out by a twelfth of a turn on its handle, not by pulling. It prints lying on its side, so the spring strips bend along their layers. Swap a sensor without opening the pod. |

### Gateway box

The gateway box is three more parts (`gw_body`, `gw_lid`, and a two-half cable gland) that reuse the node's lid joint and post saddle. It is powered over its Ethernet cable: a small PoE splitter stands in the box beside the board, so the gateway can sit on a pole or roof mast with no outlet nearby. It still sends readings over WiFi.

### Temperature and humidity node

Where rain and sunlight are not needed, a second enclosure carries the same board, cells and radio with only the temperature and humidity sensor: a round dry pod, 100 mm across, with a 45° cone roof, over the same radiation shield.

<table>
  <tr>
    <td align="center"><img src="docs/img/th-post.png" width="230" alt="Temperature and humidity node with the post saddle"></td>
    <td align="center"><img src="docs/img/th-hang.png" width="210" alt="Temperature and humidity node with the hanging eye"></td>
    <td align="center"><img src="docs/img/th-wood.png" width="230" alt="Temperature and humidity node screwed to a wooden post"></td>
    <td align="center"><img src="docs/img/th-section.png" width="230" alt="Section through the pod and the shield"></td>
    <td align="center"><img src="docs/img/th-lid.png" width="250" alt="The lid with the AA holder on its edge and the board on its deck"></td>
  </tr>
  <tr>
    <td align="center">Stake version</td>
    <td align="center">Hanging version</td>
    <td align="center">Wood post version</td>
    <td align="center">Section</td>
    <td align="center">The lid, loaded</td>
  </tr>
</table>

| Part | What it does |
|---|---|
| **`th_body_post`** | The pod with the node's V-block saddle on one side and two tunnels for hose clamps. Fits a ½ in EMT stake or a T-post. |
| **`th_body_hang`** | The same pod with an eye on the roof instead: a 9 mm hole for a hook, a wire, a cord or a cable tie. |
| **`th_body_wood`** | The same pod on a back plate for wood screws. Two rails on the back are all that touches the wood, so it sits firm on a flat face and straddles a round post of 70 mm or more. The four holes are above the roof line, where a driver reaches them over the pod, and the post ends up 32 mm from the shield. |
| **`th_lid`** | Closes any of the three bodies from below on the node's own joint (tongue, groove, 2 mm cord, four M3 x 12 into inserts). Carries the board on the node's deck, the AA holder standing on its long edge between two brackets, and a post for the antenna. |
| **`th_shield`** | The node's shield, unchanged apart from four equal legs that reach this lid's screws. |
| **`carrier`** | The same printed part as the node's. |

Use one of the three bodies; everything else is common to all of them. Because the shield and the carrier are the weather node's, the two kinds of node can be compared with each other. The pod is 8 mm wider than the shield, so it shades it from high sun, and a stake in the saddle clears the shield by about 16 mm.

### Soil node

The same board, cells and radio reading soil instead of air: soil water tension at two depths from two Irrometer Watermark 200SS sensors, and soil temperature from a sealed thermistor probe. The pod is the temperature and humidity node's, 16 mm wider, on the same post saddle.

<table>
  <tr>
    <td align="center"><img src="docs/img/soil-post.png" width="210" alt="Soil node on a stake, its three cables running down"></td>
    <td align="center"><img src="docs/img/soil-under.png" width="250" alt="Soil node from below: three cable glands in the lid"></td>
    <td align="center"><img src="docs/img/soil-lid.png" width="270" alt="The lid with six lever connectors in a rack over the gland nuts"></td>
    <td align="center"><img src="docs/img/soil-section.png" width="240" alt="Section through the soil node"></td>
  </tr>
  <tr>
    <td align="center">On a stake</td>
    <td align="center">From below</td>
    <td align="center">The lid, loaded</td>
    <td align="center">Section</td>
  </tr>
</table>

| Part | What it does |
|---|---|
| **`soil_body`** | Round pod, 116 mm across, with a 45° cone roof and the node's V-block saddle. |
| **`soil_lid`** | Closes the body from below on the node's joint. Carries the board on the node's deck, the AA holder on its edge, a rack for six WAGO 221-412 lever connectors, and three holes for PG7 cable glands with ribs that stop their locknuts turning. |
| **`soil_plug`** | Pin that blanks a gland with no cable in it. |

Each cable comes up through its gland straight into the pair of connectors above it, so a sensor is changed in the field with no tools and no solder. Notches on the rack number the pairs: one for the first moisture sensor, two for the second, three for the temperature probe.

**Why a Watermark.** It is a resistor (550 ohms wet to about 30 kohm dry), so it reads the same at 2.7 V as at 3.3 V and draws nothing between readings; it reports soil water tension in kPa (centibars), the unit irrigation guidance is written in; and it is made to stay buried for years. Capacitive probes cost a third as much but need 3.3 V or more, need calibrating to each soil, and are not built to stay in the ground.

**How it is read.** Direct current corrodes a Watermark's electrodes, and wet soil joins every sensor in it to every other. So each sensor hangs between two pins of its own, in series with a 10 kohm resistor. The node passes a 0.1 ms pulse one way and an equal pulse the other way, four times, and leaves a sensor's pins disconnected while it reads the others. Nothing in the soil is tied to the node's ground. The share of the supply across the sensor in the two directions together gives its resistance, whatever the cell voltage and whatever the converter's gain error. This is Irrometer's published method with the microcontroller's pins doing the job of their multiplexer, and the server uses the conversion to kPa from Irrometer's own example sketch, corrected for soil temperature.

### Wind speed node

A cup anemometer on the temperature and humidity node's round pod. The rotor (hub, three arms and three 45° cone cups, one piece, 140 mm across) turns on two 623 ball bearings on an M3 screw in the top of a hollow tower on the roof. One magnet in the rotor's base passes a glass reed switch once a turn. The reed stands on a mast on the lid, inside the tower, so it stays in the dry pod and nothing is wired between the lid and the body.

<table>
  <tr>
    <td align="center"><img src="docs/img/wind-post.png" width="250" alt="Wind node on a stake: three cone cups turning over the round pod"></td>
    <td align="center"><img src="docs/img/wind-section.png" width="240" alt="Section through the wind node"></td>
    <td align="center"><img src="docs/img/wind-top.png" width="230" alt="Section through the tower: cap, screw, two bearings, spacer, nut, and the reed switch beside the magnet"></td>
    <td align="center"><img src="docs/img/wind-lid.png" width="220" alt="The lid with the cranked mast that carries the reed switch"></td>
  </tr>
  <tr>
    <td align="center">On a stake</td>
    <td align="center">Section</td>
    <td align="center">Bearings, reed switch (blue) and magnet (red)</td>
    <td align="center">The lid and its mast</td>
  </tr>
</table>

| Part | What it does |
|---|---|
| **`wind_body`** | The round pod and post saddle with a hollow tower on the roof. An M3 insert in the top of the tower takes the axle screw. |
| **`wind_lid`** | Closes the body from below on the node's joint. Carries the board, the AA holder on its edge, and a mast that leans in over the board and rises inside the tower with the reed switch in a groove at its top. |
| **`wind_rotor`** | Hub, arms and cups in one piece, printed without supports. One 5 x 2 mm magnet in its base and two printed weights that balance it. |
| **`wind_cap`** | Push-on cover over the upper bearing and the screw head. |
| **`wind_spacer`** | Tube between the two bearings' inner rings, 0.2 mm longer than the plastic between their seats: that is the rotor's end play. |

**Why a reed switch.** The rain gauge's Hall switch samples 20 times a second, too slow for a rotor that reaches about 30 turns a second in a gale. A reed switch has no such limit and draws nothing while open; a 1 Mohm pull-up costs about 3 uA while it is closed.

**What is estimated, not measured.** Metres of wind per turn (0.94, from the cup geometry and a cup factor of 3) and the speed at which the rotor starts to turn (about 1 m/s). The first is a per-node calibration number on the server, set by running the node beside a reference station.

## What is in the repository

```
cad/         Parametric CadQuery models. Every dimension is in params.py, gateway_params.py, thnode_params.py, soilnode_params.py and wind_params.py.
print/       Scripts that lay out and slice the plates with Bambu Studio's command line, and the P2S presets they use.
firmware/
  node/      Field node, Heltec Mesh Node T114 (nRF52840 + SX1262)
  gateway/   Gateway, Heltec WiFi LoRa 32 V3 (ESP32-S3 + SX1262)
  common/    The packet layout shared by both and by the server
  node_cubecell_retired/   The first node firmware, for a board Heltec has discontinued
server/      The ingest service that runs on Hermes, with its tests
docs/        The build guide and the gateway box sheet (HTML), and the pictures used here
```

Generated files are not tracked: the STL and STEP models in `cad/out/`, the renders, and the sliced `.3mf` projects in `print/`. The scripts rebuild them, and copies are kept in Proton Drive under `3D Printing / Microclimate field nodes`.

## Build the models

The CAD needs Python 3.11 and CadQuery 2.8.

```bash
python3.11 -m venv .venv
.venv/bin/pip install cadquery==2.8.0
cd cad
../.venv/bin/python build.py            # node: STL and STEP per part, plus report.json
../.venv/bin/python gateway_build.py    # gateway box, with its clearance checks
../.venv/bin/python thnode_build.py     # temperature and humidity node, with its clearance checks
../.venv/bin/python soilnode_build.py   # soil node, with its clearance checks
../.venv/bin/python wind_build.py       # wind node: clearances, rotor balance, magnet and reed switch
../.venv/bin/python check_print.py      # lists every surface that would need support
../.venv/bin/python check_carrier.py    # sensor carrier: pushed in, pulled, shoved, rocked and turned out of the shield
../.venv/bin/python sim_bucket.py       # how much water tips the bucket
../.venv/bin/python render.py           # preview pictures
```

To change the design, edit a number in `params.py` and run `build.py` again. Every part follows, and the build reports any overlap between the body, the lid and the shield.

## Slice the plates

`print/make_plates.py` drives Bambu Studio's command line and writes one project, `print/microclimate_nodes.3mf`, with a named plate for each print job. Open it in Bambu Studio, pick a plate, press Slice plate and then Print plate.

```bash
cd print
python3 make_plates.py
```

| Plate | Name | Parts | Time | ASA |
|---|---|---|---|---|
| 1 | Node fit test | Small cuts of every tight fit. Print this first. | 2.0 h | 44 g |
| 2 | Node: funnel + shield | funnel, shield (6 mm outer brim), carrier on its side | 5.6 h | 116 g |
| 3 | Node: body + lid | body, lid (6 mm outer brim, solid plate), bucket, screen | 6.9 h | 186 g |
| 4 | Gateway fit test | roof, rail and cradle cuts, cable gland in two sizes | 0.8 h | 16 g |
| 5 | Gateway box | gateway body, lid with board mast and PoE splitter cradle, cable gland | 5.1 h | 137 g |
| 6 | Temp + humidity node: post mount | one whole node: body with the post saddle, lid, shield, carrier | 7.0 h | 157 g |
| 7 | Temp + humidity node: hanging | one whole node: body with the hanging eye, lid, shield, carrier | 6.6 h | 148 g |
| 8 | Soil node | one whole node: body, lid with the connector rack, two gland pins | 4.2 h | 111 g |
| 9 | Wind node: body + lid | body with the tower, lid with the reed switch mast | 3.6 h | 96 g |
| 10 | Wind node: rotor | rotor (6 mm outer brim), cap, two spacers | 1.2 h | 22 g |
| 11 | Sensor carrier | one sensor carrier on its own, as a spare | 0.7 h | 12 g |
| 12 | Temp + humidity node: wood post | one whole node: body with the screw plate, lid, shield, carrier | 8.1 h | 190 g |

One weather node is plates 2 and 3. A temperature and humidity node is plate 6, 7 or 12 on its own, a soil node is plate 8, and a wind node is plates 9 and 10. Settings are Bambu Studio's own presets for the P2S with a 0.4 mm nozzle, 0.20 mm layers and Generic ASA, changed to Arachne walls, 4 wall loops, no supports, nozzle clumping detection on and the bed at 100 °C (the figure in Bambu's own ASA preset for this printer; Generic ASA says 90). Every part has a fixed place in `make_plates.py`, clear of the P2S's clumping-detection strip.

Wide flat parts warp in ASA. The first print of the node lid lifted at a corner: it sat in the front left corner of the bed with no brim, and the slicer had put a thin sparse core inside its 2.4 mm plate, capped by a layer printed with the fan at 80%. The lids now sit at least 20 mm from the bed edge, carry a 6 mm outer brim and print as a solid plate (7 bottom layers on those two parts). Start plate 3 with the door shut and the chamber warm. The times and weights are the slicer's own and are recorded in `print/plates.json`; `print/plate_layout.py` draws each plate's first layer against the strip.

## Build and flash the firmware

Both firmwares build with PlatformIO. Its toolchains take several gigabytes in `~/.platformio`.

```bash
python3 -m venv firmware/.venv
firmware/.venv/bin/pip install platformio
cd firmware
./get_secrets.sh                              # writes both secrets.h files from Hermes (needs SSH to Hermes)
./set_wifi.sh                                 # asks for the gateway's WiFi name and password (2.4 GHz) and writes them in
cd node    && ../.venv/bin/pio run            # build the node
cd ../gateway && ../.venv/bin/pio run         # build the gateway
```

Flash the gateway with `../.venv/bin/pio run -t upload`.

Flash a node from a Mac with `.venv/bin/python flash_node.py node` in `firmware` (or `node_th`, `node_soil`, `node_wind`): start it, press the board's RST button twice quickly, and click Allow if the Mac asks to let the accessory connect. The script builds, checks that the board's loader matches the build, flashes, and prints the node's first minute of reports, which start with its four-character id. `pio run -t upload` fails for a node on a Mac, and still prints SUCCESS: asked over USB, the board's loader waits only 3 seconds for the computer, and the Mac holds a USB device it has not approved for longer than that. Entered with the button, the loader waits. Use the script with the same environment name wherever an upload command appears below. A node can also be flashed without tools: press RST twice and drag `.pio/build/node/fieldnode.uf2` onto the drive that appears.

A temperature and humidity node runs the same program built without the rain and light parts: `../.venv/bin/pio run -e node_th -t upload` in `firmware/node` (the file to drag is then `.pio/build/node_th/fieldnode.uf2`). That build leaves the Hall pin unused, skips the light sensor, wakes only to report, and sets a flag in every packet saying the node has no rain gauge. The server then stores that node's rain as unknown, never as zero, and `status` shows a dash in its rain and light columns.

A soil node is the `node_soil` environment: `../.venv/bin/pio run -e node_soil -t upload`. It reads no air sensors. A five-pin piece of header in holes 9 to 13 of row P2 carries three 10 kohm resistors (between holes 9 and 10, 11 and 12, 12 and 13). The first Watermark goes between hole 13 and pin 0.08, the second between hole 10 and pin 0.16, and the thermistor between hole 11 and pin 0.13. Nothing connects to ground.

A wind node is the `node_wind` environment: `../.venv/bin/pio run -e node_wind -t upload`. It reads no other sensors. The reed switch goes between 1.01 and GND, with a 1 Mohm resistor from 1.01 to 3V3. An interrupt counts each closing of the reed, ignoring the contacts' chatter, and once a second the node notes the turns in that second so it can report the best three seconds as the gust.

To check that the code compiles without the real secrets:

```bash
FN_EXTRA_FLAGS=-DFN_USE_EXAMPLE_SECRETS ../.venv/bin/pio run
```

### Wiring a node

Pin names are the ones printed on the back of the T114.

| Board pin | Goes to |
|---|---|
| `Ve` | V+ of both sensor boards (switched off between readings) |
| `0.16`, `0.13` | SDA and SCL of the SHT41 and the VEML7700 |
| `3V3` | Hall switch supply (always on) |
| `1.01` | Hall switch output |
| Battery socket | 2 x AA through a 1N5817 diode in the + lead |

> [!WARNING]
> The diode is not optional. The board has a lithium charger that switches on whenever USB is plugged in, and it must never push current into primary AA cells.

## Run the receive side

`server/microclimate.py` is one file with no dependencies beyond Python 3.

```bash
cd server
python3 test_microclimate.py          # 49 tests: codec, rain bookkeeping, nodes with no rain gauge, soil nodes, wind nodes, HTTP endpoint, band survey, gateway health, read API, naming
python3 microclimate.py serve         # HTTP ingest on port 8720
python3 microclimate.py status        # one line per node: last reading, rain today, battery, signal
python3 microclimate.py simulate      # post fake packets from test nodes to a running server
python3 microclimate.py survey request --minutes 3 --wait   # have the gateway survey the 902 to 928 MHz band
python3 microclimate.py gateways      # each gateway: last check-in, WiFi signal, WiFi drops, failed posts
```

Other commands name a node, set its calibration, and purge test data; `python3 microclimate.py --help` lists them. One of the tests compiles the firmware's C header and checks that it builds the same bytes as the Python decoder.

To show the readings somewhere else, ask the running service: `GET /api/sensors?hours=24` answers with every node's newest reading, its readings over those hours averaged into even steps (five minutes for a day, longer for a month), the gateways, and, where the farm's weather station database is on the same machine, the stations' temperature and humidity for comparison. It is read-only, needs no token and opens its own read-only connection, so a dashboard polling it never holds up a gateway. Values are in degrees C, % RH, volts, dBm, lux, mm, kPa and m/s.

The same dashboard can name a node: `POST /api/nodes/<id>` with `{"name": ..., "zone": ...}` does what `microclimate.py name ID NAME --zone ZONE` does, for a node that has already reported. A node always keeps its four-character id; the name and the zone are labels kept on the server, so they show the same in `status`, in the metrics and on the dashboard, and can be changed at any time without touching the node. The call is taken only from the addresses listed in `MICROCLIMATE_ADMIN_HOSTS` (this machine alone unless set), so only the dashboard's own server can rename a node.

**Gateway health.** Every minute the gateway reports its own WiFi signal, how often it has lost WiFi, how many posts failed and how many packets are waiting. `gateways` lists that. `gateway gw1 --push-url URL` also passes each report to a monitor such as an Uptime Kuma push monitor: up or down, a line of text, and the signal as the charted number (78 means -78 dBm). The gateway is reported down when its signal has been -85 dBm or worse for three reports running, and up again after three at -80 or better; the monitor's own timeout covers a gateway that stops checking in.

**Band survey.** The gateway has one radio, so it can look at the rest of the band only by not listening for nodes meanwhile. `survey request` leaves a note that the gateway picks up at its next check-in, within a minute. It then measures signal strength at every 250 kHz step from 902 to 928 MHz, tries LoRa detection on this network's channel, on two control frequencies with the same settings, and on the public defaults of Meshtastic and LoRaWAN, listens on Meshtastic's default channel, and posts what it found. The report says how busy each part of the band is, whether this network's channel is clear, and which channels are quieter. Nodes are not heard while a survey runs, so with nodes in the field keep it short. Typing `survey` on the gateway's USB serial port starts one too.

The radio chip's LoRa detector trips by mistake on empty channels: 5 to 12 looks in 100 at the library's stock threshold, measured on 9 Dec 2026. The survey uses a threshold three steps higher, where an empty channel gave none in 1,250 looks, and the report judges this network's channel against the control frequencies, not on raw detections. The detector has not yet been tried against a known LoRa sender.

By default the service keeps its database and secrets under `~/.hermes/`. To try it somewhere else, set `MICROCLIMATE_DB` and `MICROCLIMATE_SECRETS` to scratch files first. The tests use temporary files of their own and touch nothing.

On Hermes the script is installed as `~/.hermes/scripts/microclimate.py` and runs as the user service in `server/microclimate.service`. The copy here is the source: after changing it, copy it to Hermes and restart the service.

## Radio and packet

| Setting | Value |
|---|---|
| Frequency | 918.0 MHz, in the gap between the LoRaWAN US915 uplink and downlink channels |
| Bandwidth | 500 kHz, which is what makes a fixed channel legal under FCC 15.247 |
| Spreading factor, coding rate | SF9, 4/5 |
| Sync word | 0x12 (private network) |
| Transmit power | 14 dBm, can be raised toward 20 |

The packet is 22 bytes, little-endian. It is defined in [`firmware/common/fieldnode_packet.h`](firmware/common/fieldnode_packet.h) and decoded by [`server/microclimate.py`](server/microclimate.py). Change both together.

| Bytes | Field |
|---|---|
| 0 | Version (0xA1) |
| 1-2 | Node id |
| 3-4 | Sequence number |
| 5 | Session: a random byte chosen at power-up, so the server knows the counters restarted |
| 6 | Flags: sensor reads succeeded, heater pulsed, rain since last packet, boot packet, Hall level, no rain gauge fitted, soil or wind node |
| 7-8 | Battery, millivolts |
| 9-10 | SHT41 temperature, raw |
| 11-12 | SHT41 humidity, raw |
| 13-14 | VEML7700 light, raw counts |
| 15 | VEML7700 gain and integration time used |
| 16-17 | Bucket tips since power-up |
| 18-21 | Keyed check: low 4 bytes of SipHash-2-4 over bytes 0 to 17 with the network key |

A soil node sets the soil flag and uses bytes 9 to 14 for its own three readings: the thermistor, the first Watermark and the second. Each is the sensor's share of the voltage across it and its 10 kohm resistor, 0 to 65535, so resistance is 10 kohm x share / (65535 - share); 65535 means nothing is connected. The gateway forwards it like any other packet.

A wind node sets the same flag bit, the last one there was, and is told apart by byte 15 (1 for soil, 2 for wind). Bytes 13 and 14 carry the most turns of its rotor in any three seconds since the previous packet, and the tip count field carries the running count of turns. The server stores turns and turns them into speeds on read, with metres of wind per turn as the node's calibration (`microclimate.py cal ID --m-per-turn`).

### How a node behaves

- Reports every five minutes, and every minute while the bucket is tipping.
- Sends three quick packets after power-up, so a new node shows up within seconds.
- Pulses the humidity sensor's heater when it has read above about 97% for half an hour, at most once an hour, to clear condensation.
- Looks at the bucket's Hall switch four times a second. The switch holds its level between tips, so a tip cannot be missed or counted twice.
- Restarts itself if the program ever stops, and keeps reporting battery and rain if a sensor cable is shorted.

### What protects the data

- Every packet carries a keyed check, so other LoRa traffic on the channel cannot write to the database.
- Rain uses the running tip count, so a lost packet loses no rain.
- The gateway queues about 40 minutes of packets if WiFi or Hermes is down.
- Duplicates from a second gateway are dropped.
- The gateway does not hold the network key. It forwards raw packets and Hermes checks them.

## Secrets

No secret is in this repository. The two `secrets.h` files are ignored by git, and `secrets.example.h` beside each one shows the shape.

- The network key and the gateway token live on Hermes. `firmware/get_secrets.sh` fetches them and writes both headers without printing anything.
- The WiFi name and password go into `firmware/gateway/include/secrets.h`: `firmware/set_wifi.sh` asks for them, does not show the password as you type, and prints neither.
- A node built with the all-zero example key is ignored by the server.

## Parts and cost

A weather node costs $44.51 at the prices read on 27 Nov 2026: $17.90 for the board, about $11 for the two sensors and their cable, about $4 for cells, holder and diode, about $4 for the Hall switch, magnets, lid seal, clamps and stainless hardware, and $7 of filament. Thirty nodes, the gateway with its PoE splitter and supplies bought in whole packs come to about $1,570 before shipping and tax. A three-node prototype order is about $380, and everything in it is part of the full order.

A temperature and humidity node costs about $34 on a stake, about $32 hanging and about $34 screwed to a wooden post: it drops the light sensor, the Hall switch, the magnets, the pivot pin and two screws, and uses about half the filament.

A soil node costs about $125 with two Watermark sensors and about $79 with one. The sensors are $46 each (read from two farm suppliers on 5 Dec 2026) and are most of it.

A wind node costs about $30: the board and cells, two ball bearings ($2.20), a reed switch, a resistor, a magnet, and 117 g of filament. The bearing, reed switch and resistor prices were read from their listings on 5 Dec 2026.

The exact items, sellers and links are in the build guide.

## What is not proven yet

| Item | Where it stands |
|---|---|
| The prints | Printing started on 29 Nov 2026. Plate 3 warped on its first try and was laid out again; the new layout has not been printed yet. The fit test covers the tight fits. |
| Firmware on hardware | The gateway firmware has run on its board since 9 Dec 2026: it joins WiFi and the server logs its status post every minute. The temperature and humidity build first ran on a T114 on 11 Dec 2026 with no sensor wired: it starts, its radio answers, and the server accepted every packet through the gateway across a bench. On 12 Dec 2026 its SHT41 was wired and it went onto its battery: it has reported temperature and humidity every five minutes since, the server heard every report in the first hour, and outdoors that night (calm, 38 °F) it read within about 1 °F of the farm's weather stations. Sleep current and radio range are unmeasured, and the other three node builds have not run on a board. |
| Running the T114 from two AAs | The cells give about 2.7 to 3.3 V through the diode, below the 3.0 to 4.2 V the battery socket is rated for. The first node ran its first evening at 2.75 to 2.80 V at the plug with no restart. The week-long test has not been run. |
| Tip volume | 2.95 mL per tip comes from a static balance model. Expect within about 25%, then calibrate each node. |
| Board deck in the lid | Drawn from Heltec's dimension drawing and photos. The fit test proves it once a board is in hand. |
| Radiation shield accuracy | Unmeasured. Passive shields typically read 1 to 2 °C high in calm full sun. |
| Temperature and humidity node | Drawn, checked in CAD and sliced on 5 Dec 2026, never printed. Its lid joint, board deck, shield and carrier are the weather node's, so the node fit test covers them. The AA holder's fit between its brackets is new and untested. The server stores its rain as unknown rather than zero and publishes no rain or light figure for it; that was checked with simulated nodes, not a real one. |
| Soil node | Drawn, checked in CAD and sliced on 5 Dec 2026, never printed, and no sensor has been in hand. Its firmware compiles and has never run on a board. The server side passes its tests and was checked with simulated soil nodes. Unproven: the reading circuit on hardware, the rack's fit to real connectors, and the diameter of the Watermark's lead, which Irrometer does not publish (the glands take 3 to 6.5 mm). |
| Wind node | Drawn, checked in CAD and sliced on 5 Dec 2026, never printed, and no bearing or reed switch has been in hand. Unproven: the bearing seats, the thin mast printing straight, whether the reed closes exactly once a turn (calculated, with margins of 2.5 and 3.7), the starting speed, and the 0.94 m per turn. Its firmware compiles and has never run on a board. The server side was checked with simulated nodes only. |

The plan is to build three nodes and the gateway first and run the tests in the build guide (AA supply, sleep current under 25 µA, bucket volume, light window, range) before ordering thirty, then run all thirty side by side for 48 hours to measure their offsets.

## Why it is built this way

- **A star, not a mesh.** One hop covers the farm and a node is awake for about 0.2 seconds every five minutes. A true mesh needs relays that listen all the time, roughly 100 times the power.
- **Batteries, not solar.** At about 0.8 mAh a day a panel buys nothing, and lithium AAs are rated from -40 to 60 °C with nothing to charge.
- **Heltec Mesh Node T114.** The CubeCell board the node was first drawn around was discontinued. The T114 is Heltec's successor, with a battery socket, a switched sensor rail and a USB bootloader.
- **Raw values on the air, calibration on the server.** A node never needs reflashing to correct a reading.
- **The lid closes from below.** Water cannot pool on the joint, and a battery change is four screws.
- **Soil moisture as tension, from a sensor that is only a resistor.** It needs no regulated supply and no per-soil calibration, and it is read with equal and opposite pulses so it does not corrode.

## Guides

The full build guide and the gateway box sheet are HTML pages. GitHub shows their source, so open them in a browser from a clone:

- [`docs/field-node-build-guide.html`](docs/field-node-build-guide.html): parts with links, wiring, assembly, the prototype tests
- [`docs/gateway-box.html`](docs/gateway-box.html): the gateway box, its antenna and its fit test
