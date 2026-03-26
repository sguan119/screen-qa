from pynput import keyboard
import time

print("=" * 40)
print("TEST 1: pynput keyboard listener")
print("You have 10 seconds. PRESS ANY KEY!")
print("=" * 40)

captured = []

def on_press(key):
    captured.append(key)
    print(f"  CAPTURED: {key}")

listener = keyboard.Listener(on_press=on_press)
listener.start()

for i in range(10, 0, -1):
    print(f"  {i}...")
    time.sleep(1)

listener.stop()
print(f"\nResult: captured {len(captured)} keys")

if len(captured) == 0:
    print("\nFAILED - pynput cannot capture keys.")
    print("Trying PyObjC approach instead...")
    try:
        import objc
        from Quartz import (
            CGEventTapCreate, kCGSessionEventTap,
            kCGHeadInsertEventTap, kCGEventTapOptionListenOnly,
            CGEventMaskBit, kCGEventKeyDown,
            CFMachPortCreateRunLoopSource,
            CFRunLoopGetCurrent, CFRunLoopAddSource,
            kCFRunLoopCommonModes, CFRunLoopRunInMode,
            kCFRunLoopDefaultMode,
        )
        print("Quartz import OK")

        tap_captured = []

        def callback(proxy, event_type, event, refcon):
            tap_captured.append(1)
            print(f"  TAP CAPTURED event type: {event_type}")
            return event

        tap = CGEventTapCreate(
            kCGSessionEventTap,
            kCGHeadInsertEventTap,
            kCGEventTapOptionListenOnly,
            CGEventMaskBit(kCGEventKeyDown),
            callback,
            None,
        )
        if tap is None:
            print("CGEventTapCreate returned None - no permission")
        else:
            print("CGEventTapCreate succeeded! Press keys for 5 seconds...")
            source = CFMachPortCreateRunLoopSource(None, tap, 0)
            CFRunLoopAddSource(CFRunLoopGetCurrent(), source, kCFRunLoopCommonModes)
            for i in range(5):
                CFRunLoopRunInMode(kCFRunLoopDefaultMode, 1.0, False)
            print(f"CGEventTap captured: {len(tap_captured)} keys")
    except ImportError as e:
        print(f"PyObjC not available: {e}")
else:
    print("SUCCESS - pynput works!")
