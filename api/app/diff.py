from __future__ import annotations

from typing import Any


def diff_scans(current: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    if previous is None:
        return {
            "scan_id": current["id"],
            "previous_scan_id": None,
            "new_hosts": current["hosts"],
            "removed_hosts": [],
            "new_ports": [],
            "closed_ports": [],
            "version_changes": [],
        }

    current_hosts = {host["ip"]: host for host in current["hosts"]}
    previous_hosts = {host["ip"]: host for host in previous["hosts"]}

    new_hosts = [host for ip, host in current_hosts.items() if ip not in previous_hosts]
    removed_hosts = [host for ip, host in previous_hosts.items() if ip not in current_hosts]
    new_ports: list[dict[str, Any]] = []
    closed_ports: list[dict[str, Any]] = []
    version_changes: list[dict[str, Any]] = []

    # Compare ports only for hosts that exist in both scans. The port identity is
    # protocol + number, while version changes include product/service metadata.
    for ip in sorted(set(current_hosts) & set(previous_hosts)):
        current_ports = _ports_by_key(current_hosts[ip]["ports"])
        previous_ports = _ports_by_key(previous_hosts[ip]["ports"])

        for key, port in current_ports.items():
            if key not in previous_ports:
                new_ports.append({"ip": ip, **port})

        for key, port in previous_ports.items():
            if key not in current_ports:
                closed_ports.append({"ip": ip, **port})
                continue

            before = previous_ports[key]
            after = current_ports[key]
            if _version_signature(before) != _version_signature(after):
                version_changes.append(
                    {
                        "ip": ip,
                        "port": after["port"],
                        "protocol": after["protocol"],
                        "before": _version_signature(before),
                        "after": _version_signature(after),
                    }
                )

    return {
        "scan_id": current["id"],
        "previous_scan_id": previous["id"],
        "new_hosts": new_hosts,
        "removed_hosts": removed_hosts,
        "new_ports": new_ports,
        "closed_ports": closed_ports,
        "version_changes": version_changes,
    }


def _ports_by_key(ports: list[dict[str, Any]]) -> dict[tuple[str, int], dict[str, Any]]:
    return {(port["protocol"], port["port"]): port for port in ports}


def _version_signature(port: dict[str, Any]) -> dict[str, Any]:
    return {
        "service_name": port.get("service_name"),
        "product": port.get("product"),
        "version": port.get("version"),
        "extra_info": port.get("extra_info"),
    }
