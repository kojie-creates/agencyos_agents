import React, { useState, useEffect } from 'react';
import './main.css';

// ===== Supabase Client (reusing parent project's supabase) =====
const supabaseUrl = import.meta.env.VITE_SUPABASE_URL || 'https://upqbjkgdiohyfoqzamkh.supabase.co';
const supabaseKey = import.meta.env.VITE_SUPABASE_SERVICE_ROLE_KEY || 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InVwcWJqa2dkaW9oeWZvcXphbWtoIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc5MzUxMjg1MCwiZXhwIjoyMTA5MDg4ODUwfQ.xLKh2ejcNelUCSFpLzFgclmpw9uM7GBPvfil2SVxc6Q';

const { createClient } = await import('supabase');
const supabase = createClient(supabaseUrl, supabaseKey);

// ===== Components =====

function Dashboard() {
  const [stats, setStats] = useState({ pending: 0, approved: 0, rejected: 0 });
  
  useEffect(() => {
    async function fetchStats() {
      const { data, error } = await supabase
        .from('approval_requests')
        .select('*')
        .limit(1); // Get count
      
      if (error) console.error('Error fetching stats:', error);
    }
    fetchStats();
  }, []);

  return (
    <div className="dashboard">
      <h1>AgencyOS Compliance Dashboard</h1>
      
      <div className="stats-grid">
        <div className="stat-card">
          <h3>Pending Approvals</h3>
          <p className="stat-number">{stats.pending}</p>
        </div>
        <div className="stat-card success">
          <h3>Approved</h3>
          <p className="stat-number">{stats.approved}</p>
        </div>
        <div className="stat-card error">
          <h3>Rejected</h3>
          <p className="stat-number">{stats.rejected}</p>
        </div>
      </div>

      <section>
        <h2>Compliance Requests Queue</h2>
        <table className="data-table">
          <thead>
            <tr>
              <th>Request ID</th>
              <th>Type</th>
              <th>State</th>
              <th>Risk Score</th>
              <th>Submitted By</th>
              <th>Date</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Loading...</td>
              <td>-</td>
              <td>-</td>
              <td>-</td>
              <td>-</td>
              <td>-</td>
              <td>-</td>
            </tr>
          </tbody>
        </table>
      </section>
    </div>
  );
}

function RequestDetail() {
  const [request, setRequest] = useState(null);
  const [evidence, setEvidence] = useState([]);

  return (
    <div className="request-detail">
      <button onClick={() => window.location.href = '/'}>&larr; Back to Dashboard</button>
      
      {request && (
        <>
          <h2>Request #{request.request_id}</h2>
          
          <div className="detail-grid">
            <div>
              <h3>Request Type</h3>
              <p>{request.request_type || 'N/A'}</p>
            </div>
            <div>
              <h3>Current State</h3>
              <span className={`badge ${request.state}`}>{request.state}</span>
            </div>
          </div>

          <div className="risk-section">
            <h3>Risk Assessment</h3>
            <p>Risk Score: {request.risk_score || 'N/A'}</p>
            <p>Risk Threshold Required: 3</p>
          </div>

          <div className="evidence-section">
            <h3>Compliance Evidence</h3>
            {evidence.length === 0 ? (
              <p>No evidence uploaded yet</p>
            ) : (
              <ul>
                {evidence.map((item, idx) => (
                  <li key={idx}>
                    <strong>{item.file_name}</strong><br/>
                    SHA-256: {item.sha256_hash?.substring(0, 16)}...
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="actions">
            <button className="btn-success">Approve Request</button>
            <button className="btn-danger">Reject Request</button>
          </div>
        </>
      )}
    </div>
  );
}

function EvidenceViewer() {
  const [files, setFiles] = useState([]);

  return (
    <div className="evidence-viewer">
      <h2>Evidence Repository</h2>
      
      {files.length === 0 ? (
        <p>No evidence files uploaded yet.</p>
      ) : (
        <ul>
          {files.map((file, idx) => (
            <li key={idx}>
              <a href={file.url} target="_blank" rel="noopener noreferrer">
                {file.file_name}
              </a><br/>
              Hash: {file.sha256_hash?.substring(0, 32)}...
            </li>
          ))}
        </ul>
      )}

      <button className="btn-upload">Upload New Evidence</button>
    </div>
  );
}

function UserManagement() {
  const [users, setUsers] = useState([]);

  useEffect(() => {
    async function fetchUsers() {
      const { data, error } = await supabase
        .from('approvers')
        .select('*');
      
      if (error) console.error('Error fetching users:', error);
      else setUsers(data || []);
    }
    fetchUsers();
  }, []);

  return (
    <div className="user-management">
      <h2>Approver Management</h2>
      
      {users.length === 0 ? (
        <p>No approvers configured yet.</p>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>User</th>
              <th>Email</th>
              <th>Role</th>
              <th>Last Login</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((user) => (
              <tr key={user.user_id}>
                <td>{user.username || user.user_id}</td>
                <td>{user.email || '-'}</td>
                <td>{user.role || 'Approver'}</td>
                <td>-</td>
                <td>
                  <button>Edit</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// ===== Main App with Navigation =====

function App() {
  const [currentView, setCurrentView] = useState('dashboard');

  const views = {
    dashboard: <Dashboard />,
    request: <RequestDetail />,
    evidence: <EvidenceViewer />,
    users: <UserManagement />,
  };

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: '📊' },
    { id: 'request', label: 'Approvals', icon: '✅' },
    { id: 'evidence', label: 'Evidence', icon: '📁' },
    { id: 'users', label: 'Users', icon: '👥' },
  ];

  return (
    <div className="app">
      <header className="app-header">
        <h1>AgencyOS Compliance Engine</h1>
        <nav className="app-nav">
          {navItems.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${currentView === item.id ? 'active' : ''}`}
              onClick={() => setCurrentView(item.id)}
            >
              {item.icon} {item.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="app-main">
        {views[currentView] || <Dashboard />}
      </main>

      <footer className="app-footer">
        <p>AgencyOS v4.0.0 — Compliance Engine</p>
        <p>Data encrypted via Supabase (ADR-020 governance active)</p>
      </footer>
    </div>
  );
}

export default App;
