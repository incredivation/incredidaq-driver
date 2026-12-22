# incredidaq (Python)

Python driver for the Incredivation DAQ-100 (analog input, analog output,
digital I/O) and RLY-100 (24 relays).

## Install

```bash
python3 -m pip install "incredidaq @ git+https://github.com/incredivation/incredidaq-driver#subdirectory=python"
```

To work on the driver itself, clone this repository and run
`python3 -m pip install -e .` in this folder instead.

On macOS and Linux the commands are `python3` and `python3 -m pip`. If the
install fails, upgrade pip first (the one that ships with macOS is old):

```bash
python3 -m pip install --upgrade pip
```

Needs Python 3.9 or newer. `pyusb`, `msgpack` and (on macOS and Windows) a
bundled libusb are installed with it.

- **Linux:** add a udev rule so the device opens without root, then re-plug:
  `ACTION=="add", SUBSYSTEMS=="usb", ATTRS{idVendor}=="2e8a", ATTRS{idProduct}=="1077", MODE="660", GROUP="plugdev"`
  in `/etc/udev/rules.d/50-incredidaq.rules`.
- **Windows:** not yet tested. The vendor interface needs the WinUSB driver.

Only one program can have a module open at a time. Close the IncrediDAQ app
(or any other script) before running yours.

## Use

```python
import incredidaq as iq

ai = iq.open_ai()
ai.configure([0, (2, 3)], rate=100)   # input 0 single-ended, 2 minus 3 differential
print(ai.read_voltage())              # {0: 0.0012, 2: -0.0003}
for scan in ai.stream():              # Scan(time, volts), forever
    print(scan.time, scan.volts)

ao = iq.open_ao()
ao.write(0, 2.5)                      # volts, -12 to +12
ao.write({1: 1.0, 2: -1.0})

dio = iq.open_dio()
dio.set_vcc(3.3)                      # logic level, 1.2 to 5.5 V
dio.write_line(3, True)               # line 3 becomes an output, driven high
print(dio.read_line(4))

relay = iq.open_relay()
relay.energize(1, 5)                  # relays are numbered 1 to 24
relay.release_all()

daq = iq.open_daq()                   # .ai, .ao and .dio of one DAQ-100
```

Every module also has `info()`, `serial`, `temperature()`, `rails()`,
`calibration()`, and raw protocol access through `get()`, `set()` and
`request()`. Each `open_*` takes `serial=` to pick one of several devices, and
every object works as a context manager (`with iq.open_ai() as ai:`).

| Module | Class | Main methods |
|---|---|---|
| Analog input | `AnalogInput` | `configure`, `read_voltage`, `read`, `stream`, `scan_period`, `inputs` |
| Analog output | `AnalogOutput` | `write`, `write_all`, `read_back`, `read_current`, `onewire`, `onewire_read_rom` |
| Digital I/O | `DigitalIO` | `read`, `write`, `configure`, `read_line`, `write_line`, `set_input`, `all_inputs`, `set_vcc`, `get_vcc` |
| Relay | `Relay` | `energize`, `release`, `release_all`, `is_energized`, `get_mask`, `set_mask` |

## Things to know

- The analog input module streams continuously. `configure()` sets which inputs
  and how fast; the setting stays until changed or the board is power-cycled.
  At power-on all 16 inputs are enabled at one scan every 2.4 s.
- `Scan.time` is derived from the module's packet counter and scan period. The
  raw `timePps`/`time` packet fields are not used.
- The module applies its stored calibration itself. Readings are in volts.
- Calibration writing and the bootloader command are deliberately not wrapped.

## Tests

```bash
python3 -m pip install -e ".[dev]"
python3 -m pytest
```

These run without hardware. The `Relay` class has not been run against a real
RLY-100 yet.
