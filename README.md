<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/hero.svg">
    <img src=".github/readme/light/hero.svg" alt="BLE Presence: Two ESP32 nodes agree on who is in the room." width="100%">
  </picture>
</p>

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="Live dashboard with two nodes and two demo students" width="100%">
</p>

<p align="center"><sub>The live dashboard. Both nodes and students here are simulated.</sub></p>

I built this classroom presence system as my embedded systems capstone. A teammate contributed one ESP32 board and LEDs.
Two ESP32 nodes scan for registered BLE advertisements, report detections
and heartbeats to a Flask server on the laptop, which applies rule-based,
time-window presence verification (no ML, no majority voting) and logs
attendance to CSV — with a live dashboard.

```
BLE-Classroom-Presence/
├── esp32_node_1/node_1.ino        NODE_1 firmware
├── esp32_node_2/node_2.ino        NODE_2 firmware
├── laptop_server/
│   ├── server.py                  Flask app: routes + presence logic + CSV
│   ├── requirements.txt
│   └── templates/dashboard.html   Live dashboard (polls the Flask API)
├── data/attendance.csv            Attendance log (header pre-created)
└── README.md
```

> **Attendance rule:** attendance is now decided over the whole class, as described in [CHANGES.md](CHANGES.md). Sections 12 and 15 below describe the earlier rule.

I kept it to what is needed to run and test the system.

**Paper and evaluation:** the conference paper is in [paper/](paper/paper.pdf). The simulator behind its results is in
[evaluation/](evaluation/), along with a replay of public BLE recordings
([real_radio.py](evaluation/real_radio.py)) and a [protocol for a real classroom trial](evaluation/FIELD_TRIAL.md).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/stats.svg">
    <img src=".github/readme/light/stats.svg" alt="2 nodes must agree; 3 detections per node; 30 s rolling window; 75% presence to pass" width="100%">
  </picture>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/card-1.svg">
    <img src=".github/readme/light/card-1.svg" alt="Whole-class presence: A check runs every 10 seconds. Leaving partway through can mean ABSENT." width="49%">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/card-2.svg">
    <img src=".github/readme/light/card-2.svg" alt="Network faults are skipped: If a node goes silent, checks pause and nobody loses attendance." width="49%">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/card-3.svg">
    <img src=".github/readme/light/card-3.svg" alt="Live dashboard: State, timeline and percentage per student, with CSV export." width="49%">
  </picture>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/card-4.svg">
    <img src=".github/readme/light/card-4.svg" alt="Rule-based decision: RSSI is shown as evidence and never decides presence." width="49%">
  </picture>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/flow.svg">
    <img src=".github/readme/light/flow.svg" alt="From a phone to an attendance row: Phone advert, then ESP32 x 2, then Flask rules, then CSV + dashboard" width="100%">
  </picture>
</p>

<a id="1-arduino-ide-library-requirements"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-01.svg">
    <img src=".github/readme/light/h-01.svg" alt="1. Arduino IDE library requirements" width="100%">
  </picture>
</p>

You need **no extra libraries**. Everything used (`WiFi.h`, `HTTPClient.h`,
`BLEDevice.h`, `BLEUtils.h`, `BLEScan.h`, `BLEAdvertisedDevice.h`) ships
with the official **ESP32 board package** for Arduino. Install that
package via:

1. Arduino IDE → **File → Preferences** → Additional Board Manager URLs:
   `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json`
2. **Tools → Board → Boards Manager** → search "esp32" → install
   **esp32 by Espressif Systems**.

<a id="2-esp32-board-settings-arduino-ide"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-02.svg">
    <img src=".github/readme/light/h-02.svg" alt="2. ESP32 board settings (Arduino IDE)" width="100%">
  </picture>
</p>

For each upload:

| Setting | Value |
|---|---|
| Board | **ESP32 Dev Module** |
| Upload Speed | 921600 (drop to 115200 if uploads fail) |
| Flash Frequency | 80MHz |
| Flash Mode | DIO |
| Flash Size | 4MB (32Mb) |
| Partition Scheme | Default |
| Core Debug Level | None |
| Port | your board's `/dev/ttyUSB0` or `/dev/ttyACM0` (check with `ls /dev/tty*` before/after plugging in) |

<a id="3-exact-led-wiring"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-03.svg">
    <img src=".github/readme/light/h-03.svg" alt="3. Exact LED wiring" width="100%">
  </picture>
</p>

Identical wiring on **both** nodes. For each LED: `GPIO pin → 220–330Ω
resistor → LED long leg (anode) → LED short leg (cathode) → GND`.

