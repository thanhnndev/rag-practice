"""
Monitoring and Alerting Configuration

Sets up monitoring and alerting for the production GraphRAG system.
Configures metrics collection, dashboards, and alerting rules.
"""
import os
import json
import yaml
import logging
from typing import Dict, Any, List
from pathlib import Path
import requests
from datetime import datetime


# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class MonitoringSetup:
    """
    Handles monitoring and alerting configuration for GraphRAG system
    """
    def __init__(self, config_dir: str = "./monitoring"):
        self.config_dir = Path(config_dir)
        self.config_dir.mkdir(exist_ok=True)
        
        # Default configuration paths
        self.prometheus_config_path = self.config_dir / "prometheus.yml"
        self.alertmanager_config_path = self.config_dir / "alertmanager.yml"
        self.grafana_dashboards_path = self.config_dir / "dashboards"
        self.grafana_dashboards_path.mkdir(exist_ok=True)
    
    def setup_monitoring(self) -> bool:
        """
        Set up comprehensive monitoring for the GraphRAG system
        """
        logger.info("Setting up monitoring for GraphRAG system...")
        
        try:
            # Create Prometheus configuration
            self._create_prometheus_config()
            
            # Create Alertmanager configuration
            self._create_alertmanager_config()
            
            # Create Grafana dashboards
            self._create_grafana_dashboards()
            
            # Create application metrics configuration
            self._create_app_metrics_config()
            
            # Create monitoring documentation
            self._create_monitoring_docs()
            
            logger.info("✅ Monitoring setup completed successfully!")
            return True
            
        except Exception as e:
            logger.error(f"❌ Monitoring setup failed: {e}")
            return False
    
    def _create_prometheus_config(self):
        """
        Create Prometheus configuration file
        """
        config = {
            'global': {
                'scrape_interval': '15s',
                'evaluation_interval': '15s'
            },
            'rule_files': [
                'alert_rules.yml'
            ],
            'scrape_configs': [
                {
                    'job_name': 'graphrag-app',
                    'static_configs': [
                        {
                            'targets': ['app:8000'],
                            'labels': {'service': 'graphrag-app'}
                        }
                    ],
                    'scrape_interval': '5s',
                    'scrape_timeout': '10s'
                },
                {
                    'job_name': 'neo4j',
                    'static_configs': [
                        {
                            'targets': ['neo4j:7474'],
                            'labels': {'service': 'neo4j'}
                        }
                    ],
                    'scrape_interval': '10s',
                    'scrape_timeout': '10s'
                },
                {
                    'job_name': 'postgres',
                    'static_configs': [
                        {
                            'targets': ['db:9187'],  # PostgreSQL Exporter
                            'labels': {'service': 'postgres'}
                        }
                    ],
                    'scrape_interval': '10s',
                    'scrape_timeout': '10s'
                },
                {
                    'job_name': 'redis',
                    'static_configs': [
                        {
                            'targets': ['redis:9121'],  # Redis Exporter
                            'labels': {'service': 'redis'}
                        }
                    ],
                    'scrape_interval': '10s',
                    'scrape_timeout': '10s'
                },
                {
                    'job_name': 'qdrant',
                    'static_configs': [
                        {
                            'targets': ['qdrant:6334'],  # Qdrant metrics endpoint
                            'labels': {'service': 'qdrant'}
                        }
                    ],
                    'scrape_interval': '10s',
                    'scrape_timeout': '10s'
                },
                {
                    'job_name': 'node-exporter',
                    'static_configs': [
                        {
                            'targets': ['node-exporter:9100'],
                            'labels': {'service': 'node-exporter'}
                        }
                    ],
                    'scrape_interval': '30s',
                    'scrape_timeout': '10s'
                }
            ]
        }
        
        with open(self.prometheus_config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        
        logger.info(f"✅ Prometheus configuration created at {self.prometheus_config_path}")
    
    def _create_alertmanager_config(self):
        """
        Create Alertmanager configuration file
        """
        config = {
            'global': {
                'smtp_smarthost': os.getenv('SMTP_SMARTHOST', 'smtp.gmail.com:587'),
                'smtp_from': os.getenv('SMTP_FROM', 'alerts@graphrag-system.com'),
                'smtp_auth_username': os.getenv('SMTP_USERNAME'),
                'smtp_auth_password': os.getenv('SMTP_PASSWORD')
            },
            'route': {
                'group_by': ['alertname', 'cluster', 'service'],
                'group_wait': '30s',
                'group_interval': '5m',
                'repeat_interval': '12h',
                'receiver': 'team-webhook',
                'routes': [
                    {
                        'match': {
                            'severity': 'critical'
                        },
                        'receiver': 'team-critical'
                    },
                    {
                        'match': {
                            'severity': 'warning'
                        },
                        'receiver': 'team-warning'
                    }
                ]
            },
            'receivers': [
                {
                    'name': 'team-webhook',
                    'webhook_configs': [
                        {
                            'url': 'http://alert-webhook:5001/webhook'
                        }
                    ]
                },
                {
                    'name': 'team-critical',
                    'email_configs': [
                        {
                            'to': 'admin@graphrag-system.com',
                            'headers': {
                                'Subject': '{{ template "email.subject" . }}'
                            }
                        }
                    ],
                    'webhook_configs': [
                        {
                            'url': os.getenv('CRITICAL_ALERT_WEBHOOK', 'http://hooks.slack.com/services/YOUR/SLACK/WEBHOOK'),
                            'send_resolved': True
                        }
                    ]
                },
                {
                    'name': 'team-warning',
                    'webhook_configs': [
                        {
                            'url': os.getenv('WARNING_ALERT_WEBHOOK', 'http://hooks.slack.com/services/YOUR/SLACK/WEBHOOK'),
                            'send_resolved': True
                        }
                    ]
                }
            ],
            'templates': [
                '/etc/alertmanager/template/*.tmpl'
            ]
        }
        
        with open(self.alertmanager_config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        
        logger.info(f"✅ Alertmanager configuration created at {self.alertmanager_config_path}")
    
    def _create_grafana_dashboards(self):
        """
        Create Grafana dashboards for GraphRAG monitoring
        """
        # Application Performance Dashboard
        app_dashboard = {
            "dashboard": {
                "id": None,
                "title": "GraphRAG Application Performance",
                "tags": ["graphrag", "performance", "application"],
                "timezone": "browser",
                "panels": [
                    {
                        "id": 1,
                        "title": "API Request Rate",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "rate(http_requests_total[5m])",
                                "legendFormat": "{{handler}} - {{method}}"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Requests/sec",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 2,
                        "title": "API Response Time",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))",
                                "legendFormat": "P95 Response Time"
                            },
                            {
                                "expr": "histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))",
                                "legendFormat": "P99 Response Time"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Seconds",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 3,
                        "title": "API Error Rate",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "rate(http_requests_total{status=~\"5..\"}[5m])",
                                "legendFormat": "5xx Errors"
                            },
                            {
                                "expr": "rate(http_requests_total{status=~\"4..\"}[5m])",
                                "legendFormat": "4xx Errors"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Errors/sec",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 4,
                        "title": "Cache Hit Rate",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "rate(cache_hits_total[5m]) / (rate(cache_hits_total[5m]) + rate(cache_misses_total[5m]))",
                                "legendFormat": "Cache Hit Rate"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Ratio",
                                "show": True
                            }
                        ]
                    }
                ],
                "time": {
                    "from": "now-6h",
                    "to": "now"
                },
                "refresh": "30s"
            },
            "folder": "GraphRAG",
            "overwrite": True
        }
        
        # Database Performance Dashboard
        db_dashboard = {
            "dashboard": {
                "id": None,
                "title": "GraphRAG Database Performance",
                "tags": ["graphrag", "database", "performance"],
                "timezone": "browser",
                "panels": [
                    {
                        "id": 1,
                        "title": "Neo4j Query Performance",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "histogram_quantile(0.95, sum(rate(neo4j_query_execution_time_seconds_bucket[5m])) by (le))",
                                "legendFormat": "P95 Query Time"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Seconds",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 2,
                        "title": "Neo4j Connection Pool",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "neo4j_connection_pool_active_connections",
                                "legendFormat": "Active Connections"
                            },
                            {
                                "expr": "neo4j_connection_pool_idle_connections",
                                "legendFormat": "Idle Connections"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Connections",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 3,
                        "title": "PostgreSQL Performance",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "rate(pg_stat_activity_count[5m])",
                                "legendFormat": "Active Connections"
                            },
                            {
                                "expr": "pg_database_size_bytes",
                                "legendFormat": "Database Size"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Count/Bytes",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 4,
                        "title": "Redis Performance",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "redis_commands_processed_total",
                                "legendFormat": "Commands Processed"
                            },
                            {
                                "expr": "redis_memory_used_bytes",
                                "legendFormat": "Memory Used"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Count/Bytes",
                                "show": True
                            }
                        ]
                    }
                ],
                "time": {
                    "from": "now-6h",
                    "to": "now"
                },
                "refresh": "30s"
            },
            "folder": "GraphRAG",
            "overwrite": True
        }
        
        # System Performance Dashboard
        system_dashboard = {
            "dashboard": {
                "id": None,
                "title": "GraphRAG System Performance",
                "tags": ["graphrag", "system", "performance"],
                "timezone": "browser",
                "panels": [
                    {
                        "id": 1,
                        "title": "CPU Usage",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "100 - (avg by(instance) (rate(node_cpu_seconds_total{mode=\"idle\"}[5m])) * 100)",
                                "legendFormat": "{{instance}}"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Percentage",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 2,
                        "title": "Memory Usage",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "node_memory_MemUsed_bytes / node_memory_MemTotal_bytes * 100",
                                "legendFormat": "{{instance}}"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Percentage",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 3,
                        "title": "Disk Usage",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "100 - ((node_filesystem_avail_bytes * 100) / node_filesystem_size_bytes)",
                                "legendFormat": "{{mountpoint}} - {{instance}}"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Percentage",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 4,
                        "title": "Network Traffic",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "rate(node_network_receive_bytes_total[5m])",
                                "legendFormat": "{{interface}} Receive - {{instance}}"
                            },
                            {
                                "expr": "rate(node_network_transmit_bytes_total[5m])",
                                "legendFormat": "{{interface}} Transmit - {{instance}}"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Bytes/sec",
                                "show": True
                            }
                        ]
                    }
                ],
                "time": {
                    "from": "now-6h",
                    "to": "now"
                },
                "refresh": "30s"
            },
            "folder": "GraphRAG",
            "overwrite": True
        }
        
        # GraphRAG Specific Dashboard
        graphrag_dashboard = {
            "dashboard": {
                "id": None,
                "title": "GraphRAG Specific Metrics",
                "tags": ["graphrag", "graph", "search"],
                "timezone": "browser",
                "panels": [
                    {
                        "id": 1,
                        "title": "Hybrid Search Performance",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "histogram_quantile(0.95, sum(rate(graphrag_hybrid_search_duration_seconds_bucket[5m])) by (le))",
                                "legendFormat": "P95 Search Time"
                            },
                            {
                                "expr": "rate(graphrag_hybrid_search_total[5m])",
                                "legendFormat": "Searches/second"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Seconds / Requests",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 2,
                        "title": "Graph Query Performance",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "histogram_quantile(0.95, sum(rate(graphrag_graph_query_duration_seconds_bucket[5m])) by (le))",
                                "legendFormat": "P95 Graph Query Time"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Seconds",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 3,
                        "title": "Vector Search Performance",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "histogram_quantile(0.95, sum(rate(graphrag_vector_search_duration_seconds_bucket[5m])) by (le))",
                                "legendFormat": "P95 Vector Search Time"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Seconds",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 4,
                        "title": "Relationship Discovery",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "rate(graphrag_relationship_discovery_total[5m])",
                                "legendFormat": "Discoveries/second"
                            },
                            {
                                "expr": "graphrag_average_relationships_found",
                                "legendFormat": "Average Relationships Found"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Count",
                                "show": True
                            }
                        ]
                    },
                    {
                        "id": 5,
                        "title": "Temporal Reasoning",
                        "type": "graph",
                        "targets": [
                            {
                                "expr": "rate(graphrag_temporal_query_total[5m])",
                                "legendFormat": "Temporal Queries/second"
                            },
                            {
                                "expr": "histogram_quantile(0.95, sum(rate(graphrag_temporal_query_duration_seconds_bucket[5m])) by (le))",
                                "legendFormat": "P95 Temporal Query Time"
                            }
                        ],
                        "yAxes": [
                            {
                                "label": "Count / Seconds",
                                "show": True
                            }
                        ]
                    }
                ],
                "time": {
                    "from": "now-6h",
                    "to": "now"
                },
                "refresh": "30s"
            },
            "folder": "GraphRAG",
            "overwrite": True
        }
        
        # Write dashboard files
        with open(self.grafana_dashboards_path / "app_performance.json", 'w') as f:
            json.dump(app_dashboard, f, indent=2)
        
        with open(self.grafana_dashboards_path / "database_performance.json", 'w') as f:
            json.dump(db_dashboard, f, indent=2)
        
        with open(self.grafana_dashboards_path / "system_performance.json", 'w') as f:
            json.dump(system_dashboard, f, indent=2)
        
        with open(self.grafana_dashboards_path / "graphrag_specific.json", 'w') as f:
            json.dump(graphrag_dashboard, f, indent=2)
        
        logger.info(f"✅ Grafana dashboards created in {self.grafana_dashboards_path}")
    
    def _create_app_metrics_config(self):
        """
        Create application-level metrics configuration
        """
        metrics_config = {
            "metrics": {
                "enabled": True,
                "endpoint": "/metrics",
                "format": "prometheus",
                "labels": {
                    "service": "graphrag",
                    "environment": "${APP_ENV:-development}"
                },
                "timers": [
                    {
                        "name": "graphrag_hybrid_search_duration_seconds",
                        "description": "Time spent on hybrid search operations",
                        "buckets": [0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0, 7.5, 10.0]
                    },
                    {
                        "name": "graphrag_graph_query_duration_seconds", 
                        "description": "Time spent on graph queries",
                        "buckets": [0.001, 0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0]
                    },
                    {
                        "name": "graphrag_vector_search_duration_seconds",
                        "description": "Time spent on vector search operations",
                        "buckets": [0.001, 0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0]
                    },
                    {
                        "name": "graphrag_temporal_query_duration_seconds",
                        "description": "Time spent on temporal queries",
                        "buckets": [0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1.0, 2.5, 5.0]
                    }
                ],
                "counters": [
                    {
                        "name": "graphrag_hybrid_search_total",
                        "description": "Total number of hybrid searches"
                    },
                    {
                        "name": "graphrag_relationship_discovery_total",
                        "description": "Total number of relationship discoveries"
                    },
                    {
                        "name": "graphrag_temporal_query_total",
                        "description": "Total number of temporal queries"
                    }
                ],
                "gauges": [
                    {
                        "name": "graphrag_average_relationships_found",
                        "description": "Average number of relationships found in search"
                    }
                ]
            }
        }
        
        with open(self.config_dir / "app_metrics.json", 'w') as f:
            json.dump(metrics_config, f, indent=2)
        
        logger.info(f"✅ Application metrics configuration created at {self.config_dir / 'app_metrics.json'}")
    
    def _create_monitoring_docs(self):
        """
        Create monitoring documentation
        """
        docs_content = """
# GraphRAG Monitoring Documentation

## Overview
This document describes the monitoring and alerting setup for the GraphRAG system.

## Components

### Prometheus
- Scrapes metrics from all services every 15 seconds
- Collects application, database, and system metrics
- Stores metrics for querying and alerting

### Alertmanager
- Processes alerts sent by Prometheus
- Deduplicates, groups, and routes alerts to correct receivers
- Handles notification channels (email, Slack, webhooks)

### Grafana
- Visualizes metrics in dashboards
- Provides alerting based on metric thresholds
- Offers drill-down capabilities for troubleshooting

## Dashboards

### Application Performance
- API request rate and response times
- Error rates and cache performance
- User experience metrics

### Database Performance
- Neo4j query performance and connection pools
- PostgreSQL activity and size metrics
- Redis memory usage and command processing

### System Performance
- CPU, memory, disk, and network usage
- Container resource utilization
- Infrastructure health

### GraphRAG Specific
- Hybrid search performance
- Graph query times and relationship discovery
- Temporal reasoning metrics

## Alerting

### Critical Alerts
- Service unavailable (>5% error rate)
- High response times (>5s average)
- Database connection failures
- System resource exhaustion

### Warning Alerts
- Moderate error rates (1-5%)
- Elevated response times (2-5s average)
- Resource utilization >80%

## Configuration Files

- `prometheus.yml`: Prometheus scraping configuration
- `alertmanager.yml`: Alert routing and notification configuration
- `dashboards/`: Grafana dashboard definitions
- `app_metrics.json`: Application-level metrics configuration

## Maintenance

### Regular Tasks
- Review alert patterns weekly
- Update dashboard panels as needed
- Tune alert thresholds based on baseline behavior

### Troubleshooting
- Check Prometheus targets for down services
- Review Alertmanager logs for routing issues
- Verify Grafana data sources and permissions
        """
        
        with open(self.config_dir / "MONITORING_DOCS.md", 'w') as f:
            f.write(docs_content)
        
        logger.info(f"✅ Monitoring documentation created at {self.config_dir / 'MONITORING_DOCS.md'}")
    
    def configure_alerts(self) -> Dict[str, Any]:
        """
        Configure specific alerting rules for GraphRAG system
        
        Returns:
            Dictionary with alert configuration results
        """
        logger.info("Configuring alerting rules...")
        
        # Create alert rules file
        alert_rules_path = self.config_dir / "alert_rules.yml"
        
        alert_rules = {
            'groups': [
                {
                    'name': 'graphrag.rules',
                    'rules': [
                        # High error rate alert
                        {
                            'alert': 'HighAPIErrorRate',
                            'expr': 'rate(http_requests_total{status=~"5.."}[5m]) > 10',
                            'for': '2m',
                            'labels': {
                                'severity': 'critical'
                            },
                            'annotations': {
                                'summary': 'High error rate on API',
                                'description': 'API is returning errors at a rate of {{ $value }} errors per second'
                            }
                        },
                        # High response time alert
                        {
                            'alert': 'HighResponseTime',
                            'expr': 'histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le)) > 5',
                            'for': '5m',
                            'labels': {
                                'severity': 'critical'
                            },
                            'annotations': {
                                'summary': 'High API response time',
                                'description': 'P95 response time is {{ $value }} seconds'
                            }
                        },
                        # Low cache hit rate alert
                        {
                            'alert': 'LowCacheHitRate',
                            'expr': 'rate(cache_hits_total[5m]) / (rate(cache_hits_total[5m]) + rate(cache_misses_total[5m])) < 0.8',
                            'for': '10m',
                            'labels': {
                                'severity': 'warning'
                            },
                            'annotations': {
                                'summary': 'Low cache hit rate',
                                'description': 'Cache hit rate is {{ $value }}%'
                            }
                        },
                        # Neo4j connection pool exhausted
                        {
                            'alert': 'Neo4jConnectionPoolExhausted',
                            'expr': 'neo4j_connection_pool_active_connections / neo4j_connection_pool_max_connections > 0.9',
                            'for': '5m',
                            'labels': {
                                'severity': 'critical'
                            },
                            'annotations': {
                                'summary': 'Neo4j connection pool nearly exhausted',
                                'description': 'Neo4j is using {{ $value }}% of its connection pool'
                            }
                        },
                        # High memory usage
                        {
                            'alert': 'HighMemoryUsage',
                            'expr': '(node_memory_MemUsed_bytes / node_memory_MemTotal_bytes) * 100 > 90',
                            'for': '5m',
                            'labels': {
                                'severity': 'critical'
                            },
                            'annotations': {
                                'summary': 'High memory usage',
                                'description': 'Memory usage is {{ $value }}%'
                            }
                        },
                        # High CPU usage
                        {
                            'alert': 'HighCPUUsage',
                            'expr': '100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100) > 90',
                            'for': '5m',
                            'labels': {
                                'severity': 'warning'
                            },
                            'annotations': {
                                'summary': 'High CPU usage',
                                'description': 'CPU usage is {{ $value }}%'
                            }
                        },
                        # GraphRAG specific: Slow hybrid search
                        {
                            'alert': 'SlowHybridSearch',
                            'expr': 'histogram_quantile(0.95, sum(rate(graphrag_hybrid_search_duration_seconds_bucket[5m])) by (le)) > 3',
                            'for': '5m',
                            'labels': {
                                'severity': 'warning'
                            },
                            'annotations': {
                                'summary': 'Slow GraphRAG hybrid search',
                                'description': 'P95 hybrid search time is {{ $value }} seconds'
                            }
                        }
                    ]
                }
            ]
        }
        
        with open(alert_rules_path, 'w') as f:
            yaml.dump(alert_rules, f, default_flow_style=False)
        
        logger.info(f"✅ Alert rules created at {alert_rules_path}")
        
        return {
            "timestamp": datetime.now().isoformat(),
            "alert_rules_configured": len(alert_rules['groups'][0]['rules']),
            "config_path": str(alert_rules_path),
            "rules": [rule['alert'] for rule in alert_rules['groups'][0]['rules']]
        }


