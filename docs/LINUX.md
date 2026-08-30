# Linux support

The Linux runtime talks to the printer through the host's BlueZ service using
[Bleak](https://bleak.readthedocs.io/) and renders 384-pixel raster jobs with
[Pillow](https://pillow.readthedocs.io/). It does not pair the printer as a
desktop printer and does not use CUPS.

## System prerequisites

Debian and Ubuntu:

```bash
sudo apt update
sudo apt install bluez python3-venv fonts-dejavu-core
sudo systemctl enable --now bluetooth
```

Then verify the adapter:

```bash
bluetoothctl show
rfkill list bluetooth
```

Bluetooth should report `Powered: yes`, and rfkill should show neither a soft
nor hard block.

## Plugin runtime

`scripts/run-mcp` detects Linux automatically. On first launch it invokes:

```bash
./scripts/setup-linux
```

The setup creates `.venv/` inside the installed plugin and installs the pinned
dependency ranges from `requirements-linux.txt`. It never uses `sudo` and does
not modify the system Python installation.

For development, run setup manually and test discovery:

```bash
./scripts/setup-linux
./scripts/linux-driver list
./scripts/linux-driver status MX10
```

Render tests do not require Bluetooth and do not consume paper:

```bash
printf '%s' '{"mode":"note","title":"TEST","body":"Linux render"}' \
  | ./scripts/linux-driver render /tmp/cat-printer-test.png
```

## Selection and tuning

- `CAT_PRINTER_SELECTOR`: default Bluetooth name or Linux MAC address.
- `CAT_PRINTER_FONT`: regular Unicode TrueType font path.
- `CAT_PRINTER_FONT_BOLD`: bold Unicode TrueType font path.
- `CAT_PRINTER_PACKET_DELAY_MS`: delay between protocol packets; default `22`.
- `CAT_PRINTER_LIST_SCAN_SECONDS`: discovery time for `list`; default `8`.
- `CAT_PRINTER_STATUS_SCAN_SECONDS`: discovery time for `status`; default `12`.
- `CAT_PRINTER_PRINT_SCAN_SECONDS`: discovery time before printing; default `20`.

The driver prefers DejaVu Sans and falls back to Liberation Sans. Install
`fonts-dejavu-core` for reliable Cyrillic output.

## Troubleshooting

If the printer is visible from a phone or Mac but not Linux:

1. Close FunPrint and any other process connected to the printer.
2. Confirm that `bluetoothctl show` reports a powered controller.
3. Run `bluetoothctl scan le`, wait at least 20 seconds, then run
   `bluetoothctl scan off`.
4. Restart the printer and repeat `./scripts/linux-driver list`.
5. Inspect BlueZ logs with `journalctl -u bluetooth --since -10m`.

These printers are BLE peripherals. Normal desktop pairing is not required and
may fail even when direct GATT printing works.
