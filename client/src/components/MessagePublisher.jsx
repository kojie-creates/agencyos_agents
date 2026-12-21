import React, { useState } from 'react';

function MessagePublisher({ onSendMessage }) {
  const [messageContent, setMessageContent] = useState('{\n  "event_type": "test-message",\n  "payload": {\n    "from": "agent_alpha",\n    "to": "agent_beta",\n    "data": "Hello from agent Alpha!"\n  }\n}');
  const [formErrors, setFormErrors] = useState({});
  const [sending, setSending] = useState(false);

  const eventTypes = [
    'test-message',
    'query-classification-test',
    'complexity-classification',
    'agent-handoff',
    'agent-status-change'
  ];

  const validateMessage = () => {
    const errors = {};
    
    try {
      JSON.parse(messageContent);
    } catch (err) {
      errors.content = 'Invalid JSON. Please check your message format.';
    }
    
    const messageData = JSON.parse(messageContent);
    
    if (!messageData.event_type) {
      errors.event_type = 'Event type is required';
    } else if (!eventTypes.includes(messageData.event_type)) {
      errors.event_type = `Invalid event type. Must be one of: ${eventTypes.join(', ')}`;
    }
    
    if (messageData.payload) {
      if (messageData.event_type === 'agent-handoff') {
        if (!messageData.payload.from) {
          errors.payload = 'Agent handoff requires "from" field';
        }
        if (!messageData.payload.to) {
          errors.payload = 'Agent handoff requires "to" field';
        }
      } else if (!messageData.payload.query) {
        errors.payload = 'Query-based events require "query" field in payload';
      }
    }
    
    setFormErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSendMessage = async () => {
    if (!validateMessage()) {
      return;
    }
    
    setSending(true);
    try {
      await onSendMessage(JSON.parse(messageContent));
      setMessageContent('{\n  "event_type": "test-message",\n  "payload": {\n    "from": "agent_alpha",\n    "to": "agent_beta",\n    "data": "Hello from agent Alpha!"\n  }\n}');
      setFormErrors({});
    } catch (err) {
      console.error('Send message error:', err);
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && e.ctrlKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  return (
    <div className="message-publisher">
      <h3>📤 Send Test Message</h3>
      
      <div className="form-group">
        <label htmlFor="event-type">Event Type</label>
        <select
          id="event-type"
          value={formErrors.event_type ? '' : (JSON.parse(messageContent)?.event_type || '')}
          onChange={(e) => {
            setMessageContent(JSON.stringify({
              event_type: e.target.value,
              payload: { query: 'Test query', complexity_hint: 'medium' }
            }, null, 2));
            if (formErrors.event_type && e.target.value) {
              setFormErrors(prev => ({ ...prev, event_type: '' }));
            }
          }}
          style={{
            width: '100%',
            padding: '0.5rem',
            borderRadius: '4px',
            border: '1px solid #cbd5e1',
            background: formErrors.event_type ? '#fef3c7' : 'white',
            color: formErrors.event_type ? '#92400e' : 'inherit'
          }}
        >
          <option value="">Select an event type...</option>
          {eventTypes.map(type => (
            <option key={type} value={type}>{type}</option>
          ))}
        </select>
        {formErrors.event_type && (
          <p className="error-message" style={{ color: '#ef4444', fontSize: '0.875rem', marginTop: '0.25rem' }}>
            {formErrors.event_type}
          </p>
        )}
      </div>

      <div className="form-group">
        <label htmlFor="message-content">Message Content (JSON)</label>
        <textarea
          id="message-content"
          value={messageContent}
          onChange={(e) => {
            setMessageContent(e.target.value);
            if (formErrors.content) {
              setFormErrors(prev => ({ ...prev, content: null }));
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder='Enter your message in JSON format...'
          rows={8}
          style={{
            width: '100%',
            padding: '0.5rem',
            borderRadius: '4px',
            border: '1px solid #cbd5e1',
            background: formErrors.content ? '#fef3c7' : 'white',
            color: formErrors.content ? '#92400e' : 'inherit',
            fontFamily: 'ui-monospace, "Cascadia Code", Consolas, monospace',
            fontSize: '0.875rem',
            resize: 'vertical'
          }}
        />
        {formErrors.content && (
          <p className="error-message" style={{ color: '#ef4444', fontSize: '0.875rem', marginTop: '0.25rem' }}>
            {formErrors.content}
          </p>
        )}
        <p style={{ fontSize: '0.75rem', color: '#868e96', marginTop: '0.5rem' }}>
          Press <kbd style={{ background: '#f3f4f6', padding: '0.1rem 0.4rem', borderRadius: '4px' }}>Ctrl+Enter</kbd> to send
        </p>
      </div>

      <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1rem' }}>
        <button
          onClick={handleSendMessage}
          disabled={sending}
          style={{
            background: sending ? '#9ca3af' : 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
            color: 'white',
            border: 'none',
            padding: '0.6rem 1.2rem',
            borderRadius: '8px',
            cursor: sending ? 'not-allowed' : 'pointer',
            fontWeight: 500,
            opacity: sending ? 0.6 : 1,
            transition: 'all 0.2s'
          }}
        >
          {sending ? '⏳ Sending...' : '📨 Send Message'}
        </button>
        <button
          onClick={() => {
            setFormErrors({});
            setMessageContent('{\n  "event_type": "test-message",\n  "payload": {\n    "from": "agent_alpha",\n    "to": "agent_beta",\n    "data": "Hello from agent Alpha!"\n  }\n}');
          }}
          style={{
            background: '#6b7280',
            color: 'white',
            border: 'none',
            padding: '0.6rem 1.2rem',
            borderRadius: '8px',
            cursor: 'pointer',
            fontWeight: 500
          }}
        >
          🔄 Reset
        </button>
      </div>

      <div className="info-box" style={{ marginTop: '1.5rem', background: '#f8f9fa', borderLeft: '4px solid #667eea' }}>
        <h4>Message Format Examples</h4>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '1rem', marginTop: '1rem' }}>
          <div>
            <strong>Test Message:</strong>
            <pre style={{ 
              background: '#f3f4f6', 
              padding: '0.75rem', 
              borderRadius: '4px', 
              fontFamily: 'ui-monospace, "Cascadia Code", Consolas, monospace',
              fontSize: '0.75rem',
              margin: '0.5rem 0 0 0',
              overflowWrap: 'anywhere'
            }}>
              {"{\n  \"event_type\": \"test-message\",\n  \"payload\": {\n    \"data\": \"Hello World\"\n  }\n}"}
            </pre>
          </div>
          <div>
            <strong>Complexity Classification:</strong>
            <pre style={{ 
              background: '#f3f4f6', 
              padding: '0.75rem', 
              borderRadius: '4px', 
              fontFamily: 'ui-monospace, "Cascadia Code", Consolas, monospace',
              fontSize: '0.75rem',
              margin: '0.5rem 0 0 0',
              overflowWrap: 'anywhere'
            }}>
              {"{\n  \"event_type\": \"complexity-classification\",\n  \"payload\": {\n    \"query\": \"What is the capital of France?\",\n    \"complexity_hint\": \"simple\"\n  }\n}"}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}

export default MessagePublisher;
