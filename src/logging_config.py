import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.configs import get_observability_context, get_settings

LOG_FORMAT = "[%(asctime)s] %(levelname)s | %(name)s | request_id=%(request_id)s | trace=%(trace_name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
THIRD_PARTY_LOGGER_LEVELS = {
    "agentops": logging.WARNING,
    "google": logging.WARNING,
    "google.adk": logging.WARNING,
    "httpcore": logging.WARNING,
    "httpx": logging.WARNING,
    "litellm": logging.WARNING,
    "LiteLLM": logging.WARNING,
    "openai": logging.WARNING,
    "urllib3": logging.WARNING,
    "websockets": logging.WARNING,
}


class ObservabilityContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        context = get_observability_context()
        record.request_id = context.get("request_id", "-")
        record.trace_name = context.get("trace_name", "-")
        return True


def _configure_third_party_loggers() -> None:
    for logger_name, level in THIRD_PARTY_LOGGER_LEVELS.items():
        logging.getLogger(logger_name).setLevel(level)


def setup_logging(
    log_level: str | None = None,
    log_dir: str = "logs",
    log_file: str = "app.log",
):
    if log_level is None:
        log_level = get_settings().log_level
    log_dir_path = Path(log_dir)
    log_dir_path.mkdir(parents=True, exist_ok=True)
    log_path = log_dir_path / log_file

    level = getattr(logging, log_level.upper(), logging.INFO)

    logger = logging.getLogger()
    logger.setLevel(level)

    if logger.handlers:
        return

    observability_filter = ObservabilityContextFilter()

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.addFilter(observability_filter)

    try:
        from colorlog import ColoredFormatter

        console_format = ColoredFormatter(
            "%(log_color)s" + LOG_FORMAT,
            datefmt=DATE_FORMAT,
            log_colors={
                "DEBUG": "cyan",
                "INFO": "green",
                "WARNING": "yellow",
                "ERROR": "red",
                "CRITICAL": "bold_red,bg_white",
            },
        )
        console_handler.setFormatter(console_format)
    except ImportError:
        console_handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))

    file_handler = RotatingFileHandler(log_path, maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.addFilter(observability_filter)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    _configure_third_party_loggers()
