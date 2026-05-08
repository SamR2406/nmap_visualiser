import ipaddress
import shlex
import subprocess
import threading
from datetime import datetime, timezone

from fastapi import HTTPException


DEFAULT_FLAGS = "-sV -O --open"
DEFAULT_SCAN_TIMEOUT_SECONDS = 900


def normalize_flags(flags: str | None) -> str:
    return flags.strip() if flags and flags.strip() else DEFAULT_FLAGS


def validate_subnet(subnet: str) -> str:
    try:
        ipaddress.ip_network(subnet, strict=False)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid subnet: {subnet}") from exc
    return subnet


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_timeout(timeout_seconds: int | None) -> int:
    return timeout_seconds or DEFAULT_SCAN_TIMEOUT_SECONDS


class ScanCanceled(Exception):
    pass


class ScanTimedOut(Exception):
    pass


class NmapProcessManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._processes: dict[int, subprocess.Popen[str]] = {}
        self._cancel_requested: set[int] = set()

    def run(self, scan_id: int, subnet: str, flags: str, timeout_seconds: int) -> str:
        command = ["nmap", "-oX", "-", *shlex.split(flags), subnet]
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        with self._lock:
            if scan_id in self._cancel_requested:
                process.terminate()
            self._processes[scan_id] = process

        try:
            stdout, stderr = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            self.cancel(scan_id)
            raise ScanTimedOut(f"Scan exceeded {timeout_seconds} seconds") from exc
        finally:
            with self._lock:
                self._processes.pop(scan_id, None)

        with self._lock:
            was_canceled = scan_id in self._cancel_requested
            self._cancel_requested.discard(scan_id)

        if was_canceled:
            raise ScanCanceled("Scan was canceled")

        if process.returncode != 0:
            raise RuntimeError(stderr.strip() or f"nmap exited with code {process.returncode}")

        return stdout

    def cancel(self, scan_id: int) -> bool:
        with self._lock:
            self._cancel_requested.add(scan_id)
            process = self._processes.get(scan_id)

        if process is None:
            return False

        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
        return True


nmap_processes = NmapProcessManager()