| LED | GPIO Pin | Meaning |
|---|---|---|
| Green | GPIO 25 | System ready (Wi-Fi connected) |
| Blue | GPIO 26 | Actively scanning BLE |
| Yellow | GPIO 27 | Just sent data to laptop (brief ~150ms flash) |
| Red | GPIO 14 | Wi-Fi down or 3+ consecutive failed HTTP sends |

**LED behavior, exactly as implemented:**
- **Green** is solid ON whenever Wi-Fi is connected, OFF otherwise. It
  does not turn off during scanning — it's a baseline "board is alive
  and networked" indicator.
- **Blue** turns ON for the duration of each 4-second BLE scan and OFF
  once that scan ends. Between scans there's a brief gap while the
  node processes results and sends any HTTP detections/heartbeat —
  normally well under a second unless the network is slow — so Blue
  will blink off momentarily between cycles rather than staying
  literally continuous.
- **Yellow** flashes ON for 150ms every time an HTTP POST (detection or
  heartbeat) succeeds, then turns off automatically — non-blocking, so
  it never stalls scanning.
- **Red** turns ON if Wi-Fi is disconnected, or after 3 consecutive
  failed HTTP sends. It clears the moment a send succeeds again. Red
  and Green can be on/off independently; they're not mutually
  exclusive by design (e.g., Wi-Fi could be up but the server briefly
  unreachable).

These states never conflict with BLE scanning because all LED writes
are plain `digitalWrite()` calls with no `delay()` in the scan path —
timing is handled with `millis()` comparisons only.

<a id="4-exact-nrf-connect-configuration-per-phone"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-04.svg">
    <img src=".github/readme/light/h-04.svg" alt="4. Exact nRF Connect configuration (per phone)" width="100%">
  </picture>
</p>

1. Install **nRF Connect for Mobile** (Nordic Semiconductor) from the
   Play Store / App Store.
2. Open the app and go to the **Advertiser** feature (in recent
   versions this is a dedicated tab or accessible from the app's main
   menu — look for "Advertiser" or a "+" to create a new advertising
   packet).
3. Create a new advertising packet and add an AD (advertising data)
   entry of type **"Local name"** (sometimes labeled "Complete Local
   Name").
4. Set its value to exactly:
   - `ATTEND-KAVIN` on my phone
   - `ATTEND-STUDENT2` on the second phone
   (Case-sensitive — must match `REGISTERED_DEVICES[]` in the firmware
   exactly.)
5. Leave the packet as **non-connectable / general discoverable** —
   connectability isn't needed, only the advertisement matters.
6. Start advertising and **keep the phone screen on and the app in the
   foreground** during testing/demo. Android aggressively throttles or
   stops BLE advertising when the screen locks or the app is
   backgrounded on many OS versions — this is a real limitation, not a
   bug in our code, and it is a practical deployment constraint.

<a id="5-wi-fi-configuration"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-05.svg">
    <img src=".github/readme/light/h-05.svg" alt="5. Wi-Fi configuration" width="100%">
  </picture>
</p>

Set the network name and password in both `.ino` files before flashing. I keep the real password out of this repo:
```cpp
const char* WIFI_SSID     = "Amrita_CHN2";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
```
Do not commit the real password.

**If college Wi-Fi blocks ESP32 ↔ laptop communication** (client/AP
isolation or a captive portal login page — both are common on
institutional networks and would make BLE detection work but HTTP
posts silently fail), switch to a laptop hotspot instead.

**Experimentally observed on this network:** on testing, the college
Wi-Fi (`Amrita_CHN2`) was *not* actually isolating the ESP32 from the
laptop — both addresses fell within the same `/19` subnet and `ping`
succeeded — but round-trip latency was extremely high and inconsistent
(20ms to 6600+ ms, with duplicate packets and up to ~40% loss in some
samples), consistent with a congested or roaming mesh Wi-Fi
deployment. This caused HTTP requests from the ESP32 to time out
(`code=-1` in Serial Monitor) even though the network path itself was
open. The firmware and server timeouts in this project (`HTTP_TIMEOUT_MS
= 8000` on the ESP32, `HEARTBEAT_TIMEOUT_SECONDS = 45` on the server,
and `WiFi.setSleep(false)` to disable ESP32 modem sleep, which
otherwise worsens latency further on a busy AP) were tuned specifically
to tolerate this. If your node still shows frequent `code=-1` failures
after these changes, that's this network's congestion, not a bug — the
hotspot fallback below sidesteps it entirely.

If you still want/need the hotspot fallback:

1. On your CachyOS laptop, create a Wi-Fi hotspot (Settings → Wi-Fi →
   "Turn On Wi-Fi Hotspot", or `nmcli device wifi hotspot ssid <name>
   password <password>` from a terminal).
2. Update `WIFI_SSID` / `WIFI_PASSWORD` in **both** `.ino` files to the
   hotspot's credentials, re-flash both nodes.
3. Find your laptop's new IP on the hotspot interface (`ip addr show`
   — look for the hotspot interface, often `10.42.0.1` by default on
   NetworkManager hotspots) and update `SERVER_IP` in both `.ino`
   files to match.
