#!/usr/bin/env python3
"""Daily time sync for the Xiaomi LYWSD02MMC e-ink temperature/humidity monitor.

The stock firmware exposes a GATT time characteristic that accepts
``uint32_le(UTC epoch) + int8(timezone_hours)``. This script writes the current
host time in a short-lived connection, so the display stays accurate without
flashing firmware, extracting bindkeys, or using the Xiaomi cloud.

Designed to be invoked once per day by the Windows Task Scheduler.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import struct
import sys
import time
from pathlib import Path

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

SERVICE_UUID = "ebe0ccb0-7a0a-4b0c-8a1a-6ff2997da3a6"
TIME_UUID = "ebe0ccb7-7a0a-4b0c-8a1a-6ff2997da3a6"
BATTERY_UUID = "ebe0ccc4-7a0a-4b0c-8a1a-6ff2997da3a6"
MI_SERVICE_UUID = "0000fe95-0000-1000-8000-00805f9b34fb"

DEVICE_NAME = "LYWSD02MMC"
PRODUCT_IDS = {0x2542, 0x16E4}  # Hardware revisions of LYWSD02MMC

TIME_PAYLOAD = struct.Struct("<Ib")
MAC_PATTERN = re.compile(r"^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
PLACEHOLDER_MAC = "AA:BB:CC:DD:EE:FF"

log = logging.getLogger("lywsd02mmc_clock")


def setup_logging(log_file: Path, console: bool) -> None:
    """Configure plain UTF-8 logging with a single stable format."""
    log.setLevel(logging.INFO)
    log.handlers.clear()
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    try:
        handler: logging.Handler = logging.FileHandler(log_file, encoding="utf-8")
    except OSError as exc:
        print(f"Cannot open log file {log_file}: {exc}", file=sys.stderr)
        handler = logging.NullHandler()
    handler.setFormatter(formatter)
    log.addHandler(handler)

    if console:
        stream = logging.StreamHandler(sys.stdout)
        stream.setFormatter(formatter)
        log.addHandler(stream)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments; the MAC can also come from an environment variable."""
    parser = argparse.ArgumentParser(
        description="Sync the clock of a Xiaomi LYWSD02MMC over BLE GATT."
    )
    parser.add_argument(
        "--mac",
        default=os.environ.get("LYWSD02MMC_MAC", PLACEHOLDER_MAC),
        help="Device MAC address, e.g. AA:BB:CC:DD:EE:FF (or env LYWSD02MMC_MAC)",
    )
    parser.add_argument(
        "--timezone",
        type=int,
        default=8,
        help="Signed timezone offset in hours written to the device (default: 8)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Discovery and connection timeout in seconds (default: 30)",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=1,
        help="Extra attempts after the first failure (default: 1)",
    )
    parser.add_argument(
        "--offset-hours",
        type=float,
        default=0.0,
        help="Write now plus this offset in hours; used for manual clock checks",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Write a time one hour behind, pause, then write the correct time back",
    )
    parser.add_argument(
        "--hold-seconds",
        type=float,
        default=20.0,
        help="Pause between the two writes in --verify mode (default: 20)",
    )
    parser.add_argument(
        "--no-battery",
        action="store_true",
        help="Skip reading the battery level characteristic",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=Path("clock_sync.log"),
        help="Log file path, relative to the current working directory",
    )
    parser.add_argument(
        "--console",
        action="store_true",
        help="Also print log lines to stdout",
    )
    parser.add_argument(
        "--discover",
        action="store_true",
        help="Scan for the device, print its MAC to stdout, and exit without writing",
    )

    args = parser.parse_args()
    if args.discover:
        return args
    args.mac = args.mac.upper().strip()
    if not MAC_PATTERN.fullmatch(args.mac):
        parser.error(f"Invalid MAC address: {args.mac}")
    if not -12 <= args.timezone <= 14:
        parser.error("--timezone must be between -12 and 14")
    if args.retries < 0 or args.timeout <= 0 or args.hold_seconds < 0:
        parser.error("timeout, retries and hold-seconds must be non-negative")
    return args


def build_payload(utc_epoch: int, timezone: int, offset_hours: float = 0.0) -> tuple[int, bytes]:
    """Return the target UTC epoch and the 5-byte GATT write payload."""
    target = int(utc_epoch + offset_hours * 3600)
    return target, TIME_PAYLOAD.pack(target & 0xFFFFFFFF, timezone)


async def discover_device(mac: str, timeout: float):
    """Actively scan until the target MAC appears; WinRT needs this before connecting."""
    deadline = time.monotonic() + timeout
    async with BleakScanner(scanning_mode="active") as scanner:
        while True:
            for device in scanner.discovered_devices:
                if device.address.upper() == mac:
                    return device
            if time.monotonic() >= deadline:
                return None
            await asyncio.sleep(0.2)


