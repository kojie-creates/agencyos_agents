import React from 'react';

function QueueStats({ stats }) {
  if (!stats || Object.keys(stats).length === 0) {
    return (
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-label">No queues available</div>
          <div className="stat-value" style={{ fontSize: '1.5rem', color: '#9ca3af' }}>-</div>
          <p style={{ fontSize: '0.75rem', color: '#9ca3af', marginTop: '0.5rem' }}>
            Queues will appear after agents are deployed
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="stats-grid">
      {Object.entries(stats).map(([queueName, queueData]) => (
        <div key={queueName} className="stat-card">
          <div className="stat-label">{queueName}</div>
          <div className="stat-value" style={{ fontSize: '1.5rem' }}>
            {queueData.messages || 0}
          </div>
          <div style={{ fontSize: '0.75rem', color: '#868e96', marginTop: '0.25rem' }}>
            Ready: {queueData.messages_ready || 0} | Unacked: {queueData.messages_unacknowledged || 0}
          </div>
        </div>
      ))}
    </div>
  );
}

export default QueueStats;
