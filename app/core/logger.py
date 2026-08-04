from loguru import logger
from pathlib import Path


class Logger:

    def __init__(self):

        root = Path(__file__).resolve().parents[2]

        log_folder = root / "logs"

        log_folder.mkdir(exist_ok=True)

        logger.add(

            log_folder / "federico.log",

            rotation="10 MB",

            retention=10,

            level="INFO"

        )

        self.logger = logger

    def get(self):

        return self.logger