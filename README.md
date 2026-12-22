# incredidaq-driver

Host-side drivers for Incredivation USB devices (DAQ-100, RLY-100), one
folder per language. Example programs that use them are in
[incredidaq-examples](https://github.com/incredivation/incredidaq-examples).

| Language | Folder | Status |
|---|---|---|
| Python | [python/](python/) | Working: AI, AO and DIO tested on a DAQ-100; relay untested |
| Go, C, C++, Node.js, Julia | | Not started |

Every driver exposes the same operations under the same names where the
language allows, so an example reads the same in each language.

## License

Not open source. Free to use, modify and include in your own software,
including open-source software under permissive licenses, for use with
Incredivation hardware only. See [LICENSE](LICENSE).
