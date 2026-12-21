#!/usr/bin/env bash
set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/.."

if [ -f .env ]; then
    set -a
    . ./.env
    set +a
fi

: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is not set}"

POSTGRES_USER="${POSTGRES_USER:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-utility_monitor_db}"
SOURCE_CONTAINER="${DB_CONTAINER:-utility_monitor}"
RESTORE_CONTAINER="utility_restore"
RESTORE_DB="utility_monitor_db_restore"
IMAGE="timescale/timescaledb:latest-pg16"

if [ "$#" -ge 1 ]; then
    BACKUP_FILE="$1"
else
    BACKUP_FILE="$(ls -t backups/*.dump 2>/dev/null | head -n 1 || true)"
fi

if [ -z "${BACKUP_FILE:-}" ] || [ ! -f "$BACKUP_FILE" ]; then
    echo "Не найден файл резервной копии."
    echo "Использование: $0 [путь-к-dump]"
    exit 1
fi

COUNTS_SQL="SELECT
    (SELECT count(*) FROM measurements) || '|' ||
    (SELECT count(*) FROM devices) || '|' ||
    (SELECT count(*) FROM incidents) || '|' ||
    (SELECT count(*) FROM service_works) || '|' ||
    (SELECT count(*) FROM users);"

echo "Файл копии: $BACKUP_FILE"

docker rm -f "$RESTORE_CONTAINER" >/dev/null 2>&1 || true

docker run -d \
    --name "$RESTORE_CONTAINER" \
    -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
    -e POSTGRES_DB="$RESTORE_DB" \
    --health-cmd "pg_isready -U postgres -d $RESTORE_DB" \
    --health-interval 1s \
    --health-timeout 3s \
    --health-retries 60 \
    --health-start-period 20s \
    "$IMAGE" >/dev/null

READY=0
for attempt in $(seq 1 60); do
    STATUS="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$RESTORE_CONTAINER" 2>/dev/null || true)"
    if [ "$STATUS" = "healthy" ]; then
        READY=1
        break
    fi
    if [ "$STATUS" = "exited" ] || [ "$STATUS" = "dead" ]; then
        echo "Контейнер восстановления завершился с ошибкой."
        docker logs "$RESTORE_CONTAINER" 2>&1 | tail -30
        exit 1
    fi
    sleep 1
done

if [ "$READY" -ne 1 ]; then
    echo "Контейнер восстановления не стал готов."
    exit 1
fi

docker cp "$BACKUP_FILE" "$RESTORE_CONTAINER:/tmp/backup.dump"
docker exec "$RESTORE_CONTAINER" \
    psql -U postgres -d "$RESTORE_DB" \
    -c "SELECT timescaledb_pre_restore();" >/dev/null
docker exec "$RESTORE_CONTAINER" \
    pg_restore -U postgres --no-owner --no-privileges \
    -d "$RESTORE_DB" /tmp/backup.dump
docker exec "$RESTORE_CONTAINER" \
    psql -U postgres -d "$RESTORE_DB" \
    -c "SELECT timescaledb_post_restore();" >/dev/null

SOURCE_COUNTS="$(docker exec "$SOURCE_CONTAINER" \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "$COUNTS_SQL")"
RESTORE_COUNTS="$(docker exec "$RESTORE_CONTAINER" \
    psql -U postgres -d "$RESTORE_DB" -tAc "$COUNTS_SQL")"

echo "Исходная БД: $SOURCE_COUNTS"
echo "Восстановленная БД: $RESTORE_COUNTS"

if [ "$SOURCE_COUNTS" != "$RESTORE_COUNTS" ]; then
    echo "ОШИБКА: количество записей не совпадает."
    exit 1
fi

echo "Восстановление выполнено успешно."
echo "Контейнер: $RESTORE_CONTAINER, база: $RESTORE_DB"
