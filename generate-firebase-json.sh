#!/bin/bash
# Script to generate Firebase credentials JSON from environment variables
# This converts .env format to Firebase JSON format

set -e

FIREBASE_JSON=".env.json"

# Check if .env.json already exists
if [ -f "$FIREBASE_JSON" ]; then
    echo "✅ Firebase credentials file already exists"
    exit 0
fi

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "❌ .env file not found"
    exit 1
fi

# Source the .env file
set -a
source .env
set +a

# Verify all required Firebase variables are present
required_vars=(
    "FIREBASE_PROJECT_ID"
    "FIREBASE_PRIVATE_KEY_ID"
    "FIREBASE_PRIVATE_KEY"
    "FIREBASE_CLIENT_EMAIL"
    "FIREBASE_CLIENT_ID"
    "FIREBASE_CLIENT_CERT_URL"
)

for var in "${required_vars[@]}"; do
    if [ -z "${!var}" ]; then
        echo "❌ Missing required variable: $var"
        exit 1
    fi
done

# Create Firebase JSON file
cat > "$FIREBASE_JSON" << EOF
{
  "type": "service_account",
  "project_id": "$FIREBASE_PROJECT_ID",
  "private_key_id": "$FIREBASE_PRIVATE_KEY_ID",
  "private_key": $FIREBASE_PRIVATE_KEY,
  "client_email": "$FIREBASE_CLIENT_EMAIL",
  "client_id": "$FIREBASE_CLIENT_ID",
  "auth_uri": "https://accounts.google.com/o/oauth2/auth",
  "token_uri": "https://oauth2.googleapis.com/token",
  "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
  "client_x509_cert_url": "$FIREBASE_CLIENT_CERT_URL"
}
EOF

echo "✅ Firebase credentials JSON generated successfully"
