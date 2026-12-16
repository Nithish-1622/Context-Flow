import React, { useEffect, useId, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import ReactMarkdown from 'react-markdown';
import rehypeHighlight from 'rehype-highlight';
import rehypeKatex from 'rehype-katex';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import './styles.css';
import 'highlight.js/styles/github-dark.css';
import 'katex/dist/katex.min.css';

const API_BASE = `${import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'}`;
async function apiRequest(url, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = { ...(options.headers || {}) };
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    await fetch(`${API_BASE}/auth/csrf/`, { credentials: 'include' });
    const token = document.cookie.split('; ').find((item) => item.startsWith('csrftoken='))?.split('=')[1];
    if (token) headers['X-CSRFToken'] = decodeURIComponent(token);
  }
  return fetch(url, { ...options, headers, credentials: 'include' });
}

function Icon({ name }) {
  const icons = {
    chat: '✦', study: '▤', projects: '⌘', memory: '◈', docs: '▱', archived: '□', analytics: '↗', settings: '⚙',
    search: '⌕', plus: '+', send: '↑', chevron: '⌄', sparkle: '✧', archive: '□', more: '•••',
    close: '×', back: '‹', check: '✓', export: '⇩'
  };
  return <span className={`icon icon-${name}`}>{icons[name] || '•'}</span>;
}

