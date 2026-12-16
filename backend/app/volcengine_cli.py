"""Register a candidate from an interactive, server-only terminal."""
import asyncio
import getpass
import sqlite3
import sys
import warnings

from .config import get_settings
from .credential_checks import verify_deployment_keys
from .database import Database
from .errors import ApiError
from .project_credentials import ProjectCredentials
from .project_secrets import ProjectKeys
from .volcengine import VolcengineClient


async def _register(client: VolcengineClient, name: str, keys: ProjectKeys) -> str:
    try:
        return await ProjectCredentials(client).stage(name, keys)
    finally:
        await client.aclose()


def main() -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("请在服务器交互终端登记，不能通过管道传递密钥。", file=sys.stderr)
        return 2
    try:
        settings = get_settings()
    except ValueError:
        print("服务器配置无效，请检查加密密钥的格式及独立性。", file=sys.stderr)
        return 2
    if not settings.volcengine_project_encryption_key or not settings.database_path.is_file():
        print("请先配置独立的火山项目加密密钥并完成数据库迁移。", file=sys.stderr)
        return 2
    try:
        database = Database(settings.database_path)
        with database.connect() as db:
            if "volc_credential_id" not in {col["name"] for col in db.execute("PRAGMA table_info(projects)")}:
                print("请先完成火山项目凭证数据库迁移。", file=sys.stderr)
                return 2
            # Refuse to produce a mixed-key deployment before prompting for credentials.
            verify_deployment_keys(settings, db)
        name = input("火山 ProjectName：").strip()
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            keys = ProjectKeys(getpass.getpass("Access Key（隐藏）："), getpass.getpass("Secret Key（隐藏）："))
        client = VolcengineClient(settings, database)
        cid = asyncio.run(_register(client, name, keys))
    except ApiError as error:
        print(error.message, file=sys.stderr)
        return 1
    except ValueError:
        print("未能登记。请核对服务器加密密钥及其配套的密文文件。", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning, OSError, sqlite3.Error):
        print("未能登记。请检查终端、数据库迁移及文件权限。", file=sys.stderr)
        return 1
    print(f"已登记，编号 {cid}。请由超级管理员在「火山项目凭证」确认新版本。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
