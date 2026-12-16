"""
Logging setup with loguru and standard logging support.
"""
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional

try:
    from loguru import logger as loguru_logger
    LOGURU_AVAILABLE = True
except ImportError:
    LOGURU_AVAILABLE = False


def setup_logging(
    level: str = "INFO",
    log_file: Optional[Path] = None,
    use_loguru: bool = True,
    console_format: Optional[str] = None,
    file_format: Optional[str] = None,
) -> None:
    """
    Setup application logging.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)
        log_file: Path to log file (None for default location)
        use_loguru: Use loguru if available (default: True)
        console_format: Custom console format string
        file_format: Custom file format string
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # Default formats
    if console_format is None:
        console_format = (
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan> | "
            "<level>{message}</level>"
        )
    if file_format is None:
        file_format = (
            "{time:YYYY-MM-DD HH:mm:ss} | "
            "{level: <8} | "
            "{name} | "
            "{message}"
        )

    # Determine log file path
    if log_file is None:
        import os
        if os.name == 'nt':
            base = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local'))
        else:
            base = Path.home() / '.cache'
        log_dir = base / 'MeetRecorder' / 'logs'
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / 'meet_recorder.log'

    # Setup loguru if available and requested
    if use_loguru and LOGURU_AVAILABLE:
        _setup_loguru(numeric_level, log_file, console_format, file_format)
    else:
        _setup_standard_logging(numeric_level, log_file, console_format, file_format)

    # Reduce noise from some libraries
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('PIL').setLevel(logging.WARNING)
    logging.getLogger('faster_whisper').setLevel(logging.WARNING)
    logging.getLogger('ollama').setLevel(logging.WARNING)

    logging.info(f"Logging initialized at level {level}")


def _setup_loguru(level: int, log_file: Path, console_format: str, file_format: str) -> None:
    """Setup logging using loguru."""
    # Remove default handler
    loguru_logger.remove()

    # Console handler with colors - only if stdout is available (not in windowed PyInstaller)
    if sys.stdout is not None:
        loguru_logger.add(
            sys.stdout,
            level=level,
            format=console_format,
            colorize=True,
            backtrace=True,
            diagnose=True,
        )

    # File handler with rotation
    try:
        loguru_logger.add(
            log_file,
            level=level,
            format=file_format,
            rotation="5 MB",
            retention="3 days",
            compression="zip",
            encoding="utf-8",
            backtrace=True,
            diagnose=True,
        )
    except ValueError as e:
        # Fallback for loguru version compatibility issues
        if 'retention' in str(e).lower() or 'duration' in str(e).lower():
            loguru_logger.add(
                log_file,
                level=level,
                format=file_format,
                rotation="5 MB",
                retention=3,  # Keep 3 files
                compression="zip",
                encoding="utf-8",
                backtrace=True,
                diagnose=True,
            )
        else:
            raise

    # Also configure standard logging to use loguru
    class LoguruHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            try:
                loguru_logger.opt(depth=6, exception=record.exc_info).log(
                    record.levelno, record.getMessage()
                )
            except Exception:
                self.handleError(record)

    # Redirect standard logging to loguru
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(level)
    root_logger.addHandler(LoguruHandler())


def _setup_standard_logging(level: int, log_file: Path, console_format: str, file_format: str) -> None:
    """Setup logging using standard library."""
    # Create formatters
    console_formatter = logging.Formatter(
        console_format.replace('<green>', '').replace('</green>', '')
                     .replace('<level>', '').replace('</level>', '')
                     .replace('<cyan>', '').replace('</cyan>', ''),
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_formatter = logging.Formatter(file_format, datefmt='%Y-%m-%d %H:%M:%S')

    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # File handler with rotation
    try:
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=5 * 1024 * 1024,  # 5 MB
            backupCount=3,
            encoding='utf-8'
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)
    except Exception as e:
        print(f"Failed to setup file logging: {e}")


def get_logger(name: str) -> logging.Logger:
    """Get standard library logger instance."""
    return logging.getLogger(name)


def get_loguru_logger():
    """Get loguru logger instance if available."""
    if LOGURU_AVAILABLE:
        return loguru_logger
    return None


class LoggingContext:
    """Context manager for temporary log level changes."""

    def __init__(self, logger_name: str, level: int):
        self.logger = logging.getLogger(logger_name)
        self.old_level = self.logger.level
        self.new_level = level

    def __enter__(self):
        self.logger.setLevel(self.new_level)
        return self.logger

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.logger.setLevel(self.old_level)
        return False


def set_log_level(logger_name: str, level: str) -> None:
    """Set log level for a specific logger."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.getLogger(logger_name).setLevel(numeric_level)


def add_file_handler(
    logger_name: str,
    log_file: Path,
    level: str = "INFO",
    format_str: Optional[str] = None,
) -> logging.Handler:
    """Add a file handler to a specific logger."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    if format_str is None:
        format_str = (
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        )

    formatter = logging.Formatter(format_str, datefmt='%Y-%m-%d %H:%M:%S')

    handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding='utf-8'
    )
    handler.setLevel(numeric_level)
    handler.setFormatter(formatter)

    logger = logging.getLogger(logger_name)
    logger.addHandler(handler)

    return handler


if __name__ == "__main__":
    # Test logging
    setup_logging("DEBUG")

    logger = get_logger(__name__)
    logger.debug("Debug message")
    logger.info("Info message")
    logger.warning("Warning message")
    logger.error("Error message")

    print("\n--- Testing loguru (if available) ---")
    if LOGURU_AVAILABLE:
        loguru_logger.debug("Loguru debug")
        loguru_logger.info("Loguru info")
        loguru_logger.warning("Loguru warning")
        loguru_logger.error("Loguru error")