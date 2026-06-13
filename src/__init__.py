from src.configs import get_settings
from src.logging_config import setup_logging

setup_logging(log_level=get_settings().log_level)
