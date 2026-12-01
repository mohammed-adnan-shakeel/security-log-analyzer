# Security Log Analyzer

A web-based security monitoring platform for collecting, analyzing, and monitoring system logs. It helps identify suspicious activity, detect potential security threats, and manage alerts through a centralized dashboard.

> **Project status:** Version 1 — under active development.

## Features

- **Log collection:** Collect log events through a Python-based collector.
- **Event processing:** Parse, normalize, and store incoming security events.
- **Threat detection:** Identify suspicious activity using configurable detection rules.
- **Alert management:** Generate and manage alerts based on detected threats.
- **Dashboard:** View security metrics, event trends, and alert summaries.
- **Event explorer:** Search and filter collected events.
- **Authentication:** Secure API access using token-based authentication.
- **Organization support:** Separate security data by organization.
- **Containerized setup:** Run application services using Docker Compose.

## Architecture

The application is organized into three main components:

| Component | Technology | Responsibility |
|---|---|---|
| Frontend | React, TypeScript, Vite | Dashboard and user interface |
| Backend | Python, FastAPI | REST API, authentication, event processing, detection |
| Collector | Python | Read log files and send events to the backend |
| Database | PostgreSQL | Store users, organizations, events, and alerts |
| Database migrations | Alembic | Manage database schema changes |
| Deployment | Docker Compose | Run application services |

## Repository Structure

```text
security-log-analyzer/
├── .github/
│   └── copilot-instructions.md
├── backend/
│   ├── app/
│   ├── migrations/
│   ├── tests/
│   ├── bench/
│   ├── Dockerfile
│   └── requirements.txt
├── collector/
│   ├── src/
│   ├── tests/
│   └── README.md
├── frontend/
│   ├── src/
│   ├── package.json
│   └── vite.config.ts
├── docs/
│   ├── PERFORMANCE.md
│   └── TEST_COVERAGE.md
├── docker-compose.yml
├── .env.example
└── README.md
```

## Getting Started

### Prerequisites

Install the following tools:

- Git
- Docker Desktop with Docker Compose
- Node.js and npm
- Python 3.12 or a compatible project-supported version

### 1. Clone the repository

```bash
git clone https://github.com/mohammed-adnan-shakeel/security-log-analyzer.git
cd security-log-analyzer
```

### 2. Configure environment variables

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Review the environment variables and update them as needed for your local setup.

Never commit real credentials, API keys, or production secrets.

### 3. Start the application

```bash
docker compose up --build -d
```

Check running services:

```bash
docker compose ps
```

### 4. Run the frontend separately (if developing outside Docker)

```bash
cd frontend
npm install
npm run dev
```

Use the frontend API configuration in `frontend/.env.example` when configuring the backend URL.

## Testing

### Backend

From the `backend` directory:

```bash
pytest -q
```

### Collector

From the repository root:

```bash
pytest collector/tests -v
```

### Frontend

From the `frontend` directory:

```bash
npm run typecheck
npm run build
```

## Performance Benchmarks

The backend includes a benchmark suite for evaluating event ingestion, API response times, detection processing, and concurrent ingestion.

Run the benchmark help:

```bash
cd backend
python -m bench --explain
```

Example benchmark execution:

```bash
python -m bench --events 100000 --alerts 1000
```

The benchmark suite requires PostgreSQL. Refer to [`docs/PERFORMANCE.md`](docs/PERFORMANCE.md) for methodology and execution details. Record actual benchmark results rather than assuming baseline values.

## Documentation

- [Collector documentation](collector/README.md)
- [Test coverage](docs/TEST_COVERAGE.md)
- [Performance methodology](docs/PERFORMANCE.md)
- [GitHub Copilot instructions](.github/copilot-instructions.md)

## Security Notes

- Do not commit `.env` files or real credentials.
- Use strong, unique secrets outside local development.
- Keep collector API keys private.
- Rotate any credentials that may have been exposed.
- Do not use development credentials in production.

## License

Copyright (c) 2026 Mohammed Adnan Shakeel. All rights reserved.

This project is provided for educational and development purposes. No permission is granted to copy, redistribute, or use the source code without the copyright holder's authorization.