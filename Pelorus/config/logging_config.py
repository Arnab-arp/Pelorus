import logging
from logging.config import dictConfig
from config.agent_config import LOGS_PATH, VERSION

def get_logging_config():
    LOGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    return {
        "version": VERSION,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": "%(asctime)s | %(levelname)s | %(name)s | %(messages)s"
            },
        },
        "handlers": {
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "filename": str(LOGS_PATH),
                "maxBytes": 5 * 1024 * 1024,
                "backupCount": 3,
                "encoding": "utf-8",
                "formatter": "standard",
                "level": "INFO",
            },
            "console":{
                "class": "logging.StreamHandler",
                "formatter": "standard",
                "level": "INFO",
            }
        },
        "root": {
            "handlers": ["file", "console"],
            "level": "INFO"
            }
    }

def configure_logging() -> None:
    dictConfig(get_logging_config())
    logging.getLogger(__name__).info("Logging initialized.")

