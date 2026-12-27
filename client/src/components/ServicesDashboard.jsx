import React, { useState, useEffect, useMemo } from 'react';
import './ServicesDashboard.css';

/**
 * ServicesDashboard Component
 * Displays all running services with health status, metrics, and real-time updates.
 */

// Service status badge styles
const getStatusStyles = (status) => {
  const baseStyle = {
    display: 'inline-block',
    padding: '0.25rem 0.75rem',
    borderRadius: '6px',
    fontSize: '0.85rem',
    fontWeight: '500',
  };

  switch (status.toLowerCase()) {
    case 'healthy':
      return { ...baseStyle, backgroundColor: 'rgba(16, 185, 129, 0.2)', color: '#10b981' };
    case 'unhealthy':
      return { ...baseStyle, backgroundColor: 'rgba(239, 68, 68, 0.2)', color: '#ef4444' };
    case 'degraded':
      return { ...baseStyle, backgroundColor: 'rgba(245, 158, 11, 0.2)', color: '#f59e0b' };
    default:
      return baseStyle;
  }
};

// Mock data structure for demonstration (replace with real API calls)
const initialServices = [
  { id: 'svc-1', name: 'AuthService', status: 'healthy', cpu: 15.2, memory: 300, queueDepth: 5, connections: 120 },
  { id: 'svc-2', name: 'DataProcessor', status: 'degraded', cpu: 85.1, memory: 750, queueDepth: 50, connections: 450 },
  { id: 'svc-3', name: 'APIGateway', status: 'unhealthy', cpu: 99.9, memory: 1024, queueDepth: 10, connections: 300 },
  { id: 'svc-4', name: 'NotificationQueue', status: 'healthy', cpu: 5.5, memory: 150, queueDepth: 100, connections: 50 },
];

// Mock WebSocket data simulator - replace with real WebSocket connection
const mockWebSocketData = () => {
  const statuses = ['healthy', 'unhealthy', 'degraded'];
  return initialServices.map(svc => ({
    ...svc,
    status: statuses[Math.floor(Math.random() * 3)],
    cpu: parseFloat((Math.random() * 50 + 10).toFixed(1)),
    memory: Math.floor(Math.random() * 1000 + 100),
    queueDepth: Math.floor(Math.random() * 150),
    connections: Math.floor(Math.random() * 500 + 50),
  }));
};

