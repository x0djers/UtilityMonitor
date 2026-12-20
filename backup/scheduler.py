import os
import time

from backup.service import create_backup


def run_scheduler() -> None:
    hours = max(1, int(os.getenv("BACKUP_INTERVAL_HOURS", "24")))
    interval = hours * 3600

    while True:
        log = create_backup("scheduler")
        print(f"Backup #{log.id}: {log.status.value}")
        time.sleep(interval)


if __name__ == "__main__":
    run_scheduler()
