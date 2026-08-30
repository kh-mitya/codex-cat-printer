# Cat Thermal Printer for Codex

[Русская версия](README.ru.md) · [Linux setup](docs/LINUX.md) · [Compatibility](docs/COMPATIBILITY.md) · [MIT License](LICENSE)

Print directly from Codex to inexpensive 58 mm Bluetooth pocket printers—without FunPrint, a phone app, cloud services, or Python packages.

The plugin discovers nearby printers, lets Codex choose a specific device by name or UUID, and exposes purpose-built layouts for notes, checklists, receipts, labels, banners, and images.

> **Platforms:** macOS and Linux. **Protocol:** Cat/Meow BLE `0x5178`, usually `AE30` + `AE01`/`AE02`. **Tested hardware:** MX10 (ALE-HOP 1684000).

## Install

Paste this into a terminal:

```bash
codex plugin marketplace add kh-mitya/codex-cat-printer && codex plugin add cat-printer@codex-cat-printer
```

Restart Codex or open a new task, turn the printer on, close its phone app, and say:

> Find my pocket printer and print “Hello from Codex”.

On macOS, the native helper is built from source automatically on first use. If macOS asks for Bluetooth access, allow it. If Xcode Command Line Tools are missing, run `xcode-select --install` once.

On Debian/Ubuntu, install the system prerequisites before the first Codex task:

```bash
sudo apt install bluez python3-venv fonts-dejavu-core
sudo systemctl enable --now bluetooth
```

The plugin then creates an isolated Python environment automatically and uses BlueZ through Bleak. It does not modify the system Python. See [Linux setup and troubleshooting](docs/LINUX.md).

## What you can ask

- “Print the final summary of this task.”
- “Print this shopping list as a checklist.”
- “Make a boxed label: **CABLES / USB-C**.”
- “Print these totals like a receipt.”
- “Print this image with ordered dithering.”
- “Show me the nearby compatible printers.”
- “Use printer `MX10` for this task.”

When several compatible printers are nearby, Codex can list them and target one by its Bluetooth name, stable macOS CoreBluetooth UUID, or Linux MAC address.

## Layout modes

| Mode | Best for |
| --- | --- |
| Note | Summaries, reminders, quotes, short documents |
| Checklist | Tasks, shopping, packing, procedures |
| Receipt | Label/value rows, totals, small reports |
| Label | Storage labels, names, warnings |
| Banner | Large centered headlines |
| Image | PNG, JPEG, HEIC, GIF, TIFF, or BMP with dithering |
| Feed | Advancing blank paper |

All physical print tools request Codex approval. Discovery and status checks are read-only.

## Compatible printers

This does **not** claim to support every Bluetooth printer. It supports the reverse-engineered Cat/Meow BLE family whose devices typically:

- print at 384 dots across on 58 mm thermal paper;
- advertise an `AF30` or `AE30` BLE service;
- expose service `AE30` with write characteristic `AE01` and notify characteristic `AE02`;
- accept packets beginning with `0x51 0x78`.

Reported models in this protocol family include `GB01`, `GB02`, `GB03`, `GT01`, `YT01`, `MX05`, `MX06`, `MX08`, `MX10`, `MXTP`, `C9`, and `PD01`. Models are often rebranded, so the Bluetooth advertising name is more useful than the store listing.

Only the MX10 has been physically verified by this project so far. Other listed models are **expected compatibility**, based on public protocol implementations, and need community reports. See the full [compatibility guide](docs/COMPATIBILITY.md).

Classic-Bluetooth `YHK-xxxx`/WalkPrint devices, ESC/POS receipt printers, PeriPage, NIIMBOT, Phomemo, and unrelated label printers use other protocols unless they explicitly expose the same Cat/Meow BLE signature.

## How it works

```text
Codex task → cat-printer skill → local STDIO MCP server
           ├→ macOS native driver → CoreBluetooth → printer
           └→ Linux Python driver → BlueZ/Bleak → printer
```

- Text is rendered locally with AppKit on macOS or Pillow on Linux, so Unicode and Cyrillic work.
- Images are resized to 384 pixels and converted to 1-bit rows.
- Communication stays on the Mac and nearby Bluetooth link.
- The plugin never contacts FunPrint or a printer vendor cloud.

## Multiple printers and custom names

Use the Bluetooth name or UUID returned by `list_printers` in any print request. For example:

> Print the result on `GB01`.

> Use printer `YOUR-PRINTER-UUID`.

You can also set `CAT_PRINTER_SELECTOR` in the MCP environment when maintaining a custom installation. An explicit tool argument takes priority.

## Development

Run the platform-neutral checks:

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile scripts/server.py scripts/cat_protocol.py scripts/linux_driver.py
```

On macOS, build and inspect with `./scripts/build-driver` and `./bin/cat-printer-driver list`.
On Linux, run `./scripts/setup-linux` and `./scripts/linux-driver list`.

Render a job without consuming paper:

```bash
printf '%s' '{"mode":"label","title":"PREVIEW","body":"No paper used"}' \
  | ./bin/cat-printer-driver render /tmp/cat-printer-preview.png
```

The macOS runtime uses native Foundation, AppKit, and CoreBluetooth frameworks. Linux dependencies are isolated in the plugin's `.venv` and listed in `requirements-linux.txt`.

## Privacy and safety

Everything runs locally. Print content and image paths are passed to a local process, then raster data is sent over Bluetooth. No telemetry is included.

Thermal paper is consumable and may contain chemicals such as BPA/BPS depending on the roll. Follow the paper manufacturer's handling guidance. The project is unofficial and is not affiliated with ALE-HOP, FunPrint, or any printer manufacturer.

## Credits

The device protocol is proprietary and undocumented. See [Acknowledgements](ACKNOWLEDGEMENTS.md) for the reverse-engineering projects used as protocol references. The implementation is MIT-licensed.

Codex plugin packaging follows the [official OpenAI plugin documentation](https://developers.openai.com/plugins/build/plugins).
