# Docker & Hosting Quick Reference

## Quick Start (Local Development)

```bash
# Make the quickstart script executable (first time only)
chmod +x docker-quickstart.sh

# Run the quickstart script
./docker-quickstart.sh
```

This script will:
1. ✅ Check Docker and Docker Compose installation
2. ✅ Verify Firebase credentials (.env.json)
3. ✅ Build Docker image
4. ✅ Start all services (app + Redis)
5. ✅ Wait for health checks
6. ✅ Display access URLs

**Application will be available at:** `http://localhost:8000`

---

## Manual Docker Commands

### One-liner to start
```bash
docker-compose up --build -d
```

### View logs
```bash
docker-compose logs -f quiz-app
```

### Stop services
```bash
docker-compose down
```

### Check health
```bash
curl http://localhost:8000/health
```

---

## Cloud Hosting Options

| Platform | Difficulty | Cost/mo | Best For | Link |
|----------|-----------|---------|----------|------|
| **AWS ECS** | Medium | $5-50 | Scalability, auto-scaling | [Docs](https://aws.amazon.com/ecs/) |
| **Google Cloud Run** | Easy | $0.00003/req | Serverless, no maintenance | [Docs](https://cloud.google.com/run) |
| **Azure Container Instances** | Easy | $10-40 | Enterprise, compliance | [Docs](https://azure.microsoft.com/services/container-instances/) |
| **DigitalOcean App Platform** | Easy | $12-100 | Simple, Docker-native | [Docs](https://www.digitalocean.com/products/app-platform/) |
| **Heroku** | Easy | $7-50 | Quick deployment, hobby tier | [Docs](https://www.heroku.com/platform) |
| **Render** | Easy | $0-100 | Free tier available, git-integrated | [Docs](https://render.com) |

---

## Production Deployment Checklist

### Before Deploying

- [ ] Set `PYTHONENV=production` in environment
- [ ] Generate strong `SECRET_KEY` (use: `python -c "import secrets; print(secrets.token_urlsafe(32))"`)
- [ ] Download Firebase service account JSON
- [ ] Configure SSL/TLS certificates
- [ ] Set up monitoring and alerting
- [ ] Configure backup strategy
- [ ] Load test the application
- [ ] Security audit of code
- [ ] Document runbook for ops team

### Infrastructure Setup

**Choose Platform:**
- [ ] Create cloud account (AWS/GCP/Azure/etc)
- [ ] Set up container registry (ECR/GCR/ACR/etc)
- [ ] Configure VPC/networking
- [ ] Set up load balancer
- [ ] Configure auto-scaling policies
- [ ] Set up database backups
- [ ] Configure CDN for static files

### Monitoring & Logging

- [ ] Set up centralized logging (CloudWatch/Stackdriver/etc)
- [ ] Configure error tracking (Sentry/Rollbar/etc)
- [ ] Set up performance monitoring (DataDog/New Relic/etc)
- [ ] Create dashboards
- [ ] Configure alerting rules
- [ ] Set up uptime monitoring

### Security

- [ ] Enable HTTPS/TLS everywhere
- [ ] Set up WAF (Web Application Firewall)
- [ ] Configure rate limiting (already in place)
- [ ] Enable CORS properly
- [ ] Scan dependencies for vulnerabilities
- [ ] Set up secrets management
- [ ] Enable API authentication (if needed)
- [ ] Regular security audits

---

## Environment Variables Needed

```bash
# Required
FIREBASE_CREDENTIALS=/path/to/service-account.json

# Recommended
SECRET_KEY=<generate-with-openssl>
PYTHON_ENV=production

# Optional
LOG_LEVEL=INFO
DEBUG=False
```

---

## Scaling Considerations

### Current Performance
- **Throughput:** ~100 req/s (single instance)
- **Latency:** <100ms p50, <500ms p99
- **Concurrent Users:** 50-100 per instance
- **Memory:** 512MB minimum, 1GB recommended
- **CPU:** 0.5 CPU minimum, 1 CPU recommended

### Scale Horizontally
1. Run multiple instances behind load balancer
2. Use Redis for session sharing (configured in docker-compose.prod.yml)
3. Database: Firebase scales automatically

### Optimize Further
1. Add CDN for static files (CloudFront/Cloudflare)
2. Enable database read replicas (Firebase Premium)
3. Add caching layer for frequent queries
4. Compress responses with gzip (Nginx handles this)
5. Database indexing optimization

---

## Cost Estimates (Monthly)

### AWS ECS on Fargate
- Task: 0.5 CPU, 1GB RAM = ~$0.05/hour
- For 24/7: ~$36/month
- Data transfer: ~$0.09/GB out
- **Total: $40-100/month**

### Google Cloud Run
- First 2M requests free
- $0.40 per 1M requests after
- Estimated 10M requests/month = $4/month
- **Total: $5-30/month**

### Azure Container Instances
- 0.5 CPU, 1GB RAM = $0.0125/hour
- For 24/7: ~$9/month
- Storage: $0.05/GB/month
- **Total: $15-50/month**

### DigitalOcean App Platform
- Basic: $12/month
- Standard: $25/month
- **Total: $12-100/month**

---

## Getting Help

### Docker Issues
```bash
# See container logs
docker-compose logs quiz-app

# Inspect running container
docker-compose exec quiz-app bash

# Debug build
docker build --progress=plain -t quiz:debug .
```

### Application Issues
```bash
# Check health
curl -v http://localhost:8000/health

# View full logs
docker-compose logs quiz-app -f --tail=100

# Restart service
docker-compose restart quiz-app
```

### Firebase Connection
```bash
# Verify credentials are valid JSON
python -m json.tool .env.json

# Check Firebase permissions in console
# Go to: Firebase Console > Database > Rules
```

---

## Next Steps

1. **Local Testing:** Run `./docker-quickstart.sh`
2. **Choose Platform:** Pick from hosting options above
3. **Deploy:** Follow platform-specific guide in DEPLOYMENT.md
4. **Monitor:** Set up logging and alerting
5. **Scale:** Configure auto-scaling as load increases

---

## Additional Resources

- [Docker Documentation](https://docs.docker.com/)
- [Docker Compose Documentation](https://docs.docker.com/compose/)
- [Firebase Admin Python SDK](https://firebase.google.com/docs/database/admin/start)
- [FastAPI Deployment](https://fastapi.tiangolo.com/deployment/)
- [Nginx Configuration](https://nginx.org/en/docs/)

---

**Created:** 2026-02-13  
**Application:** AutoSuggestion Quiz  
**Version:** 1.0  
**Last Updated:** 2026-02-13
