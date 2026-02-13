# 🏗️ Deployment Architecture

## Local Development Setup

```
┌─────────────────────────────────────────────────────┐
│           Your Computer (localhost)                 │
├─────────────────────────────────────────────────────┤
│                                                     │
│  ┌──────────────────────────────────────────────┐  │
│  │         Docker Desktop / Engine              │  │
│  │                                              │  │
│  │  ┌────────────────────────────────────────┐ │  │
│  │  │      Quiz App Container                │ │  │
│  │  │  ├─ Python 3.11                        │ │  │
│  │  │  ├─ FastAPI                            │ │  │
│  │  │  ├─ Uvicorn (2 workers)                │ │  │
│  │  │  └─ Port: 8000                         │ │  │
│  │  └────────────────────────────────────────┘ │  │
│  │                                              │  │
│  │  ┌────────────────────────────────────────┐ │  │
│  │  │      Redis Container (Optional)        │ │  │
│  │  │  ├─ Cache layer                        │ │  │
│  │  │  └─ Port: 6379                         │ │  │
│  │  └────────────────────────────────────────┘ │  │
│  │                                              │  │
│  └──────────────────────────────────────────────┘  │
│                       │                             │
│                       ▼                             │
│            ┌──────────────────────┐                │
│            │ Firebase Realtime DB │                │
│            │  (Cloud)             │                │
│            └──────────────────────┘                │
│                                                     │
└─────────────────────────────────────────────────────┘

     Access: http://localhost:8000
```

---

## Production Deployment - AWS ECS

```
┌────────────────────────────────────────────────────────────────┐
│                        AWS Cloud                               │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  ┌──────────────────────────────────────────────────────────┐│
│  │  Route 53 (DNS)                                          ││
│  │  quiz.example.com → Load Balancer                       ││
│  └──────────────────────────────────────────────────────────┘│
│                         │                                     │
│                         ▼                                     │
│  ┌──────────────────────────────────────────────────────────┐│
│  │  Application Load Balancer (ALB)                         ││
│  │  ├─ HTTPS (Port 443)                                     ││
│  │  ├─ SSL/TLS Certificate                                 ││
│  │  └─ Health Checks (/health endpoint)                     ││
│  └──────────────────────────────────────────────────────────┘│
│        │              │              │                        │
│        ▼              ▼              ▼                        │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐         │
│  │ ECS Task 1   │ │ ECS Task 2   │ │ ECS Task N   │ (Auto-scaled)
│  ├──────────────┤ ├──────────────┤ ├──────────────┤         │
│  │ Container    │ │ Container    │ │ Container    │         │
│  │ ├─ Quiz App  │ │ ├─ Quiz App  │ │ ├─ Quiz App  │         │
│  │ └─ Nginx     │ │ └─ Nginx     │ │ └─ Nginx     │         │
│  └──────────────┘ └──────────────┘ └──────────────┘         │
│        │              │              │                        │
│        └──────────────┼──────────────┘                        │
│                       ▼                                       │
│  ┌──────────────────────────────────────────────────────────┐│
│  │  ElastiCache for Redis                                   ││
│  │  ├─ Distributed Cache                                    ││
│  │  └─ Session Storage                                      ││
│  └──────────────────────────────────────────────────────────┘│
│                                                               │
└────────────────────────────────────────────────────────────────┘
         │
         │ (Secure connection)
         │
         ▼
┌──────────────────────────────────────┐
│   Firebase Realtime Database         │
│   ├─ Quiz data                       │
│   ├─ User data                       │
│   ├─ Scores & attempts               │
│   └─ Auto backups                    │
└──────────────────────────────────────┘
```

---

## Production Deployment - Google Cloud Run

```
┌────────────────────────────────────────────────────────┐
│         Google Cloud Platform                         │
├────────────────────────────────────────────────────────┤
│                                                       │
│  ┌──────────────────────────────────────────────────┐│
│  │  Cloud Domains / DNS                            ││
│  │  quiz.example.com → Cloud Load Balancer        ││
│  └──────────────────────────────────────────────────┘│
│                       │                              │
│                       ▼                              │
│  ┌──────────────────────────────────────────────────┐│
│  │  Cloud Load Balancer                            ││
│  │  ├─ HTTPS (SSL cert via Google)                 ││
│  │  └─ Health Checks                               ││
│  └──────────────────────────────────────────────────┘│
│                       │                              │
│                       ▼                              │
│  ┌──────────────────────────────────────────────────┐│
│  │  Cloud Run (Serverless)                         ││
│  │  ├─ Auto-scaling (0-100 instances)              ││
│  │  ├─ Container from Artifact Registry            ││
│  │  ├─ Health checks (/health endpoint)            ││
│  │  └─ No server management needed                 ││
│  └──────────────────────────────────────────────────┘│
│                       │                              │
│                       ▼                              │
│  ┌──────────────────────────────────────────────────┐│
│  │  Cloud Memorystore (Redis)                      ││
│  │  └─ Session cache & distributed cache           ││
│  └──────────────────────────────────────────────────┘│
│                                                       │
└────────────────────────────────────────────────────────┘
         │
         │
         ▼
┌──────────────────────────────────────┐
│   Firebase Realtime Database         │
│   └─ Data storage & backups          │
└──────────────────────────────────────┘
```

