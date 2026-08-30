# Compatibility

## Support boundary

The plugin implements one specific reverse-engineered printer family: Cat/Meow BLE devices using the `0x5178` packet protocol and a 384-dot print head. Similar plastic cases or the same phone app do not guarantee protocol compatibility.

### Hardware verified by this project

| Model | Store identity | Bluetooth | Result |
| --- | --- | --- | --- |
| MX10 | ALE-HOP 1684000 / FunPrint | Advertises `AF30`; connects through `AE30`, `AE01`, `AE02` | macOS: text, Cyrillic, layouts, images, status, and feed verified. Linux verification in progress |

### Reported in compatible open-source implementations

These models are candidates, not all physically tested here:

- GB01, GB02, GB03
- GT01, YT01
- MX05, MX06, MX08, MX10, MXTP
- C9
- PD01

The list comes from public implementations including [NaitLee/Cat-Printer](https://github.com/NaitLee/Cat-Printer), [JJJollyjim/catprinter](https://github.com/JJJollyjim/catprinter), [rhnvrm/catprinter](https://github.com/rhnvrm/catprinter), and [MeowPrinter](https://github.com/thiagokokada/MeowPrinter).

## What the plugin detects

A device is considered a likely candidate when at least one of these is true:

1. It advertises service `AF30` or `AE30`.
2. Its Bluetooth name starts with a known family prefix such as `GB`, `GT`, `YT`, `MX`, `C9`, or `PD`.
3. The user explicitly supplies its Bluetooth name, CoreBluetooth UUID, or Linux MAC address.

Before printing, the driver still requires service `AE30` or `AF30` and write characteristic `AE01`. Notify characteristic `AE02` is used when available.

The packet protocol is:

```text
51 78  COMMAND  00  LENGTH_LO  LENGTH_HI  PAYLOAD...  CRC8  FF
```

Raster rows are 48 bytes (384 pixels), least-significant bit first on the wire.

## Commonly incompatible families

- `YHK-xxxx` / WalkPrint devices that use Bluetooth Classic.
- ESC/POS receipt printers over USB, serial, TCP, or Bluetooth Classic.
- PeriPage, NIIMBOT, Phomemo, and label-printer families with their own packet formats.
- Devices exposing only vendor-specific GATT services without `AE01` and the `0x5178` protocol.

Some storefronts reuse names, cases, and apps. Treat protocol evidence as authoritative, not the product photo.

## Trying an unknown printer

1. Turn the printer on and disconnect/close its phone app.
2. Ask Codex: “List nearby compatible pocket printers.”
3. If it appears, run a read-only status check by name or UUID.
4. Try a short label at low density.
5. Report the model and results using [CONTRIBUTING.md](../CONTRIBUTING.md).

If discovery shows nothing, the device probably uses a different BLE signature or Bluetooth Classic. Adding another family requires a separate explicit protocol profile; do not send guessed commands to unknown hardware.
