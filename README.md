# Microclimate Field Nodes

Thirty battery-powered LoRa sensors that report temperature, humidity, sunlight and falling water (rain or sprinklers) every five minutes, so the microclimates around the farm can be compared: greenhouses, open ground, under trees.

Each node is one printed ASA enclosure about 120 mm across that clamps to a post and runs for years on two lithium AA cells. This repository holds everything needed to build them: the enclosure CAD, the print files' recipe, the node and gateway firmware, and the service that receives and stores the data.

<p align="center">
  <img src="docs/img/node.png" width="430" alt="Rendered field node: rain funnel on top, light tower, sloped electronics pod, louvred radiation shield underneath">
</p>

> [!IMPORTANT]
> **Status on 29 Nov 2026: printing has started, nothing assembled yet.** The enclosures slice cleanly, both firmwares compile, and the receive side passes its 20 tests and is installed on Hermes, waiting for a first packet. The first plate printed cleanly; the first try at plate 3 lifted a corner of the lid, and the plate was changed for it (see [Slice the plates](#slice-the-plates)). No firmware has run on a board. See [What is not proven yet](#what-is-not-proven-yet).

## At a glance

| | |
|---|---|
| **Temperature and humidity** | Sensirion SHT41 inside a louvred radiation shield |
| **Sunlight** | VEML7700 under a printed 0.8 mm white ASA window, at funnel-rim height so nothing shades it |
| **Rain and sprinklers** | 100.0 cm² funnel into a printed tipping bucket, about 0.3 mm per tip, counted by a Hall switch through the wall |
| **Reporting** | Every 5 minutes, every minute while the bucket is tipping |
| **Radio** | LoRa at 918.0 MHz, every node straight to one gateway (a star, not a mesh) |
| **Power** | 2 x Energizer Ultimate Lithium AA, about 0.8 mAh a day by estimate |
| **Cost** | $44.37 per node with filament; about $1,570 for 30 nodes, the gateway and supplies |
| **Printing** | 12.2 hours and 296 g of white ASA per node, two plates, no supports |
| **Without the rain gauge** | A smaller [temperature and humidity node](#temperature-and-humidity-node): one plate, about 6.5 hours and 150 g, about $34, for a post or to hang from above |

## How it works

```mermaid
flowchart TD
    N["Field node x 30<br/>Heltec T114, 2 x AA"]
    G["Gateway<br/>Heltec LoRa 32 V3"]
    H["Ingest on Hermes<br/>SQLite"]
    D["Grafana<br/>on Sentinel"]
    N -- "LoRa" --> G
    G -- "WiFi" --> H
    H -- "metrics" --> D
```

A node wakes, reads its sensors, sends one 22-byte packet at 918.0 MHz and goes back to sleep. The gateway listens all the time and forwards every packet over WiFi (an HTTP POST) to the ingest service, which checks it, stores the raw values and applies calibration when the data is read. A metrics exporter, Prometheus and the Grafana dashboard ("Microclimate field nodes") live with the rest of the farm's monitoring, outside this repository.

Nodes send raw sensor values and a running count of bucket tips. Calibration lives on the server, so correcting a node re-scales its whole history, and a lost packet never loses rain.

## The enclosure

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
| **Carrier** | Snaps into the bottom of the shield and holds the sensor board. Swap a sensor without opening the pod. |

The gateway box is three more parts (`gw_body`, `gw_lid`, and a two-half cable gland) that reuse the node's lid joint and post saddle. It is powered over its Ethernet cable: a small PoE splitter stands in the box beside the board, so the gateway can sit on a pole or roof mast with no outlet nearby. It still sends readings over WiFi.

### Temperature and humidity node

Where rain and sunlight are not needed, a second enclosure carries the same board, cells and radio with only the temperature and humidity sensor: a round dry pod, 100 mm across, with a 45° cone roof, over the same radiation shield.

<table>
  <tr>
    <td align="center"><img src="docs/img/th-post.png" width="230" alt="Temperature and humidity node with the post saddle"></td>
    <td align="center"><img src="docs/img/th-hang.png" width="210" alt="Temperature and humidity node with the hanging eye"></td>
    <td align="center"><img src="docs/img/th-section.png" width="230" alt="Section through the pod and the shield"></td>
    <td align="center"><img src="docs/img/th-lid.png" width="250" alt="The lid with the AA holder on its edge and the board on its deck"></td>
  </tr>
  <tr>
    <td align="center">Post version</td>
    <td align="center">Hanging version</td>
    <td align="center">Section</td>
    <td align="center">The lid, loaded</td>
  </tr>
</table>

| Part | What it does |
|---|---|
| **`th_body_post`** | The pod with the node's V-block saddle on one side and two tunnels for hose clamps. Fits a ½ in EMT stake or a T-post. |
| **`th_body_hang`** | The same pod with an eye on the roof instead: a 9 mm hole for a hook, a wire, a cord or a cable tie. |
| **`th_lid`** | Closes either body from below on the node's own joint (tongue, groove, 2 mm cord, four M3 x 12 into inserts). Carries the board on the node's deck, the AA holder standing on its long edge between two brackets, and a post for the antenna. |
| **`th_shield`** | The node's shield, unchanged apart from four equal legs that reach this lid's screws. |
| **`carrier`** | The same printed part as the node's. |

Use one body or the other; everything else is common to both. Because the shield and the carrier are the full node's, the two kinds of node can be compared with each other. The pod is 8 mm wider than the shield, so it shades it from high sun, and a stake in the saddle clears the shield by about 16 mm.

## What is in the repository

```
cad/         Parametric CadQuery models. Every dimension is in params.py, gateway_params.py and thnode_params.py.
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
../.venv/bin/python check_print.py      # lists every surface that would need support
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
| 1 | Node fit test | Small cuts of every tight fit. Print this first. | 1.8 h | 39 g |
| 2 | Node: funnel + shield | funnel, shield (6 mm outer brim) | 5.1 h | 104 g |
| 3 | Node: body + lid | body, lid (6 mm outer brim, solid plate), bucket, carrier, screen | 7.1 h | 192 g |
| 4 | Gateway fit test | roof, rail and cradle cuts, cable gland in two sizes | 0.8 h | 16 g |
| 5 | Gateway box | gateway body, lid with board mast and PoE splitter cradle, cable gland | 5.1 h | 137 g |
| 6 | Temp + humidity node: post mount | one whole node: body with the post saddle, lid, shield, carrier | 6.7 h | 152 g |
| 7 | Temp + humidity node: hanging | one whole node: body with the hanging eye, lid, shield, carrier | 6.4 h | 143 g |

One full node is plates 2 and 3. A temperature and humidity node is plate 6 or plate 7 on its own. Settings are Bambu Studio's own presets for the P2S with a 0.4 mm nozzle, 0.20 mm layers and Generic ASA, changed to Arachne walls, 4 wall loops, no supports, nozzle clumping detection on and the bed at 100 °C (the figure in Bambu's own ASA preset for this printer; Generic ASA says 90). Every part has a fixed place in `make_plates.py`, clear of the P2S's clumping-detection strip.

Wide flat parts warp in ASA. The first print of the node lid lifted at a corner: it sat in the front left corner of the bed with no brim, and the slicer had put a thin sparse core inside its 2.4 mm plate, capped by a layer printed with the fan at 80%. The lids now sit at least 20 mm from the bed edge, carry a 6 mm outer brim and print as a solid plate (7 bottom layers on those two parts). Start plate 3 with the door shut and the chamber warm. The times and weights are the slicer's own and are recorded in `print/plates.json`; `print/plate_layout.py` draws each plate's first layer against the strip.

## Build and flash the firmware

Both firmwares build with PlatformIO. Its toolchains take several gigabytes in `~/.platformio`.

```bash
python3 -m venv firmware/.venv
firmware/.venv/bin/pip install platformio
cd firmware
./get_secrets.sh                              # writes both secrets.h files from Hermes (needs SSH to Hermes)
cd node    && ../.venv/bin/pio run            # build the node
cd ../gateway && ../.venv/bin/pio run         # build the gateway
```

Flash either one with `../.venv/bin/pio run -t upload`. The node can also be flashed without tools: press its reset button twice and drag `.pio/build/node/fieldnode.uf2` onto the drive that appears.

A temperature and humidity node runs the same program built without the rain and light parts: `../.venv/bin/pio run -e node_th -t upload` in `firmware/node` (the file to drag is then `.pio/build/node_th/fieldnode.uf2`). That build leaves the Hall pin unused, skips the light sensor, wakes only to report, and sets a flag in every packet saying the node has no rain gauge. The server then stores that node's rain as unknown, never as zero, and `status` shows a dash in its rain and light columns.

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
python3 test_microclimate.py          # 23 tests: codec, rain bookkeeping, nodes with no rain gauge, HTTP endpoint
python3 microclimate.py serve         # HTTP ingest on port 8720
python3 microclimate.py status        # one line per node: last reading, rain today, battery, signal
python3 microclimate.py simulate      # post fake packets from test nodes to a running server
```

Other commands name a node, set its calibration, and purge test data; `python3 microclimate.py --help` lists them. One of the tests compiles the firmware's C header and checks that it builds the same bytes as the Python decoder.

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
| 6 | Flags: sensor reads succeeded, heater pulsed, rain since last packet, boot packet, Hall level, no rain gauge fitted |
| 7-8 | Battery, millivolts |
| 9-10 | SHT41 temperature, raw |
| 11-12 | SHT41 humidity, raw |
| 13-14 | VEML7700 light, raw counts |
| 15 | VEML7700 gain and integration time used |
| 16-17 | Bucket tips since power-up |
| 18-21 | Keyed check: low 4 bytes of SipHash-2-4 over bytes 0 to 17 with the network key |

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
- The WiFi name and password are typed into `firmware/gateway/include/secrets.h` by hand.
- A node built with the all-zero example key is ignored by the server.

## Parts and cost

One node costs $44.37 at the prices read on 27 Nov 2026: $17.90 for the board, about $11 for the two sensors and their cable, about $4 for cells, holder and diode, about $4 for the Hall switch, magnets, lid seal, clamps and stainless hardware, and $7 of filament. Thirty nodes, the gateway with its PoE splitter and supplies bought in whole packs come to about $1,570 before shipping and tax. A three-node prototype order is about $380, and everything in it is part of the full order.

A temperature and humidity node costs about $34 on a post and about $32 hanging: it drops the light sensor, the Hall switch, the magnets, the pivot pin and two screws, and uses about half the filament.

The exact items, sellers and links are in the build guide.

## What is not proven yet

| Item | Where it stands |
|---|---|
| The prints | Printing started on 29 Nov 2026. Plate 3 warped on its first try and was laid out again; the new layout has not been printed yet. The fit test covers the tight fits. |
| Firmware on hardware | Both compile. Neither has run on a board, so sleep current, sensors and radio range are unmeasured. |
| Running the T114 from two AAs | The cells give about 2.7 to 3.3 V through the diode, below the 3.0 to 4.2 V the battery socket is rated for. Expected to work, not measured. |
| Tip volume | 2.95 mL per tip comes from a static balance model. Expect within about 25%, then calibrate each node. |
| Board deck in the lid | Drawn from Heltec's dimension drawing and photos. The fit test proves it once a board is in hand. |
| Radiation shield accuracy | Unmeasured. Passive shields typically read 1 to 2 °C high in calm full sun. |
| Temperature and humidity node | Drawn, checked in CAD and sliced on 5 Dec 2026, never printed. Its lid joint, board deck, shield and carrier are the full node's, so the node fit test covers them. The AA holder's fit between its brackets is new and untested. The server stores its rain as unknown rather than zero and publishes no rain or light figure for it; that was checked with simulated nodes, not a real one. |

The plan is to build three nodes and the gateway first and run the tests in the build guide (AA supply, sleep current under 25 µA, bucket volume, light window, range) before ordering thirty, then run all thirty side by side for 48 hours to measure their offsets.

## Why it is built this way

- **A star, not a mesh.** One hop covers the farm and a node is awake for about 0.2 seconds every five minutes. A true mesh needs relays that listen all the time, roughly 100 times the power.
- **Batteries, not solar.** At about 0.8 mAh a day a panel buys nothing, and lithium AAs are rated from -40 to 60 °C with nothing to charge.
- **Heltec Mesh Node T114.** The CubeCell board the node was first drawn around was discontinued. The T114 is Heltec's successor, with a battery socket, a switched sensor rail and a USB bootloader.
- **Raw values on the air, calibration on the server.** A node never needs reflashing to correct a reading.
- **The lid closes from below.** Water cannot pool on the joint, and a battery change is four screws.

## Guides

The full build guide and the gateway box sheet are HTML pages. GitHub shows their source, so open them in a browser from a clone:

- [`docs/field-node-build-guide.html`](docs/field-node-build-guide.html): parts with links, wiring, assembly, the prototype tests
- [`docs/gateway-box.html`](docs/gateway-box.html): the gateway box, its antenna and its fit test
