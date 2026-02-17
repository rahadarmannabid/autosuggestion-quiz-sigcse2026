#!/bin/bash
# Quick start script for Docker deployment

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

echo "🚀 AutoSuggestion Quiz - Docker Quick Start"
echo "=========================================="

# Check prerequisites
check_prerequisites() {
    echo "📋 Checking prerequisites..."
    
    if ! command -v docker &> /dev/null; then
        echo "❌ Docker is not installed"
        exit 1
    fi
    echo "✅ Docker found"
    
    if ! command -v docker-compose &> /dev/null; then
        echo "❌ Docker Compose is not installed"
        exit 1
    fi
    echo "✅ Docker Compose found"
}

# Setup Firebase credentials
setup_firebase() {
    echo ""
    echo "🔐 Setting up Firebase credentials..."
    
    # Check if .env.json already exists
    if [ -f "$SCRIPT_DIR/.env.json" ]; then
        echo "✅ Firebase credentials found (.env.json)"
        return 0
    fi
    
    # Check if .env file exists
    if [ ! -f "$SCRIPT_DIR/.env" ]; then
        echo "❌ Neither .env.json nor .env file found"
        echo "📝 Please create .env file with Firebase credentials"
        exit 1
    fi
    
    echo "📝 Found .env file, generating Firebase JSON from environment variables..."
    
    # Make the generation script executable
    chmod +x "$SCRIPT_DIR/generate-firebase-json.sh"
    
    # Run the script to generate .env.json from .env
    if ! "$SCRIPT_DIR/generate-firebase-json.sh"; then
        echo "❌ Failed to generate Firebase JSON"
        echo "📝 Please ensure your .env file has all required Firebase variables:"
        echo "   - FIREBASE_PROJECT_ID"
        echo "   - FIREBASE_PRIVATE_KEY_ID"
        echo "   - FIREBASE_PRIVATE_KEY"
        echo "   - FIREBASE_CLIENT_EMAIL"
        echo "   - FIREBASE_CLIENT_ID"
        echo "   - FIREBASE_CLIENT_CERT_URL"
        exit 1
    fi
}

# Build Docker image
build_image() {
    echo ""
    echo "🏗️  Building Docker image..."
    docker-compose build --no-cache
    echo "✅ Docker image built successfully"
}

# Start services
start_services() {
    echo ""
    echo "▶️  Starting services..."
    docker-compose up -d
    echo "✅ Services started"
}

# Wait for service to be healthy
wait_for_health() {
    echo ""
    echo "⏳ Waiting for application to be healthy..."
    
    max_attempts=30
    attempt=1
    
    while [ $attempt -le $max_attempts ]; do
        if curl -s http://localhost:8000/health > /dev/null 2>&1; then
            echo "✅ Application is healthy"
            return 0
        fi
        echo "   Attempt $attempt/$max_attempts..."
        sleep 2
        ((attempt++))
    done
    
    echo "❌ Application failed to become healthy"
    docker-compose logs quiz-app
    exit 1
}

# Display access information
show_access_info() {
    echo ""
    echo "=========================================="
    echo "✨ Application is ready!"
    echo "=========================================="
    echo ""
    echo "🌐 Access the application:"
    echo "   URL: http://localhost:8000"
    echo ""
    echo "📊 Instructor Login: http://localhost:8000/instructor/login"
    echo "📝 Student Quiz: http://localhost:8000/student_v1.html"
    echo ""
    echo "🏥 Health Check: http://localhost:8000/health"
    echo ""
    echo "📋 Useful commands:"
    echo "   docker-compose logs -f          # View application logs"
    echo "   docker-compose ps               # View running containers"
    echo "   docker-compose down             # Stop all services"
    echo "   docker-compose stop quiz-app    # Stop application only"
    echo "   docker-compose start quiz-app   # Start application only"
    echo ""
    echo "📚 For production deployment, see: DEPLOYMENT.md"
    echo "=========================================="
}

# Main execution
main() {
    check_prerequisites
    setup_firebase
    build_image
    start_services
    wait_for_health
    show_access_info
}

main