---

## Data Flow Diagram

```
User Browser
    │
    ├─ HTTP Request
    │
    ▼
Nginx (Reverse Proxy)
    ├─ Rate Limiting
    ├─ SSL/TLS Termination
    ├─ Gzip Compression
    ├─ Cache Static Files
    │
    ▼
Uvicorn/FastAPI Application
    ├─ Session Management
    ├─ Route Handling
    ├─ Authentication
    │
    ├─┬─ API Requests
    │ │
    │ ▼
    │ Redis Cache
    │ └─ Session data, instructor tests
    │
    ├─┬─ Database Queries
    │ │
    │ ▼
    │ Firebase Realtime Database
    │ ├─ Quiz data
    │ ├─ Participant data
    │ ├─ Scores
    │ └─ Distractors
    │
    │
    ▼
HTML Response
    │
    ├─ Static Assets (cached 1 year)
    ├─ JavaScript
    ├─ CSS
    │
    ▼
User Browser (Rendered)
```

---

## Container Architecture (docker-compose.prod.yml)

```
┌──────────────────────────────────────────────────────────────┐
│                    Docker Network                            │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────────┐         ┌───────────────────────┐ │
│  │   nginx:latest       │         │  Redis:7-alpine       │ │
│  ├──────────────────────┤         ├───────────────────────┤ │
│  │ Port: 80 (HTTP)      │─────┐   │ Port: 6379            │ │
│  │ Port: 443 (HTTPS)    │     │   │ Volume: redis_data    │ │
│  │ Rate limiting        │     │   │ RDB persistence       │ │
│  │ SSL/TLS              │     │   └───────────────────────┘ │
│  │ Static caching       │     │                              │
│  │ Compression (gzip)   │     │                              │
│  └──────────────────────┘     │                              │
│           │                    │                              │
│           └─ proxy_pass       │                              │
│                │               │                              │
│                ▼               │                              │
│  ┌──────────────────────────────────────────────────────────┐│
│  │      AutoSuggestion Quiz App                            ││
│  │                                                          ││
│  │  ├─ Python 3.11                                        ││
│  │  ├─ FastAPI Framework                                  ││
│  │  ├─ Uvicorn ASGI Server                                ││
│  │  │  └─ 2 Worker processes                              ││
│  │  │                                                      ││
│  │  ├─ WebSocket Support                                  ││
│  │  │  └─ Real-time code execution                       ││
│  │  │                                                      ││
│  │  ├─ Session Management                                 ││
│  │  │  └─ Uses Redis for distributed sessions             ││
│  │  │                                                      ││
│  │  ├─ Firebase Admin SDK                                 ││
│  │  │  └─ Realtime Database integration                   ││
│  │  │                                                      ││
│  │  ├─ Rate Limiting (slowapi)                            ││
│  │  │  └─ 3 reqs/min for OTP, 10 reqs/sec for API         ││
│  │  │                                                      ││
│  │  └─ Health Check: /health endpoint                     ││
│  │     └─ Used by Docker, orchestrators, load balancers   ││
│  │                                                          ││
│  │  Environment: /app/.env.json (Firebase credentials)    ││
│  │  Resources: 1 CPU max, 1GB RAM max                      ││
│  │                                                          ││
│  └──────────────────────────────────────────────────────────┘│
│           │                                                   │
│           └──────────────────────────────────────────┐       │
│                                                      │        │
│                                                      ▼        │
│                      ┌─────────────────────────────────────┐ │
│                      │ Firebase Realtime Database (Cloud) │ │
│                      ├─────────────────────────────────────┤ │
│                      │ Automatic scaling                  │ │
│                      │ Real-time sync                     │ │
│                      │ Built-in backups                   │ │
│                      └─────────────────────────────────────┘ │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

---

## Deployment Flow (CI/CD)

```
┌─────────────────────────────────────────────────────────────┐
│                    Developer                                │
│                   (Local Changes)                           │
└────────────────────────┬────────────────────────────────────┘
                         │
                         │ git push main
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│              GitHub Actions Workflow                        │
│  (.github/workflows/docker-build.yml)                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Step 1: Checkout Code                                     │
│  Step 2: Setup Docker Buildx                               │
│  Step 3: Configure AWS Credentials                         │
│  Step 4: Login to ECR                                      │
│  Step 5: Build Docker Image                                │
│       └─ Multi-stage build                                 │
│       └─ Security scanning                                 │
│  Step 6: Push to ECR                                       │
│       ├─ tag: {COMMIT_SHA}                                 │
│       └─ tag: latest                                       │
│  Step 7: Trigger ECS Deployment                            │
│       └─ Force new deployment                              │
│  Step 8: Notify Status                                     │
│                                                             │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│         AWS Elastic Container Registry (ECR)                │
│  autosuggestion-quiz:{COMMIT_SHA}                           │
│  autosuggestion-quiz:latest                                │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│           AWS ECS Cluster                                   │
│  ├─ ECS Service: quiz-service                              │
│  │  └─ Update to new image                                 │
│  │                                                         │
│  └─ ECS Tasks (Rolling Update)                             │
│     ├─ Old: Drain connections                              │
│     ├─ New: Start with new image                           │
│     ├─ Health checks pass?                                 │
│     │  └─ Yes: Complete deployment                         │
│     │  └─ No: Rollback to previous                         │
│     └─ Repeat for each instance                            │
│                                                             │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│          Production Application Running                     │
│  - Zero downtime deployment                                │
│  - Health monitored by ALB                                 │
│  - Logs sent to CloudWatch                                 │
│  - Metrics sent to CloudWatch                              │
│  - Auto-scaling active                                     │
└─────────────────────────────────────────────────────────────┘
```

---

## Performance Optimization Stack

```
Client Request
    │
    ▼
