/**
 * API client for OpenNoteRAG backend
 */
import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Types
export interface Document {
  id: number
  filename: string
  source: 'upload' | 'google_drive'
  drive_file_id?: string
  file_size?: number
  total_chunks: number
  status: string
  error_message?: string
  created_at: string
  updated_at: string
}

export interface ChatMessage {
  role: 'user' | 'assistant' | 'system'
  content: string
}

export interface ChatRequest {
  message: string
  document_ids?: number[]
  llm_provider?: 'gemini' | 'ollama'
  stream?: boolean
  conversation_history?: ChatMessage[]
}

export interface ChatSource {
  filename: string
  chunk_index: number
  similarity: number
  preview: string
}

export interface LLMConfig {
  provider: 'gemini' | 'ollama'
  api_key?: string
  ollama_url?: string
  model?: string
}

export interface LLMConfigResponse {
  current_provider: string
  gemini_configured: boolean
  ollama_configured: boolean
}

export interface DriveFileInfo {
  id: string
  name: string
  mimeType: string
  size?: number
  createdTime?: string
  modifiedTime?: string
}

// API Functions

// Health Check
export const healthCheck = async () => {
  const response = await api.get('/health')
  return response.data
}

// Documents
export const listDocuments = async (): Promise<Document[]> => {
  const response = await api.get('/api/documents')
  return response.data
}

export const getDocument = async (id: number): Promise<Document> => {
  const response = await api.get(`/api/documents/${id}`)
  return response.data
}

export const deleteDocument = async (id: number): Promise<void> => {
  await api.delete(`/api/documents/${id}`)
}

export const uploadDocument = async (file: File): Promise<Document> => {
  const formData = new FormData()
  formData.append('file', file)

  const response = await api.post('/api/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  })
  return response.data
}

// Google Drive
export const listDriveFiles = async (folderId?: string): Promise<DriveFileInfo[]> => {
  const response = await api.get('/api/drive/files', {
    params: { folder_id: folderId },
  })
  return response.data
}

export const syncDriveFiles = async (fileIds?: string[], folderId?: string) => {
  const response = await api.post('/api/drive/sync', {
    file_ids: fileIds,
    folder_id: folderId,
  })
  return response.data
}

// Chat - Streaming
export const chatStream = async (
  request: ChatRequest,
  onContent: (content: string) => void,
  onSources: (sources: ChatSource[]) => void,
  onError: (error: string) => void
): Promise<void> => {
  try {
    const response = await fetch(`${API_BASE_URL}/api/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ ...request, stream: true }),
    })

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`)
    }

    const reader = response.body?.getReader()
    if (!reader) {
      throw new Error('No response body')
    }

    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()

      if (done) {
        break
      }

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.slice(6)
          try {
            const parsed = JSON.parse(data)

            if (parsed.type === 'content') {
              onContent(parsed.content)
            } else if (parsed.type === 'sources') {
              onSources(parsed.sources)
            } else if (parsed.type === 'done') {
              return
            }
          } catch (e) {
            console.error('Failed to parse SSE data:', e)
          }
        }
      }
    }
  } catch (error) {
    console.error('Chat stream error:', error)
    onError(error instanceof Error ? error.message : 'Unknown error')
  }
}

// Chat - Non-streaming
export const chat = async (request: ChatRequest) => {
  const response = await api.post('/api/chat', { ...request, stream: false })
  return response.data
}

// LLM Configuration
export const getLLMConfig = async (): Promise<LLMConfigResponse> => {
  const response = await api.get('/api/config/llm')
  return response.data
}

export const updateLLMConfig = async (config: LLMConfig) => {
  const response = await api.post('/api/config/llm', config)
  return response.data
}

export default api
