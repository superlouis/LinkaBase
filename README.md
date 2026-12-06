# Linkabase

Linkabase is a self-hosted workspace for planning projects and keeping the work behind them in one place. Use topics to group wiki pages, Excalidraw diagrams, and linked tasks.

![Linkabase Topics view in the Midnight theme, showing six sample launch topics on a color-coded Gantt chart](linkabase/docs/screenshots/topics-gantt.webp)

- **Topics** shows a Gantt chart of start dates, target dates, and durations. Open a topic for its own duration chart, content, and linked tasks.
- **Tasks** gives you a Kanban board and a list for managing assignments, priorities, and due dates.
- **Secrets** gives project admins an encrypted KeePass vault for dev, staging, and prod credentials.
- **Wiki and Diagrams** give you topic-scoped libraries, Markdown editing with revision history, and an embedded drawing editor.

## Quick start

Run both services locally with uv and Python 3.11–3.13.

```bash
cd linkabase
uv sync --frozen
uv run python main.py start
```

Or build and run both services with Docker Compose.

```bash
cd linkabase
docker compose up -d --build
```

Open [Linkabase on localhost](http://localhost:8501). On a fresh workspace, create the initial super-admin privately, create a project, then choose **Topics → New topic**. Give it a title and, if you want it on the Gantt chart, set a **Start date**, a **Target completion date**, or both.

Stop the running services before switching between uv and Docker on the same ports or workspace. If you need custom settings, use [the environment template](linkabase/.env.example) to create a local `.env` and preserve any existing configuration.

## Documentation

- [Plan work with the topic Gantt chart](linkabase/README.md#plan-topics-with-the-gantt-chart)
- [Set up project secret vaults](linkabase/README.md#project-secrets)
- [Set up and run Linkabase](linkabase/README.md#run-directly-with-uv)
- [Upgrade an existing workspace](linkabase/README.md#upgrade-an-existing-workspace)
- [Back up the workspace](linkabase/README.md#data-deletion-and-backups)
- [Transfer projects with encrypted archives](linkabase/README.md#password-encrypted-project-transfers)
- [Review remote deployment and security](linkabase/SECURITY_REVIEW.md)
