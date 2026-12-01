
# HTGDO ESPHome firmware

ESPHome firmware for HTGDO-v2, based on the upstream ratgdo ESPHome component.
The unified HTGDO-v2 configs support both HTGDO-v2.2 and HTGDO-v2.5 boards.
They use the upstream ratgdo32 v32board pin mapping and support Security+ 1.0
and Security+ 2.0 openers.

## Web Installer

Official release artifacts are published from manual releases tagged
`htgdo-v2-esphome-N`, for example `htgdo-v2-esphome-5`. Earlier releases
use the `htgdo-v2.2-esphome-N` format.

The [Web Installer](https://henrywang6.github.io/HTGDO-v2-ESPHome-firmware/)
defaults to the highest-numbered official release. When a newer prerelease is
available for both protocols, select **Include pre-release** to use it for USB
installation and OTA downloads. The checkbox starts unchecked.

The installer presents one protocol name and one release version. Official
release versions use the exact GitHub tag, such as
`htgdo-v2-esphome-5`. The firmware identities stored on the device are
`htgdo.secplus2` and `htgdo.secplus1`; they remain stable across releases so
the installer can distinguish updates from protocol changes.

ESP Web Tools shows the device node name (for example `garage-door-xxxxxx`) in
the dialog header. Its install/update action and confirmation text use the
friendly protocol name, while the connected firmware row shows the stable
identity and exact release tag.

Each release publishes these customer-facing assets:

- `secplus2-manifest.json` and `secplus1-manifest.json`
- `<release-tag>-secplus2.factory.bin` and `<release-tag>-secplus1.factory.bin`
- `<release-tag>-secplus2.ota.bin` and `<release-tag>-secplus1.ota.bin`
- `SHA256SUMS`

The `ESPHome Version` diagnostic entity reports the ESPHome build-tool version.
It is separate from the hardware-linked firmware release tag above.

## First use after adding to Home Assistant

The ESPHome firmware will allow you to open the door to any position after calibration. To calibrate the door, open and close it once without stopping.

<img width="560" alt="position_demo" src="https://github.com/RATGDO/esphome-ratgdo/assets/663432/22a9873e-67bb-4b2f-bb32-70047cfe666d">

## ESPHome configs

| Board | Chip | Protocol | Config |
|-------|------|----------|--------|
| HTGDO-v2.2 and HTGDO-v2.5 | ESP32 | Security+ 2.0 | [htgdo_v2_secplus2.yaml](static/htgdo_v2_secplus2.yaml) |
| HTGDO-v2.2 and HTGDO-v2.5 | ESP32 | Security+ 1.0 | [htgdo_v2_secplus1.yaml](static/htgdo_v2_secplus1.yaml) |

The legacy `static/htgdo_v2_2_*` URLs forward to the unified configs so shipped
v2.2 devices can still be adopted in the ESPHome Dashboard.

An optional hardware obstruction sensor can be connected to GPIO4 on v2.5.
When there are no GPIO4 pulses, including on v2.2 where the pin is unconnected,
the firmware uses obstruction status from opener messages.

Both configs provide a **Factory reset** button in Home Assistant and the
device web interface. Pressing it erases the device's saved Wi-Fi credentials
and other ESPHome preferences, then reboots into the initial provisioning flow
with the `HTGDO Setup` access point. It does not remove the device entry from
Home Assistant or erase any paired remotes, keypads, or wall controls from the
garage door opener. Remove the Home Assistant entry separately when transferring
the device. The current device web interface and native API have no
authentication, so use this control only on a trusted local network.

Upstream reference configs are kept in this repo for comparison. Pull-request
CI runs the Python tests and compiles the two unified configs, one per
protocol. The manual release workflow publishes official binaries and updates
the GitHub Pages installer.

## Release workflow

- `publish_prerelease` builds both protocols, verifies their project metadata
  and checksums, publishes a GitHub prerelease, and refreshes the installer.
  For the current configurations, use a tag such as `htgdo-v2-esphome-5`.
- `promote` verifies the published prerelease's source commit, manifests, and
  checksums, then clears its prerelease flag and refreshes the installer from
  the existing release assets. The highest official version becomes the
  default.
- `sync_pages` refreshes the installer using published release assets. Leave
  the tag blank. This operation leaves releases untouched.

Pages compares version numbers across both `htgdo-v2.2-esphome-N` and
`htgdo-v2-esphome-N` tags and shows a prerelease only when its number is greater
than the official version.

![Home Assistant Screen Shot](static/hass.png)

## ESP32 Framework

The unified HTGDO-v2 and upstream v32board configs use the ESP-IDF
framework.
