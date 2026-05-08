from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .database import init_db
from .diff import diff_scans
from .nmap_runner import (
    ScanCanceled,
    ScanTimedOut,
    nmap_processes,
    normalize_flags,
    normalize_timeout,
    utc_now,
    validate_subnet,
)
from .parser import parse_scan_xml
from .repository import (
    create_scan_run,
    finish_scan_run,
    get_previous_scan,
    get_scan,
    list_scans,
    mark_scan_status,
)
from .schemas import ScanDetailOut, ScanRequest, ScanRunOut


app = FastAPI(title="Network Asset Mapper API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/scan", response_model=ScanDetailOut)
def create_scan(payload: ScanRequest, background_tasks: BackgroundTasks) -> dict:
    subnet = validate_subnet(payload.subnet)
    flags = normalize_flags(payload.flags)
    timeout_seconds = normalize_timeout(payload.timeout_seconds)
    scan = create_scan_run(subnet, flags, utc_now(), timeout_seconds)
    background_tasks.add_task(run_scan_job, scan["id"], subnet, flags, timeout_seconds)
    return scan


@app.get("/scans", response_model=list[ScanRunOut])
def read_scans() -> list[dict]:
    return list_scans()


@app.get("/scans/{scan_id}", response_model=ScanDetailOut)
def read_scan(scan_id: int) -> dict:
    scan = get_scan(scan_id)
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan not found")
    return scan


@app.get("/scans/{scan_id}/diff")
def read_scan_diff(scan_id: int) -> dict:
    scan = get_scan(scan_id)
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan["status"] != "completed":
        raise HTTPException(status_code=409, detail="Diff is only available for completed scans")
    previous = get_previous_scan(scan_id)
    return diff_scans(scan, previous)


@app.post("/scans/{scan_id}/cancel", response_model=ScanDetailOut)
def cancel_scan(scan_id: int) -> dict:
    scan = get_scan(scan_id)
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan["status"] != "running":
        return scan

    nmap_processes.cancel(scan_id)
    mark_scan_status(scan_id, "canceled", utc_now(), "Canceled by user")
    updated = get_scan(scan_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="Scan not found")
    return updated


def run_scan_job(scan_id: int, subnet: str, flags: str, timeout_seconds: int) -> None:
    try:
        xml_text = nmap_processes.run(scan_id, subnet, flags, timeout_seconds)
        hosts = parse_scan_xml(xml_text)
        finish_scan_run(scan_id, utc_now(), hosts)
    except ScanCanceled:
        mark_scan_status(scan_id, "canceled", utc_now(), "Canceled by user")
    except ScanTimedOut as exc:
        mark_scan_status(scan_id, "timed_out", utc_now(), str(exc))
    except Exception as exc:
        mark_scan_status(scan_id, "failed", utc_now(), str(exc))
