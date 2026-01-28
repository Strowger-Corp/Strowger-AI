# Local Infra (Redis + Qdrant)

## Start
docker compose -f infra/docker-compose.yml up -d

## Logs
docker compose -f infra/docker-compose.yml logs -f

## Stop
docker compose -f infra/docker-compose.yml down

## Reset (⚠️ deletes data)
docker compose -f infra/docker-compose.yml down -v

## Ports
- Redis: 6379
- Qdrant: 6333 (HTTP), 6334 (gRPC)