function App() {
  const [view, setView] = useState('chat');
  const [theme, setTheme] = useState(() => localStorage.getItem('contextflow-theme') || 'dark');
  const [user, setUser] = useState(null);
  const [authReady, setAuthReady] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [guestMode, setGuestMode] = useState(false);
  const [authError, setAuthError] = useState('');
  const [conversations, setConversations] = useState([]);
  const [projects, setProjects] = useState([]);
  const [loadingConversations, setLoadingConversations] = useState(true);
  const [conversationRefresh, setConversationRefresh] = useState(0);
  const [projectRefresh, setProjectRefresh] = useState(0);
  const [workspaceError, setWorkspaceError] = useState('');
  const [activeId, setActiveId] = useState(1);
  const [query, setQuery] = useState('');
  const [input, setInput] = useState('');
  const [contextOpen, setContextOpen] = useState(() => localStorage.getItem('contextflow-show-context') !== 'false');
  const [isThinking, setIsThinking] = useState(false);
  const [provider, setProvider] = useState(() => localStorage.getItem('contextflow-provider') || 'groq');
  const [studyDocumentId, setStudyDocumentId] = useState('');
  const [branchDraft, setBranchDraft] = useState(null);
  const active = conversations.find((item) => item.id === activeId) || conversations[0];
  const setContextPanelOpen = (open) => {
    setContextOpen(open);
    localStorage.setItem('contextflow-show-context', String(open));
  };

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'light' ? '#f5f6fa' : '#0c0f14');
    localStorage.setItem('contextflow-theme', theme);
  }, [theme]);

  useEffect(() => {
    let cancelled = false;
    async function checkSession() {
      try {
        const profile = await apiRequest(`${API_BASE}/auth/profile/`);
        if (profile.ok) {
          if (!cancelled) setUser(await profile.json());
          return;
        }
        const health = await apiRequest(`${API_BASE}/health/`);
        if (!health.ok) throw new Error('Unable to connect to the ContextFlow API.');
        const status = await health.json();
        if (!cancelled) {
          setGuestMode(Boolean(status.guest_mode));
          setAuthRequired(!status.guest_mode);
        }
      } catch {
        if (!cancelled) {
          setAuthRequired(true);
          setAuthError('Could not connect to the ContextFlow API. Check that the backend is running.');
        }
      } finally {
        if (!cancelled) setAuthReady(true);
      }
    }
    checkSession();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!authReady || authRequired) return undefined;
    let cancelled = false;
    const timer = setTimeout(() => {
      apiRequest(`${API_BASE}/conversations/?q=${encodeURIComponent(query)}`)
        .then(async (response) => {
          if (!response.ok) throw new Error('Unable to load conversations from the API.');
          const payload = await response.json();
          const rows = (payload.results || payload).map((item) => ({
            id: item.id,
            serverId: item.id,
            title: item.title,
            project: item.project_name || 'Personal',
            projectId: item.project,
            updated: new Date(item.updated_at).toLocaleDateString(),
            messages: (item.messages || []).map((message) => ({
              id: message.id,
              role: message.role,
              content: message.content,
              parentId: message.parent,
              time: new Date(message.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
            }))
          }));
          if (cancelled) return;
          setConversations(rows);
          if (rows.length && !rows.some((item) => item.id === activeId)) setActiveId(rows[0].id);
        })
        .catch((error) => { if (!cancelled) setWorkspaceError(error.message); })
        .finally(() => { if (!cancelled) setLoadingConversations(false); });
    }, query ? 250 : 0);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [query, conversationRefresh, authReady, authRequired]);
  useEffect(() => {
    if (!authReady || authRequired) return undefined;
    let cancelled = false;
    apiRequest(`${API_BASE}/projects/`)
      .then(async (response) => {
        if (!response.ok) throw new Error('Unable to load projects.');
        const payload = await response.json();
        if (!cancelled) setProjects(payload.results || payload);
      })
      .catch((error) => { if (!cancelled) setWorkspaceError(error.message); });
    return () => { cancelled = true; };
  }, [authReady, authRequired, view, projectRefresh]);
  useEffect(() => {
    const navigate = (event) => setView(event.detail);
    const openDocument = (event) => { setStudyDocumentId(event.detail); setView('study'); };
    const contextToggle = (event) => setContextPanelOpen(event.detail);
    window.addEventListener('contextflow:navigate', navigate);
    window.addEventListener('contextflow:open-document', openDocument);
    window.addEventListener('contextflow:context-toggle', contextToggle);
    return () => {
      window.removeEventListener('contextflow:navigate', navigate);
      window.removeEventListener('contextflow:open-document', openDocument);
      window.removeEventListener('contextflow:context-toggle', contextToggle);
    };
  }, []);
  useEffect(() => {
    const refresh = () => setConversationRefresh((value) => value + 1);
    const refreshProjects = () => setProjectRefresh((value) => value + 1);
    window.addEventListener('contextflow:conversations-refresh', refresh);
    window.addEventListener('contextflow:projects-refresh', refreshProjects);
    return () => {
      window.removeEventListener('contextflow:conversations-refresh', refresh);
      window.removeEventListener('contextflow:projects-refresh', refreshProjects);
    };
  }, []);
  useEffect(() => localStorage.setItem('contextflow-provider', provider), [provider]);

  async function createConversation() {
    try {
      const response = await apiRequest(`${API_BASE}/conversations/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: 'New conversation' })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Could not create conversation.');
      const next = { id: payload.id, serverId: payload.id, title: payload.title, project: 'Personal', projectId: null, updated: 'Just now', messages: [] };
      setConversations((items) => [next, ...items]);
      setActiveId(next.id);
      setBranchDraft(null);
      setView('chat');
      setWorkspaceError('');
    } catch (error) { setWorkspaceError(error.message); }
  }

  async function authenticate(username, password, createAccount) {
    setAuthError('');
    try {
      const response = await apiRequest(`${API_BASE}/auth/${createAccount ? 'register' : 'login'}/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Authentication failed.');
      setUser(payload);
      setAuthRequired(false);
      setGuestMode(false);
      setWorkspaceError('');
    } catch (error) { setAuthError(error.message); }
  }

  async function logout() {
    const response = await apiRequest(`${API_BASE}/auth/logout/`, { method: 'POST' });
    if (!response.ok) { setWorkspaceError('Could not sign out.'); return; }
    setUser(null);
    setAuthRequired(!guestMode);
    setConversations([]);
  }

  async function deleteAccount() {
    if (!window.confirm('Delete your account and all data owned by it? This cannot be undone.')) return;
    const response = await apiRequest(`${API_BASE}/auth/delete/`, { method: 'DELETE' });
    if (!response.ok) { setWorkspaceError('Could not delete the account.'); return; }
    setUser(null);
    setAuthRequired(!guestMode);
    setConversations([]);
  }

  async function archiveConversation(id) {
    try {
      const response = await apiRequest(`${API_BASE}/conversations/${id}/archive/`, { method: 'POST' });
      if (!response.ok) throw new Error('Could not archive conversation.');
      const remaining = conversations.filter((item) => item.id !== id);
      setConversations(remaining);
      if (activeId === id) setActiveId(remaining[0]?.id || null);
    } catch (error) { setWorkspaceError(error.message); }
  }

  async function renameConversation(conversation) {
    const title = window.prompt('Conversation title', conversation.title)?.trim();
    if (!title || title === conversation.title) return;
    try {
      const response = await apiRequest(`${API_BASE}/conversations/${conversation.id}/`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title })
      });
      if (!response.ok) throw new Error('Could not rename conversation.');
      setConversations((items) => items.map((item) => item.id === conversation.id ? { ...item, title } : item));
    } catch (error) { setWorkspaceError(error.message); }
  }

  async function assignProject(projectId) {
    if (!active) return;
    try {
      const response = await apiRequest(`${API_BASE}/conversations/${active.serverId}/`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project: projectId || null })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Could not assign this conversation to the project.');
      setConversations((items) => items.map((item) => item.id === active.id
        ? { ...item, projectId: payload.project, project: payload.project_name || 'Personal' }
        : item));
      setWorkspaceError('');
    } catch (error) { setWorkspaceError(error.message); }
  }

  async function deleteConversation(id) {
    if (!window.confirm('Delete this conversation and its messages? This cannot be undone.')) return;
    try {
      const response = await apiRequest(`${API_BASE}/conversations/${id}/`, { method: 'DELETE' });
      if (!response.ok) throw new Error('Could not delete conversation.');
      const remaining = conversations.filter((item) => item.id !== id);
      setConversations(remaining);
      if (activeId === id) setActiveId(remaining[0]?.id || null);
    } catch (error) { setWorkspaceError(error.message); }
  }

  async function sendMessage(options = {}) {
    const activeBranch = options.draft || branchDraft;
    const trimmed = (options.text ?? input).trim();
    if (!trimmed || isThinking) return;
    const userMessage = { id: Date.now(), role: 'user', content: trimmed, time: 'Just now' };
    const history = activeBranch
      ? activeBranch.history
      : [...active.messages, userMessage].map(({ role, content }) => ({ role, content }));
    setConversations((items) => items.map((item) => item.id === active.id
      ? { ...item, title: item.title === 'New conversation' ? trimmed.slice(0, 42) : item.title, updated: 'Just now', messages: [...item.messages, userMessage] }
      : item));
    setInput('');
    setBranchDraft(null);
    setIsThinking(true);
    try {
      const baseUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';
      const response = await apiRequest(`${baseUrl}/chat/stream/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: trimmed,
          history,
          provider,
          conversation_id: active.serverId,
          parent_message_id: activeBranch?.parentId
        })
      });
      if (!response.ok || !response.body) {
        const payload = await response.json();
        throw new Error(payload.detail || 'The AI provider could not complete this request.');
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let content = '';
      let metadata = null;
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split('\n\n');
        buffer = events.pop() || '';
        for (const event of events) {
          if (!event.startsWith('data: ')) continue;
          const payload = JSON.parse(event.slice(6));
          if (payload.error) throw new Error(payload.error);
          if (payload.token) content += payload.token;
          if (payload.meta) metadata = payload.meta;
        }
      }
      if (!content) throw new Error('The provider returned an empty response.');
      const assistant = { id: metadata?.message_id || Date.now() + 1, role: 'assistant', content, time: 'Just now', sources: metadata?.sources || 0, parentId: metadata?.user_message_id };
      setConversations((items) => items.map((item) => {
        if (item.id !== active.id) return item;
        const messages = item.messages.map((message) => message.id === userMessage.id
          ? { ...message, id: metadata?.user_message_id || message.id, parentId: activeBranch?.parentId || null }
          : message);
        return { ...item, serverId: metadata?.conversation_id || item.serverId, messages: [...messages, assistant] };
      }));
    } catch (error) {
      const assistant = { id: Date.now() + 1, role: 'assistant', content: `I couldn’t complete that request: ${error.message}`, time: 'Just now', error: true };
      setConversations((items) => items.map((item) => item.id === active.id ? { ...item, messages: [...item.messages, assistant] } : item));
      setInput(trimmed);
      if (activeBranch) setBranchDraft(activeBranch);
    } finally {
      setIsThinking(false);
    }
  }

  function editMessage(message) {
    const index = active.messages.findIndex((item) => item.id === message.id);
    if (index < 0) return;
    setBranchDraft({
      parentId: message.id,
      history: active.messages.slice(0, index).map(({ role, content }) => ({ role, content }))
    });
    setInput(message.content);
  }

  function regenerateMessage(message) {
    const parentIndex = active.messages.findIndex((item) => item.id === message.parentId && item.role === 'user');
    if (parentIndex < 0) {
      setWorkspaceError('Could not find the user message for this response.');
      return;
    }
    const parent = active.messages[parentIndex];
    sendMessage({
      text: parent.content,
      draft: {
        parentId: parent.id,
        history: active.messages.slice(0, parentIndex).map(({ role, content }) => ({ role, content }))
      }
    });
  }

  function navigateToMessage(messageId) {
    const target = document.getElementById(`message-${messageId}`);
    if (!target) {
      setWorkspaceError('That message is not present in the loaded conversation history.');
      return;
    }
    target.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  function copyMessage(content) {
    if (!navigator.clipboard?.writeText) return Promise.reject(new Error('Clipboard access is unavailable.'));
    return navigator.clipboard.writeText(content);
  }

  function selectConversation(id) {
    setActiveId(id);
    setBranchDraft(null);
    setView('chat');
  }

  if (!authReady) return <div className="auth-page"><p>Connecting to ContextFlow…</p></div>;
  if (authRequired) return <AuthView onSubmit={authenticate} error={authError} />;

  return (
    <div className="app-shell" data-theme={theme}>
      <Sidebar view={view} setView={setView} query={query} setQuery={setQuery} conversations={conversations} activeId={activeId} onSelect={selectConversation} onNew={createConversation} onRename={renameConversation} onArchive={archiveConversation} onDelete={deleteConversation} user={user} guestMode={guestMode} />
      <main className="main-shell">
        {view === 'chat' && (active ? <ChatView active={active} projects={projects} onSetProject={assignProject} input={input} setInput={setInput} sendMessage={sendMessage} isThinking={isThinking} contextOpen={contextOpen} setContextOpen={setContextPanelOpen} provider={provider} setProvider={setProvider} onEditMessage={editMessage} onCopyMessage={copyMessage} onRegenerateMessage={regenerateMessage} onNavigateToMessage={navigateToMessage} branchDraft={branchDraft} clearBranch={() => setBranchDraft(null)} /> : <div className="empty-workspace">{loadingConversations ? 'Loading conversations…' : 'No conversations yet.'}<button className="primary-btn" onClick={createConversation}>Start a conversation</button>{workspaceError && <p role="alert">{workspaceError}</p>}</div>)}
        {view === 'memory' && <MemoryView />}
        {view === 'study' && <StudyView provider={provider} documentId={studyDocumentId} />}
        {view === 'analytics' && <AnalyticsView />}
        {view === 'projects' && <ProjectsView />}
        {view === 'docs' && <DocumentsView />}
        {view === 'archived' && <ArchivedConversationsView />}
        {view === 'settings' && <SettingsView provider={provider} setProvider={setProvider} theme={theme} setTheme={setTheme} user={user} guestMode={guestMode} onLogout={logout} onDeleteAccount={deleteAccount} />}
      </main>
    </div>
  );
}

function AuthView({ onSubmit, error }) {
  const [createAccount, setCreateAccount] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    await onSubmit(username.trim(), password, createAccount);
    setBusy(false);
  }
  return <main className="auth-page"><form className="auth-card" onSubmit={submit}><img className="auth-logo" src="/contextflow-logo.png" alt="ContextFlow — Your Context. Always in Flow." /><h1>{createAccount ? 'Create your account' : 'Sign in'}</h1><p>Your conversations and memory are private to your account.</p><label>Username<input autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required minLength={3} /></label><label>Password<input type="password" autoComplete={createAccount ? 'new-password' : 'current-password'} value={password} onChange={(event) => setPassword(event.target.value)} required minLength={8} /></label>{error && <p className="auth-error" role="alert">{error}</p>}<button className="primary-btn" disabled={busy}>{busy ? 'Please wait…' : createAccount ? 'Create account' : 'Sign in'}</button><button type="button" className="auth-switch" onClick={() => setCreateAccount((value) => !value)}>{createAccount ? 'Already have an account? Sign in' : 'New to ContextFlow? Create an account'}</button></form></main>;
}

function Sidebar({ view, setView, query, setQuery, conversations, activeId, onSelect, onNew, onRename, onArchive, onDelete, user, guestMode }) {
  const nav = [['chat', 'Chat'], ['study', 'Study'], ['projects', 'Projects'], ['memory', 'Memory Explorer'], ['docs', 'Documents'], ['archived', 'Archived'], ['analytics', 'Analytics']];
  return <aside className="sidebar">
    <div className="brand"><img className="brand-logo" src="/contextflow-logo.png" alt="ContextFlow — Your Context. Always in Flow." /><div className="brand-mark" aria-hidden="true">C</div></div>
    <button className="new-chat" onClick={onNew}><Icon name="plus" /> New conversation <kbd>⌘ K</kbd></button>
    <div className="search-box"><Icon name="search" /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search conversations" /><kbd>⌘ /</kbd></div>
    <nav className="nav-list">{nav.map(([key, label]) => <button key={key} className={view === key ? 'nav-item active' : 'nav-item'} onClick={() => setView(key)}><Icon name={key} /><span>{label}</span></button>)}</nav>
    <div className="side-label">RECENT</div>
    <div className="conversation-list">{conversations.map((item) => <div key={item.id} className="conversation-row"><button className={activeId === item.id && view === 'chat' ? 'conversation active' : 'conversation'} onClick={() => onSelect(item.id)}><span className="conversation-dot" /><span className="conversation-copy"><strong>{item.title}</strong><small>{item.project} · {item.updated}</small></span></button><div className="conversation-actions"><button title="Rename conversation" aria-label={`Rename ${item.title}`} onClick={() => onRename(item)}>✎</button><button title="Archive conversation" aria-label={`Archive ${item.title}`} onClick={() => onArchive(item.id)}>□</button><button title="Delete conversation" aria-label={`Delete ${item.title}`} onClick={() => onDelete(item.id)}>×</button></div></div>)}</div>
    <div className="sidebar-bottom"><button className={view === 'settings' ? 'nav-item active' : 'nav-item'} onClick={() => setView('settings')}><Icon name="settings" /><span>Settings</span></button><div className="profile"><div className="avatar">{user?.username?.[0]?.toUpperCase() || 'G'}</div><div><strong>{user?.username || 'Guest session'}</strong><small>{guestMode && !user ? 'Development guest' : 'Personal workspace'}</small></div><Icon name="more" /></div></div>
  </aside>;
}

function Header({ title, project, projectId, projects, onSetProject, onToggleContext, provider, setProvider }) {
  return <header className="topbar"><div><div className="eyebrow"><span className="status-dot" /> {project || 'Workspace'} <Icon name="chevron" /></div><h1>{title}</h1></div><div className="top-actions"><label className="project-select"><span>Project</span><select value={projectId || ''} onChange={(event) => onSetProject(event.target.value)} aria-label="Assign conversation to project"><option value="">Personal</option>{projects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label className="model-select"><span className="model-dot" /><select value={provider} onChange={(event) => setProvider(event.target.value)} aria-label="LLM provider"><option value="groq">Groq · GPT OSS 120B</option><option value="openai">OpenAI</option><option value="anthropic">Claude</option><option value="gemini">Gemini</option><option value="local">Local model</option></select><Icon name="chevron" /></label><button className="icon-btn" onClick={onToggleContext} title="Toggle context panel"><Icon name="memory" /></button><button className="icon-btn"><Icon name="more" /></button></div></header>;
}

function ChatView({ active, projects, onSetProject, input, setInput, sendMessage, isThinking, contextOpen, setContextOpen, provider, setProvider, onEditMessage, onCopyMessage, onRegenerateMessage, onNavigateToMessage, branchDraft, clearBranch }) {
  const branchesByParent = new Map();
  active.messages.filter((message) => message.role === 'user' && message.parentId).forEach((message) => {
    const branches = branchesByParent.get(message.parentId) || [];
    branches.push(message);
    branchesByParent.set(message.parentId, branches);
  });
  return <div className="workspace"><section className="chat-pane"><Header title={active.title} project={active.project} projectId={active.projectId} projects={projects} onSetProject={onSetProject} onToggleContext={() => setContextOpen(!contextOpen)} provider={provider} setProvider={setProvider} /><div className="message-scroll">{active.messages.length === 0 && <div className="empty-chat"><div className="empty-orb"><Icon name="sparkle" /></div><h2>What would you like to explore?</h2><p>Your conversations become useful knowledge over time. Ask a question, make a decision, or start a new thread.</p><div className="prompt-suggestions"><button onClick={() => setInput('Summarize what we know about this project')}>Summarize this project <Icon name="chevron" /></button><button onClick={() => setInput('Help me make an architecture decision')}>Make an architecture decision <Icon name="chevron" /></button></div></div>}{active.messages.map((message) => <Message key={message.id} message={message} branchTargets={branchesByParent.get(message.id) || []} onNavigateToMessage={onNavigateToMessage} onEdit={onEditMessage} onRetry={sendMessage} onCopy={onCopyMessage} onRegenerate={onRegenerateMessage} />)}{isThinking && <div className="message assistant"><div className="message-avatar assistant-avatar">✧</div><div className="message-body"><div className="thinking"><span /><span /><span /></div></div></div>}</div><div className="composer-wrap">{branchDraft && <div className="branch-notice">Editing as a new branch <button onClick={clearBranch}>Cancel</button></div>}<div className="composer"><textarea value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); } }} placeholder="Ask anything… (Enter to send)" rows="1" /><div className="composer-tools"><button><Icon name="plus" /></button><span>Memory is on · {provider}</span><button className="send-btn" onClick={sendMessage} disabled={!input.trim() || isThinking}><Icon name="send" /></button></div></div><small>ContextFlow can make mistakes. Check important information.</small></div></section>{contextOpen && <ContextPanel conversationId={active.serverId} refreshKey={active.messages.length} />}</div>;
}

function Message({ message, branchTargets, onNavigateToMessage, onEdit, onRetry, onCopy, onRegenerate }) {
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState('');
  async function copy() {
    try {
      await onCopy(message.content);
      setCopied(true);
      setCopyError('');
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopyError('Could not copy response. Check clipboard permissions.');
    }
  }
  return <article id={`message-${message.id}`} className={`message ${message.role}`}><div className={`message-avatar ${message.role === 'assistant' ? 'assistant-avatar' : 'user-avatar'}`}>{message.role === 'assistant' ? '✧' : 'N'}</div><div className="message-body"><div className="message-meta"><strong>{message.role === 'assistant' ? 'ContextFlow' : 'You'}</strong><span>{message.time}</span></div><div className="message-content"><ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex, rehypeHighlight]} components={{ code: MarkdownCode, pre: MarkdownPre, a: MarkdownLink }}>{message.content}</ReactMarkdown></div>{message.parentId && message.role === 'user' && <button className="branch-label" onClick={() => onNavigateToMessage(message.parentId)}>Return to original question</button>}{branchTargets.map((branch, index) => <button key={branch.id} className="branch-label" onClick={() => onNavigateToMessage(branch.id)}>View alternate branch {index + 1}</button>)}{message.role === 'user' && onEdit && <button className="message-edit" onClick={() => onEdit(message)}>Edit &amp; branch</button>}{message.role === 'assistant' && !message.error && <div className="message-actions"><button className="message-edit" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>{onRegenerate && <button className="message-edit" onClick={() => onRegenerate(message)}>Regenerate</button>}</div>}{copyError && <p className="message-error" role="alert">{copyError}</p>}{message.error && onRetry && <button className="message-edit" onClick={onRetry}>Retry</button>}{message.sources > 0 && <button className="sources"><Icon name="memory" /> {message.sources} sources used <Icon name="chevron" /></button>}</div></article>;
}

function MarkdownPre({ children }) {
  if (React.isValidElement(children) && /^language-mermaid\b/.test(children.props.className || '')) return children;
  return <pre>{children}</pre>;
}

function MarkdownCode({ className, children, ...props }) {
  const language = /language-(\w+)/.exec(className || '')?.[1];
  if (language === 'mermaid') return <MermaidDiagram source={String(children).replace(/\n$/, '')} />;
  return <code className={className} {...props}>{children}</code>;
}

function MarkdownLink({ href, children, ...props }) {
  return <a href={href} target="_blank" rel="noopener noreferrer" {...props}>{children}</a>;
}

function StudyMarkdownEditor({ value, onChange }) {
  const editorRef = useRef(null);
  const actions = [
    { label: 'Bold', before: '**', after: '**', placeholder: 'bold text' },
    { label: 'Italic', before: '*', after: '*', placeholder: 'italic text' },
    { label: 'Heading', prefix: '## ', placeholder: 'Section heading' },
    { label: 'Bulleted list', prefix: '- ', placeholder: 'List item', multiline: true },
    { label: 'Numbered list', prefix: '1. ', placeholder: 'List item', multiline: true },
    { label: 'Link', before: '[', after: '](https://example.com)', placeholder: 'link text' },
    { label: 'Code block', before: '```text\n', after: '\n```', placeholder: 'code', block: true },
    { label: 'Table', snippet: '| Column 1 | Column 2 |\n| --- | --- |\n| Value | Value |', block: true },
    { label: 'Math', snippet: '$$\nE = mc^2\n$$', block: true },
    { label: 'Diagram', snippet: '```mermaid\ngraph TD\n  A[Start] --> B[Next]\n```', block: true },
    { label: 'Image', snippet: '![Description](https://example.com/image.png)', block: true },
    { label: 'Callout', snippet: '> **Note:** Add a callout here.', block: true }
  ];

  function applyAction(action) {
    const editor = editorRef.current;
    if (!editor) return;
    const start = editor.selectionStart;
    const end = editor.selectionEnd;
    const selected = value.slice(start, end) || action.placeholder || '';
    let replacement;
    let cursor;
    if (action.snippet) {
      replacement = action.block ? `\n\n${action.snippet}\n\n` : action.snippet;
      cursor = replacement.length;
    } else if (action.multiline) {
      replacement = selected.split('\n').map((line) => `${action.prefix}${line || action.placeholder}`).join('\n');
      cursor = replacement.length;
    } else if (action.prefix) {
      replacement = `${action.prefix}${selected}`;
      cursor = replacement.length;
    } else {
      replacement = `${action.before}${selected}${action.after}`;
      cursor = replacement.length;
    }
    if (action.block && !action.snippet) {
      replacement = `\n\n${replacement}\n\n`;
      cursor = replacement.length;
    }
    const updated = `${value.slice(0, start)}${replacement}${value.slice(end)}`;
    onChange(updated);
    requestAnimationFrame(() => {
      editor.focus();
      editor.setSelectionRange(start + cursor, start + cursor);
    });
  }

  return <div className="study-markdown-editor">
    <div className="study-markdown-toolbar" role="toolbar" aria-label="Study document formatting">
      {actions.map((action) => <button key={action.label} type="button" aria-label={action.label} title={action.label} onClick={() => applyAction(action)}>{action.label}</button>)}
    </div>
    <div className="study-markdown-panes">
      <label className="study-markdown-source">Markdown source
        <textarea ref={editorRef} className="study-section-editor" value={value} onChange={(event) => onChange(event.target.value)} placeholder="Write study content using Markdown…" />
      </label>
      <section className="study-markdown-preview" aria-label="Formatted preview">
        <span className="doc-kicker">LIVE PREVIEW</span>
        <div className="message-content"><ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex, rehypeHighlight]} components={{ code: MarkdownCode, pre: MarkdownPre, a: MarkdownLink }}>{value}</ReactMarkdown></div>
      </section>
    </div>
  </div>;
}

function MermaidDiagram({ source }) {
  const id = `contextflow-mermaid-${useId().replace(/:/g, '')}`;
  const [svg, setSvg] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    let cancelled = false;
    setSvg('');
    setError('');
    import('mermaid').then(({ default: mermaid }) => {
      mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'dark' });
      return mermaid.render(id, source);
    }).then(({ svg }) => {
      if (!cancelled) setSvg(svg);
    }).catch(() => {
      if (!cancelled) setError('Diagram could not be rendered.');
    });
    return () => { cancelled = true; };
  }, [id, source]);
  return <div className="mermaid-diagram" role="img" aria-label="Mermaid diagram">{error || (svg ? <div dangerouslySetInnerHTML={{ __html: svg }} /> : 'Rendering diagram…')}</div>;
}

function ContextPanel({ conversationId, refreshKey }) {
  const [memories, setMemories] = useState([]);
  const [usage, setUsage] = useState(null);
  useEffect(() => {
    const query = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : '';
    apiRequest(`${API_BASE}/context/usage/${query}`)
      .then((response) => response.ok ? response.json() : null)
      .then((payload) => { setUsage(payload); setMemories(payload?.selected_memories || []); })
      .catch(() => { setUsage(null); setMemories([]); });
  }, [conversationId, refreshKey]);
  const tokens = usage?.tokens_used || 0;
  const budget = usage?.token_budget || 32000;
  const percent = Math.min(100, Math.round(tokens / budget * 100));
  return <aside className="context-panel"><div className="panel-heading"><div><span className="eyebrow">LIVE CONTEXT</span><h2>Memory workspace</h2></div><span className="live-pill">● Active</span></div><div className="context-usage"><div className="usage-top"><span>Most recent request</span><strong>{percent}% <small>of {budget.toLocaleString()}</small></strong></div><div className="usage-bar"><span style={{ width: `${percent}%` }} /></div><div className="usage-bottom"><span>{tokens.toLocaleString()} tokens</span><span>{usage?.memory_count || 0} memories · {Math.round(usage?.retrieval_latency_ms || 0)}ms</span></div></div><div className="panel-section"><div className="section-title"><span>RELATED MEMORIES</span><button onClick={() => window.dispatchEvent(new CustomEvent('contextflow:navigate', { detail: 'memory' }))}>View all <Icon name="chevron" /></button></div>{memories.length ? memories.slice(0, 5).map((memory) => <MemoryCard key={memory.id} title={memory.title} kind={memory.category} score={Math.round(memory.importance * 100)} color="violet" />) : <div className="empty-memory">No matching saved memories for this conversation yet.</div>}</div><div className="panel-footer"><span><Icon name="sparkle" /> Retrieval from API</span><span>{usage?.retrieval_latency_ms ? `${Math.round(usage.retrieval_latency_ms)}ms` : '—'}</span></div></aside>;
}

function MemoryCard({ title, kind, score, color }) { return <div className="memory-card"><div className={`memory-symbol ${color}`}>{kind === 'Decision' ? '◆' : kind === 'Project' ? '⌘' : '✦'}</div><div className="memory-copy"><strong>{title}</strong><small>{kind}</small></div><span className="relevance">{score}%</span></div>; }

function MemoryView() {
  const [memories, setMemories] = useState([]);
  const [projects, setProjects] = useState([]);
  const [filter, setFilter] = useState('All');
  const [draft, setDraft] = useState(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');
  async function refresh() {
    try {
      const response = await apiRequest(`${API_BASE}/memory/`);
      if (!response.ok) throw new Error('Unable to load memory records.');
      const data = await response.json();
      setMemories(data.results || data);
    } catch (requestError) { setError(requestError.message); }
  }
  useEffect(() => { refresh(); }, []);
  useEffect(() => {
    apiRequest(`${API_BASE}/projects/`)
      .then(async (response) => {
        if (!response.ok) throw new Error('Unable to load projects.');
        const data = await response.json();
        setProjects(data.results || data);
      })
      .catch((requestError) => setError(requestError.message));
  }, []);
  const filtered = filter === 'All' ? memories : memories.filter((item) => item.category === filter.toLowerCase());
  async function save(memory, method = 'PATCH') {
    try {
      const response = await apiRequest(memory.id ? `${API_BASE}/memory/${memory.id}/` : `${API_BASE}/memory/`, {
        method, headers: { 'Content-Type': 'application/json' },
        body: method === 'DELETE' ? undefined : JSON.stringify(memory)
      });
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(payload.detail || 'Could not save memory.');
      }
      setDraft(null); setCreating(false); setError(''); await refresh();
    } catch (requestError) { setError(requestError.message); }
  }
  return <div className="page"><div className="page-header"><div><span className="eyebrow">KNOWLEDGE LAYER</span><h1>Memory Explorer</h1><p>Inspect, correct, and understand what ContextFlow remembers.</p></div><button className="primary-btn" onClick={() => { setDraft({ category: 'semantic', title: '', content: '', importance: 0.6, confidence: 0.8, status: 'active', project: null }); setCreating(true); }}><Icon name="plus" /> Add memory</button></div>{error && <p role="alert" className="error-text">{error}</p>}{(creating || draft) && <div className="memory-full-card memory-editor"><input aria-label="Memory title" placeholder="Memory title" value={draft?.title || ''} onChange={(event) => setDraft({ ...draft, title: event.target.value })} /><textarea aria-label="Memory content" placeholder="What should ContextFlow remember?" value={draft?.content || ''} onChange={(event) => setDraft({ ...draft, content: event.target.value })} /><label className="memory-project-select">Project<select value={draft?.project || ''} onChange={(event) => setDraft({ ...draft, project: event.target.value || null })}><option value="">Personal</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><div className="card-actions"><button onClick={() => { setCreating(false); setDraft(null); }}>Cancel</button><button onClick={() => save(draft, creating ? 'POST' : 'PATCH')}>Save memory</button></div></div>}<div className="memory-toolbar"><div className="tabs">{['All', 'semantic', 'episodic', 'procedural', 'summary'].map((item) => <button className={filter === item ? 'tab active' : 'tab'} key={item} onClick={() => setFilter(item)}>{item}</button>)}</div></div>{!filtered.length && <div className="empty-memory">No matching memories yet. Conversations with durable facts can create memories, or add one above.</div>}<div className="memory-grid">{filtered.map((memory) => <div className="memory-full-card" key={memory.id}><div className="full-card-top"><span className="memory-symbol violet">◈</span><span className="kind-label">{memory.category}</span></div>{draft?.id === memory.id ? <><input value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} /><textarea value={draft.content} onChange={(event) => setDraft({ ...draft, content: event.target.value })} /><label className="memory-project-select">Project<select value={draft.project || ''} onChange={(event) => setDraft({ ...draft, project: event.target.value || null })}><option value="">Personal</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label><div className="card-actions"><button onClick={() => setDraft(null)}>Cancel</button><button onClick={() => save(draft)}>Save</button></div></> : <><h3>{memory.title}</h3><p>{memory.content}</p><div className="confidence"><span>Confidence</span><strong>{Math.round(memory.confidence * 100)}%</strong></div><div className="confidence-bar"><span style={{ width: `${memory.confidence * 100}%` }} /></div><div className="source-row"><span><Icon name="docs" /> {(memory.source_message_ids || []).length} source message(s)</span><span>{Math.round(memory.importance * 100)} importance</span></div><div className="card-actions"><button onClick={() => save({ status: 'archived' , id: memory.id})}>Archive</button><button onClick={() => setDraft({ id: memory.id, title: memory.title, content: memory.content, category: memory.category, importance: memory.importance, confidence: memory.confidence, project: memory.project })}>Edit memory</button><button onClick={() => save(memory, 'DELETE')}>Delete</button></div></>}</div>)}</div></div>;
}

function StudyView({ provider, documentId }) {
  const api = `${API_BASE}/study`;
  const [documents, setDocuments] = useState([]);
  const [projects, setProjects] = useState([]);
  const [document, setDocument] = useState(null);
  const [selected, setSelected] = useState(0);
  const [subject, setSubject] = useState('');
  const [instruction, setInstruction] = useState('');
  const [versions, setVersions] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const section = document?.content?.sections?.[selected];

  async function loadDocuments() {
    try {
      const response = await apiRequest(`${api}/documents/`);
      if (!response.ok) throw new Error('Unable to load study documents.');
      const data = await response.json();
      const items = data.results || data;
      setDocuments(items);
      if (items.length && !document) setDocument(items.find((item) => item.id === documentId) || items[0]);
    } catch (requestError) { setError(requestError.message); }
  }
  useEffect(() => { loadDocuments(); }, []);
  useEffect(() => {
    apiRequest(`${API_BASE}/projects/`)
      .then(async (response) => {
        if (!response.ok) throw new Error('Unable to load projects.');
        const data = await response.json();
        setProjects(data.results || data);
      })
      .catch((requestError) => setError(requestError.message));
  }, []);

  async function assignProject(projectId) {
    if (!document) return;
    try {
      const response = await apiRequest(`${api}/documents/${document.id}/`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project: projectId || null })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Could not assign this document to the project.');
      setDocument((current) => ({ ...current, project: payload.project, project_name: payload.project_name }));
      setDocuments((items) => items.map((item) => item.id === payload.id
        ? { ...item, project: payload.project, project_name: payload.project_name }
        : item));
      setError('');
    } catch (requestError) { setError(requestError.message); }
  }

  async function createDocument(generate) {
    if (!subject.trim()) { setError('Enter a subject first.'); return; }
    setBusy(true); setError('');
    try {
      const response = await apiRequest(`${api}/${generate ? 'generate/' : 'documents/'}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(generate
          ? { subject, objective: 'Create a structured study document', provider }
          : { subject, title: subject, content: { sections: [{ title: 'Introduction', content: '' }] } })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Could not create study document.');
      setDocument(payload); setDocuments((items) => [payload, ...items]); setSelected(0);
    } catch (requestError) { setError(requestError.message); }
    finally { setBusy(false); }
  }

  async function saveSection(content) {
    if (!document || !section) return;
    const updated = { ...document, content: { ...document.content, sections: document.content.sections.map((item, index) => index === selected ? { ...item, content } : item) } };
    setDocument(updated);
    try {
      const response = await apiRequest(`${api}/documents/${document.id}/`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: updated.content })
      });
      if (!response.ok) throw new Error('Could not save your edit.');
      setError('');
    } catch (requestError) { setError(requestError.message); }
  }

  async function regenerate(action) {
    if (!document || !section) return;
    setBusy(true); setError('');
    try {
      const response = await apiRequest(`${api}/documents/${document.id}/sections/${selected}/regenerate/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction: instruction.trim() || action, provider })
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || 'Section regeneration failed.');
      setDocument(payload.document);
      setVersions((items) => [payload.version, ...items]);
    } catch (requestError) { setError(requestError.message); }
    finally { setBusy(false); }
  }

  async function loadVersions() {
    if (!document) return;
    const response = await apiRequest(`${api}/documents/${document.id}/versions/`);
    if (response.ok) {
      const payload = await response.json();
      setVersions(payload.versions.map((item) => item.version));
    } else setError('Could not load version history.');
  }

  function exportDocument(format) {
    if (!document) return;
    apiRequest(`${api}/documents/${document.id}/export/?export_format=${format}`, { method: 'POST' })
      .then(async (response) => {
        if (!response.ok) throw new Error('Document export failed.');
        const blob = await response.blob();
        const link = globalThis.document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = `${document.title.replace(/\s+/g, '_')}.${format}`;
        link.click();
        URL.revokeObjectURL(link.href);
      })
      .catch((requestError) => setError(requestError.message));
  }

  function previewDocument() {
    if (!document) return;
    const previewWindow = window.open('', '_blank');
    if (!previewWindow) {
      setError('Allow pop-ups to preview this document.');
      return;
    }
    previewWindow.opener = null;
    apiRequest(`${api}/documents/${document.id}/export/?export_format=html`, { method: 'POST' })
      .then(async (response) => {
        if (!response.ok) throw new Error('Document preview failed.');
        const url = URL.createObjectURL(await response.blob());
        previewWindow.location.href = url;
        setTimeout(() => URL.revokeObjectURL(url), 60000);
        setError('');
      })
      .catch((requestError) => {
        previewWindow.close();
        setError(requestError.message);
      });
  }

  if (!document) return <div className="page"><div className="page-header"><div><span className="eyebrow">STUDY WORKSPACE</span><h1>Create a study document</h1><p>Generate structured study material with the selected provider, or start with an editable blank document.</p></div></div>{error && <p role="alert">{error}</p>}<div className="study-create"><input value={subject} onChange={(event) => setSubject(event.target.value)} placeholder="Subject, e.g. Operating Systems" /><button className="primary-btn" disabled={busy} onClick={() => createDocument(true)}>{busy ? 'Generating…' : 'Generate with AI'}</button><button className="filter-btn" disabled={busy} onClick={() => createDocument(false)}>Create blank</button></div></div>;

  return <div className="study-layout">
    <div className="study-sidebar">
      <div className="study-title">
        <span className="eyebrow">STUDY WORKSPACE</span>
        <select value={document.id} onChange={(event) => { setDocument(documents.find((item) => item.id === event.target.value)); setSelected(0); }}>
          {documents.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select>
        <label className="study-project-select">Project
          <select value={document.project || ''} onChange={(event) => assignProject(event.target.value)} aria-label="Assign study document to project">
            <option value="">Personal</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
        </label>
        <span className="saved"><Icon name="check" /> Saved to workspace</span>
      </div>
      <div className="outline-label">DOCUMENT OUTLINE</div>
      {document.content.sections.map((item, index) => <button key={`${item.title}-${index}`} className={selected === index ? 'outline-item active' : 'outline-item'} onClick={() => setSelected(index)}><span>{String(index + 1).padStart(2, '0')}</span>{item.title}</button>)}
      <button className="study-sidebar-bottom" onClick={() => previewDocument()}>Preview document</button>
      <button className="study-sidebar-bottom" onClick={() => exportDocument('md')}><Icon name="export" /> Export Markdown</button>
      <button className="study-sidebar-bottom" onClick={() => exportDocument('html')}>Export HTML</button>
      <button className="study-sidebar-bottom" onClick={() => exportDocument('pdf')}>Export PDF</button>
      <button className="study-sidebar-bottom" onClick={() => exportDocument('docx')}>Export DOCX</button>
      <button className="study-sidebar-bottom" onClick={loadVersions}><Icon name="archive" /> Version history ({versions.length})</button>
    </div>
    <div className="study-editor">
      <div className="editor-top"><span className="back-link">{document.subject}</span><button className="primary-btn" onClick={() => saveSection(section?.content || '')}>Save section</button></div>
      <div className="editor-content">
        <span className="doc-kicker">STUDY DOCUMENT</span>
        <h2>{section?.title}</h2>
        <StudyMarkdownEditor
          value={section?.content || ''}
          onChange={(content) => setDocument((current) => ({
            ...current,
            content: {
              ...current.content,
              sections: current.content.sections.map((item, index) => index === selected ? { ...item, content } : item)
            }
          }))}
        />
        <div className="editor-ai-actions"><span>AI EDIT</span>{['Expand', 'Simplify', 'Add examples', 'Make a table'].map((action) => <button key={action} disabled={busy} onClick={() => regenerate(action)}>{action} <Icon name="sparkle" /></button>)}</div>
        <div className="study-ai-prompt"><input value={instruction} onChange={(event) => setInstruction(event.target.value)} placeholder="Ask AI to change this section…" /><button disabled={busy} onClick={() => regenerate(instruction)}>Apply</button></div>
        {error && <p role="alert" className="error-text">{error}</p>}
      </div>
    </div>
    <div className="study-chat">
      <div className="study-chat-header"><div className="assistant-avatar">✧</div><div><strong>Study document</strong><small>{document.content.sections.length} sections · {versions.length} versions loaded</small></div></div>
      <div className="study-chat-messages"><div className="mini-message">This document is saved in your ContextFlow workspace. Choose a section to edit it or ask the selected AI provider to revise only that section.</div></div>
      <div className="study-input"><input value={subject} onChange={(event) => setSubject(event.target.value)} placeholder="New document subject" /><button onClick={() => createDocument(true)} disabled={busy}><Icon name="plus" /></button></div>
    </div>
  </div>;
}

function AnalyticsView() {
  const [usage, setUsage] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { apiRequest(`${API_BASE}/analytics/usage/`).then(async (response) => { if (!response.ok) throw new Error('Unable to load analytics.'); setUsage(await response.json()); }).catch((requestError) => setError(requestError.message)); }, []);
  return <div className="page"><div className="page-header"><div><span className="eyebrow">WORKSPACE INSIGHTS</span><h1>Analytics</h1><p>Counts and timings collected from persisted API activity.</p></div></div>{error && <p role="alert">{error}</p>}{!usage ? <p>Loading workspace analytics…</p> : <><div className="stat-grid"><Stat label="Conversations" value={usage.conversations} /><Stat label="Messages" value={usage.messages} /><Stat label="Memories" value={usage.memories} /><Stat label="Context requests" value={usage.context_snapshots} /></div><div className="analytics-grid"><div className="chart-card"><div className="card-heading"><div><span className="eyebrow">MEASURED USAGE</span><h2>Context token usage</h2></div></div><div className="analytics-summary"><strong>{usage.tokens_used.toLocaleString()}</strong><span>recorded input + output tokens</span><p>Token counts may be estimates for providers that do not return usage metadata.</p></div></div><div className="chart-card retrieval-card"><div className="card-heading"><div><span className="eyebrow">RETRIEVAL</span><h2>Average latency</h2></div></div><div className="analytics-summary"><strong>{usage.average_retrieval_latency_ms} ms</strong><span>across {usage.context_snapshots} saved context snapshots</span></div></div></div></>}</div>;
}
function Stat({ label, value }) { return <div className="stat-card"><span>{label}</span><strong>{value}</strong><small>from stored records</small></div>; }
function ProjectsView() {
  const [projects, setProjects] = useState([]);
  const [name, setName] = useState('');
  const [editingProject, setEditingProject] = useState(null);
  const [error, setError] = useState('');
  async function load() { const response = await apiRequest(`${API_BASE}/projects/`); if (!response.ok) throw new Error('Could not load projects.'); const data = await response.json(); setProjects(data.results || data); }
  useEffect(() => { load().catch((requestError) => setError(requestError.message)); }, []);
  async function create() {
    if (!name.trim()) return;
    const response = await apiRequest(`${API_BASE}/projects/`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: name.trim() }) });
    if (!response.ok) { setError('Could not create project.'); return; }
    setName(''); setError(''); await load();
  }
  async function rename(project) {
    const updatedName = window.prompt('Project name', project.name)?.trim();
    if (!updatedName || updatedName === project.name) return;
    const response = await apiRequest(`${API_BASE}/projects/${project.id}/`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: updatedName })
    });
    if (!response.ok) { setError('Could not rename project.'); return; }
    setProjects((items) => items.map((item) => item.id === project.id ? { ...item, name: updatedName } : item));
  }
  function editDetails(project) {
    setEditingProject({
      ...project,
      technology_stack: (project.technology_stack || []).join('\n'),
      decisions: (project.decisions || []).join('\n'),
      tasks: (project.tasks || []).join('\n')
    });
  }
  async function saveDetails() {
    const listFromLines = (value) => value.split('\n').map((item) => item.trim()).filter(Boolean);
    const payload = {
      description: editingProject.description,
      architecture: editingProject.architecture,
      technology_stack: listFromLines(editingProject.technology_stack),
      decisions: listFromLines(editingProject.decisions),
      tasks: listFromLines(editingProject.tasks)
    };
    const response = await apiRequest(`${API_BASE}/projects/${editingProject.id}/`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
    });
    if (!response.ok) { setError('Could not save project workspace details.'); return; }
    const updated = await response.json();
    setProjects((items) => items.map((item) => item.id === updated.id ? updated : item));
    setEditingProject(null);
    setError('');
  }
  async function remove(project) {
    if (!window.confirm(`Delete project "${project.name}"? Conversations and memories will remain but become unassigned.`)) return;
    const response = await apiRequest(`${API_BASE}/projects/${project.id}/`, { method: 'DELETE' });
    if (!response.ok) { setError('Could not delete project.'); return; }
    setProjects((items) => items.filter((item) => item.id !== project.id));
    if (editingProject?.id === project.id) setEditingProject(null);
  }
  return <div className="page">
    <div className="page-header"><div><span className="eyebrow">YOUR WORKSPACE</span><h1>Projects</h1><p>Architecture, decisions, tasks, and knowledge connected to each project.</p></div></div>
    {error && <p role="alert">{error}</p>}
    <div className="study-create"><input aria-label="New project name" value={name} onChange={(event) => setName(event.target.value)} placeholder="New project name" /><button className="primary-btn" onClick={create}><Icon name="plus" /> Create project</button></div>
    {!projects.length ? <div className="empty-memory">No projects created yet.</div> : <div className="project-grid">{projects.map((project) => <div className="project-card" key={project.id}>
      <div className="project-icon p0">⌘</div><h2>{project.name}</h2><p>{project.description || 'No description provided.'}</p>
      <div className="project-meta"><span>{project.conversation_count} conversation(s)</span><span>{project.document_count} document(s) · {project.memory_count} memory record(s)</span></div>
      {editingProject?.id === project.id ? <div className="project-details-editor">
        <label>Description<textarea value={editingProject.description || ''} onChange={(event) => setEditingProject({ ...editingProject, description: event.target.value })} /></label>
        <label>Architecture<textarea value={editingProject.architecture || ''} onChange={(event) => setEditingProject({ ...editingProject, architecture: event.target.value })} /></label>
        <label>Technology stack <small>One item per line</small><textarea value={editingProject.technology_stack} onChange={(event) => setEditingProject({ ...editingProject, technology_stack: event.target.value })} /></label>
        <label>Decisions <small>One item per line</small><textarea value={editingProject.decisions} onChange={(event) => setEditingProject({ ...editingProject, decisions: event.target.value })} /></label>
        <label>Tasks <small>One item per line</small><textarea value={editingProject.tasks} onChange={(event) => setEditingProject({ ...editingProject, tasks: event.target.value })} /></label>
        <div className="card-actions"><button onClick={() => setEditingProject(null)}>Cancel</button><button onClick={saveDetails}>Save workspace</button></div>
      </div> : <>
        <details className="project-workspace-details">
          <summary>Workspace details</summary>
          <h3>Architecture</h3><p>{project.architecture || 'Not documented yet.'}</p>
          <h3>Technology stack</h3><p>{(project.technology_stack || []).join(', ') || 'Not documented yet.'}</p>
          <h3>Decisions</h3><ul>{(project.decisions || []).map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
          <h3>Tasks</h3><ul>{(project.tasks || []).map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
        </details>
        <div className="card-actions"><button onClick={() => editDetails(project)}>Edit workspace details</button><button onClick={() => rename(project)}>Rename</button><button onClick={() => remove(project)}>Delete</button></div>
      </>}
    </div>)}</div>}
  </div>;
}
function DocumentsView() {
  const [documents, setDocuments] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => { apiRequest(`${API_BASE}/study/documents/`).then(async (response) => { if (!response.ok) throw new Error('Could not load documents.'); const data = await response.json(); setDocuments(data.results || data); }).catch((requestError) => setError(requestError.message)); }, []);
  return <div className="page"><div className="page-header"><div><span className="eyebrow">KNOWLEDGE ARTIFACTS</span><h1>Documents</h1><p>Saved study documents from your workspace.</p></div><button className="primary-btn" onClick={() => window.dispatchEvent(new CustomEvent('contextflow:navigate', { detail: 'study' }))}><Icon name="plus" /> New document</button></div>{error && <p role="alert">{error}</p>}{!documents.length ? <div className="empty-memory">No study documents yet. Create one to get started.</div> : <div className="document-list">{documents.map((item) => <div className="document-row" key={item.id}><div className="doc-icon violet">▤</div><div><h3>{item.title}</h3><p>{item.subject} · {item.project_name || 'Personal'} · {item.content?.sections?.length || 0} sections · Updated {new Date(item.updated_at).toLocaleDateString()}</p></div><span className="doc-status">Saved</span><button className="text-btn" onClick={() => window.dispatchEvent(new CustomEvent('contextflow:open-document', { detail: item.id }))}>Open <Icon name="chevron" /></button></div>)}</div>}</div>;
}

function ArchivedConversationsView() {
  const [conversations, setConversations] = useState([]);
  const [error, setError] = useState('');
  async function load() {
    const response = await apiRequest(`${API_BASE}/conversations/?archived=true`);
    if (!response.ok) throw new Error('Could not load archived conversations.');
    const payload = await response.json();
    setConversations(payload.results || payload);
  }
  useEffect(() => { load().catch((requestError) => setError(requestError.message)); }, []);
  async function restore(id) {
    const response = await apiRequest(`${API_BASE}/conversations/${id}/restore/`, { method: 'POST' });
    if (!response.ok) { setError('Could not restore conversation.'); return; }
    setConversations((items) => items.filter((item) => item.id !== id));
    window.dispatchEvent(new CustomEvent('contextflow:conversations-refresh'));
  }
  async function remove(id) {
    if (!window.confirm('Delete this archived conversation and its messages? This cannot be undone.')) return;
    const response = await apiRequest(`${API_BASE}/conversations/${id}/`, { method: 'DELETE' });
    if (!response.ok) { setError('Could not delete conversation.'); return; }
    setConversations((items) => items.filter((item) => item.id !== id));
  }
  return <div className="page"><div className="page-header"><div><span className="eyebrow">CONVERSATION HISTORY</span><h1>Archived</h1><p>Restore or permanently delete archived conversations.</p></div></div>{error && <p role="alert">{error}</p>}{!conversations.length ? <div className="empty-memory">No archived conversations.</div> : <div className="document-list">{conversations.map((item) => <div className="document-row" key={item.id}><div className="doc-icon violet"><Icon name="archive" /></div><div><h3>{item.title}</h3><p>Archived {new Date(item.archived_at).toLocaleDateString()}</p></div><button className="text-btn" onClick={() => restore(item.id)}>Restore</button><button className="text-btn" onClick={() => remove(item.id)}>Delete</button></div>)}</div>}</div>;
}

function SettingsView({ provider, setProvider, theme, setTheme, user, guestMode, onLogout, onDeleteAccount }) {
  const [showContext, setShowContext] = useState(() => localStorage.getItem('contextflow-show-context') !== 'false');
  return <div className="page settings-page"><div className="page-header"><div><span className="eyebrow">WORKSPACE CONFIGURATION</span><h1>Settings</h1><p>Provider and local display preferences.</p></div></div><div className="settings-card"><div className="setting-row"><div><h3>Appearance</h3><p>Choose the theme for your workspace. Your choice is saved on this device.</p></div><select className="select-setting" aria-label="Color theme" value={theme} onChange={(event) => setTheme(event.target.value)}><option value="dark">Dark</option><option value="light">Light</option></select></div><div className="setting-row"><div><h3>Show context panel</h3><p>Toggle the context panel in Chat.</p></div><label className="toggle"><input type="checkbox" checked={showContext} onChange={(event) => { setShowContext(event.target.checked); localStorage.setItem('contextflow-show-context', String(event.target.checked)); window.dispatchEvent(new CustomEvent('contextflow:context-toggle', { detail: event.target.checked })); }} /><span /></label></div><div className="setting-row"><div><h3>Default provider</h3><p>Provider used for new chat and study requests.</p></div><select className="select-setting" value={provider} onChange={(event) => setProvider(event.target.value)}><option value="groq">Groq · GPT OSS 120B</option><option value="openai">OpenAI</option><option value="anthropic">Claude</option><option value="gemini">Gemini</option><option value="local">Local model</option></select></div><div className="setting-row"><div><h3>Account</h3><p>{user ? `Signed in as ${user.username}.` : guestMode ? 'Guest access is enabled for local development.' : 'Authentication required.'}</p></div>{user && <div className="account-actions"><button className="filter-btn" onClick={onLogout}>Sign out</button><button className="danger-btn" onClick={onDeleteAccount}>Delete account</button></div>}</div></div></div>;
}

createRoot(document.getElementById('root')).render(<App />);
