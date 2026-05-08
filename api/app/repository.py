from __future__ import annotations

from typing import Any

from .database import get_connection, row_to_dict


def save_scan(
    subnet: str,
    flags: str,
    started_at: str,
    finished_at: str,
    hosts: list[dict[str, Any]],
) -> dict[str, Any]:
    with get_connection() as db:
        cursor = db.execute(
            """
            INSERT INTO scan_runs (subnet, flags, started_at, finished_at, host_count)
            VALUES (?, ?, ?, ?, ?)
            """,
            (subnet, flags, started_at, finished_at, len(hosts)),
        )
        scan_id = int(cursor.lastrowid)

        for host in hosts:
            host_cursor = db.execute(
                """
                INSERT INTO hosts (scan_id, ip, hostname, state, os_guess, mac_address, vendor)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scan_id,
                    host["ip"],
                    host.get("hostname"),
                    host.get("state"),
                    host.get("os_guess"),
                    host.get("mac_address"),
                    host.get("vendor"),
                ),
            )
            host_id = int(host_cursor.lastrowid)

            for port in host["ports"]:
                db.execute(
                    """
                    INSERT INTO ports (
                        host_id, port, protocol, state, service_name, product, version, extra_info
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        host_id,
                        port["port"],
                        port["protocol"],
                        port["state"],
                        port.get("service_name"),
                        port.get("product"),
                        port.get("version"),
                        port.get("extra_info"),
                    ),
                )

        return get_scan(scan_id)


def create_scan_run(
    subnet: str,
    flags: str,
    started_at: str,
    timeout_seconds: int,
) -> dict[str, Any]:
    with get_connection() as db:
        cursor = db.execute(
            """
            INSERT INTO scan_runs (
                subnet, flags, started_at, finished_at, host_count, status, timeout_seconds
            )
            VALUES (?, ?, ?, ?, 0, 'running', ?)
            """,
            (subnet, flags, started_at, "", timeout_seconds),
        )
        scan_id = int(cursor.lastrowid)
    scan = get_scan(scan_id)
    if scan is None:
        raise RuntimeError("Scan run was created but could not be loaded")
    return scan


def finish_scan_run(scan_id: int, finished_at: str, hosts: list[dict[str, Any]]) -> None:
    with get_connection() as db:
        db.execute("DELETE FROM hosts WHERE scan_id = ?", (scan_id,))
        db.execute(
            """
            UPDATE scan_runs
            SET finished_at = ?, host_count = ?, status = 'completed', error = NULL
            WHERE id = ?
            """,
            (finished_at, len(hosts), scan_id),
        )
        _insert_hosts(db, scan_id, hosts)


def mark_scan_status(scan_id: int, status: str, finished_at: str, error: str | None = None) -> None:
    with get_connection() as db:
        db.execute(
            """
            UPDATE scan_runs
            SET status = ?, finished_at = ?, error = ?
            WHERE id = ?
            """,
            (status, finished_at, error, scan_id),
        )


def list_scans() -> list[dict[str, Any]]:
    with get_connection() as db:
        rows = db.execute(
            """
            SELECT id, subnet, flags, started_at, finished_at, host_count, status, error, timeout_seconds
            FROM scan_runs
            ORDER BY id DESC
            """
        ).fetchall()
        return [row_to_dict(row) for row in rows]


def get_scan(scan_id: int) -> dict[str, Any] | None:
    with get_connection() as db:
        scan_row = db.execute(
            """
            SELECT id, subnet, flags, started_at, finished_at, host_count, status, error, timeout_seconds
            FROM scan_runs
            WHERE id = ?
            """,
            (scan_id,),
        ).fetchone()

        if not scan_row:
            return None

        scan = row_to_dict(scan_row)
        host_rows = db.execute(
            """
            SELECT id, ip, hostname, state, os_guess, mac_address, vendor
            FROM hosts
            WHERE scan_id = ?
            ORDER BY ip
            """,
            (scan_id,),
        ).fetchall()

        hosts: list[dict[str, Any]] = []
        for host_row in host_rows:
            host = row_to_dict(host_row)
            port_rows = db.execute(
                """
                SELECT port, protocol, state, service_name, product, version, extra_info
                FROM ports
                WHERE host_id = ?
                ORDER BY protocol, port
                """,
                (host["id"],),
            ).fetchall()
            host["ports"] = [row_to_dict(row) for row in port_rows]
            host.pop("id")
            hosts.append(host)

        scan["hosts"] = hosts
        return scan


def get_previous_scan(scan_id: int) -> dict[str, Any] | None:
    with get_connection() as db:
        row = db.execute(
            """
            SELECT id
            FROM scan_runs
            WHERE id < ? AND status = 'completed'
            ORDER BY id DESC
            LIMIT 1
            """,
            (scan_id,),
        ).fetchone()

    return get_scan(row["id"]) if row else None


def _insert_hosts(db, scan_id: int, hosts: list[dict[str, Any]]) -> None:
    for host in hosts:
        host_cursor = db.execute(
            """
            INSERT INTO hosts (scan_id, ip, hostname, state, os_guess, mac_address, vendor)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scan_id,
                host["ip"],
                host.get("hostname"),
                host.get("state"),
                host.get("os_guess"),
                host.get("mac_address"),
                host.get("vendor"),
            ),
        )
        host_id = int(host_cursor.lastrowid)

        for port in host["ports"]:
            db.execute(
                """
                INSERT INTO ports (
                    host_id, port, protocol, state, service_name, product, version, extra_info
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    host_id,
                    port["port"],
                    port["protocol"],
                    port["state"],
                    port.get("service_name"),
                    port.get("product"),
                    port.get("version"),
                    port.get("extra_info"),
                ),
            )
