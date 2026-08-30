---
name: cat-printer
description: Discover and print physical notes, checklists, receipts, labels, banners, and images on nearby Cat/Meow BLE pocket thermal printers. Use when the user asks to print something, put a task result on paper, select a pocket printer, or check printer availability.
---

# Cat Thermal Printer

Use the `cat_printer` MCP tools for compatible physical thermal printers.

## Select a printer

- If the user names a printer, pass that name or UUID in the `printer` field.
- If no printer is named and only one compatible device is nearby, use it automatically.
- If more than one compatible device may be nearby, call `list_printers`. Ask which one to use unless the user's wording identifies it.
- Use `printer_status` for read-only diagnostics. It does not consume paper.

## Choose a layout

- `print_note`: prose, reminders, quotes, summaries, and final task results.
- `print_checklist`: tasks, shopping lists, packing lists, and procedures.
- `print_receipt`: aligned label/value data, totals, and compact reports.
- `print_label`: boxed names, storage labels, warnings, and captions.
- `print_banner`: one large headline with an optional subtitle.
- `print_image`: an existing local image path supplied or approved by the user.
- `feed_paper`: advance paper only when requested or needed after a cramped print.

When the user asks to print the result of a larger task, complete the task first, condense the result for 384-pixel paper, then print it. Preserve the user's language; Cyrillic is supported.

An explicit request to print authorizes preparing a tool call, but the app still asks for physical-action approval. Never silently print secrets, credentials, private keys, or unrelated private content.

This plugin targets the Cat/Meow BLE `0x5178` protocol family, not every Bluetooth or receipt printer. If discovery fails, ask the user to turn the printer on, close its phone app, and check the compatibility guide in the plugin repository.
