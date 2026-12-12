# MySQL Health Monitor

A Python-based database monitoring and health assessment tool that collects MySQL server metrics, identifies potential performance issues, and generates structured JSON reports.

Developed by **Khaled Jallad** as a database administration and Python automation portfolio project.

## Features

- Monitor MySQL server information, uptime, and connection statistics.
- Analyze database storage usage, including data and index sizes.
- Identify the 10 largest tables across accessible non-system databases.
- Inspect active database processes and detect long-running queries.
- Collect slow-query counters and slow-query logging configuration.
- Generate health alerts with severity levels and an overall health status.
- Export timestamped, human-readable JSON reports.
- Publish reports using temporary files and atomic replacement to avoid exposing partially written JSON files.
- Handle database connection, report generation, and resource cleanup errors.
- Run automated unit tests without connecting to a live MySQL server.

## Technologies

- Python 3
- MySQL
- MySQL Connector/Python (`mysql-connector-python`)
- `python-dotenv`
- JSON
- Python `unittest` and `unittest.mock`

## Project Structure

```text
mysql-health-monitor/
├── health_monitor.py       # Main monitoring application
├── test_health_monitor.py  # Automated unit tests
├── requirements.txt       # Python dependencies
├── README.md              # Project documentation
├── .env                   # Local configuration (create before running)
└── reports/               # Generated automatically
    └── database_report_YYYY-MM-DD_HH-MM-SS-ffffff.json
```

## Installation

### 1. Prerequisites

- Python 3 and pip
- A running MySQL server
- Valid MySQL credentials with permission to read the required metadata and server status

Open a terminal in the project directory.

### 2. Create a virtual environment (recommended)

```bash
python -m venv .venv
```

Activate it on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

On Linux or macOS:

```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure the database connection

Create a `.env` file in the project directory:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=your_mysql_user
DB_PASS=your_mysql_password
DB_NAME=your_database_name
```

Replace the placeholders with your local database settings. The configured database must exist. Use a dedicated, least-privilege monitoring account where possible. Without sufficient process visibility (such as the MySQL `PROCESS` privilege), the process list may not include other users' sessions. Database and table visibility also depends on account permissions.

Never commit your real `.env` file to version control.

## Usage

From the project directory, run:

```bash
python health_monitor.py
```

Example console output (illustrative):

```text
Report has been created successfully at 2026-12-12 19:30:00
Report path: /path/to/project/reports/database_report_2026-12-12_19-30-00-123456.json
Database status: HEALTHY
```

The script performs one monitoring pass per execution. The `reports/` directory is created automatically in the current working directory when a report is generated successfully.

The process returns exit code `0` when monitoring and cleanup complete successfully and `1` when an application or cleanup error occurs. A `WARNING` or `CRITICAL` health result does not by itself cause a nonzero exit code.

## Health Check Thresholds

| Metric | Healthy | Warning | Critical |
| --- | --- | --- | --- |
| Connection usage | < 70% | >= 70% and < 90% | >= 90% |
| Slow-query percentage | < 5% | >= 5% and < 10% | >= 10% |
| Running threads | < 10 | 10–24 | >= 25 |
| Long-running queries | < 30 seconds | 30–59 seconds | >= 60 seconds |

Overall health status:

- `CRITICAL`: At least one critical alert exists.
- `WARNING`: At least one warning alert exists and no critical alerts exist.
- `UNKNOWN`: One or more assessed metrics are unavailable and no warning or critical alerts exist.
- `HEALTHY`: No warning or critical alerts and no unknown assessed metrics.

Connection usage is calculated as `Threads_connected / max_connections * 100`. The slow-query percentage is calculated as `Slow_queries / Questions * 100` (rounded to two decimal places); it uses cumulative server counters, not a sampled interval, and is unavailable when `Questions` is zero. These thresholds are fixed project defaults, not universal MySQL best-practice limits. Tune them for the workload before operational use.

The long-running query check evaluates process-list entries whose command is `Query`; other command types do not trigger this alert.

## JSON Report

Each report contains:

| Field | Description |
| --- | --- |
| `title` | Report title |
| `datetime` | Local report creation time |
| `server_info` | Server version, hostname, uptime, and connection statistics |
| `database_size_info` | Storage statistics by accessible non-system database |
| `largest_tables` | Up to 10 largest accessible non-system base tables |
| `active_process` | Visible non-sleeping MySQL processes |
| `slow_query_info` | Slow-query counters, percentage, and logging settings |
| `health_check` | Overall status, alert counts, and warning/critical alert details |

Example health-check section (illustrative):

```json
{
    "health_check": {
        "overall_status": "WARNING",
        "total_alerts": 1,
        "critical_count": 0,
        "warning_count": 1,
        "alerts": [
            {
                "category": "connections",
                "value": 75.0,
                "severity": "WARNING",
                "message": "Medium connection usage",
                "threshold": 70
            }
        ]
    }
}
```

## Testing

Run the automated tests:

```bash
python -m unittest test_health_monitor -v
```

The test suite covers numeric classification, health thresholds, long-running queries, JSON generation, serialization and publishing failures, cleanup failures, resource cleanup, and successful and failed application execution using mocks.

Unit tests do not require a running MySQL server, but the dependencies must be installed. For live integration testing, configure `.env`, run the application, and verify the generated report against your server metrics. Live integration has not been independently verified as part of this documentation.

## Limitations and Security

- This tool collects a point-in-time snapshot; it does not continuously monitor the server or send notifications.
- Table row counts and storage metrics from `information_schema` may be estimates.
- The tool uses `information_schema.PROCESSLIST`; compatibility and process visibility depend on the MySQL version and account permissions.
- Reports may contain SQL statement text, hostnames, usernames, and database names. Treat them as sensitive and do not publish real reports.
- Keep `.env`, `.venv/`, `reports/`, and `__pycache__/` out of version control using a `.gitignore` file.
- The tool reports potential issues; it does not terminate queries or automatically modify database settings.

## Future Improvements

- Configurable alert thresholds and monitoring intervals
- Historical metric comparisons and trend analysis
- Email or webhook alert notifications
- Monitoring dashboards and report visualization
- Live integration tests against a dedicated MySQL instance

## Author

**Khaled Jallad** — Software Developer | Database Administration & Python Automation

## License

This project is licensed under the MIT License.
See the [LICENSE](LICENSE) file for details.

## Sample Report

View an example of the generated MySQL health report:

[Sample JSON Report](examples/sample_report.json)