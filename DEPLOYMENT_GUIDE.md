# GraphRAG Deployment Guide

## Overview
This guide explains how to deploy the enhanced Vietnamese Legal Assistant with GraphRAG capabilities. The system combines traditional vector search with graph-based relationship discovery for improved legal document retrieval.

## Prerequisites

### System Requirements
- Docker Desktop or Docker Engine (v20.10+)
- Docker Compose (v2.0+)
- At least 8GB RAM (16GB recommended for optimal performance)
- 50GB free disk space for Docker images and data
- Linux, macOS, or Windows with WSL2

### Software Dependencies
- Docker and Docker Compose
- Git (for cloning the repository)

## Installation Steps

### 1. Clone the Repository
```bash
git clone <repository-url>
cd A20-App-036
```

### 2. Configure Environment Variables
Update the `.env` file with your specific settings:

```bash
# Update Neo4j password (default is weak: 123456)
NEO4J_PASSWORD=your_secure_password_here

# Database credentials
POSTGRES_USER=postgres
POSTGRES_PASSWORD=123456
POSTGRES_DB=vbpl_db

# API keys (update with your actual keys)
OPENAI_API_KEY=your_openai_api_key
GOOGLE_API_KEY=your_google_api_key
# etc.
```

### 3. Build and Start Services

#### For CPU-based deployment (recommended):
```bash
make dev        # Dev with bind mount (hot-reload)
make prod       # Production (no bind mount)
```

#### For GPU-accelerated deployment (if you have compatible GPU):
```bash
make dev-gpu    # Dev GPU with bind mount
```

### 4. Initial Data Setup
The system will automatically:
- Initialize PostgreSQL database
- Create legal document tables
- Download required language models
- Set up Neo4j graph database

### 5. Verify Installation
Check that all services are running:

```bash
docker compose ps
```

Expected services should show as "healthy" or "running":
- `vbpl_postgres` (healthy)
- `vbpl_qdrant` (running)
- `vbpl_neo4j` (healthy)
- `vbpl_redis` (running)
- `vbpl_api_cpu` or `vbpl_api_gpu` (running)

## Configuration Options

### GraphRAG Settings
In your `.env` file, you can configure:

```bash
# Enable/disable GraphRAG functionality
GRAPHRAG_ENABLED=true
GRAPHRAG_DEFAULT=true

# Weight settings for hybrid search
GRAPHRAG_VECTOR_WEIGHT=0.6
GRAPHRAG_GRAPH_WEIGHT=0.4

# Cache settings
GRAPHRAG_CACHE_TTL=300  # Cache TTL in seconds
GRAPHRAG_MAX_CONCURRENT_SEARCHES=3

# Enable performance monitoring
GRAPHRAG_PERFORMANCE_MONITORING=true
```

### Service Ports
- **Web API**: `http://localhost:27480` (host) → `8080` (container)
- **Neo4j Browser**: `http://localhost:27474` (host) → `7474` (container)
- **Neo4j Bolt**: `bolt://localhost:27487` (host) → `7687` (container)
- **PostgreSQL**: `localhost:27438` (host) → `5432` (container)
- **Qdrant**: `http://localhost:27453` (host) → `6333` (container)
- **Redis**: `localhost:27479` (host) → `6379` (container)

## API Usage

### Basic Chat Endpoint (Backward Compatible)
```bash
curl -X POST http://localhost:27480/chat \
  -H "Content-Type: application/json" \
  -d '{
    "query": "học phí đại học",
    "max_turns": 3,
    "history": []
  }'
```

### GraphRAG Endpoints

#### Hybrid Search
```bash
curl -X POST http://localhost:27480/graphrag/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "quy định học phí",
    "limit": 10
  }'
```

#### Search with Relationships
```bash
curl -X POST http://localhost:27480/graphrag/search-with-relationships \
  -H "Content-Type: application/json" \
  -d '{
    "query": "chế độ giáo viên",
    "limit": 5
  }'
```

#### Temporal Reasoning Search
```bash
curl -X POST http://localhost:27480/graphrag/search-temporal \
  -H "Content-Type: application/json" \
  -d '{
    "query": "quy định giáo dục",
    "limit": 5,
    "target_date": "2023-01-01"
  }'
```

### Health Check
```bash
curl http://localhost:27480/graphrag/health
```

## Data Migration (if migrating from legacy system)

### 1. Stop Services
```bash
docker compose down
```

### 2. Run Migration Script
```bash
docker compose run --rm api-cpu python -m src.migration.data_migration_pipeline
```

### 3. Restart Services
```bash
docker compose up -d
```

## Monitoring and Management

### Neo4j Administration
Access the Neo4j browser at `http://localhost:7474`:
- Username: `neo4j`
- Password: Value from `NEO4J_PASSWORD` in your `.env` file

Use the browser to:
- Explore the legal document graph
- Run Cypher queries for debugging
- Monitor database performance
- View graph schema

### Performance Monitoring
The system includes built-in performance monitoring:
- Response time tracking
- Cache hit rates
- Error rate monitoring
- Resource utilization metrics

### Health Checks
Regular health checks are available at:
- `/graphrag/health` - GraphRAG-specific health
- `/` - General system health (returns dashboard)

## Troubleshooting

### Common Issues

#### Service won't start
Check logs with:
```bash
docker compose logs <service-name>
```

#### Memory issues
For systems with limited RAM, reduce service resources in `compose.yaml` or set environment variables:
```bash
export HF_DEVICE=cpu
export IS_DOCKER=True
```

#### Database connection issues
- Ensure PostgreSQL and Neo4j are healthy
- Check environment variables for correct hostnames
- Verify password settings

#### GraphRAG features not working
- Verify Neo4j is running and accessible
- Check that `GRAPHRAG_ENABLED=true` in environment
- Ensure proper graph schema has been created

### Useful Commands

#### View all logs
```bash
make logs
```

#### View specific service logs
```bash
docker compose logs -f api-cpu
docker compose logs -f neo4j
docker compose logs -f db
```

#### Stop all services
```bash
make down
```

#### Stop and remove volumes (complete reset)
```bash
make clean
```

#### Check resource usage
```bash
docker stats
```

## Scaling and Production Considerations

### Production Deployment
For production use:

1. **Security**:
   - Use strong passwords for all services
   - Implement SSL/TLS termination
   - Set up proper firewall rules
   - Regular security updates

2. **Performance**:
   - Configure appropriate resource limits
   - Set up Redis for caching
   - Monitor and tune database performance
   - Implement proper logging and monitoring

3. **Availability**:
   - Set up backup and restore procedures
   - Consider clustering for critical services
   - Implement proper monitoring and alerting
   - Plan for disaster recovery

### Backup Procedures

#### Database Backup
```bash
# PostgreSQL backup
docker exec -t vbpl_postgres pg_dump -U postgres vbpl_db > backup_$(date +%Y%m%d_%H%M%S).sql

# Neo4j backup would be done using Neo4j's built-in backup tools
```

## Updating the System

### Pull Latest Changes
```bash
git pull origin main
make clean
make build
make prod
```

### Rebuild Images
```bash
make rebuild
```

## Support and Contact

For issues with the GraphRAG system:

1. Check the logs first: `make logs`
2. Verify configuration in `.env` file
3. Check that all services are healthy: `make health`
4. Consult the documentation
5. Contact the development team if issues persist

## Performance Benchmarks

After deployment, you can run performance tests:
```bash
# Run the integration test
python test_graphrag_integration.py
```

The system should provide:
- Response times under 2 seconds for complex queries
- High availability (99.9% uptime goal)
- Scalable performance under load
- Proper fallback to legacy system if GraphRAG unavailable