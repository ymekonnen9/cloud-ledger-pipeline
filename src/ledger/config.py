from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = PROJECT_ROOT / "migrations"


@dataclass(frozen=True)
class DatabaseConfig:
    dbname: str
    user: str
    password: str
    host: str = "localhost"
    port: int = 5432

    def to_conninfo(self) -> str:
        return make_conninfo(
            dbname=self.dbname,
            user=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
        )


def load_db_config(env_path: Path | None = None) -> DatabaseConfig:
    target_env = env_path if env_path is not None else PROJECT_ROOT / ".env"
    load_dotenv(dotenv_path=target_env, override=False)

    dbname = os.getenv("POSTGRES_DB")
    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD", "")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port_raw = os.getenv("POSTGRES_PORT", "5432")

    if not dbname:
        raise RuntimeError("Missing required environment variable: POSTGRES_DB")
    if not user:
        raise RuntimeError("Missing required environment variable: POSTGRES_USER")

    try:
        port = int(port_raw)
    except ValueError as exc:
        raise RuntimeError(f"Invalid POSTGRES_PORT value: {port_raw!r}") from exc

    return DatabaseConfig(
        dbname=dbname,
        user=user,
        password=password,
        host=host,
        port=port,
    )


def get_conninfo(env_path: Path | None = None) -> str:
    return load_db_config(env_path=env_path).to_conninfo()