4. Re-flash both nodes. No server-side changes needed.

<a id="67-flashing-node-1-and-node-2"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-06.svg">
    <img src=".github/readme/light/h-06.svg" alt="6–7. Flashing Node 1 and Node 2" width="100%">
  </picture>
</p>

1. Connect ESP32 #1 via USB-C.
2. Open `esp32_node_1/node_1.ino` in Arduino IDE.
3. Select the correct **Port** (Tools → Port).
4. Click **Upload**.
5. Open **Serial Monitor** at **115200 baud** — confirm you see
   `[NODE_1] Wi-Fi connected. IP: ...`.
6. Disconnect Node 1, connect ESP32 #2.
7. Open `esp32_node_2/node_2.ino`, select its port, **Upload**.
8. Confirm `[NODE_2] Wi-Fi connected. IP: ...` in Serial Monitor.

(Only the `NODE_ID` constant differs between the two files — apart
from the Wi-Fi password, there is nothing to edit before flashing.)

<a id="8-starting-the-flask-server-on-cachyos"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-07.svg">
    <img src=".github/readme/light/h-07.svg" alt="8. Starting the Flask server on CachyOS" width="100%">
  </picture>
</p>

```bash
cd BLE-Classroom-Presence/laptop_server
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 server.py
```

You should see:
```
Multi-Node BLE Presence Verification server starting...
Dashboard: http://11.12.10.198:5000/  (or http://localhost:5000/ locally)
 * Running on all addresses (0.0.0.0)
```

Make sure your laptop's firewall allows inbound connections on port
5000 (on CachyOS with `ufw`: `sudo ufw allow 5000/tcp`; if using
`firewalld`: `sudo firewall-cmd --add-port=5000/tcp --permanent &&
sudo firewall-cmd --reload`).

<a id="9-accessing-the-dashboard"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-08.svg">
    <img src=".github/readme/light/h-08.svg" alt="9. Accessing the dashboard" width="100%">
  </picture>
</p>

From the laptop itself: **http://localhost:5000/**
From any device on the same network: **http://11.12.10.198:5000/**

It auto-refreshes node/device status every 2 seconds and attendance
history every 4 seconds — no manual refresh needed during a demo.

<a id="10-node-by-node-testing"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-09.svg">
    <img src=".github/readme/light/h-09.svg" alt="10. Node-by-node testing" width="100%">
  </picture>
</p>

1. Start the Flask server first.
2. Power **only Node 1**. Confirm on the dashboard: Node 1 shows
   **online**, Node 2 shows **offline**.
3. Start BLE advertising `ATTEND-KAVIN` on the test phone, hold it
   near Node 1.
4. Within ~15–20 seconds you should see Node 1's detection count for
   `ATTEND-KAVIN` climb and its RSSI populate on the dashboard.
5. Repeat with only Node 2 powered.

<a id="11-complete-two-node-testing"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-10.svg">
    <img src=".github/readme/light/h-10.svg" alt="11. Complete two-node testing" width="100%">
  </picture>
</p>

1. Power both nodes, confirm both show **online**.
2. Place the test phone roughly between both nodes, advertising
   `ATTEND-KAVIN`.
3. Watch both nodes' detection counts climb simultaneously on the
   dashboard.
4. Once both nodes reach `MIN_DETECTIONS_PER_NODE_IN_WINDOW` (default
   3) within `PRESENCE_WINDOW_SECONDS` (default 30s), the device's
   badge should flip to **PRESENT**.

<a id="12-attendance-testing"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-11.svg">
    <img src=".github/readme/light/h-11.svg" alt="12. Attendance testing" width="100%">
  </picture>
</p>

1. Once a device shows **PRESENT**, check `data/attendance.csv` — a
   new row should appear with student ID, date, time, both nodes'
   detection status, and both RSSI values.
2. Keep the phone advertising continuously for several more minutes —
   confirm **no duplicate row** is added for the same student on the
   same day (this is the intended duplicate-prevention behavior).
3. Stop advertising, wait past the presence window, then start
   advertising again on the **next day** (or manually test by editing
   the system date, if your setup allows) to confirm a new row is
   created the following day.

<a id="13-troubleshooting"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-12.svg">
    <img src=".github/readme/light/h-12.svg" alt="13. Troubleshooting" width="100%">
  </picture>
</p>

