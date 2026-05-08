"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  Edge,
  Node,
  ReactFlow,
  ReactFlowProvider,
} from "@xyflow/react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const RISKY_PORTS = new Set([22, 3389, 445, 23]);

type Port = {
  port: number;
  protocol: string;
  state: string;
  service_name?: string | null;
  product?: string | null;
  version?: string | null;
  extra_info?: string | null;
};

type Host = {
  ip: string;
  hostname?: string | null;
  state?: string | null;
  os_guess?: string | null;
  mac_address?: string | null;
  vendor?: string | null;
  ports: Port[];
};

type ScanSummary = {
  id: number;
  subnet: string;
  flags: string;
  started_at: string;
  finished_at: string;
  host_count: number;
  status: "running" | "completed" | "canceled" | "timed_out" | "failed";
  error?: string | null;
  timeout_seconds: number;
};

type ScanDetail = ScanSummary & {
  hosts: Host[];
};

type HostNodeData = {
  host: Host;
  status: "risky" | "clean" | "unknown";
};

function hostStatus(host: Host): HostNodeData["status"] {
  if (!host.ports.length) {
    return "unknown";
  }
  return host.ports.some((port) => RISKY_PORTS.has(port.port)) ? "risky" : "clean";
}

function hostMatches(host: Host, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) {
    return true;
  }

  return [
    host.ip,
    host.hostname,
    host.os_guess,
    ...host.ports.flatMap((port) => [
      String(port.port),
      port.service_name,
      port.product,
      port.version,
    ]),
  ]
    .filter(Boolean)
    .some((value) => String(value).toLowerCase().includes(needle));
}

function subnetGroup(ip: string): string {
  const parts = ip.split(".");
  return parts.length === 4 ? `${parts.slice(0, 3).join(".")}.0/24` : "unknown";
}

function buildGraph(hosts: Host[]): { nodes: Node<HostNodeData>[]; edges: Edge[] } {
  const groupIndexes = new Map<string, number>();
  const nodes: Node<HostNodeData>[] = hosts.map((host, index) => {
    const group = subnetGroup(host.ip);
    const groupIndex = groupIndexes.get(group) ?? groupIndexes.size;
    groupIndexes.set(group, groupIndex);

    return {
      id: host.ip,
      type: "default",
      position: {
        x: groupIndex * 280,
        y: (index % 6) * 120,
      },
      data: {
        host,
        status: hostStatus(host),
        label: <HostNode host={host} status={hostStatus(host)} />,
      },
    };
  });

  const edges: Edge[] = [];
  const groupedHosts = new Map<string, Host[]>();
  hosts.forEach((host) => {
    const group = subnetGroup(host.ip);
    groupedHosts.set(group, [...(groupedHosts.get(group) ?? []), host]);
  });

  // Edges simply connect neighbours inside the same subnet group so the canvas
  // visually clusters hosts without inventing router topology.
  groupedHosts.forEach((items) => {
    for (let index = 1; index < items.length; index += 1) {
      edges.push({
        id: `${items[index - 1].ip}-${items[index].ip}`,
        source: items[index - 1].ip,
        target: items[index].ip,
        animated: false,
      });
    }
  });

  return { nodes, edges };
}

function HostNode({ host, status }: { host: Host; status: HostNodeData["status"] }) {
  return (
    <div className={`host-node ${status}`}>
      <div className="host-node-title">{host.ip}</div>
      <div className="small">{host.hostname || "No hostname"}</div>
      <div className="small">{host.ports.length} open port{host.ports.length === 1 ? "" : "s"}</div>
    </div>
  );
}

function formatScanTime(scan: ScanSummary): string {
  if (!scan.finished_at) {
    return "in progress";
  }
  return new Date(scan.finished_at).toLocaleString();
}

