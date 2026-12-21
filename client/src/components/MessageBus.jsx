import React, { useState, useEffect, useRef } from 'react';
import MessagePublisher from './MessagePublisher';
import MessageList from './MessageList';
import QueueStats from './QueueStats';

function MessageBus() {
  const [authForm, setAuthForm] = useState({ username: 'agent_alpha', password: 'password' });
  const [authenticated, setAuthenticated] = useState(false);
  const [scopedUser, setScopedUser] = useState(null);
  const [messages, setMessages] = useState([]);
  const [queueStats, setQueueStats] = useState({
    'agents.dual_model_orchestrator': { messages: 0, messages_ready: 0, messages_unacknowledged: 0 },
    'agents.query_classifier': { messages: 0, messages_ready: 0, messages_unacknowledged: 0 },
    'agents.complexity_classifier': { messages: 0, messages_ready: 0, messages_unacknowledged: 0 }
  });
  const [totalMessages, setTotalMessages] = useState(0);
  const [lastActivity, setLastActivity] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [publishing, setPublishing] = useState(false);
  const wsRef = useRef(null);

  // Authenticate and connect to message bus
  const handleAuthenticate = async () => {
    try {
      const response = await fetch('/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(authForm)
      });
      
      const data = await response.json();
      
      if (!response.ok) {
        throw new Error(data.error || 'Authentication failed');
      }
      
      setScopedUser({ username: data.username, password: data.password });
      setAuthenticated(true);
      setError(null);
      
      // Connect WebSocket
      connectWebSocket();
      
    } catch (err) {
      console.error('Authentication error:', err);
      setError(err.message);
      setAuthenticated(false);
      setScopedUser(null);
    } finally {
      setLoading(false);
    }
  };

  // Connect WebSocket
  const connectWebSocket = () => {
    if (scopedUser) {
      // WebSocket will be handled by Flask backend on /ws
      // For now, we'll use polling
      setLoading(false);
    }
  };

  // Fetch messages
  const fetchMessages = async () => {
    try {
      const response = await fetch('/messages', {
        headers: { 'Authorization': `Basic ${btoa(`${scopedUser.username}:${scopedUser.password}`)}` }
      });
      
      if (!response.ok) {
        throw new Error('Failed to fetch messages');
      }
      
      const data = await response.json();
      setMessages(data.messages || []);
    } catch (err) {
      console.error('Error fetching messages:', err);
    }
  };

  // Fetch queue stats
  const fetchQueueStats = async () => {
    try {
      const response = await fetch('/stats/queues', {
        headers: { 'Authorization': `Basic ${btoa(`${scopedUser.username}:${scopedUser.password}`)}` }
      });
      
      if (!response.ok) {
        throw new Error('Failed to fetch queue stats');
      }
      
      const data = await response.json();
      setQueueStats(data.queues || {});
      setTotalMessages(data.total_messages || 0);
      setLastActivity(data.queue_size > 0 ? new Date(data.queue_size * 1000).toISOString() : null);
    } catch (err) {
      console.error('Error fetching queue stats:', err);
    }
  };

  // Poll for updates
  useEffect(() => {
    if (authenticated && scopedUser) {
      fetchMessages();
      fetchQueueStats();
      
      // Poll every 2 seconds for updates
      const interval = setInterval(() => {
        fetchMessages();
        fetchQueueStats();
      }, 2000);
      
      return () => clearInterval(interval);
    }
  }, [authenticated, scopedUser]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  const handleLogout = async () => {
    try {
      await fetch('/auth/logout', { method: 'POST' });
      setAuthenticated(false);
      setScopedUser(null);
      setMessages([]);
      setQueueStats({});
      setTotalMessages(0);
      setError(null);
    } catch (err) {
      console.error('Logout error:', err);
    }
  };

  const handleSendMessage = async (messageData) => {
    try {
      setPublishing(true);
      const response = await fetch('/messages', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Basic ${btoa(`${scopedUser.username}:${scopedUser.password}`)}`
        },
        body: JSON.stringify(messageData)
      });
      
      if (!response.ok) {
        throw new Error('Failed to send message');
      }
      
      const data = await response.json();
      setMessages(prev => [...prev, {
        id: data.id,
        event_type: messageData.event_type,
        payload: messageData.payload,
        timestamp: Date.now()
      }]);
      setError(null);
    } catch (err) {
      console.error('Send message error:', err);
      setError(err.message);
    } finally {
      setPublishing(false);
    }
  };

  if (loading && !authenticated) {
    return (
      <div className="message-bus">
        <div className="loading">📡 Connecting to Message Bus...</div>
      </div>
    );
  }

  if (!authenticated || !scopedUser) {
    return (
      <div className="message-bus">
        <div className="auth-section">
          <h2>🐰 AgencyOS Message Bus</h2>
          <p>Authenticate to connect to the message bus and start testing agent-to-agent communication.</p>
          <div className="auth-form">
            <div className="form-group">
              <label htmlFor="username">Username (Scoped User)</label>
              <input
                type="text"
                id="username"
                value={authForm.username}
                onChange={(e) => setAuthForm({ ...authForm, username: e.target.value })}
                placeholder="e.g., agent_alpha, agent_beta"
                style={{ marginBottom: '1rem' }}
              />
            </div>
            <div className="form-group">
              <label htmlFor="password">Password</label>
              <input
                type="password"
                id="password"
                value={authForm.password}
                onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })}
                placeholder="Enter your password"
                style={{ marginBottom: '1rem' }}
              />
            </div>
            {error && <p className="error-message" style={{ color: '#ef4444', marginBottom: '1rem' }}>{error}</p>}
            <button
              onClick={handleAuthenticate}
              style={{
                background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
                color: 'white',
                border: 'none',
                padding: '1rem 2rem',
                borderRadius: '8px',
                cursor: 'pointer',
                fontWeight: 600,
                width: '100%'
              }}
            >
              🔐 Authenticate & Connect to Message Bus
            </button>
          </div>
          <div className="info-box" style={{ marginTop: '1.5rem', background: '#f8f9fa', borderLeft: '4px solid #667eea' }}>
            <h3>How to Use</h3>
            <ul style={{ margin: '0.5rem 0 0 1.5rem', paddingLeft: '0' }}>
              <li>Use a scoped user (e.g., agent_alpha, agent_beta)</li>
              <li>Open multiple browser windows with different users to test agent-to-agent communication</li>
              <li>Send messages from one window and watch them appear in another</li>
              <li>Monitor queue statistics and message history in real-time</li>
            </ul>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="message-bus">
      <div className="auth-section" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <div>
          <h2>🐰 AgencyOS Message Bus</h2>
          <p>Connected as <strong>{scopedUser.username}</strong></p>
        </div>
        <button
          onClick={handleLogout}
          style={{
            background: '#6b7280',
            color: 'white',
            border: 'none',
            padding: '0.5rem 1rem',
            borderRadius: '8px',
            cursor: 'pointer',
            fontWeight: 500
          }}
        >
          🚪 Logout
        </button>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-value" style={{ fontSize: '2.5rem' }}>{totalMessages}</div>
          <div className="stat-label">Total Messages</div>
        </div>
        <div className="stat-card">
          <div className="stat-value" style={{ fontSize: '2.5rem' }}>{queueStats['agents.dual_model_orchestrator']?.messages || 0}</div>
          <div className="stat-label">Queue Size</div>
        </div>
        <div className="stat-card">
          <div className="stat-value" style={{ fontSize: '2.5rem' }}>{lastActivity ? new Date(lastActivity).toLocaleTimeString() : '-'}</div>
          <div className="stat-label">Last Activity</div>
        </div>
      </div>

      <MessageList messages={messages} />

      <MessagePublisher onSendMessage={handleSendMessage} />
    </div>
  );
}

export default MessageBus;
