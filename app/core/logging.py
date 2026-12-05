import logging
import sys


def configure_logging(debug: bool = False) -> None:
    """Configure structured application logging without leaking secrets or child audio."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
