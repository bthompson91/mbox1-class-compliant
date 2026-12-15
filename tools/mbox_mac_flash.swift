import Foundation
import IOUSBHost

func findDevice(vendor: Int, product: Int) -> IOUSBHostDevice? {
    let matching = IOServiceMatching("IOUSBHostDevice") as NSMutableDictionary
    matching["idVendor"] = vendor
    matching["idProduct"] = product
    var iterator: io_iterator_t = 0
    guard IOServiceGetMatchingServices(kIOMainPortDefault, matching, &iterator) == KERN_SUCCESS else { return nil }
    let service = IOIteratorNext(iterator)
    guard service != 0 else { return nil }
    return try? IOUSBHostDevice(__ioService: service, options: [], queue: nil, interestHandler: nil)
}

func control(_ device: IOUSBHostDevice, type: UInt8, request: UInt8, value: UInt16, index: UInt16, data: inout Data) throws -> Int {
    var req = IOUSBDeviceRequest()
    req.bmRequestType = type
    req.bRequest = request
    req.wValue = value
    req.wIndex = index
    req.wLength = UInt16(data.count)
    let mutable = NSMutableData(data: data)
    var transferred = 0
    try device.__send(req, data: mutable, bytesTransferred: &transferred, completionTimeout: 5)
    data = mutable as Data
    return transferred
}

let args = CommandLine.arguments
guard args.count == 3 || (args.count == 2 && args[1] == "reset") || ((args.count == 4 && args[1] == "setiface") || (args.count == 3 && args[1] == "selector") || (args.count == 2 && args[1] == "rate48000")) else {
    print("usage: swift mbox_mac_flash.swift detach|flash <image>")
    exit(2)
}

if args[1] == "detach" {
    guard let device = findDevice(vendor: 0x0dba, product: 0x1000) else {
        print("runtime Mbox 0dba:1000 not found")
        exit(1)
    }
    var empty = Data()
    do {
        _ = try control(device, type: 0x21, request: 0x00, value: 1000, index: 0, data: &empty)
        print("detach sent. Unplug/replug into this Mac for DFU.")
    } catch {
        print("detach failed: \(error)")
        exit(1)
    }
} else if args[1] == "flash" {
    let image = try Data(contentsOf: URL(fileURLWithPath: args[2]))
    guard image.count == 8192 else {
        print("image must be 8192 bytes, got \(image.count)")
        exit(1)
    }
    guard let device = findDevice(vendor: 0xffff, product: 0xfffe) else {
        print("DFU device ffff:fffe not found")
        exit(1)
    }
    do {
        // GETSTATUS first; CLRSTATUS only if error state (ROM stalls it idle)
        func status() throws -> (UInt8, UInt8) {
            var data = Data(count: 6)
            _ = try control(device, type: 0xa1, request: 0x03, value: 0, index: 0, data: &data)
            return (data[0], data[4])
        }
        var (err, state) = try status()
        print("initial status error=\(err) state=\(state)")
        if err != 0 || state == 10 {
            var empty = Data()
            _ = try control(device, type: 0x21, request: 0x04, value: 0, index: 0, data: &empty)
            (err, state) = try status()
            print("after CLRSTATUS error=\(err) state=\(state)")
        }
        let blockSize = 64
        var block: UInt16 = 0
        var offset = 0
        while offset < image.count {
            var chunk = Data(image[offset..<min(offset + blockSize, image.count)])
            _ = try control(device, type: 0x21, request: 0x01, value: block, index: 0, data: &chunk)
            (err, state) = try status()
            guard err == 0 else {
                print("block \(block) error=\(err) state=\(state)")
                exit(1)
            }
            block += 1
            offset += blockSize
        }
        print("downloaded \(block) blocks")
        var empty = Data()
        _ = try control(device, type: 0x21, request: 0x01, value: block, index: 0, data: &empty)
        for _ in 0..<10 {
            (err, state) = try status()
            print("manifestation error=\(err) state=\(state)")
            if state == 2 { break }
            Thread.sleep(forTimeInterval: 0.5)
        }
        print("done. Unplug/replug.")
    } catch {
        print("flash failed: \(error)")
        exit(1)
    }
}

if args[1] == "reset" {
    guard let device = findDevice(vendor: 0x0dba, product: 0x1000) ?? findDevice(vendor: 0xffff, product: 0xfffe) else {
        print("no Mbox/DFU device found"); exit(1)
    }
    do { try device.reset(); print("reset sent") } catch { print("reset failed: \(error)"); exit(1) }
}

if args[1] == "setiface" {
    guard let device = findDevice(vendor: 0x0dba, product: 0x1000) else { print("not found"); exit(1) }
    var empty = Data(); let start = Date()
    do {
        _ = try control(device, type: 0x01, request: 0x0b, value: UInt16(args[3])!, index: UInt16(args[2])!, data: &empty)
        print("setiface \(args[2]) alt \(args[3]) ok \(Date().timeIntervalSince(start))s")
    } catch { print("setiface failed \(Date().timeIntervalSince(start))s: \(error)") }
}

if args[1] == "selector" {
    guard let device = findDevice(vendor: 0x0dba, product: 0x1000) else { print("not found"); exit(1) }
    var data = Data([UInt8(args[2])!])
    do { _ = try control(device, type: 0x21, request: 0x01, value: 0x0000, index: 0x0500, data: &data); print("selector set \(args[2]) ok") }
    catch { print("selector failed: \(error)") }
    var get = Data(count: 1)
    do { _ = try control(device, type: 0xa1, request: 0x01, value: 0x0000, index: 0x0500, data: &get); print("selector get", Array(get)) }
    catch { print("selector get failed: \(error)") }
}

if args[1] == "rate48000" {
    guard let device = findDevice(vendor: 0x0dba, product: 0x1000) else { print("not found"); exit(1) }
    for ep: UInt16 in [0x81, 0x02] {
        var data = Data([0x80, 0xbb, 0x00])
        do { _ = try control(device, type: 0x22, request: 0x01, value: 0x0100, index: ep, data: &data); print("rate set ep", ep, "ok") }
        catch { print("rate set ep", ep, "failed: \(error)") }
    }
}