async def discover_mac(timeout: float) -> str | None:
    """Find an LYWSD02MMC by advertised name or MiBeacon product id (read-only)."""
    found: list[str] = []

    def callback(device, adv) -> None:
        if found:
            return
        if (adv.local_name or device.name) == DEVICE_NAME:
            found.append(device.address.upper())
            return
        payload = adv.service_data.get(MI_SERVICE_UUID)
        if payload and len(payload) >= 4:
            product_id = payload[2] | (payload[3] << 8)
            if product_id in PRODUCT_IDS:
                found.append(device.address.upper())

    async with BleakScanner(detection_callback=callback, scanning_mode="active"):
        deadline = time.monotonic() + timeout
        while not found and time.monotonic() < deadline:
            await asyncio.sleep(0.2)
    return found[0] if found else None


async def write_clock(args: argparse.Namespace, utc_epoch: int, timezone: int,
                      offset_hours: float = 0.0) -> bool:
    """Connect briefly, write the time, verify readback, and optionally read battery."""
    target, payload = build_payload(utc_epoch, timezone, offset_hours)
    started = time.monotonic()

    device = await discover_device(args.mac, args.timeout)
    if device is None:
        log.warning("mac=%s result=not_found stage=discover", args.mac)
        return False

    async with BleakClient(device, timeout=args.timeout) as client:
        if not client.is_connected:
            log.warning("mac=%s result=not_connected stage=connect", args.mac)
            return False

        await client.write_gatt_char(TIME_UUID, payload, response=True)
        raw = await client.read_gatt_char(TIME_UUID)
        if len(raw) < TIME_PAYLOAD.size:
            log.warning("mac=%s result=short_readback len=%d", args.mac, len(raw))
            return False

        read_utc, read_tz = TIME_PAYLOAD.unpack_from(raw)
        if abs(read_utc - target) > 2 or read_tz != timezone:
            log.warning(
                "mac=%s result=readback_mismatch target=%d read=%d target_tz=%d read_tz=%d",
                args.mac, target, read_utc, timezone, read_tz,
            )
            return False

        battery = None
        if not args.no_battery:
            batt_raw = await client.read_gatt_char(BATTERY_UUID)
            if batt_raw:
                battery = batt_raw[0]

    elapsed = time.monotonic() - started
    log.info(
        "mac=%s result=ok utc=%d tz=%d battery=%s elapsed=%.1fs",
        args.mac, target, timezone, battery if battery is not None else "n/a", elapsed,
    )
    return True


async def run_once(args: argparse.Namespace, utc_epoch: int, timezone: int) -> None:
    """Perform one sync with bounded retries; failures only produce log lines."""
    for attempt in range(args.retries + 1):
        try:
            if await write_clock(args, utc_epoch, timezone, args.offset_hours):
                return
        except (BleakError, OSError, asyncio.TimeoutError, TimeoutError, ValueError) as exc:
            log.warning(
                "mac=%s attempt=%d result=error type=%s msg=%s",
                args.mac, attempt + 1, type(exc).__name__, str(exc)[:160],
            )
        if attempt < args.retries:
            await asyncio.sleep(2.0)
    log.error("mac=%s result=failed attempts=%d", args.mac, args.retries + 1)


async def run_verify(args: argparse.Namespace, timezone: int) -> None:
    """Write a deliberately wrong time, pause, then restore the correct time."""
    now = int(time.time())
    log.info("mac=%s mode=verify step=write_offset offset_hours=-1", args.mac)
    try:
        if not await write_clock(args, now, timezone, offset_hours=-1.0):
            log.error("mac=%s mode=verify result=failed_at_first_write", args.mac)
            return
    except (BleakError, OSError, asyncio.TimeoutError, TimeoutError, ValueError) as exc:
        log.error(
            "mac=%s mode=verify result=failed_at_first_write type=%s msg=%s",
            args.mac, type(exc).__name__, str(exc)[:160],
        )
        return

    log.info(
        "mac=%s mode=verify step=observe hold=%.0fs (check the e-ink display now)",
        args.mac, args.hold_seconds,
    )
    await asyncio.sleep(args.hold_seconds)

    log.info("mac=%s mode=verify step=restore", args.mac)
    await run_once(args, int(time.time()), timezone)


def main() -> int:
    """Entry point; always exits cleanly after logging the outcome."""
    args = parse_args()
    if args.discover:
        mac = asyncio.run(discover_mac(args.timeout))
        if mac is None:
            return 1
        print(mac, flush=True)
        return 0

    setup_logging(args.log_file, args.console)
    log.info("mac=%s action=start verify=%s tz=%d", args.mac, args.verify, args.timezone)

    try:
        if args.verify:
            asyncio.run(run_verify(args, args.timezone))
        else:
            asyncio.run(run_once(args, int(time.time()), args.timezone))
    except Exception as exc:  # noqa: BLE001 - task must only record failures
        log.error("mac=%s result=unexpected type=%s msg=%s",
                  args.mac, type(exc).__name__, str(exc)[:160])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