┌─────────────────────────────────┐
│  Cloud CDN / CloudFront (Edge)  │ ◄─ Static assets cached globally
│                                 │    (Images, CSS, JS)
└─────────────────────────────────┘
    │
    ▼ (Dynamic content only)
┌─────────────────────────────────┐
│  Application Load Balancer      │
│  ├─ Sticky sessions             │
│  ├─ Health checks               │
│  └─ Auto-routing                │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  Nginx (Web Server)             │
│  ├─ Static file caching         │
│  ├─ Gzip compression            │
│  ├─ Connection pooling          │
│  └─ Rate limiting               │
└─────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────┐
│  FastAPI Application            │
│  ├─ HTTP caching headers        │
│  ├─ Query optimization          │
│  ├─ Response compression        │
│  └─ Batch database queries      │
└─────────────────────────────────┘
    │
    ├─ Cache Hit (Redis)  ◄──────────────────────┐
    │  └─ Return cached response (ms)            │
    │                                            │
    └─ Cache Miss                                │
       │                                         │
       ▼                                         │
    ┌─────────────────────────────────┐         │
    │  Firebase Realtime Database     │         │
    │  └─ Fetch data (seconds)        │         │
    │                                 │         │
    └──────────────────┬──────────────┘         │
                       │                        │
                       └─ Store in Cache ───────┘
                       │
                       ▼
                  Response sent
                  with cache headers
```

---

## Scaling Architecture

```
Low Traffic
    ├─ 1 ECS Task
    ├─ 1 Container
    └─ ~500 MB RAM

Medium Traffic (50-100 req/s)
    ├─ 2-3 ECS Tasks
    ├─ Load Balancer distributes traffic
    ├─ Shared Redis cache
    └─ ~1.5-2 GB RAM

High Traffic (100+ req/s)
    ├─ 5-10 ECS Tasks (auto-scaling)
    ├─ Multi-AZ deployment
    ├─ Distributed caching
    ├─ Database read replicas
    └─ 5-10 GB RAM

Auto-Scaling Triggers:
    ├─ CPU > 70% → Scale up
    ├─ CPU < 30% → Scale down
    ├─ Request count > threshold
    └─ Custom metrics
```

---

This architecture provides:
- ✅ **High Availability:** Multiple instances, load balancing
- ✅ **Auto-Scaling:** Handle traffic spikes automatically
- ✅ **Performance:** Caching, CDN, compression, batch queries
- ✅ **Security:** HTTPS/TLS, rate limiting, security headers
- ✅ **Monitoring:** Health checks, logs, metrics
- ✅ **Reliability:** Automatic failover, health checks
- ✅ **Maintainability:** Infrastructure as code, CI/CD automation
