# Contributing

Compatibility reports and focused pull requests are welcome.

For a printer report, include:

- The Bluetooth advertising name and model printed on the device or box.
- The companion phone app name.
- Whether `list_printers` sees it.
- The advertised service UUIDs and the print service/write/notify UUIDs, if known.
- Whether a status check, blank feed, text, and image print succeed.

Do not post Bluetooth captures containing unrelated personal device data. New protocol families should be implemented as explicit profiles instead of being guessed from a similar product shell.

Before submitting code, run:

```bash
./scripts/build-driver
python3 -m py_compile scripts/server.py
```

The project intentionally keeps runtime dependencies at zero: Python standard library plus native macOS frameworks.
