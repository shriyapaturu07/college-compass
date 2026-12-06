# 🚀 Azure Deployment Guide for College Compass

This guide walks you through deploying College Compass to Azure App Service.

## Prerequisites

1. **Azure Account** - [Create free account](https://azure.microsoft.com/free/)
2. **Azure CLI** - [Install guide](https://docs.microsoft.com/en-us/cli/azure/install-azure-cli)
3. **Docker Desktop** - [Install guide](https://www.docker.com/products/docker-desktop)

## Option 1: Quick Deploy (Manual)

### Step 1: Login to Azure

```bash
az login
```

### Step 2: Run the deployment script

```bash
chmod +x azure-deploy.sh
./azure-deploy.sh
```

### Step 3: Set Environment Variables

Go to **Azure Portal** → **App Services** → **college-compass-app** → **Configuration** → **Application settings**

Add these settings:
| Name | Value |
|------|-------|
| `OPENAI_API_KEY` | Your OpenAI API key |
| `SERPAPI_KEY` | Your SerpAPI key |
| `PINECONE_API_KEY` | Your Pinecone API key |

Click **Save** and **Restart** the app.

---

## Option 2: Step-by-Step Manual Deployment

### 1. Create Resource Group

```bash
az group create --name college-compass-rg --location eastus
```

### 2. Create Container Registry

```bash
az acr create \
    --resource-group college-compass-rg \
    --name collegecompassacr \
    --sku Basic \
    --admin-enabled true
```

### 3. Build and Push Docker Image

```bash
# Get ACR login server
ACR_LOGIN_SERVER=$(az acr show --name collegecompassacr --query loginServer -o tsv)

# Build image
docker build -t $ACR_LOGIN_SERVER/college-compass:latest .

# Login to ACR
az acr login --name collegecompassacr

# Push image
docker push $ACR_LOGIN_SERVER/college-compass:latest
```

### 4. Create App Service

```bash
# Create App Service Plan (B1 = Basic tier, ~$13/month)
az appservice plan create \
    --name college-compass-plan \
    --resource-group college-compass-rg \
    --sku B1 \
    --is-linux

# Create Web App
az webapp create \
    --resource-group college-compass-rg \
    --plan college-compass-plan \
    --name college-compass-app \
    --deployment-container-image-name collegecompassacr.azurecr.io/college-compass:latest
```

### 5. Configure Container Registry

```bash
# Get ACR credentials
ACR_PASSWORD=$(az acr credential show --name collegecompassacr --query passwords[0].value -o tsv)

# Configure webapp to use ACR
az webapp config container set \
    --name college-compass-app \
    --resource-group college-compass-rg \
    --docker-custom-image-name collegecompassacr.azurecr.io/college-compass:latest \
    --docker-registry-server-url https://collegecompassacr.azurecr.io \
    --docker-registry-server-user collegecompassacr \
    --docker-registry-server-password $ACR_PASSWORD
```

### 6. Set Environment Variables

```bash
az webapp config appsettings set \
    --resource-group college-compass-rg \
    --name college-compass-app \
    --settings \
        OPENAI_API_KEY="sk-your-key" \
        SERPAPI_KEY="your-serpapi-key" \
        PINECONE_API_KEY="your-pinecone-key"
```

### 7. Access Your App

```bash
# Get the URL
az webapp show --name college-compass-app --resource-group college-compass-rg --query defaultHostName -o tsv
```

Your app will be at: `https://college-compass-app.azurewebsites.net`

---

## Option 3: CI/CD with GitHub Actions

### 1. Create Azure Service Principal

```bash
az ad sp create-for-rbac \
    --name "college-compass-github" \
    --role contributor \
    --scopes /subscriptions/{subscription-id}/resourceGroups/college-compass-rg \
    --sdk-auth
```

Copy the JSON output.

### 2. Add GitHub Secrets

Go to your GitHub repo → **Settings** → **Secrets and variables** → **Actions**

Add these secrets:
| Secret Name | Value |
|-------------|-------|
| `AZURE_CREDENTIALS` | The JSON from step 1 |
| `ACR_USERNAME` | `collegecompassacr` |
| `ACR_PASSWORD` | Get from: `az acr credential show --name collegecompassacr --query passwords[0].value -o tsv` |

### 3. Push to Main

The GitHub Action at `.github/workflows/azure-deploy.yml` will automatically deploy on push to main.

---

## 💰 Cost Estimation

| Resource | SKU | Monthly Cost |
|----------|-----|--------------|
| App Service Plan | B1 (Basic) | ~$13 |
| Container Registry | Basic | ~$5 |
| **Total** | | **~$18/month** |

**Free tier alternative:**
- App Service Plan F1 (Free) - Limited to 60 min CPU/day
- Container Registry Basic - First 10GB free

---

## 🔧 Useful Commands

```bash
# View logs
az webapp log tail --name college-compass-app --resource-group college-compass-rg

# Restart app
az webapp restart --name college-compass-app --resource-group college-compass-rg

# Scale up (if needed)
az appservice plan update --name college-compass-plan --resource-group college-compass-rg --sku S1

# Delete everything
az group delete --name college-compass-rg --yes --no-wait
```

---

## 🐛 Troubleshooting

### App not loading?
1. Check logs: `az webapp log tail --name college-compass-app --resource-group college-compass-rg`
2. Ensure all env variables are set
3. Restart the app

### Container not pulling?
1. Verify ACR credentials are correct
2. Check if image exists: `az acr repository list --name collegecompassacr`

### Database issues?
The app uses SQLite which is stored in the container. For production, consider:
- Azure SQL Database
- Azure Cosmos DB
- Azure Blob Storage for persistent SQLite

---

## 📁 Files Created

| File | Purpose |
|------|---------|
| `Dockerfile` | Container definition |
| `.dockerignore` | Files to exclude from container |
| `azure-deploy.sh` | One-click deployment script |
| `.github/workflows/azure-deploy.yml` | CI/CD automation |

---

## Need Help?

- [Azure App Service Docs](https://docs.microsoft.com/en-us/azure/app-service/)
- [Streamlit on Azure](https://docs.streamlit.io/knowledge-base/deploy/deploy-streamlit-on-azure)
- [Azure Container Registry Docs](https://docs.microsoft.com/en-us/azure/container-registry/)


