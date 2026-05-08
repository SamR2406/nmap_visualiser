from pydantic import BaseModel, Field


class ScanRequest(BaseModel):
    subnet: str = Field(..., examples=["192.168.1.0/24"])
    flags: str | None = Field(None, examples=["-sV -O --open"])
    timeout_seconds: int | None = Field(None, ge=30, le=7200, examples=[900])


class PortOut(BaseModel):
    port: int
    protocol: str
    state: str
    service_name: str | None = None
    product: str | None = None
    version: str | None = None
    extra_info: str | None = None


class HostOut(BaseModel):
    ip: str
    hostname: str | None = None
    state: str | None = None
    os_guess: str | None = None
    mac_address: str | None = None
    vendor: str | None = None
    ports: list[PortOut] = []


class ScanRunOut(BaseModel):
    id: int
    subnet: str
    flags: str
    started_at: str
    finished_at: str
    host_count: int
    status: str
    error: str | None = None
    timeout_seconds: int


class ScanDetailOut(ScanRunOut):
    hosts: list[HostOut]
