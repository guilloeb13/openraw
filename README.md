# OpenNoteRAG 🚀

A production-ready, open-source **RAG (Retrieval-Augmented Generation)** system similar to NotebookLM. Chat with your PDF documents using AI - completely free!

![OpenNoteRAG](https://img.shields.io/badge/OpenNoteRAG-v1.0.0-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.11+-blue)
![React](https://img.shields.io/badge/react-18.2-blue)

## ✨ Features

- 📄 **PDF Document Processing**: Upload and process PDF documents with automatic text extraction and chunking
- 💬 **AI-Powered Chat**: Chat with your documents using Google Gemini or Ollama
- 🔍 **Semantic Search**: Advanced vector similarity search using pgvector
- 🌐 **PWA Support**: Install as a mobile/desktop app with offline capabilities
- 🔄 **Google Drive Integration**: Sync PDFs directly from Google Drive (optional)
- 🎯 **Zero Cost**: Uses free-tier Gemini API and local embeddings
- 🚀 **Production Ready**: Built with FastAPI, React, PostgreSQL, and modern best practices

## 🏗️ Architecture

### Tech Stack

**Backend:**
- Python 3.11+ with FastAPI (async)
- PostgreSQL with pgvector for vector storage
- Sentence Transformers for local embeddings (free!)
- Google Gemini 1.5 Flash / Ollama for LLM
- LangChain for orchestration

**Frontend:**
- React 18 with TypeScript
- Vite for blazing-fast builds
- TailwindCSS + Shadcn/UI for beautiful UI
- PWA with offline support

## 📋 Prerequisites

- Docker & Docker Compose
- Node.js 18+ and npm/yarn
- Python 3.11+ (for local development)
- Google Gemini API Key (free tier available)

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone <repository-url>
cd openraw
```

### 2. Set Up Environment Variables

**Backend:**
```bash
cp .env.example .env
```

Edit `.env` and add your Gemini API key:
```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Get your free Gemini API key from: https://makersuite.google.com/app/apikey

**Frontend:**
```bash
cd frontend
cp .env.example .env
```

### 3. Start with Docker Compose (Recommended)

```bash
# Start all services
docker-compose up -d

# Check logs
docker-compose logs -f
```

This will start:
- PostgreSQL with pgvector on port 5432
- Backend API on http://localhost:8000
- Frontend will need to be started separately (see below)

### 4. Start Frontend Development Server

```bash
cd frontend
npm install
npm run dev
```

Frontend will be available at: http://localhost:5173

### 5. Access the Application

Open your browser and navigate to:
- **Frontend**: http://localhost:5173
- **API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health

## 🛠️ Manual Setup (Without Docker)

### Backend Setup

1. **Install PostgreSQL with pgvector:**

```bash
# On Ubuntu/Debian
sudo apt-get install postgresql postgresql-contrib
sudo -u postgres psql -c "CREATE EXTENSION vector;"

# Or use Docker for PostgreSQL only
docker run -d \
  --name postgres-pgvector \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=openraw \
  -p 5432:5432 \
  ankane/pgvector
```

2. **Create Python Virtual Environment:**

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install Dependencies:**

```bash
pip install -r requirements.txt
```

4. **Run Migrations:**

```bash
# Initialize database
python -c "import asyncio; from app.database import init_db; asyncio.run(init_db())"
```

5. **Start Backend Server:**

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend Setup

1. **Install Dependencies:**

```bash
cd frontend
npm install
```

2. **Start Development Server:**

```bash
npm run dev
```

3. **Build for Production:**

```bash
npm run build
npm run preview
```

## 📱 PWA Installation

The app supports Progressive Web App features:

1. Open the app in Chrome/Edge
2. Click the "Install" button in the address bar
3. The app will be installed and can work offline (UI shell)

## 🔧 Configuration

### LLM Providers

**Google Gemini (Default):**
- Free tier: 60 requests/minute
- Get API key: https://makersuite.google.com/app/apikey
- Configure in UI Settings or `.env`

**Ollama (Local):**
- Install Ollama: https://ollama.ai
- Pull a model: `ollama pull llama2`
- Update `.env`: `OLLAMA_BASE_URL=http://localhost:11434`

### Google Drive Integration (Optional)

1. Create a Google Cloud Project
2. Enable Google Drive API
3. Create a Service Account
4. Download JSON key
5. Set in `.env`:
```env
GOOGLE_SERVICE_ACCOUNT_JSON='{"type":"service_account",...}'
```

## 📖 API Documentation

FastAPI provides automatic interactive documentation:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Key Endpoints

- `POST /api/upload` - Upload PDF
- `GET /api/documents` - List documents
- `DELETE /api/documents/{id}` - Delete document
- `POST /api/chat` - Chat with documents (streaming)
- `GET /api/config/llm` - Get LLM configuration
- `POST /api/config/llm` - Update LLM configuration

## 🧪 Testing

### Backend Tests

```bash
cd backend
pytest tests/
```

### Frontend Tests

```bash
cd frontend
npm run test
```

## 📊 Database Schema

**Documents Table:**
- Stores document metadata
- Tracks processing status
- Links to embeddings

**Embeddings Table:**
- Stores text chunks with vector embeddings
- Uses pgvector for similarity search
- Indexed for fast retrieval

## 🎯 Usage Guide

### 1. Upload Documents

- Click "Upload PDF" button
- Select a PDF file (max 10MB)
- Wait for processing to complete

### 2. Chat with Documents

- Select one or more documents from sidebar
- Type your question in the chat input
- Receive AI-generated answers with sources

### 3. Configure LLM

- Click Settings icon
- Choose provider (Gemini/Ollama)
- Enter API key or Ollama URL
- Save configuration

## 🔍 How It Works

1. **Document Ingestion:**
   - PDF uploaded → Text extracted
   - Text split into chunks (1000 chars, 200 overlap)
   - Embeddings generated using local model
   - Stored in PostgreSQL with pgvector

2. **Query Processing:**
   - User query → Generate embedding
   - Semantic search in vector database
   - Retrieve top-k relevant chunks
   - Construct prompt with context

3. **Response Generation:**
   - Send prompt to LLM (Gemini/Ollama)
   - Stream response back to user
   - Display sources with similarity scores

## 🚀 Production Deployment

### Using Docker

```bash
# Build and run in production mode
docker-compose -f docker-compose.prod.yml up -d
```

### Environment Variables for Production

```env
ENVIRONMENT=production
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
FRONTEND_URL=https://yourdomain.com
```

### Nginx Configuration

```nginx
server {
    listen 80;
    server_name yourdomain.com;

    location / {
        root /var/www/opennoterag;
        try_files $uri $uri/ /index.html;
    }

    location /api {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
    }
}
```

## 🐛 Troubleshooting

### Common Issues

**1. Database Connection Error:**
```bash
# Check PostgreSQL is running
docker ps | grep postgres

# Check connection
psql -U postgres -h localhost -d openraw
```

**2. Embedding Model Download:**
```bash
# First run will download the model (~80MB)
# Ensure you have internet connection
```

**3. CORS Issues:**
```bash
# Update FRONTEND_URL in .env to match your frontend URL
FRONTEND_URL=http://localhost:5173
```

**4. Out of Memory:**
```bash
# Reduce batch size in ingestion.py
# Or increase Docker memory limit
```

## 📈 Performance Optimization

- **Batch Processing**: Documents processed in background
- **Connection Pooling**: Async SQLAlchemy with connection reuse
- **Vector Indexing**: IVFFlat index for fast similarity search
- **Streaming Responses**: Real-time token streaming for better UX
- **Lazy Loading**: Models loaded on-demand

## 🤝 Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## 📄 License

MIT License - See LICENSE file for details

## 🙏 Acknowledgments

- Inspired by Google's NotebookLM
- Built with FastAPI, React, and modern web technologies
- Uses open-source models and free-tier cloud services

## 🔗 Links

- **Documentation**: [Full Docs](./docs/)
- **Issue Tracker**: [GitHub Issues](https://github.com/yourusername/openraw/issues)
- **Discussions**: [GitHub Discussions](https://github.com/yourusername/openraw/discussions)

## 📞 Support

- Create an issue: [GitHub Issues](https://github.com/yourusername/openraw/issues)
- Discussions: [GitHub Discussions](https://github.com/yourusername/openraw/discussions)

---

**Built with ❤️ by the OpenNoteRAG Team**

*Star this repo if you find it useful! ⭐*
