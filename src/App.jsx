import React, { useState, useEffect } from 'react';
import './main.css';
import Approvals from './components/Approvals';
import Evidence from './components/Evidence';
import Users from './components/Users';
import { supabase } from './supabaseClient';

// Dashboard component with real data fetching
function Dashboard() {
  const [stats, setStats] = useState({ pending: 0, approved: 0, rejected: 0 });
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [users, setUsers] = useState([]);

  useEffect(() => {
    async function fetchData() {
      try {
        const { data: requestsData, error: reqError } = await supabase.from('pending_requests').select('*');
        
        if (reqError) {
          console.error('Error fetching requests:', reqError);
        } else {
          setRequests(requestsData || []);
          setStats({ pending: requestsData?.length || 0 });
        }

        const { data: userData, error: userError } = await supabase.from('users').select('*');
        
        if (userError) {
          console.error('Error fetching users:', userError);
          const demoUsers = [
            { username: 'bio.qwen-byte', email: 'bio.qwen-byte@agencyos.com', role: 'system_actor', department: 'Model Service', status: 'active' },
            { username: 'bio.qwen-bit', email: 'bio.qwen-bit@agencyos.com', role: 'system_actor', department: 'Model Service', status: 'active' }
          ];
          setUsers(demoUsers);
        } else {
          setUsers(userData || []);
        }
      } catch (error) {
        console.error('Error fetching data:', error);
      } finally {
        setLoading(false);
      }
    }
    fetchData();
  }, []);

  return (
    <div className="dashboard">
      <h1>AgencyOS Compliance Dashboard</h1>
      
      <div className="stats-grid">
        <div className="stat-card">
          <h3>Pending Approvals</h3>
          <p className="stat-number">{loading ? '...' : stats.pending}</p>
        </div>
        <div className="stat-card success">
          <h3>Approved</h3>
          <p className="stat-number">0</p>
        </div>
        <div className="stat-card error">
          <h3>Rejected</h3>
          <p className="stat-number">0</p>
        </div>
      </div>

      <section>
        <h2>Compliance Requests Queue</h2>
        
        {loading ? (
          <tr><td colSpan="7">Loading data...</td></tr>
        ) : requests.length === 0 ? (
          <tr><td colSpan="7">No pending requests found</td></tr>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Action Hash</th>
                <th>Type</th>
                <th>State</th>
                <th>Risk Score</th>
                <th>Submitted By</th>
                <th>Date</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((req, idx) => (
                <tr key={idx}>
                  <td>{req.action_hash || req.id}</td>
                  <td>{req.request_type}</td>
                  <td>{req.status}</td>
                  <td>{req.risk_level}</td>
                  <td>{req.actor_id || 'system'}</td>
                  <td>{new Date(req.submitted_at).toLocaleString()}</td>
                  <td>👁️</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section>
        <h2>Scoped Agents (from Supabase)</h2>
        <table className="data-table">
          <thead>
            <tr>
              <th>Username</th>
              <th>Email</th>
              <th>Role</th>
              <th>Department</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan="5">Loading users...</td></tr>
            ) : (
              users.map((user, idx) => (
                <tr key={idx}>
                  <td>{user.username || user.id}</td>
                  <td>{user.email}</td>
                  <td>{user.role}</td>
                  <td>{user.department}</td>
                  <td>{user.status}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}

export default function App() {
  const [currentView, setCurrentView] = useState('dashboard');
  
  const views = {
    dashboard: <Dashboard />,
    request: <Approvals />,
    evidence: <Evidence />,
    users: <Users />
  };

  const viewConfig = {
    dashboard: { label: 'Dashboard', icon: '📊' },
    request: { label: 'Approvals', icon: '✅' },
    evidence: { label: 'Evidence', icon: '📁' },
    users: { label: 'Users', icon: '👥' }
  };

  return (
    <div className="app">
      <header className="app-header">
        <h1>AgencyOS Compliance</h1>
        <nav className="app-nav">
          {Object.entries(viewConfig).map(([key, config]) => (
            <button
              key={key}
              onClick={() => setCurrentView(key)}
              style={{ 
                background: currentView === key ? 'rgba(255,255,255,0.2)' : 'transparent',
                border: 'none',
                color: currentView === key ? 'white' : 'rgba(255,255,255,0.7)',
                padding: '.75rem 1rem',
                borderRadius: '8px',
                cursor: 'pointer',
                fontWeight: currentView === key ? 600 : 400,
                opacity: 1,
                transition: 'all 0.2s'
              }}
            >
              {config.icon} {config.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="app-main">
        {views[currentView]}
      </main>
    </div>
  );
}
