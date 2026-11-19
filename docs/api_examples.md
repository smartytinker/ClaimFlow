# ClaimFlow API Examples

Base URL: `http://localhost:8000`

## Service metadata

```bash
curl -s http://localhost:8000/
```

```json
{
  "service": "ClaimFlow",
  "version": "0.1.0",
  "docs": "/docs",
  "health": "/health"
}
```

## Liveness

```bash
curl -s http://localhost:8000/health
```

```json
{
  "status": "ok",
  "service": "ClaimFlow",
  "version": "0.1.0",
  "environment": "local"
}
```

## Readiness (database connectivity)

```bash
curl -i http://localhost:8000/health/ready
```

Success:

```json
{"status": "ok", "checks": {"database": "up"}}
```

Failure:

```http
HTTP/1.1 503 Service Unavailable
```

```json
{"status": "unavailable", "checks": {"database": "down"}}
```

## Swagger

Open <http://localhost:8000/docs> for the interactive OpenAPI documentation.

Authentication, customer, policy, claim, reviewer and report examples are added
as those endpoints are implemented.