def setup_monitoring(config_dir: str = "./monitoring") -> bool:
    """
    Set up monitoring for the GraphRAG system
    
    Args:
        config_dir: Directory to store monitoring configuration files
        
    Returns:
        True if monitoring setup was successful, False otherwise
    """
    monitor = MonitoringSetup(config_dir)
    return monitor.setup_monitoring()


def configure_alerts(config_dir: str = "./monitoring") -> Dict[str, Any]:
    """
    Configure alerting rules for the GraphRAG system
    
    Args:
        config_dir: Directory containing monitoring configuration files
        
    Returns:
        Dictionary with alert configuration results
    """
    monitor = MonitoringSetup(config_dir)
    return monitor.configure_alerts()


def main():
    """
    Main function to run monitoring setup
    """
    import sys
    config_dir = sys.argv[1] if len(sys.argv) > 1 else "./monitoring"
    
    print(f"Setting up monitoring in: {config_dir}")
    print("="*60)
    
    # Set up monitoring
    success = setup_monitoring(config_dir)
    
    if success:
        # Configure alerts
        alert_config = configure_alerts(config_dir)
        
        print("✅ Monitoring setup completed successfully!")
        print(f"📊 Alert rules configured: {alert_config['alert_rules_configured']}")
        print(f"📁 Configuration stored in: {alert_config['config_path']}")
        
        print("\n📋 Configured alerts:")
        for rule in alert_config['rules']:
            print(f"   • {rule}")
    else:
        print("❌ Monitoring setup failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()