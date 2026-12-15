#!/usr/bin/env python3
"""Mbox 1 DFU probe/detach/flash. Default mode is read-only probe.
Flashing requires:  mbox_dfu.py flash <image.bin> --yes-i-mean-it
Needs PyUSB + libusb:  pip install pyusb   (macOS: brew install libusb)
"""
import argparse, hashlib, sys, time
try:
    import usb.core, usb.util
except ImportError:
    sys.exit("PyUSB missing: pip install pyusb (macOS also: brew install libusb)")
try:
    import libusb_package
    _backend=libusb_package.get_libusb1_backend()
except Exception:
    _backend=None
VID=0x0dba; RUNTIME=0x1000; DFU=0x1001
def find(pid): return usb.core.find(idVendor=VID,idProduct=pid,backend=_backend)
def find_dfu():
    return find(DFU) or usb.core.find(idVendor=0xffff,idProduct=0xfffe,backend=_backend)
def dfu_functional(extra):
    extra=bytes(extra or b'');i=0
    while i+2<=len(extra):
        ln,typ=extra[i],extra[i+1]
        if typ==0x21 and ln>=7 and i+ln<=len(extra):
            return {'attrs':extra[i+2],'detachTimeout':extra[i+3]|extra[i+4]<<8,
                    'transferSize':extra[i+5]|extra[i+6]<<8,
                    'dfuVersion':(extra[i+7]|extra[i+8]<<8) if ln>=9 else 0}
        if ln<2: break
        i+=ln
    return None
def dfu_info(dev):
    """(interface_number, transferSize) from the DFU interface, or (None,None).
    DFU functional descriptor (type 0x21) normally sits in the interface's
    extra descriptors, not the configuration's, so scan both."""
    for cfg in dev:
        found=dfu_functional(cfg.extra_descriptors)
        for intf in cfg:
            fn=dfu_functional(intf.extra_descriptors) or found
            if intf.bInterfaceClass==0xfe and intf.bInterfaceSubClass==0x01:
                return intf.bInterfaceNumber,(fn or {}).get('transferSize')
            if fn and found is None: found=fn
        if found: return None,found.get('transferSize')
    return None,None
def describe(dev,label):
    print(f"{label}: {dev.idVendor:04x}:{dev.idProduct:04x} bcdDevice={dev.bcdDevice:04x} configs={dev.bNumConfigurations}")
    for cfg in dev:
        print(f" config {cfg.bConfigurationValue} total={cfg.wTotalLength}")
        fn=dfu_functional(cfg.extra_descriptors)
        if fn: print(f"  DFU functional (config): attrs={fn['attrs']:02x} detachTimeout={fn['detachTimeout']}ms transferSize={fn['transferSize']} dfuVersion={fn['dfuVersion']:04x}")
        for intf in cfg:
            print(f"  iface {intf.bInterfaceNumber} alt {intf.bAlternateSetting} class {intf.bInterfaceClass:02x}/{intf.bInterfaceSubClass:02x}/{intf.bInterfaceProtocol:02x}")
            fn=dfu_functional(intf.extra_descriptors)
            if fn: print(f"   DFU functional: attrs={fn['attrs']:02x} detachTimeout={fn['detachTimeout']}ms transferSize={fn['transferSize']} dfuVersion={fn['dfuVersion']:04x}")
            for ep in intf: print(f"   ep {ep.bEndpointAddress:02x} attr {ep.bmAttributes:02x} max {ep.wMaxPacketSize}")
def probe():
    found=False
    for pid,label in [(RUNTIME,'runtime'),(DFU,'DFU upgrade mode')]:
        dev=find_dfu() if pid==DFU else find(pid)
        if dev: describe(dev,label);found=True
    if not found: print("No Mbox found (0dba:1000 or 0dba:1001). Plug it in and retry.")
