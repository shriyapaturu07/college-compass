#!/bin/bash
# Azure Deployment Script for College Compass
# 
# Prerequisites:
# 1. Install Azure CLI: https://docs.microsoft.com/en-us/cli/azure/install-azure-cli
# 2. Login: az login
# 3. Set your subscription: az account set --subscription "Your Subscription Name"

set -e

# ============ CONFIGURATION ============
# Change these values to match your setup
RESOURCE_GROUP="college-compass-rg"
LOCATION="eastus"
APP_NAME="college-compass-app"
ACR_NAME="collegecompassacr"  # Must be globally unique, lowercase, no hyphens
PLAN_NAME="college-compass-plan"

# ============ COLORS ============
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}🚀 College Compass - Azure Deployment${NC}"
echo "========================================"

# Check if logged in
echo -e "${YELLOW}Checking Azure CLI login...${NC}"
az account show > /dev/null 2>&1 || { echo -e "${RED}Please login first: az login${NC}"; exit 1; }

# Create Resource Group
echo -e "${YELLOW}Creating Resource Group: $RESOURCE_GROUP${NC}"
az group create --name $RESOURCE_GROUP --location $LOCATION --output none

# Create Azure Container Registry
echo -e "${YELLOW}Creating Container Registry: $ACR_NAME${NC}"
az acr create \
    --resource-group $RESOURCE_GROUP \
    --name $ACR_NAME \
    --sku Basic \
    --admin-enabled true \
    --output none

# Get ACR credentials
ACR_LOGIN_SERVER=$(az acr show --name $ACR_NAME --query loginServer --output tsv)
ACR_PASSWORD=$(az acr credential show --name $ACR_NAME --query passwords[0].value --output tsv)

# Build and push Docker image
echo -e "${YELLOW}Building Docker image...${NC}"
docker build -t $ACR_LOGIN_SERVER/$APP_NAME:latest .

echo -e "${YELLOW}Logging into ACR...${NC}"
docker login $ACR_LOGIN_SERVER -u $ACR_NAME -p $ACR_PASSWORD

echo -e "${YELLOW}Pushing image to ACR...${NC}"
docker push $ACR_LOGIN_SERVER/$APP_NAME:latest

# Create App Service Plan
echo -e "${YELLOW}Creating App Service Plan: $PLAN_NAME${NC}"
az appservice plan create \
    --name $PLAN_NAME \
    --resource-group $RESOURCE_GROUP \
    --sku B1 \
    --is-linux \
    --output none

# Create Web App
echo -e "${YELLOW}Creating Web App: $APP_NAME${NC}"
az webapp create \
    --resource-group $RESOURCE_GROUP \
    --plan $PLAN_NAME \
    --name $APP_NAME \
    --deployment-container-image-name $ACR_LOGIN_SERVER/$APP_NAME:latest \
    --output none

# Configure container registry
az webapp config container set \
    --name $APP_NAME \
    --resource-group $RESOURCE_GROUP \
    --docker-custom-image-name $ACR_LOGIN_SERVER/$APP_NAME:latest \
    --docker-registry-server-url https://$ACR_LOGIN_SERVER \
    --docker-registry-server-user $ACR_NAME \
    --docker-registry-server-password $ACR_PASSWORD \
    --output none

# Configure app settings (environment variables)
echo -e "${YELLOW}Configuring environment variables...${NC}"
echo -e "${RED}⚠️  You need to set these manually in Azure Portal or via CLI:${NC}"
echo "   OPENAI_API_KEY=your-key"
echo "   SERPAPI_KEY=your-key"
echo "   PINECONE_API_KEY=your-key"

# Example command to set env vars:
# az webapp config appsettings set \
#     --resource-group $RESOURCE_GROUP \
#     --name $APP_NAME \
#     --settings OPENAI_API_KEY="sk-xxx" SERPAPI_KEY="xxx" PINECONE_API_KEY="xxx"

# Enable logging
az webapp log config \
    --name $APP_NAME \
    --resource-group $RESOURCE_GROUP \
    --docker-container-logging filesystem \
    --output none

# Get the URL
APP_URL=$(az webapp show --name $APP_NAME --resource-group $RESOURCE_GROUP --query defaultHostName --output tsv)

echo ""
echo -e "${GREEN}✅ Deployment Complete!${NC}"
echo "========================================"
echo -e "🌐 Your app is available at: ${GREEN}https://$APP_URL${NC}"
echo ""
echo -e "${YELLOW}Next steps:${NC}"
echo "1. Set environment variables in Azure Portal → App Service → Configuration"
echo "2. Add: OPENAI_API_KEY, SERPAPI_KEY, PINECONE_API_KEY"
echo "3. Restart the app after adding variables"
echo ""
echo "Useful commands:"
echo "  View logs:    az webapp log tail --name $APP_NAME --resource-group $RESOURCE_GROUP"
echo "  Restart app:  az webapp restart --name $APP_NAME --resource-group $RESOURCE_GROUP"
echo "  Delete all:   az group delete --name $RESOURCE_GROUP --yes --no-wait"


