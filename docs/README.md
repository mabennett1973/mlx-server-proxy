# mabennett1973-app-logger

A reusable application logging library for Python that provides configurable loggers with support for console and file output, rotating file handlers, and level-based formatting.

## Description

`mabennett1973-app-logger` is a lightweight logging utility built on Python's standard `logging` module. It simplifies the process of setting up application logging with sensible defaults while providing the flexibility to customize every aspect of your logging configuration.

This library wraps Python's built-in logging functionality to provide:
- Easy-to-use logger initialization
- Automatic handler management (console and file)
- Rotating file support for log rotation
- Level-based formatting (different formats for info, warnings, and errors)
- Context support for error codes and client messages
- Custom handler support (attach any `logging.Handler`, e.g. for AWS)

## Features

- **Simple API**: Get a configured logger with just one function call
- **Flexible Configuration**: Use the `LoggingConfig` dataclass to customize all aspects
- **Console & File Output**: Enable both console and file logging simultaneously
- **Rotating File Handler**: Automatic log rotation with configurable size and backup count
- **Level-Based Formatting**: Different log formats for INFO, WARNING, and ERROR levels
- **Context Support**: Built-in support for error codes, client messages, and error parameters
- **Custom Handlers**: Attach any `logging.Handler` (AWS, Datadog, Sentry, ...) via `extra_handlers`
- **Safe Formatting**: Automatic handling of missing log record attributes
- **No External Dependencies**: Built on Python's standard library only

## Installation

### From PyPI

```bash
pip install mabennett1973-app-logger
```

### From Source

```bash
git clone https://github.com/mabennett1973/mabennett1973-app-logger
cd mabennett1973-app-logger
pip install -e .
```

### Development Installation

```bash
pip install -e ".[dev]"
```

## Quick Start

### Basic Usage

```python
from mabennett1973_app_logger import get_logger

# Get a logger with default configuration
logger = get_logger("my_app")

# Use it like a standard logger
logger.info("Application started")
logger.warning("Low disk space")
logger.error("Failed to connect to database")
```

### With Custom Configuration

```python
from mabennett1973_app_logger import get_logger, LoggingConfig
import logging

# Create a custom configuration
config = LoggingConfig(
    level=logging.DEBUG,
    console_enabled=True,
    file_enabled=True,
    file_path="logs/app.log",
    max_bytes=5 * 1024 * 1024,  # 5MB
    backup_count=3,
    date_format="%Y-%m-%d %H:%M:%S"
)

# Get a logger with custom configuration
logger = get_logger("my_app", config)

logger.info("Application started with custom config")
```

### Import Options

You can import from the package in several ways:

```python
# Most common - just get a logger
from mabennett1973_app_logger import get_logger

# With configuration
from mabennett1973_app_logger import get_logger, LoggingConfig

# Direct class access
from mabennett1973_app_logger import AppLogger, LoggingConfig

# From submodules (if you need advanced features)
from mabennett1973_app_logger.classes import AppLogger, get_logger
from mabennett1973_app_logger.config import HandlerFactory, LoggingConfig
from mabennett1973_app_logger.functions import create_handlers
```

## Usage Examples

### Logging with Context

The logger supports additional context for error tracking:

```python
from mabennett1973_app_logger import get_logger

logger = get_logger("my_app")

# Log with error context
logger.error(
    "Database connection failed",
    extra={
        "errorCode": 500,
        "clientMessage": "Please try again later",
        "errorParam": {"host": "db.example.com", "port": 5432}
    }
)
```

### Reconfiguring a Logger

```python
from mabennett1973_app_logger import get_logger, LoggingConfig
import logging

logger = get_logger("my_app")

# Later, reconfigure with different settings
new_config = LoggingConfig(
    level=logging.WARNING,  # Only show warnings and above
    console_enabled=False,   # Disable console output
    file_enabled=True,
    file_path="logs/warnings.log"
)

logger.reconfigure(new_config)
```

### Custom Handlers

Any `logging.Handler` — including third-party handlers for AWS, Datadog, Sentry, and the like — can be attached to the logger. Pass handler **instances** and/or **factories** (zero-argument callables that return a handler) via `LoggingConfig.extra_handlers`:

```python
import logging
import boto3
from mabennett1973_app_logger import get_logger, LoggingConfig

class CloudWatchHandler(logging.Handler):
    """Send log records to an AWS CloudWatch Logs group."""

    def __init__(self, client, log_group: str):
        super().__init__()
        self.client = client
        self.log_group = log_group

    def emit(self, record: logging.LogRecord) -> None:
        self.client.put_log_events(
            logGroupName=self.log_group,
            logStreamName="app",
            logEvents=[{
                "timestamp": int(record.created * 1000),
                "message": record.getMessage(),
                "errorCode": getattr(record, "errorCode", 0),
                "clientMessage": getattr(record, "clientMessage", ""),
            }],
        )

config = LoggingConfig(
    console_enabled=True,
    extra_handlers=[
        CloudWatchHandler(client=boto3.client("logs"), log_group="my-app"),
    ],
)

logger = get_logger("my_app", config)
logger.error(
    "Database connection failed",
    extra={"errorCode": 503, "clientMessage": "Service unavailable"},
)
```

#### How custom handlers work

| What you pass | Lifecycle |
|---------------|-----------|
| Handler **instance** | Attached as-is. On `reconfigure()` the library removes it from the logger but **never closes it** — you own it. |
| **Factory** (`HandlerFactory`) | Called on every (re)configure to produce a fresh handler. The library **closes** the previous one. |

