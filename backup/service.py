import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import paramiko
from sqlalchemy.engine import make_url

from core.database import get_admin_session
from core.models import BackupLog, BackupStatusEnum


def _dump_database(path: Path) -> None:
    url = make_url(os.environ["ADMIN_DATABASE_URL"])
    host = url.host or "localhost"
    port = url.port or 5432
    user = url.username or "postgres"
    database = url.database or "utility_monitor_db"
    password = url.password or ""

    command = [
        "pg_dump",
        "-Fc",
        "--no-owner",
        "--no-privileges",
        "-h",
        host,
        "-p",
        str(port),
        "-U",
        user,
        "-d",
        database,
        "-f",
        str(path),
    ]

    environment = os.environ.copy()
    environment["PGPASSWORD"] = password

    subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )


def _upload_and_cleanup(local_path: Path, filename: str) -> str:
    host = os.getenv("SFTP_HOST", "localhost")
    port = int(os.getenv("SFTP_PORT", "2222"))
    user = os.getenv("SFTP_USER", "backup")
    password = os.environ["SFTP_PASSWORD"]
    remote_dir = os.getenv("SFTP_REMOTE_DIR", "upload")
    retention_days = int(
        os.getenv("BACKUP_RETENTION_DAYS", "7")
    )

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        client.connect(
            host,
            port=port,
            username=user,
            password=password,
            timeout=10,
        )
        sftp = client.open_sftp()

        try:
            remote_path = f"{remote_dir}/{filename}"
            sftp.put(str(local_path), remote_path)

            cutoff = datetime.now(timezone.utc) - timedelta(
                days=retention_days
            )
            for attr in sftp.listdir_attr(remote_dir):
                if not attr.filename.endswith(".dump"):
                    continue
                changed_at = datetime.fromtimestamp(
                    attr.st_mtime, timezone.utc
                )
                if changed_at < cutoff:
                    sftp.remove(
                        f"{remote_dir}/{attr.filename}"
                    )

            return remote_path
        finally:
            sftp.close()
    finally:
        client.close()


def _cleanup_local(retention_days: int) -> None:
    backup_dir = Path("backups")
    if not backup_dir.exists():
        return

    cutoff = datetime.now(timezone.utc) - timedelta(
        days=retention_days
    )
    for path in backup_dir.glob("*.dump"):
        changed_at = datetime.fromtimestamp(
            path.stat().st_mtime, timezone.utc
        )
        if changed_at < cutoff:
            path.unlink()


def create_backup(created_by: str = "admin") -> BackupLog:
    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S"
    )
    filename = f"utility_monitor_{timestamp}.dump"

    backup_dir = Path("backups")
    backup_dir.mkdir(parents=True, exist_ok=True)
    local_path = backup_dir / filename

    started_at = datetime.now(timezone.utc)

    with get_admin_session() as session:
        log = BackupLog(
            started_at=started_at,
            status=BackupStatusEnum.IN_PROGRESS,
            file_name=filename,
            created_by=created_by,
        )
        session.add(log)
        session.commit()
        session.refresh(log)
        log_id = log.id

    status = BackupStatusEnum.SUCCESS
    message = "Резервная копия создана."
    remote_path = None
    size_bytes = None
    retention_days = int(
        os.getenv("BACKUP_RETENTION_DAYS", "7")
    )

    try:
        _dump_database(local_path)
        size_bytes = local_path.stat().st_size
        remote_path = _upload_and_cleanup(
            local_path, filename
        )
        _cleanup_local(retention_days)
        message = f"Резервная копия загружена: {remote_path}"
    except Exception as exc:
        status = BackupStatusEnum.FAILED
        message = str(exc)
        if local_path.exists():
            size_bytes = local_path.stat().st_size

    with get_admin_session() as session:
        log = session.get(BackupLog, log_id)
        log.finished_at = datetime.now(timezone.utc)
        log.status = status
        log.size_bytes = size_bytes
        log.remote_path = remote_path
        log.message = message
        session.commit()
        session.refresh(log)
        return log