def detach():
    dev=find(RUNTIME)
    if not dev: sys.exit("Runtime Mbox 0dba:1000 not found.")
    describe(dev,'runtime')
    try: dev.set_configuration()
    except usb.core.USBError as e: print("set_configuration:",e)
    iface,_=dfu_info(dev)
    if iface is None:
        iface=0;print("No DFU runtime interface in descriptors; trying interface 0.")
    print(f"Sending DFU_DETACH to interface {iface}...")
    try: usb.util.claim_interface(dev,iface)
    except usb.core.USBError as e: print("claim_interface:",e)
    try:
        dev.ctrl_transfer(0x21,0,1000,iface,None,timeout=2000)  # DFU_DETACH, wValue=timeout ms
        print("detach accepted, resetting device (DFU spec host reset)...")
        time.sleep(0.2)
        try: dev.reset()
        except usb.core.USBError as e: print("reset result:",e)
    except usb.core.USBError as e:
        print("detach transfer result:",e,"(device may have dropped off bus, that can be normal)")
    for _ in range(20):
        time.sleep(0.5)
        if find(DFU): print("Now in DFU mode:");describe(find(DFU),'DFU');return
    print("Did not reappear as 0dba:1001. Unplug/replug to recover runtime mode.")
def get_status(dev,iface=0):
    data=dev.ctrl_transfer(0xa1,3,0,iface,6,timeout=2000)  # DFU_GETSTATUS
    return data[0],data[1]|data[2]<<8|data[3]<<16,data[4]  # status,pollTimeout,state
def flash(path):
    img=open(path,'rb').read()
    assert len(img)==8192,f"image must be 8192 bytes, got {len(img)}"
    assert img[2:4]==b'\x12\x34',"missing TAS1020A header signature"
    assert sum(img[1:18])&0xff==img[0],"header checksum mismatch"
    print(path,len(img),"sha256",hashlib.sha256(img).hexdigest())
    dev=find_dfu()
    if not dev: sys.exit("DFU device 0dba:1001 / ffff:fffe not found. Run detach first.")
    describe(dev,'DFU')
    iface,size=dfu_info(dev)
    if iface is None: iface=0
    if not size:
        sys.exit("DFU wTransferSize not found in descriptors; not flashing. "
                 "Send the probe output back first - block size must match "
                 "wTransferSize exactly (a short block can end the download early).")
    print(f"DFU interface {iface}, wTransferSize {size}: sending {len(img)} bytes "
          f"in {(len(img)+size-1)//size} blocks.")
    dev.set_configuration();usb.util.claim_interface(dev,iface)
    try:
        status,poll,state=get_status(dev,iface)
        print("status before:",(status,poll,state))
        # CLRSTATUS only in error state; in dfuIDLE this ROM stalls it
        if status!=0 or state==10:
            dev.ctrl_transfer(0x21,4,0,iface,None,timeout=2000)  # DFU_CLRSTATUS
            print("status after clrstatus:",get_status(dev,iface))
        block=0
        for off in range(0,len(img),size):
            chunk=img[off:off+size]
            dev.ctrl_transfer(0x21,1,block,iface,chunk,timeout=5000)  # DFU_DNLOAD
            while True:
                status,poll,state=get_status(dev,iface)
                if state!=4: break  # dfuDNBUSY
                time.sleep(max(poll,10)/1000)
            if status!=0: sys.exit(f"DFU error status {status} state {state} at block {block}")
            print(f" block {block} ({off+len(chunk)}/{len(img)}) state {state}")
            block+=1
        dev.ctrl_transfer(0x21,1,block,iface,None,timeout=5000)  # zero-length: manifestation
        for _ in range(30):
            time.sleep(0.5)
            try:
                status,poll,state=get_status(dev,iface);print(" manifestation status",status,"state",state)
                if state in (2,8): break
            except usb.core.USBError as e:
                print(" device left bus during manifestation:",e);break
    finally:
        try: usb.util.release_interface(dev,iface)
        except Exception: pass
    print("Done. Unplug/replug, then probe. Revert: detach, then flash stock mbox1-firmware-v22-eeprom.bin")
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('cmd',choices=['probe','detach','flash']);ap.add_argument('image',nargs='?');ap.add_argument('--yes-i-mean-it',action='store_true');a=ap.parse_args()
    if a.cmd=='probe':probe()
    elif a.cmd=='detach':detach()
    else:
        if not a.image or not a.yes_i_mean_it: sys.exit("flash needs an image and --yes-i-mean-it")
        flash(a.image)
