# Mbox 1 class-compliant firmware

Patched firmware for the original Digidesign Mbox (Mbox 1) that makes it
enumerate as a standard USB Audio Class 1 device. No vendor driver needed:
the operating system's built-in USB audio driver binds to it.

## What you get

- USB Audio Class 1, 2 channels, 24-bit, 44.1 kHz and 48 kHz
- Playback only for now: no capture interface is advertised, so the
  analogue and S/PDIF inputs do not appear as recording devices yet
- Line/headphone output endpoint
- Based on Digidesign firmware v22, so units on older firmware also pick up
  the v22 fixes (including the white-noise burst fix for firmware below 0.22)

## Tested

- macOS 26.6.2 on Apple Silicon: playback confirmed at 48 kHz, music
  playing through the Mbox with the built-in driver.
- Windows 10, built-in `usbaudio` driver: playback confirmed at 48 kHz
  with an earlier build of this firmware. This exact image still needs a
  Windows retest.
- Capture is not working yet and is not advertised in this image.

## Files

- `firmware/mbox1-uac.bin` - patched firmware image (8192 bytes)
  SHA-256 `c1413ece862c53f9e90948a77538012a7c231f548700b54aa68965384f868178`
- `firmware/mbox1-stock-v22.bin` - stock Digidesign v22 image, for reverting
  SHA-256 `db7be56f3fd2e65726dde13521c0c2a7283d2493281e85048f3cba28ef90c6a6`
- `tools/mbox_dfu.py` - probe / detach / flash tool (Python 3, PyUSB)
- `tools/mbox_mac_flash.swift` - detach / flash tool for macOS (Swift,
  no install needed): `swift tools/mbox_mac_flash.swift detach firmware/mbox1-uac.bin`,
  unplug/replug, then `swift tools/mbox_mac_flash.swift flash firmware/mbox1-uac.bin`,
  unplug/replug again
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
