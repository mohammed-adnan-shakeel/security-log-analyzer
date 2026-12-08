# GitHub Copilot Instructions

## Project Overview

Security Log Analyzer is a web-based security monitoring application. It collects system logs, processes security events, detects suspicious activity, and provides alerts through a centralized interface.

The repository contains three primary components:

- `backend/` — FastAPI backend and database integration.
- `frontend/` — React and TypeScript web application.
- `collector/` — Python-based log collection agent.

Read the relevant existing code before suggesting or making changes. Follow established project patterns instead of introducing unnecessary architectural changes.

## Technology Stack

Use the following technologies:

### Backend
- Python 3.11+
- FastAPI
- Pydantic
- SQLAlchemy
- PostgreSQL
- Pytest

### Frontend
- React.js
- **TypeScript** (strict mode; deviates from the original JavaScript
  designation — TypeScript was chosen during Phase 6 planning for
  type safety on security-critical UI code; documented in
  `docs/ARCHITECTURE.md § 6.5`)
- HTML
- CSS (Tailwind CSS)
- Vite (build tool)
- Recharts (charts)
- React Router (routing)

### Development Tools
- Git and GitHub
- Docker
- Postman
- VS Code

Do not introduce additional frameworks or libraries without a clear
technical reason.

Before adding dependencies, check whether the existing stack already
provides the required functionality.


## General Development Rules

1. Keep changes focused and consistent with the existing architecture.
2. Prefer simple, readable, maintainable code.
3. Avoid unnecessary dependencies.
4. Do not duplicate existing functionality.
5. Use meaningful names for variables, functions, classes, and files.
6. Add type annotations to Python code where appropriate.
7. Use TypeScript types instead of `any` wherever possible.
8. Handle errors explicitly; do not silently ignore failures.
9. Do not introduce breaking API changes without updating dependent frontend and collector code.
10. Update relevant documentation when behavior or configuration changes.

## Backend Guidelines

- Follow the existing FastAPI router, service, model, and schema structure.
- Keep route handlers focused on HTTP concerns.
- Put reusable business logic in service modules.
- Use SQLAlchemy consistently for database operations.
- Follow existing asynchronous database patterns.
- Use Alembic migrations for database schema changes.
- Validate incoming request data using the project's existing validation approach.
- Return consistent HTTP status codes and error responses.
- Avoid exposing internal exception details to API clients.
- Keep organization-level data properly isolated.
- Preserve existing authentication and authorization checks.

## Frontend Guidelines

- Use functional React components and hooks.
- Keep components focused and reusable.
- Use TypeScript interfaces or types for API responses and component props.
- Keep API communication in the existing service/API layer.
- Handle loading, empty, success, and error states.
- Avoid unnecessary component state and duplicated API calls.
- Follow existing styling and Tailwind CSS conventions.
- Ensure UI changes remain usable on different screen sizes.
- Do not hardcode API URLs when environment configuration is available.

## Collector Guidelines

- Keep log reading, parsing, batching, state management, and HTTP communication separated.
- Handle missing files, file rotation, network failures, and interrupted execution safely.
- Avoid sending duplicate events when resuming from saved state.
- Preserve checkpoint and retry behavior.
- Use bounded retries and appropriate timeouts.
- Never log collector API keys or other secrets.
- Ensure local state remains safe during concurrent operations.
- Keep collector tests independent of real production credentials and services.

## Security Requirements

Security is a core requirement of this project.

- Never hardcode passwords, tokens, API keys, or private secrets.
- Never commit `.env` files, local collector configuration, or runtime state.
- Keep `.env.example` files free of real credentials.
- Never expose password hashes, access tokens, or secret values in API responses.
- Enforce authentication and authorization on protected endpoints.
- Validate and sanitize untrusted input.
- Use parameterized database operations through the existing ORM patterns.
- Apply organization-level access restrictions to database queries.
- Avoid logging sensitive information.
- Preserve secure password hashing and token validation behavior.
- Do not weaken security checks merely to make tests pass.

## Testing Requirements

Before considering a change complete:

1. Add or update tests for changed behavior.
2. Include tests for expected failure cases.
3. Test authorization and organization isolation when relevant.
4. Test collector retry, restart, and state behavior when relevant.
5. Run the relevant test suite.
6. Run frontend type checking and production build for frontend changes.
7. Do not claim tests passed unless they were actually executed.

Backend:

```bash
pytest -q
```

Collector:

```bash
pytest collector/tests -v
```

Frontend:

```bash
npm run typecheck
npm run build
```

## Database and Migration Rules

- Do not modify database schema without an appropriate migration.
- Keep migrations reversible when practical.
- Do not edit previously applied migrations unless the project explicitly requires it.
- Preserve existing data and relationships.
- Test migrations against the supported PostgreSQL setup.

## Performance and Reliability

- Avoid unnecessary database queries and repeated data processing.
- Use pagination for potentially large result sets.
- Keep ingestion and processing operations efficient.
- Avoid unbounded queues, retries, and memory growth.
- Use the existing benchmark infrastructure when evaluating performance-sensitive changes.
- Never fabricate benchmark results or performance claims.

## Documentation

When adding or changing functionality:

- Update relevant README files.
- Document new environment variables.
- Document new API behavior where appropriate.
- Update test coverage documentation when acceptance criteria change.
- Keep performance methodology and actual benchmark results clearly distinguished.

## Git and Change Management

- Make small, logically grouped changes.
- Do not commit generated files, build output, local databases, secrets, or runtime state.
- Do not modify unrelated files.
- Use clear commit messages.
- Review `git diff` before committing.
- Do not claim a change is complete until relevant checks have been performed.

## Important Instruction

When unsure about an implementation detail, inspect the existing code and tests first. Do not invent routes, models, environment variables, configuration options, or project behavior. Ask for clarification when the existing implementation does not provide enough information.