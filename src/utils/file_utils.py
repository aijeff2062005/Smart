import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def read_markdown_file(file_path: str | Path) -> str:
    """
    Read the contents of a markdown file.

    Args:
        file_path (str | Path): The path to the markdown file.

    Returns:
        str: The contents of the file.

    Raises:
        FileNotFoundError: If the file does not exist.
        IOError: If there is an error reading the file.
    """
    path = Path(file_path)
    if not path.exists():
        logger.error(f"File not found: {path}", exc_info=True)
        raise FileNotFoundError(f"File not found: {path}")

    try:
        with path.open(encoding="utf-8") as f:
            return f.read()
    except OSError as exc:
        logger.error(f"Error reading file {path}: {exc}", exc_info=True)
        raise OSError(f"Error reading file {path}: {exc}") from exc
