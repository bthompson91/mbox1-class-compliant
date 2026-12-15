# Mbox 1 class-compliant firmware

Patched firmware for the original Digidesign Mbox (Mbox 1) that makes it
enumerate as a standard USB Audio Class 1 device. No vendor driver needed:
the operating system's built-in USB audio driver binds to it.

## What you get

- USB Audio Class 1, 2 channels, 24-bit, 44.1 kHz and 48 kHz
- Separate capture and playback streaming interfaces
- Analogue and S/PDIF input endpoints, line output endpoint
- Based on Digidesign firmware v22, so units on older firmware also pick up
  the v22 fixes (including the white-noise burst fix for firmware below 0.22)

## Tested

- Windows 10, built-in `usbaudio` driver: device starts cleanly, playback
  confirmed at 48 kHz with test tones, left and right channels correct.
- Capture, macOS and other Windows versions: not yet tested. Reports welcome.

## Files

- `firmware/mbox1-uac.bin` - patched firmware image (8192 bytes)
  SHA-256 `39a006ebaeea672ab32c2fcd2cfc501cf34d40c8f21939a8749b8572adc813c9`
- `firmware/mbox1-stock-v22.bin` - stock Digidesign v22 image, for reverting
  SHA-256 `db7be56f3fd2e65726dde13521c0c2a7283d2493281e85048f3cba28ef90c6a6`
- `tools/mbox_dfu.py` - probe / detach / flash tool (Python 3, PyUSB)
- `tools/winusb/` - Windows WinUSB driver package used to talk to the device
  during flashing (self-signed, installed with `install_winusb.ps1` as admin)

## Flashing

You need Python 3 with PyUSB and a libusb backend
(`pip install pyusb libusb-package` on Windows). On Windows, first bind
WinUSB to the Mbox interface by running `tools/winusb/install_winusb.ps1`
from an elevated PowerShell. On Linux, run as root or add a udev rule.

```text
python tools/mbox_dfu.py probe
python tools/mbox_dfu.py detach
```

Detach only takes effect after a physical unplug/replug. The Mbox then
re-enumerates in DFU upgrade mode as `ffff:fffe`. On Windows, run
`install_winusb.ps1` again so WinUSB binds to that mode too. Then:

```text
python tools/mbox_dfu.py flash firmware/mbox1-uac.bin --yes-i-mean-it
```

Unplug and replug again. The Mbox should now appear as a normal USB audio
device. On Windows, remove the WinUSB driver package afterwards
(`pnputil /delete-driver oemXX.inf /uninstall /force`, using the published
name shown when it was installed) so the built-in audio driver can bind.

## Reverting

Same process, flashing `firmware/mbox1-stock-v22.bin` instead. You will need
WinUSB bound to the control interface again first on Windows, since the audio
driver will be holding it.

## Warning

This writes to the Mbox's EEPROM. It worked on the one unit tested, and the
chip's boot ROM falls back to DFU mode if an image is invalid, so a bad flash
should be recoverable by flashing again. That is not a guarantee. Flash at
your own risk, and keep the stock image handy.

Not affiliated with Avid or Digidesign. Mbox is their product; this is a
hobbyist patch for hardware they no longer support.
