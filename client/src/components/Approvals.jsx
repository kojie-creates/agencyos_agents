import React, { useEffect, useState, useMemo } from 'react';
import { supabase } from '../supabaseClient';

export default function Approvals() {
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [sortConfig, setSortConfig] = useState({ key: 'submitted_at', direction: 'desc' });

  async function loadRequests() {
    try {
      const { data, error } = await supabase.from('pending_requests').select('*');
      if (!error && Array.isArray(data)) {
        setRequests(data);
      }
    } catch (err) {
      console.error('Error loading requests:', err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadRequests();
  }, []);

  // Handle sort clicks - toggle between asc and desc
  const handleSort = (key) => {
    let direction = sortConfig.direction;
    
    if (sortConfig.key === key) {
      // Same column clicked - toggle direction
      if (direction === 'asc') {
        direction = 'desc';
      } else {
        direction = 'asc';
      }
    } else {
      // Different column - start with asc
      direction = 'asc';
    }
    
    setSortConfig({ key, direction });
  };

  // Use useMemo to sort requests on every render when sortConfig or requests change
  const sortedRequests = useMemo(() => {
    if (!sortConfig.key) return requests;
    
    return [...requests].sort((a, b) => {
      let aKey = sortConfig.key === 'submitted_at' ? 'submitted_at' : sortConfig.key;
      let aValue = a[aKey] || a[sortConfig.key] || '';
      let bValue = b[aKey] || b[sortConfig.key] || '';
      
      if (aValue === null) aValue = '';
      if (bValue === null) bValue = '';
      
      if (typeof aValue === 'string') {
        return sortConfig.direction === 'asc' 
          ? aValue.localeCompare(bValue) 
          : bValue.localeCompare(aValue);
      } else {
        return sortConfig.direction === 'asc' 
          ? aValue - bValue 
          : bValue - aValue;
      }
    });
  }, [requests, sortConfig]);

  const displayRequests = sortedRequests;

  // Normalize status for display
  const getUserStatus = (status) => {
    if (!status) return 'pending';
    const normalized = status.replace(/_/g, '-');
    const displayStatus = ['pending', 'approved', 'rejected'].includes(normalized)
      ? normalized
      : status;
    return displayStatus;
  };

  // Risk level colors
  const getRiskColor = (level) => {
    if (!level) return 'medium';
    const numLevel = parseInt(level);
    if (numLevel >= 8) return 'high';
    if (numLevel >= 5) return 'medium';
    return 'low';
  };

  return (
    <div className="request-management">
      <h2>Pending Requests</h2>
      <p>{requests.length} items pending review</p>
      <button onClick={loadRequests} className="btn-refresh">🔄 Refresh</button>
      
      <table className="agencyos-table">
        <thead>
          <tr>
            <th onClick={() => handleSort('id')} style={{ cursor: 'pointer', width: '60px' }}>ID {sortConfig.key === 'id' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('request_type')} style={{ cursor: 'pointer' }}>Request Type {sortConfig.key === 'request_type' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('action_hash')} style={{ cursor: 'pointer', width: '100px' }}>Action Hash {sortConfig.key === 'action_hash' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('actor_id')} style={{ cursor: 'pointer' }}>Actor ID {sortConfig.key === 'actor_id' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('scope_resource')} style={{ cursor: 'pointer', width: '120px' }}>Scope Resource {sortConfig.key === 'scope_resource' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('scope_env')} style={{ cursor: 'pointer', width: '100px' }}>Scope Env {sortConfig.key === 'scope_env' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('risk_level')} style={{ cursor: 'pointer' }}>Risk Level {sortConfig.key === 'risk_level' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('status')} style={{ cursor: 'pointer' }}>Status {sortConfig.key === 'status' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('submitted_at')} style={{ cursor: 'pointer', width: '100px' }}>Submitted At {sortConfig.key === 'submitted_at' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th>Description</th>
          </tr>
        </thead>
        <tbody>
          {loading ? (
            <tr><td colSpan="10" style={{ padding: '.75rem', textAlign: 'center' }}>Loading requests...</td></tr>
          ) : displayRequests.length === 0 ? (
            <tr><td colSpan="10" style={{ padding: '.75rem', textAlign: 'center' }}>No pending requests.</td></tr>
          ) : displayRequests.map(request => (
            <tr key={request.id}>
              <td className="id-cell">{request.id}</td>
              <td>{request.request_type || 'N/A'}</td>
              <td className="hash">{request.action_hash || 'N/A'}</td>
              <td>{request.actor_id || 'N/A'}</td>
              <td>{request.scope?.resource || 'N/A'}</td>
              <td>{request.scope?.environment || 'N/A'}</td>
              <td style={{ textAlign: 'center' }}>
                <span className={`risk risk-${getRiskColor(request.risk_level)}`}>
                  {request.risk_level || 3}
                </span>
              </td>
              <td style={{ textAlign: 'center' }}>
                <span className={`status status-${getUserStatus(request.status)}`}>
                  {getUserStatus(request.status)}
                </span>
              </td>
              <td className="hash">{request.submitted_at || 'N/A'}</td>
              <td>{request.description || ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
