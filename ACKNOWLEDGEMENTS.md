# Acknowledgements and protocol references

This implementation was written for this project using macOS CoreBluetooth, AppKit, Foundation, and the Python standard library. The proprietary printer protocol is undocumented by the device vendors, so its packet format and device-family compatibility were cross-checked against public reverse-engineering work:

- [WerWolv — Hacking a Cat Printer](https://werwolv.net/blog/cat_printer)
- [rbaron/catprinter](https://github.com/rbaron/catprinter)
- [NaitLee/Cat-Printer](https://github.com/NaitLee/Cat-Printer)
- [JJJollyjim/catprinter](https://github.com/JJJollyjim/catprinter)
- [rhnvrm/catprinter and PD01 protocol notes](https://github.com/rhnvrm/catprinter)

The first hardware target and validation device was an MX10 sold by ALE-HOP as model 1684000 and normally used through FunPrint.

No vendor SDK, FunPrint code, cloud service, or phone-app credentials are included.
