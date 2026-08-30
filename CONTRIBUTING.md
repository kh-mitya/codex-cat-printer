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
python3 -m unittest discover -s tests -v
python3 -m py_compile scripts/server.py scripts/cat_protocol.py scripts/linux_driver.py
```

On macOS, also rebuild the native helper:

```bash
./scripts/build-driver
```

On Linux, prepare the isolated runtime and test a render without consuming paper:

```bash
./scripts/setup-linux
printf '%s' '{"mode":"label","title":"LINUX","body":"Render test"}' \
  | ./scripts/linux-driver render /tmp/cat-printer-linux.png
```

The macOS runtime uses native Apple frameworks and has no third-party runtime dependencies. The Linux runtime keeps Bleak and Pillow in a plugin-local virtual environment.