export default function Home() {
  const [subnet, setSubnet] = useState("192.168.1.0/24");
  const [flags, setFlags] = useState("");
  const [query, setQuery] = useState("");
  const [scans, setScans] = useState<ScanSummary[]>([]);
  const [activeScan, setActiveScan] = useState<ScanDetail | null>(null);
  const [selectedHost, setSelectedHost] = useState<Host | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadScans = useCallback(async () => {
    const response = await fetch(`${API_BASE}/scans`);
    if (!response.ok) {
      throw new Error("Could not load previous scans");
    }
    const data = (await response.json()) as ScanSummary[];
    setScans(data);
    return data;
  }, []);

  const loadScanDetail = useCallback(async (id: number) => {
    setError(null);
    const response = await fetch(`${API_BASE}/scans/${id}`);
    if (!response.ok) {
      setError("Could not load scan detail");
      return;
    }
    const data = (await response.json()) as ScanDetail;
    setActiveScan(data);
    setSelectedHost(data.hosts[0] ?? null);
  }, []);

  useEffect(() => {
    loadScans()
      .then((items) => {
        if (items[0]) {
          return loadScanDetail(items[0].id);
        }
      })
      .catch((err: Error) => setError(err.message));
  }, [loadScanDetail, loadScans]);

  const filteredHosts = useMemo(
    () => activeScan?.hosts.filter((host) => hostMatches(host, query)) ?? [],
    [activeScan, query],
  );

  const graph = useMemo(() => buildGraph(filteredHosts), [filteredHosts]);
  const scanIsRunning = activeScan?.status === "running";

  useEffect(() => {
    if (!scanIsRunning || !activeScan) {
      return;
    }

    const timer = window.setInterval(() => {
      loadScanDetail(activeScan.id);
      loadScans().catch((err: Error) => setError(err.message));
    }, 2000);

    return () => window.clearInterval(timer);
  }, [activeScan, loadScanDetail, loadScans, scanIsRunning]);

  async function startScan() {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${API_BASE}/scan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subnet, flags: flags || null }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Scan failed");
      }

      const scan = (await response.json()) as ScanDetail;
      setActiveScan(scan);
      setSelectedHost(null);
      await loadScans();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scan failed");
    } finally {
      setLoading(false);
    }
  }

  async function cancelScan() {
    if (!activeScan) {
      return;
    }

    setError(null);
    try {
      const response = await fetch(`${API_BASE}/scans/${activeScan.id}/cancel`, {
        method: "POST",
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Cancel failed");
      }
      const scan = (await response.json()) as ScanDetail;
      setActiveScan(scan);
      await loadScans();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cancel failed");
    }
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <h1 className="brand">Network Asset Mapper</h1>
        <div className="form-stack">
          <div className="field">
            <label htmlFor="subnet">Subnet</label>
            <input
              id="subnet"
              value={subnet}
              onChange={(event) => setSubnet(event.target.value)}
              placeholder="192.168.1.0/24"
            />
          </div>
          <div className="field">
            <label htmlFor="flags">nmap flags</label>
            <input
              id="flags"
              value={flags}
              onChange={(event) => setFlags(event.target.value)}
              placeholder="-sV -O --open"
            />
          </div>
          <button className="primary-button" onClick={startScan} disabled={loading || scanIsRunning || !subnet}>
            {scanIsRunning ? "Scan running" : loading ? "Launching..." : "Launch scan"}
          </button>
          {scanIsRunning && (
            <button className="secondary-button" onClick={cancelScan}>
              Cancel scan
            </button>
          )}
        </div>

        <h2 className="section-title">Past scans</h2>
        <div className="scan-list">
          {scans.length === 0 && <div className="small">No scans yet.</div>}
          {scans.map((scan) => (
            <button
              className={`scan-item ${activeScan?.id === scan.id ? "active" : ""}`}
              key={scan.id}
              onClick={() => loadScanDetail(scan.id)}
            >
              <strong>#{scan.id} {scan.subnet}</strong>
              <span className="small">{scan.status} · {scan.host_count} hosts · {formatScanTime(scan)}</span>
            </button>
          ))}
        </div>
      </aside>

      <section className="canvas-area">
        <div className="toolbar">
          <input
            className="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Filter by IP, port, or service"
          />
          <span className="status">
            {activeScan
              ? `${activeScan.status} · ${filteredHosts.length} of ${activeScan.hosts.length} hosts shown`
              : "No scan loaded"}
          </span>
          {activeScan?.error && <span className="error-state">{activeScan.error}</span>}
          {error && <span className="error-state">{error}</span>}
        </div>
        <div className="graph-wrap">
          {scanIsRunning ? (
            <div className="empty-state">Scan running. Results will appear when nmap finishes.</div>
          ) : !activeScan ? (
            <div className="empty-state">Run a scan to populate the graph.</div>
          ) : filteredHosts.length === 0 ? (
            <div className="empty-state">No hosts match the current filter.</div>
          ) : (
            <ReactFlowProvider>
              <ReactFlow
                nodes={graph.nodes}
                edges={graph.edges}
                fitView
                onNodeClick={(_, node) => setSelectedHost((node.data as HostNodeData).host)}
              >
                <Background />
                <Controls />
              </ReactFlow>
            </ReactFlowProvider>
          )}
        </div>
      </section>

      <aside className="detail-panel">
        {selectedHost ? <HostDetail host={selectedHost} /> : <div className="empty-state">Select a host.</div>}
      </aside>
    </main>
  );
}

function HostDetail({ host }: { host: Host }) {
  return (
    <>
      <h2 className="brand">{host.ip}</h2>
      <p className="small">{host.hostname || "No hostname"} · {host.state || "unknown"}</p>
      <p><strong>OS:</strong> {host.os_guess || "Unknown"}</p>
      <p><strong>MAC:</strong> {host.mac_address || "Unknown"}</p>
      <p><strong>Vendor:</strong> {host.vendor || "Unknown"}</p>

      <h3 className="section-title">Ports</h3>
      {host.ports.length === 0 ? (
        <div className="small">No open ports reported.</div>
      ) : (
        <table className="port-table">
          <thead>
            <tr>
              <th>Port</th>
              <th>Service</th>
              <th>Version</th>
            </tr>
          </thead>
          <tbody>
            {host.ports.map((port) => (
              <tr key={`${port.protocol}-${port.port}`}>
                <td>{port.port}/{port.protocol}</td>
                <td>{port.service_name || "unknown"}</td>
                <td>{[port.product, port.version, port.extra_info].filter(Boolean).join(" ") || "unknown"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
