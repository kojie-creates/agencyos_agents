import React from 'react';

function MessageList({ messages }) {
  const containerRef = React.useRef(null);
  const scrollRef = React.useRef(null);

  // Auto-scroll to latest message
  React.useEffect(() => {
    if (messages.length > 0 && scrollRef.current) {
      scrollRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages]);

  const formatTimestamp = (timestamp) => {
    if (!timestamp) return 'N/A';
    return new Date(timestamp).toLocaleTimeString();
  };

  const getMessageTypeColor = (eventType) => {
    const colors = {
      'test-message': '#667eea',
      'query-classification-test': '#f59e0b',
      'complexity-classification': '#10b981',
      'agent-handoff': '#8b5cf6',
      'agent-status-change': '#3b82f6',
      'default': '#6b7280'
    };
    return colors[eventType] || colors.default;
  };

  if (messages.length === 0) {
    return (
      <div className="message-list" style={{ padding: '2rem', textAlign: 'center' }}>
        <div className="loading">
          <p>📡 Connected to Message Bus</p>
          <p style={{ marginTop: '0.5rem', fontSize: '0.875rem', color: '#868e96' }}>
            Waiting for messages...
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="message-list">
      <h3>📥 Received Messages</h3>
      <div 
        ref={containerRef}
        style={{ 
          maxHeight: '400px', 
          overflowY: 'auto',
          display: 'flex',
          flexDirection: 'column',
          gap: '0.75rem'
        }}
      >
        {messages.slice().reverse().map((message, idx) => (
          <div 
            key={message.id} 
            className="message-item"
            style={{ 
              borderLeftColor: getMessageTypeColor(message.event_type)
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
              <div>
                <span 
                  className="message-type"
                  style={{ 
                    color: getMessageTypeColor(message.event_type),
                    fontWeight: 600
                  }}
                >
                  {message.event_type}
                </span>
                {message.payload && (
                  <span className="from-agent" style={{ color: '#6b7280', fontSize: '0.875rem', marginLeft: '0.5rem' }}>
                    {message.payload.from && ` ← from ${message.payload.from}`}
                  </span>
                )}
                {message.payload && message.payload.to && (
                  <span className="to-agent" style={{ color: '#6b7280', fontSize: '0.875rem', marginLeft: '0.25rem' }}>
                    → {message.payload.to}
                  </span>
                )}
              </div>
              <span className="message-timestamp" style={{ fontSize: '0.75rem', color: '#868e96' }}>
                {formatTimestamp(message.timestamp)}
              </span>
            </div>
            
            {message.payload && (
              <div className="message-body">
                <pre style={{ margin: 0, fontFamily: 'ui-monospace, "Cascadia Code", Consolas, monospace', fontSize: '0.8rem' }}>
                  {JSON.stringify(message.payload, null, 2)}
                </pre>
              </div>
            )}
          </div>
        ))}
        <div ref={scrollRef} />
      </div>

      <p style={{ fontSize: '0.875rem', color: '#868e96', marginTop: '1rem', textAlign: 'center' }}>
        Showing {messages.length} message{messages.length !== 1 ? 's' : ''}
      </p>
    </div>
  );
}

export default MessageList;
