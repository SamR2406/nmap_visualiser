# Network Asset Mapper

A small full-stack tool that scans a local network with `nmap`, stores results in SQLite, and visualises discovered hosts as an interactive graph.

## Stack

- FastAPI backend
- SQLite storage
- `python-nmap` calling the system `nmap` binary
- Next.js frontend
- React Flow graph canvas
- Docker Compose deployment

## Project Structure

```text
.
├── api/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── database.py
│   │   ├── diff.py
│   │   ├── main.py
│   │   ├── nmap_runner.py
│   │   ├── parser.py
│   │   ├── repository.py
│   │   └── schemas.py
│   ├── .dockerignore
│   ├── Dockerfile
│   └── requirements.txt
├── web/
│   ├── app/
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx
│   ├── public/
│   │   └── .gitkeep
│   ├── .dockerignore
│   ├── .eslintrc.json
│   ├── Dockerfile
│   ├── next-env.d.ts
│   ├── next.config.ts
│   ├── package-lock.json
│   ├── package.json
│   └── tsconfig.json
├── docker-compose.yml
└── README.md
```

## Requirements

For Docker usage:

- Docker
- Docker Compose

For local development without Docker:

- Python 3.12+
- Node.js 22+
- `nmap` installed on the host

On ParrotOS/Debian-based systems:

```bash
sudo apt update
sudo apt install nmap
```

## Run With Docker Compose

```bash
docker compose up --build
```

Open the web UI at:

```text
http://localhost:51731
```

The API is available at:

```text
http://localhost:8000
```

The SQLite database persists in the Docker volume named `nmap_sqlite-data`.

## API Usage

Start a scan:

```bash
curl -X POST http://localhost:8000/scan \
  -H "Content-Type: application/json" \
  -d '{"subnet":"192.168.1.0/24"}'
```

`POST /scan` starts a background scan and returns the new scan run immediately with `status: "running"`. The frontend polls `GET /scans/{id}` until the status changes.

If no flags are supplied, scans default to:

```text
-sV -O --open
```

The default scan timeout is 900 seconds, which is 15 minutes. You can override it per scan:

```bash
curl -X POST http://localhost:8000/scan \
  -H "Content-Type: application/json" \
  -d '{"subnet":"192.168.1.0/24","timeout_seconds":300}'
```

Cancel a running scan:

```bash
curl -X POST http://localhost:8000/scans/1/cancel
```

List past scans:

```bash
curl http://localhost:8000/scans
```

Get one scan:

```bash
curl http://localhost:8000/scans/1
```

Compare a scan with the previous scan:

```bash
curl http://localhost:8000/scans/1/diff
```

The diff returns:

- `new_hosts`
- `removed_hosts`
- `new_ports`
- `closed_ports`
- `version_changes`

## Local Backend Development

```bash
cd api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

By default, the local database is created at:

```text
api/data/network_mapper.sqlite3
```

Set `DB_PATH` to override it:

```bash
DB_PATH=/tmp/network_mapper.sqlite3 uvicorn app.main:app --reload
```

## Local Frontend Development

```bash
cd web
npm install
npm run dev
```

If the API is not on `http://localhost:8000`, set:

```bash
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 npm run dev
```

## Notes

- OS detection with `-O` usually needs elevated privileges or raw socket access. The Compose API service includes `cap_add: [NET_RAW]` for this.
- Scanning networks you do not own or administer can be illegal or disruptive. Use this on local networks you are authorised to scan.
- Risky host colouring is based on open ports `22`, `3389`, `445`, and `23`.
