# Deployment Guide

This guide covers dockerizing and deploying the AutoSuggestion Quiz application.

## Prerequisites

- Docker & Docker Compose installed
- Firebase project with credentials (service account JSON)
- For cloud hosting: AWS account (ECS/EC2), Google Cloud (Cloud Run), Azure (Container Instances), or similar

## Quick Start - Local Docker

### 1. Prepare Firebase Credentials

```bash
# Get your Firebase service account JSON
# Download from Firebase Console > Project Settings > Service Accounts
# Place it in the root directory as: .env.json
```

### 2. Build and Run with Docker Compose

```bash
# Build the image
docker-compose build

# Run the application
docker-compose up -d

# Check logs
docker-compose logs -f quiz-app

# Stop the application
docker-compose down
```

The app will be available at `http://localhost:8000`

## Manual Docker Commands

### Build the Image

```bash
docker build -t autosuggestion-quiz:latest .
```

### Run as Container

```bash
docker run -d \
  --name quiz-app \
  -p 8000:8000 \
  -e PYTHONUNBUFFERED=1 \
  -v $(pwd)/.env.json:/app/.env.json:ro \
  autosuggestion-quiz:latest
```

### Check Health

```bash
curl http://localhost:8000/health
```

## Hosting Options

### Option 1: AWS ECS (Recommended)

1. **Create ECR Repository**
   ```bash
   aws ecr create-repository --repository-name autosuggestion-quiz --region us-east-1
   ```

2. **Push Image to ECR**
   ```bash
   # Login to ECR
   aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <AWS_ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com

   # Tag and push
   docker tag autosuggestion-quiz:latest <AWS_ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/autosuggestion-quiz:latest
   docker push <AWS_ACCOUNT_ID>.dkr.ecr.us-east-1.amazonaws.com/autosuggestion-quiz:latest
   ```

3. **Create ECS Task Definition** (see `ecs-task-definition.json` template)

4. **Create ECS Service**
   - Use EC2 or Fargate launch type
   - Configure load balancer
   - Set auto-scaling policies

### Option 2: Google Cloud Run

```bash
# Build with Google Cloud Build
gcloud builds submit --tag gcr.io/PROJECT_ID/autosuggestion-quiz

# Deploy to Cloud Run
gcloud run deploy autosuggestion-quiz \
  --image gcr.io/PROJECT_ID/autosuggestion-quiz \
  --platform managed \
  --region us-central1 \
  --port 8000 \
  --set-env-vars FIREBASE_CREDENTIALS=/app/.env.json
```

### Option 3: Azure Container Instances

```bash
# Login to Azure Container Registry
az acr login --name myregistry

# Build and push
az acr build --registry myregistry --image autosuggestion-quiz:latest .

# Deploy
az container create \
  --resource-group myResourceGroup \
  --name autosuggestion-quiz \
  --image myregistry.azurecr.io/autosuggestion-quiz:latest \
  --ports 8000 \
  --environment-variables PYTHONUNBUFFERED=1 \
  --registry-login-server myregistry.azurecr.io \
  --registry-username <username> \
  --registry-password <password>
```

### Option 4: DigitalOcean App Platform

1. Push to Docker Hub or GitHub Container Registry
2. Connect your repository to DigitalOcean App Platform
3. Create new app, select the container
4. Configure port 8000
5. Deploy

### Option 5: Heroku

```bash
# Login to Heroku
heroku login

# Create app
heroku create autosuggestion-quiz

# Push Docker image
heroku container:push web -a autosuggestion-quiz

# Release
heroku container:release web -a autosuggestion-quiz

# View logs
heroku logs --tail -a autosuggestion-quiz
```

## Production Considerations

### 1. Environment Variables

Create a `.env` file with:
```
SECRET_KEY=your-long-random-secret-key
FIREBASE_CREDENTIALS=path/to/credentials.json
PYTHON_ENV=production
```

### 2. Database Persistence

For Firebase Realtime Database:
- Ensure backup rules are configured
- Enable Google Cloud backups
- Monitor database size and costs

### 3. Security

- Use HTTPS/TLS (handled by load balancer in production)
- Set secure session cookies
- Implement rate limiting (already configured with slowapi)
- Use environment variables for all secrets
- Regularly rotate service account keys

### 4. Performance

The app is already optimized with:
- Batch database queries (fixed N+1 queries)
- Response caching with HTTP headers (1-year TTL for static files)
- In-memory instructor test caching (15-minute TTL)
- Pagination (20 quizzes per page)
- Multiple Uvicorn workers

For higher load:
- Add Redis caching layer
- Use CDN for static files (CloudFront, Cloudflare)
- Database read replicas
- Load balancer with auto-scaling

### 5. Monitoring & Logging

Recommended tools:
- **AWS CloudWatch** - For AWS deployments
- **Google Cloud Logging** - For GCP deployments
- **DataDog** - Cross-cloud monitoring
- **Sentry** - Error tracking
- **New Relic** - Performance monitoring

### 6. Health Checks

The application has a `/health` endpoint at `GET /health` that returns:
```json
{
  "status": "healthy",
  "timestamp": "2026-02-13T10:30:00.000000"
}
```

Configure your orchestration platform to use this for health checks.

## Docker Image Specifications

- **Base Image:** Python 3.11-slim (secure, lightweight)
- **Size:** ~400-500 MB
- **Security:** Non-root user (appuser, UID 1000)
- **Health Check:** Built-in Docker HEALTHCHECK
- **Multi-stage Build:** Reduces final image size by excluding build dependencies

## Troubleshooting

### Container won't start
```bash
docker logs <container-id>
```

### Firebase credentials not loading
- Verify `.env.json` file exists and is mounted correctly
- Check file permissions
- Ensure valid service account JSON format

### Port already in use
```bash
# Find process on port 8000
lsof -i :8000

# Kill it
kill -9 <PID>
```

### Database connection issues
- Verify Firebase project ID in credentials
- Check Firebase Realtime Database URL
- Ensure network allows outbound HTTPS to Firebase

## Next Steps

1. Choose your hosting provider above
2. Set up CI/CD pipeline for automatic deployments
3. Configure monitoring and alerting
4. Set up automated backups
5. Plan capacity and auto-scaling
6. Document runbooks for your ops team

For more details, see the main README.md.
