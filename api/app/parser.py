from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any


RISKY_PORTS = {22, 3389, 445, 23}


def parse_scan_xml(xml_text: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    hosts: list[dict[str, Any]] = []

    # nmap's XML is a host list with nested address, hostname, port, service,
    # and osmatch elements. ElementTree keeps this parser dependency-free and
    # makes each extracted field visible for junior readers.
    for host_element in root.findall("host"):
        address = _address(host_element, "ipv4") or _address(host_element, "ipv6")
        if not address:
            continue

        mac_address = _address(host_element, "mac")
        status = host_element.find("status")
        hostname = host_element.find("hostnames/hostname")
        vendor = None
        if mac_address:
            mac_element = host_element.find("./address[@addrtype='mac']")
            vendor = mac_element.get("vendor") if mac_element is not None else None

        host = {
            "ip": address,
            "hostname": hostname.get("name") if hostname is not None else None,
            "state": status.get("state") if status is not None else None,
            "os_guess": _best_xml_os_guess(host_element),
            "mac_address": mac_address,
            "vendor": vendor,
            "ports": [],
        }

        for port_element in host_element.findall("ports/port"):
            service = port_element.find("service")
            state = port_element.find("state")
            host["ports"].append(
                {
                    "port": int(port_element.get("portid", "0")),
                    "protocol": port_element.get("protocol", "tcp"),
                    "state": state.get("state", "unknown") if state is not None else "unknown",
                    "service_name": service.get("name") if service is not None else None,
                    "product": service.get("product") if service is not None else None,
                    "version": service.get("version") if service is not None else None,
                    "extra_info": service.get("extrainfo") if service is not None else None,
                }
            )

        hosts.append(host)

    return hosts


def parse_scan(scanner: Any) -> list[dict[str, Any]]:
    hosts: list[dict[str, Any]] = []

    # python-nmap exposes the XML data as nested dictionaries. This loop keeps
    # the parsing explicit so it is easy to see which nmap fields become API data.
    for ip in scanner.all_hosts():
        host_data = scanner[ip]
        hostnames = host_data.get("hostnames", [])
        addresses = host_data.get("addresses", {})
        vendor_map = host_data.get("vendor", {})
        mac_address = addresses.get("mac")

        host = {
            "ip": ip,
            "hostname": _first_hostname(hostnames),
            "state": host_data.get("status", {}).get("state"),
            "os_guess": _best_os_guess(host_data.get("osmatch", [])),
            "mac_address": mac_address,
            "vendor": vendor_map.get(mac_address) if mac_address else None,
            "ports": [],
        }

        for protocol in ("tcp", "udp"):
            if protocol not in host_data:
                continue

            for port_number in sorted(host_data[protocol].keys()):
                port_data = host_data[protocol][port_number]
                host["ports"].append(
                    {
                        "port": int(port_number),
                        "protocol": protocol,
                        "state": port_data.get("state", "unknown"),
                        "service_name": port_data.get("name") or None,
                        "product": port_data.get("product") or None,
                        "version": port_data.get("version") or None,
                        "extra_info": port_data.get("extrainfo") or None,
                    }
                )

        hosts.append(host)

    return hosts


def _first_hostname(hostnames: list[dict[str, Any]]) -> str | None:
    for item in hostnames:
        name = item.get("name")
        if name:
            return name
    return None


def _best_os_guess(matches: list[dict[str, Any]]) -> str | None:
    if not matches:
        return None
    best = max(matches, key=lambda item: int(item.get("accuracy", 0)))
    return best.get("name")


def _address(host_element: ET.Element, address_type: str) -> str | None:
    address = host_element.find(f"./address[@addrtype='{address_type}']")
    return address.get("addr") if address is not None else None


def _best_xml_os_guess(host_element: ET.Element) -> str | None:
    matches = host_element.findall("os/osmatch")
    if not matches:
        return None
    best = max(matches, key=lambda item: int(item.get("accuracy", 0)))
    return best.get("name")