- **Formatter policy**: a custom handler without a formatter gets the library's level-based formatter; a handler that sets its own formatter (e.g. JSON) keeps it.
- **Context**: custom handlers receive the full `LogRecord`, including the `errorCode`, `clientMessage`, and `errorParam` fields added by the logger.
- `reconfigure()` replaces the entire handler set; handlers attached later with `add_handler()` are removed (but not closed) on the next reconfigure.

### Multiple Loggers

```python
from mabennett1973_app_logger import get_logger

# Create multiple loggers for different components
api_logger = get_logger("my_app.api")
db_logger = get_logger("my_app.database")
auth_logger = get_logger("my_app.auth")

api_logger.info("API endpoint called")
db_logger.info("Query executed")
auth_logger.warning("Failed login attempt")
```

## Configuration

The `LoggingConfig` dataclass provides all configuration options:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `level` | `int` | `logging.INFO` | Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL) |
| `console_enabled` | `bool` | `True` | Enable console output |
| `file_enabled` | `bool` | `False` | Enable file output |
| `file_path` | `str \| None` | `None` | Path to log file (required if `file_enabled=True`) |
| `max_bytes` | `int` | `10485760` | Max file size before rotation (10MB) |
| `backup_count` | `int` | `5` | Number of backup files to keep |
| `date_format` | `str` | `"%Y%m%d-%H:%M:%S"` | Date/time format for log timestamps |
| `encoding` | `str` | `"utf-8"` | File encoding for log files |
| `extra_handlers` | `Sequence[logging.Handler \| HandlerFactory]` | `[]` | Custom handler instances and/or zero-argument factories |

## Log Formats

The logger uses different formats based on log level:

- **INFO**: `levelname | timestamp | name: message`
- **WARNING**: Includes function name and message
- **ERROR**: Includes function name, file, line number, error code, message, client message, and error parameters

## Project Structure

```
mabennett1973_app_logger/
├── src/
│   └── mabennett1973_app_logger/
│       ├── __init__.py          # Public API
│       ├── classes/
│       │   ├── logger.py        # AppLogger class
│       │   └── formatters.py    # Log formatters
│       ├── config/
│       │   └── logger_config.py # Configuration dataclass
│       └── functions/
│           └── handlers.py      # Handler creation functions
├── tests/
│   ├── unit/                    # Unit tests
│   └── integration/             # Integration tests
├── docs/                        # Documentation
├── pyproject.toml               # Project configuration
└── README.md                    # This file
```

## Development

### Prerequisites

- Python 3.10+
- [uv](https://github.com/astral-sh/uv)

### Setting Up Development Environment

```bash
# Create virtual environment and install dependencies
uv sync --extra dev

# Or create a virtual environment first
uv venv .venv
source .venv/bin/activate  # Linux/macOS
# or
.venv\Scripts\activate     # Windows

# Then install dependencies
uv sync --extra dev
```

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with verbose output
uv run pytest -v

# Run with coverage report
uv run pytest --cov=mabennett1973_app_logger

# Run with coverage and missing lines
uv run pytest --cov=mabennett1973_app_logger --cov-report=term-missing

# Run specific test file
uv run pytest tests/unit/test_logger.py

# Run specific test
uv run pytest tests/unit/test_logger.py::TestAppLogger::test_log_info
```

### Code Quality

This project uses:
- **pytest** for testing
- **pytest-cov** for coverage reports

### Test Structure

The test suite is organized as follows:

```
tests/
├── unit/                    # Unit tests
│   ├── test_config.py       # LoggingConfig tests
│   ├── test_formatters.py   # Formatter tests
│   ├── test_handlers.py     # Handler creation tests
│   └── test_logger.py       # AppLogger class tests
└── integration/             # Integration tests
    └── test_logger_integration.py  # Full logger functionality tests
```

### Test Coverage

The test suite provides comprehensive coverage:
- **Unit Tests**: Test individual components in isolation
- **Integration Tests**: Test complete logger workflows
- **Coverage**: Currently 97% code coverage

Run coverage report:

```bash
uv run pytest --cov=mabennett1973_app_logger --cov-report=html
```

Then open `htmlcov/index.html` in your browser.

### Lock File

This project uses `uv.lock` for reproducible builds. The lock file pins all dependencies (including transitive dependencies) to ensure consistent installations across environments.

To update dependencies:

```bash
# Add a new dependency
uv add pytest

# Add a dev dependency
uv add --dev mypy

# Update all dependencies
uv sync --upgrade
```

## Contributing

Contributions are welcome! Please read our [Contributing Guide](.github/CONTRIBUTING.md) before submitting a pull request.

### Development Setup

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature`
3. Make your changes
4. Run tests: `pytest`
5. Run linting: `ruff check .`
6. Commit your changes
7. Push to your fork
8. Submit a Pull Request

## License

This project is licensed under the GNU Lesser General Public License v3.0 or later (LGPL-3.0-or-later). See the [LICENSES](LICENSES) folder for details.

## Acknowledgments

This project is built on Python's excellent [logging module](https://docs.python.org/3/library/logging.html).

---

**Author**: Mark Bennett  
**Repository**: [GitHub](https://github.com/mabennett1973/mabennett1973-app-logger)  
**Issues**: [Report Issues](https://github.com/mabennett1973/mabennett1973-app-logger/issues)
