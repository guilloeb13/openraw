import { useEffect, useState, useRef } from 'react'
import {
  FileText,
  Upload,
  Settings,
  Trash2,
  Send,
  Loader2,
  Menu,
  X,
  ChevronDown,
  AlertCircle
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { cn } from './lib/utils'
import {
  listDocuments,
  uploadDocument,
  deleteDocument,
  chatStream,
  getLLMConfig,
  updateLLMConfig,
  Document,
  ChatMessage,
  ChatSource,
  LLMConfigResponse
} from './api'

interface Message {
  role: 'user' | 'assistant'
  content: string
  sources?: ChatSource[]
}

function App() {
  const [documents, setDocuments] = useState<Document[]>([])
  const [selectedDocs, setSelectedDocs] = useState<number[]>([])
  const [messages, setMessages] = useState<Message[]>([])
  const [inputMessage, setInputMessage] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isSidebarOpen, setIsSidebarOpen] = useState(true)
  const [isConfigOpen, setIsConfigOpen] = useState(false)
  const [llmConfig, setLlmConfig] = useState<LLMConfigResponse | null>(null)
  const [configForm, setConfigForm] = useState({
    provider: 'gemini' as 'gemini' | 'ollama',
    apiKey: '',
    ollamaUrl: 'http://localhost:11434',
    model: 'llama2'
  })
  const [error, setError] = useState<string | null>(null)

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // Load documents and config on mount
  useEffect(() => {
    loadDocuments()
    loadLLMConfig()
  }, [])

  // Scroll to bottom when messages change
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const loadDocuments = async () => {
    try {
      const docs = await listDocuments()
      setDocuments(docs)
    } catch (err) {
      console.error('Failed to load documents:', err)
      setError('Failed to load documents')
    }
  }

  const loadLLMConfig = async () => {
    try {
      const config = await getLLMConfig()
      setLlmConfig(config)
      setConfigForm(prev => ({
        ...prev,
        provider: config.current_provider as 'gemini' | 'ollama'
      }))
    } catch (err) {
      console.error('Failed to load LLM config:', err)
    }
  }

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return

    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setError('Only PDF files are supported')
      return
    }

    try {
      setIsLoading(true)
      setError(null)
      await uploadDocument(file)
      await loadDocuments()
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    } catch (err) {
      console.error('Upload failed:', err)
      setError('Failed to upload document')
    } finally {
      setIsLoading(false)
    }
  }

  const handleDeleteDocument = async (id: number) => {
    if (!confirm('Are you sure you want to delete this document?')) return

    try {
      await deleteDocument(id)
      setDocuments(docs => docs.filter(d => d.id !== id))
      setSelectedDocs(docs => docs.filter(d => d !== id))
    } catch (err) {
      console.error('Delete failed:', err)
      setError('Failed to delete document')
    }
  }

  const handleSendMessage = async () => {
    if (!inputMessage.trim() || isLoading) return

    const userMessage: Message = {
      role: 'user',
      content: inputMessage
    }

    setMessages(prev => [...prev, userMessage])
    setInputMessage('')
    setIsLoading(true)
    setError(null)

    const assistantMessage: Message = {
      role: 'assistant',
      content: '',
      sources: []
    }

    setMessages(prev => [...prev, assistantMessage])

    try {
      await chatStream(
        {
          message: inputMessage,
          document_ids: selectedDocs.length > 0 ? selectedDocs : undefined,
          llm_provider: configForm.provider,
          conversation_history: messages.map(m => ({
            role: m.role,
            content: m.content
          }))
        },
        (content) => {
          setMessages(prev => {
            const updated = [...prev]
            const lastMsg = updated[updated.length - 1]
            if (lastMsg.role === 'assistant') {
              lastMsg.content += content
            }
            return updated
          })
        },
        (sources) => {
          setMessages(prev => {
            const updated = [...prev]
            const lastMsg = updated[updated.length - 1]
            if (lastMsg.role === 'assistant') {
              lastMsg.sources = sources
            }
            return updated
          })
        },
        (error) => {
          setError(`Chat error: ${error}`)
        }
      )
    } catch (err) {
      console.error('Chat failed:', err)
      setError('Failed to send message')
    } finally {
      setIsLoading(false)
    }
  }

  const handleUpdateLLMConfig = async () => {
    try {
      await updateLLMConfig({
        provider: configForm.provider,
        api_key: configForm.apiKey || undefined,
        ollama_url: configForm.ollamaUrl || undefined,
        model: configForm.model || undefined
      })
      await loadLLMConfig()
      setIsConfigOpen(false)
      setError(null)
    } catch (err) {
      console.error('Failed to update config:', err)
      setError('Failed to update LLM configuration')
    }
  }

  const toggleDocumentSelection = (id: number) => {
    setSelectedDocs(prev =>
      prev.includes(id) ? prev.filter(d => d !== id) : [...prev, id]
    )
  }

  return (
    <div className="flex h-screen bg-background">
      {/* Sidebar */}
      <div
        className={cn(
          'bg-card border-r border-border flex flex-col transition-all duration-300',
          isSidebarOpen ? 'w-80' : 'w-0'
        )}
      >
        {isSidebarOpen && (
          <div className="flex flex-col h-full">
            {/* Sidebar Header */}
            <div className="p-4 border-b border-border">
              <div className="flex items-center justify-between mb-4">
                <h1 className="text-xl font-bold">OpenNoteRAG</h1>
                <button
                  onClick={() => setIsSidebarOpen(false)}
                  className="lg:hidden p-2 hover:bg-accent rounded-md"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              {/* Upload Button */}
              <button
                onClick={() => fileInputRef.current?.click()}
                disabled={isLoading}
                className="w-full flex items-center justify-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-md hover:bg-primary/90 disabled:opacity-50"
              >
                <Upload className="w-4 h-4" />
                Upload PDF
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf"
                onChange={handleFileUpload}
                className="hidden"
              />
            </div>

            {/* Documents List */}
            <div className="flex-1 overflow-y-auto p-4">
              <div className="flex items-center justify-between mb-2">
                <h2 className="text-sm font-semibold text-muted-foreground">
                  Documents ({documents.length})
                </h2>
                <button
                  onClick={() => setIsConfigOpen(true)}
                  className="p-1 hover:bg-accent rounded-md"
                  title="Settings"
                >
                  <Settings className="w-4 h-4" />
                </button>
              </div>

              <div className="space-y-2">
                {documents.map(doc => (
                  <div
                    key={doc.id}
                    className={cn(
                      'p-3 rounded-md border cursor-pointer transition-colors',
                      selectedDocs.includes(doc.id)
                        ? 'border-primary bg-primary/10'
                        : 'border-border hover:bg-accent'
                    )}
                    onClick={() => toggleDocumentSelection(doc.id)}
                  >
                    <div className="flex items-start gap-2">
                      <FileText className="w-4 h-4 mt-1 flex-shrink-0" />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">
                          {doc.filename}
                        </p>
                        <div className="flex items-center gap-2 mt-1">
                          <span
                            className={cn(
                              'text-xs px-2 py-0.5 rounded',
                              doc.status === 'completed'
                                ? 'bg-green-100 text-green-800'
                                : doc.status === 'processing'
                                ? 'bg-yellow-100 text-yellow-800'
                                : doc.status === 'failed'
                                ? 'bg-red-100 text-red-800'
                                : 'bg-gray-100 text-gray-800'
                            )}
                          >
                            {doc.status}
                          </span>
                          <span className="text-xs text-muted-foreground">
                            {doc.total_chunks} chunks
                          </span>
                        </div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation()
                          handleDeleteDocument(doc.id)
                        }}
                        className="p-1 hover:bg-destructive/10 rounded-md text-destructive"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <div className="h-16 border-b border-border flex items-center px-4 gap-2">
          {!isSidebarOpen && (
            <button
              onClick={() => setIsSidebarOpen(true)}
              className="p-2 hover:bg-accent rounded-md"
            >
              <Menu className="w-5 h-5" />
            </button>
          )}
          <div className="flex-1">
            <h2 className="font-semibold">
              {selectedDocs.length > 0
                ? `Chat with ${selectedDocs.length} document${selectedDocs.length > 1 ? 's' : ''}`
                : 'Chat with all documents'}
            </h2>
            <p className="text-xs text-muted-foreground">
              Powered by {llmConfig?.current_provider || 'Gemini'}
            </p>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-4">
          {messages.length === 0 && (
            <div className="h-full flex items-center justify-center">
              <div className="text-center max-w-md">
                <FileText className="w-16 h-16 mx-auto mb-4 text-muted-foreground" />
                <h3 className="text-xl font-semibold mb-2">
                  Welcome to OpenNoteRAG
                </h3>
                <p className="text-muted-foreground mb-4">
                  Upload PDF documents and start chatting with them using AI.
                  Your personal NotebookLM alternative!
                </p>
                <p className="text-sm text-muted-foreground">
                  Select documents from the sidebar or chat with all of them at once.
                </p>
              </div>
            </div>
          )}

          <div className="space-y-4 max-w-4xl mx-auto">
            {messages.map((message, idx) => (
              <div
                key={idx}
                className={cn(
                  'flex gap-3',
                  message.role === 'user' ? 'justify-end' : 'justify-start'
                )}
              >
                <div
                  className={cn(
                    'rounded-lg px-4 py-3 max-w-[80%]',
                    message.role === 'user'
                      ? 'bg-primary text-primary-foreground'
                      : 'bg-muted'
                  )}
                >
                  <div className="prose prose-sm dark:prose-invert">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {message.content}
                    </ReactMarkdown>
                  </div>

                  {message.sources && message.sources.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-border">
                      <details className="text-xs">
                        <summary className="cursor-pointer font-semibold flex items-center gap-1">
                          <ChevronDown className="w-3 h-3" />
                          Sources ({message.sources.length})
                        </summary>
                        <div className="mt-2 space-y-2">
                          {message.sources.map((source, sidx) => (
                            <div
                              key={sidx}
                              className="p-2 bg-background rounded border border-border"
                            >
                              <p className="font-medium">{source.filename}</p>
                              <p className="text-muted-foreground">
                                Chunk {source.chunk_index} • Similarity:{' '}
                                {(source.similarity * 100).toFixed(1)}%
                              </p>
                              <p className="mt-1 text-muted-foreground italic">
                                {source.preview}
                              </p>
                            </div>
                          ))}
                        </div>
                      </details>
                    </div>
                  )}
                </div>
              </div>
            ))}

            {isLoading && (
              <div className="flex gap-3">
                <div className="bg-muted rounded-lg px-4 py-3">
                  <Loader2 className="w-5 h-5 animate-spin" />
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Error Message */}
        {error && (
          <div className="mx-4 mb-2 p-3 bg-destructive/10 border border-destructive/20 rounded-md flex items-center gap-2 text-sm text-destructive">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{error}</span>
            <button
              onClick={() => setError(null)}
              className="ml-auto p-1 hover:bg-destructive/20 rounded"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Input */}
        <div className="border-t border-border p-4">
          <div className="max-w-4xl mx-auto flex gap-2">
            <input
              type="text"
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && handleSendMessage()}
              placeholder="Ask a question about your documents..."
              disabled={isLoading}
              className="flex-1 px-4 py-3 bg-background border border-border rounded-lg focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-50"
            />
            <button
              onClick={handleSendMessage}
              disabled={isLoading || !inputMessage.trim()}
              className="px-6 py-3 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 disabled:opacity-50 flex items-center gap-2"
            >
              <Send className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Config Modal */}
      {isConfigOpen && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-card rounded-lg border border-border max-w-md w-full p-6">
            <h2 className="text-xl font-bold mb-4">LLM Configuration</h2>

            <div className="space-y-4">
              {/* Provider Selection */}
              <div>
                <label className="block text-sm font-medium mb-2">
                  Provider
                </label>
                <select
                  value={configForm.provider}
                  onChange={(e) =>
                    setConfigForm(prev => ({
                      ...prev,
                      provider: e.target.value as 'gemini' | 'ollama'
                    }))
                  }
                  className="w-full px-3 py-2 bg-background border border-border rounded-md"
                >
                  <option value="gemini">Google Gemini</option>
                  <option value="ollama">Ollama (Local)</option>
                </select>
              </div>

              {/* Gemini Config */}
              {configForm.provider === 'gemini' && (
                <div>
                  <label className="block text-sm font-medium mb-2">
                    Gemini API Key
                  </label>
                  <input
                    type="password"
                    value={configForm.apiKey}
                    onChange={(e) =>
                      setConfigForm(prev => ({ ...prev, apiKey: e.target.value }))
                    }
                    placeholder="Enter your Gemini API key"
                    className="w-full px-3 py-2 bg-background border border-border rounded-md"
                  />
                  <p className="text-xs text-muted-foreground mt-1">
                    Get your key from{' '}
                    <a
                      href="https://makersuite.google.com/app/apikey"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-primary hover:underline"
                    >
                      Google AI Studio
                    </a>
                  </p>
                </div>
              )}

              {/* Ollama Config */}
              {configForm.provider === 'ollama' && (
                <>
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Ollama URL
                    </label>
                    <input
                      type="text"
                      value={configForm.ollamaUrl}
                      onChange={(e) =>
                        setConfigForm(prev => ({
                          ...prev,
                          ollamaUrl: e.target.value
                        }))
                      }
                      placeholder="http://localhost:11434"
                      className="w-full px-3 py-2 bg-background border border-border rounded-md"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Model Name
                    </label>
                    <input
                      type="text"
                      value={configForm.model}
                      onChange={(e) =>
                        setConfigForm(prev => ({ ...prev, model: e.target.value }))
                      }
                      placeholder="llama2"
                      className="w-full px-3 py-2 bg-background border border-border rounded-md"
                    />
                  </div>
                </>
              )}

              {/* Current Status */}
              <div className="pt-4 border-t border-border">
                <p className="text-sm text-muted-foreground mb-2">
                  Current Status:
                </p>
                <div className="space-y-1 text-xs">
                  <div className="flex items-center gap-2">
                    <div
                      className={cn(
                        'w-2 h-2 rounded-full',
                        llmConfig?.gemini_configured
                          ? 'bg-green-500'
                          : 'bg-gray-300'
                      )}
                    />
                    <span>Gemini: {llmConfig?.gemini_configured ? 'Configured' : 'Not configured'}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div
                      className={cn(
                        'w-2 h-2 rounded-full',
                        llmConfig?.ollama_configured
                          ? 'bg-green-500'
                          : 'bg-gray-300'
                      )}
                    />
                    <span>Ollama: {llmConfig?.ollama_configured ? 'Configured' : 'Not configured'}</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Actions */}
            <div className="flex gap-2 mt-6">
              <button
                onClick={() => setIsConfigOpen(false)}
                className="flex-1 px-4 py-2 border border-border rounded-md hover:bg-accent"
              >
                Cancel
              </button>
              <button
                onClick={handleUpdateLLMConfig}
                className="flex-1 px-4 py-2 bg-primary text-primary-foreground rounded-md hover:bg-primary/90"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default App
