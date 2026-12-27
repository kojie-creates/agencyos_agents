import React, { useState, useEffect } from 'react';
import Evidence from './components/Evidence';
import Users from './components/Users';
import Approvals from './components/Approvals';
import MessageBus from './components/MessageBus';
import ServicesDashboard from './components/ServicesDashboard';
import { supabase } from './supabaseClient';

// Error boundary for graceful error handling
class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true };
  }

  componentDidCatch(error, errorInfo) {
    console.error('React Error:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{ padding: '2rem', background: '#fee', color: '#900' }}>
          <h2>Error loading application</h2>
          <p>Please refresh the page or check console for errors.</p>
        </div>
      );
    }

    return this.props.children;
  }
}

function App() {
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

          // Calculate stats from the fetched data using status field
          const pending = requestsData.filter(r => r.status === 'pending').length;
          const approved = requestsData.filter(r => r.status === 'approved').length;
          const rejected = requestsData.filter(r => r.status === 'rejected').length;

          setStats({ pending, approved, rejected });

          const { data: userData, error: userError } = await supabase.from('users').select('*');

          if (!userError && Array.isArray(userData)) {
            setUsers(userData);
          }
        }
      } catch (err) {
        console.error('Error fetching data:', err);
      } finally {
        setLoading(false);
      }
    }

    fetchData();
  }, []);

  const [currentView, setCurrentView] = useState('dashboard');

  // Build view content dynamically
  let content;
  switch (currentView) {
    case 'dashboard':
      content = (
        <div className="dashboard-view">
          <h1>Dashboard</h1>
          <div className="dashboard-stats">
            <div className="stat-card">
              <h3>Pending Requests</h3>
              <p>{stats.pending}</p>
            </div>
            <div className="stat-card">
              <h3>Approved</h3>
              <p>{stats.approved}</p>
            </div>
            <div className="stat-card">
              <h3>Rejected</h3>
              <p>{stats.rejected}</p>
            </div>
          </div>
        </div>
      );
      break;
    case 'evidence':
      content = <Evidence />;
      break;
    case 'approvals':
      content = <Approvals />;
      break;
    case 'users':
      content = <Users />;
      break;
    case 'messagebus':
      content = <MessageBus />;
      break;
    case 'services':
      content = <ServicesDashboard />;
      break;
    default:
      content = <div>Unknown view: {currentView}</div>;
  }

  const viewConfig = {
    dashboard: { label: 'Dashboard', icon: '📊' },
    evidence: { label: 'Evidence', icon: '📁' },
    approvals: { label: 'Approvals', icon: '✅' },
    users: { label: 'Users', icon: '👥' },
    messagebus: { label: 'Message Bus', icon: '🐰' },
    services: { label: 'Services', icon: '🛠️' }
  };



  return (
    <ErrorBoundary>
      <div className="app">
        <header className="app-header">
          <h1>AgencyOS Compliance v2</h1>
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
          {content}
        </main>
      </div>
    </ErrorBoundary>
  );
}

export default App;