| Symptom | Likely cause | Fix |
|---|---|---|
| Node never shows "online" | Wrong Wi-Fi credentials, or client isolation on college Wi-Fi | Check Serial Monitor for connection errors; try the hotspot fallback (Section 5) |
| Node online, but no detections ever appear | nRF Connect "Local name" doesn't exactly match `REGISTERED_DEVICES[]`, or phone stopped advertising (screen locked/app backgrounded) | Double-check spelling/case; keep phone screen on and app foregrounded |
| Frequent `HTTP POST ... failed, code=-1` in Serial Monitor even though Wi-Fi shows connected | Congested/high-latency college Wi-Fi (verify with `ping <esp32-ip>` from the laptop — very high or wildly varying round-trip times confirm this) | Already mitigated with an 8s HTTP timeout and `WiFi.setSleep(false)`; if it persists, use the hotspot fallback above |
| Detections appear but device never reaches PRESENT | Not enough detections within the window from both nodes | Lower `MIN_DETECTIONS_PER_NODE_IN_WINDOW` or increase `PRESENCE_WINDOW_SECONDS` in `server.py`, or hold the phone closer/longer during testing |
| Red LED stuck on | Node lost Wi-Fi or can't reach `11.12.10.198:5000` | Check laptop firewall (port 5000), confirm laptop and ESP32 are on the same network/subnet |
| Dashboard shows blank/error | Server not running, or wrong IP typed in browser | Confirm `python3 server.py` is running and note the exact IP it prints |
| CSV has duplicate rows for the same student same day | Should not happen with default logic — if it does, check that both node clocks/server weren't restarted mid-test (restarting the server clears `attendance_recorded` in memory) | Restart server only between demo sessions, not during one |

<a id="14-final-deployment-checklist"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-13.svg">
    <img src=".github/readme/light/h-13.svg" alt="14. Final deployment checklist" width="100%">
  </picture>
</p>

- [ ] Both `.ino` files flashed, each printing its own Wi-Fi IP over Serial
- [ ] Both boards' LEDs wired per Section 3
- [ ] Flask server running (`python3 server.py`) on the laptop at 11.12.10.198:5000
- [ ] Dashboard loads and both nodes show **online**
- [ ] Both phones configured in nRF Connect with correct Local Names
- [ ] `data/attendance.csv` exists with header row (pre-created for you)
- [ ] Full walk-through test (Section 11–12) completed at least once before the actual demo
- [ ] Fallback hotspot credentials ready in case college Wi-Fi has client isolation (Section 5)

<a id="15-viva-explanation--how-the-complete-system-works"></a>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/dark/h-14.svg">
    <img src=".github/readme/light/h-14.svg" alt="15. Viva explanation — how the complete system works" width="100%">
  </picture>
</p>

**End-to-end flow:** A phone advertises a fixed BLE "Local Name"
(`ATTEND-KAVIN` / `ATTEND-STUDENT2`) via nRF Connect. Both ESP32 nodes
independently run BLE scans and, whenever they see one of these
registered names, record its RSSI and immediately report it to the
laptop over HTTP (Wi-Fi). The laptop's Flask server timestamps every
observation itself (not the ESP32's clock, avoiding sync issues),
keeps a rolling window of detections per device per node, and applies
a simple rule: **if both nodes have each seen the device at least 3
times in the last 30 seconds, the device is verified present.** RSSI
is recorded and displayed for reference but does **not** gate the
decision by default — it's supporting evidence, since RSSI is affected
by walls, orientation, and multipath and isn't a reliable distance
measurement without experimental calibration, which we have not done yet.
The first time a device flips to "present," one row is written to
`attendance.csv`; further detections that day don't create duplicate
rows. A live dashboard polls the server every 2–4 seconds so the whole
process — node connectivity, live RSSI, and attendance — is visible in
real time.

**Why this isn't ML, majority voting, or identity verification:** the
decision is a fixed, human-readable rule (`count ≥ threshold within a
time window, from both nodes`), not a learned model. Majority voting
needs 3+ nodes to be meaningful — with exactly 2, "majority" would
just mean "both agree," which is already what `REQUIRE_BOTH_NODES_FOR_PRESENCE`
does directly and transparently. The system verifies that a
**registered device** is present, not the identity of whoever is
carrying it, so it does not detect phone-sharing.

---

<p align="center">
  Marked PRESENT: <a href="https://github.com/Kavin-JS">Kavin J S</a>. Both nodes agree.<br>
  <a href="https://kavinjs.me">Portfolio</a> · <a href="https://www.linkedin.com/in/kavinjs/">LinkedIn</a> · <a href="https://leetcode.com/u/kavinjs/">LeetCode</a> · <a href="mailto:kavinjs.dev@gmail.com">Email</a>
</p>