const ServicesDashboard = () => {
  const [services, setServices] = useState(initialServices);
  const [loading, setLoading] = useState(false);
  const [selectedService, setSelectedService] = useState(null);
  const [filterText, setFilterText] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');

  // Simulate WebSocket polling for real-time updates (replace with actual WS endpoint)
  useEffect(() => {
    const intervalId = setInterval(() => {
      setServices(mockWebSocketData());
    }, 2000); // Update every 2 seconds

    return () => clearInterval(intervalId);
  }, []);

  // Filtering logic
  const filteredServices = useMemo(() => {
    return services.filter(service => {
      const matchesText = service.name.toLowerCase().includes(filterText.toLowerCase()) ||
                          service.status.toLowerCase().includes(filterText.toLowerCase());
      const matchesStatus = statusFilter === 'all' || service.status.toLowerCase() === statusFilter.toLowerCase();
      return matchesText && matchesStatus;
    });
  }, [services, filterText, statusFilter]);

  // Calculate aggregate stats
  const stats = useMemo(() => {
    const total = services.length;
    const healthyCount = services.filter(s => s.status === 'healthy').length;
    const degradedCount = services.filter(s => s.status === 'degraded').length;
    const unhealthyCount = services.filter(s => s.status === 'unhealthy').length;
    
    const totalCpu = total > 0 ? (services.reduce((sum, s) => sum + s.cpu, 0) / total).toFixed(1) : 0;
    const totalMem = total > 0 ? (services.reduce((sum, s) => sum + s.memory, 0) / total).toFixed(0) : 0;

    return { total, healthyCount, degradedCount, unhealthyCount, totalCpu, totalMem };
  }, [services]);

  // Handlers
  const handleServiceSelect = (service) => {
    setSelectedService(service);
  };

  const ServiceRow = ({ service }) => {
    const statusStyles = getStatusStyles(service.status);

    return (
      <tr className={`service-row ${service.status}-status`}>
        <td>{service.name}</td>
        <td>
          <span style={statusStyles} className={`badge badge-${service.status}`}>
            {service.status.toUpperCase()}
          </span>
        </td>
        <td>{service.cpu.toFixed(1)}%</td>
        <td>{service.memory} MB</td>
        <td>{service.queueDepth}</td>
        <td>{service.connections}</td>
        <td>
          <button onClick={() => handleServiceSelect(service)} className="btn btn-primary btn-sm view-details-btn">
            Details
          </button>
        </td>
      </tr>
    );
  };

  // Service Details Modal
  const ServiceDetailsModal = () => {
    if (!selectedService) return null;

    return (
      <div className="modal-backdrop">
        <div className="modal-content">
          <h2>Service Details: {selectedService.name}</h2>
          
          {/* Metrics Grid */}
          <div className="details-grid metrics-section">
            <div className="metric-item">
              <strong>Status:</strong>
              <span style={getStatusStyles(selectedService.status)} className={`badge badge-${selectedService.status}`}>
                {selectedService.status.toUpperCase()}
              </span>
            </div>
            <div className="metric-item">
              <strong>CPU Usage:</strong>
              <div className="cpu-bar-container">
                <div className="progress-bar">
                  <div 
                    className={`progress-fill ${selectedService.cpu > 80 ? 'fill-warning' : selectedService.cpu > 50 ? 'fill-info' : 'fill-primary'}`}
                    style={{ width: `${Math.min(selectedService.cpu, 100)}%` }}
                  />
                </div>
                <span className="cpu-value">{selectedService.cpu.toFixed(1)}%</span>
              </div>
            </div>
            <div className="metric-item">
              <strong>Memory:</strong> {selectedService.memory} MB
              <div className="memory-bar-container">
                <div className="progress-bar">
                  <div 
                    className="progress-fill fill-primary"
                    style={{ width: `${Math.min((selectedService.memory / 2048) * 100, 100)}%` }}
                  />
                </div>
                <span className="memory-value">{(selectedService.memory / 1024).toFixed(2)} GB</span>
              </div>
            </div>
            <div className="metric-item">
              <strong>Queue Depth:</strong> {selectedService.queueDepth} messages
            </div>
            <div className="metric-item">
              <strong>Active Connections:</strong> {selectedService.connections}
            </div>
          </div>

          {/* Logs Section */}
          <hr className="modal-divider" />
          
          <h3>Recent Logs</h3>
          <pre className="logs-container">
{`[${new Date().toISOString()}] Health check passed.
[${new Date().toISOString()}] Queue depth is ${selectedService.queueDepth}.
[${new Date().toISOString()}] Active connections: ${selectedService.connections}
`}
          </pre>

          {/* Actions */}
          <div className="modal-actions">
            <button onClick={() => setSelectedService(null)} className="btn btn-secondary">
              Close
            </button>
            <button className="btn btn-primary">
              View Configuration
            </button>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="dashboard-container">
      {/* Header */}
      <header className="dashboard-header">
        <h1>AgencyOS Services Dashboard</h1>
        
        {/* Filters */}
        <div className="filters">
          <div className="filter-group">
            <select 
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="form-select"
            >
              <option value="all">All Statuses</option>
              <option value="healthy">Healthy</option>
              <option value="degraded">Degraded</option>
              <option value="unhealthy">Unhealthy</option>
            </select>
          </div>
          <input 
            type="text" 
            placeholder="Filter by Name, Status, Port..."
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            className="filter-input"
          />
        </div>
      </header>

      {/* Stats Overview */}
      <div className="stats-grid">
        <div className="stat-card success">
          <h3>Total Services</h3>
          <p className="stat-number">{stats.total}</p>
        </div>
        <div className="stat-card info">
          <h3>Healthy</h3>
          <p className="stat-number">{stats.healthyCount}</p>
        </div>
        <div className="stat-card warning">
          <h3>Degraded</h3>
          <p className="stat-number">{stats.degradedCount}</p>
        </div>
        <div className="stat-card error">
          <h3>Unhealthy</h3>
          <p className="stat-number">{stats.unhealthyCount}</p>
        </div>
      </div>

      {/* Services Table */}
      <div className="data-table-container">
        <table className="data-table">
          <thead>
            <tr>
              <th>Service</th>
              <th>Status</th>
              <th>CPU</th>
              <th>Memory</th>
              <th>Queue</th>
              <th>Connections</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filteredServices.length === 0 ? (
              <tr>
                <td colSpan="7" className="no-results">No services found matching your filter.</td>
              </tr>
            ) : (
              filteredServices.map(service => (
                <ServiceRow key={service.id} service={service} />
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Service Details Modal */}
      <ServiceDetailsModal />
    </div>
  );
};

export default ServicesDashboard;
