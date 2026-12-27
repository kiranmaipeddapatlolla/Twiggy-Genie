import os
from pathlib import Path

import pymysql
from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent

ENV_FILE = PROJECT_DIR / ".env"

load_dotenv(ENV_FILE)
def get_connection():

    connection = pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "twiggy_genie"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False
    )

    return connection
