import React from 'react';
import { supabase } from '../supabaseClient';

function Approvals() {
  const [requests, setRequests] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [selectedRequest, setSelectedRequest] = React.useState(null);
  const [viewingDetails, setViewingDetails] = React.useState(false);

  React.useEffect(() => {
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
    loadRequests();
  }, []);

  const handleSelectRequest = async (reqId) => {
    try {
      const { data, error } = await supabase.from('pending_requests').select('*').eq('id', reqId).single();
      if (!error && data) {
        setSelectedRequest(data);
        setViewingDetails(true);
      }
    } catch (err) {
      console.error('Error loading request:', err);
    }
  };

  const handleBack = () => {
    setViewingDetails(false);
    setSelectedRequest(null);
  };

  if (viewingDetails && selectedRequest) {
    return (
      <div className="request-detail">
        <button onClick={handleBack} style={{ marginBottom: '1rem', padding: '.5rem 1rem' }}>← Back to Queue</button>
        
        <h2>Request Details</h2>
        
        <div style={{ background: '#f8fafc', padding: '1.5rem', borderRadius: '8px', margin: '1rem 0' }}>
          <h3>Action Hash</h3>
          <p style={{ fontFamily: 'monospace', background: '#e2e8f0', padding: '.5rem', wordBreak: 'break-all' }}>{selectedRequest.action_hash}</p>
          
          <h3>Type</h3>
          <p>{selectedRequest.request_type}</p>
          
          <h3>Status</h3>
          <span style={{ 
            background: selectedRequest.status === 'pending' ? '#f59e0b' : (selectedRequest.status === 'approved' ? '#10b981' : '#ef4444'),
            color: 'white', padding: '.25rem .75rem', borderRadius: '4px', fontSize: '0.875rem' 
          }}>{selectedRequest.status.toUpperCase()}</span>
          
          <h3>Risk Level</h3>
          <p>{selectedRequest.risk_level}</p>
        </div>

        {selectedRequest.description && (
          <div style={{ background: '#fef2f2', padding: '1.5rem', borderRadius: '8px', borderLeft: '4px solid #ef4444' }}>
            <h3>Description</h3>
            <p>{selectedRequest.description}</p>
          </div>
        )}

        <div style={{ marginTop: '1.5rem', display: 'flex', gap: '0.75rem' }}>
          <button 
            onClick={async () => {
              await supabase.from('pending_requests').update({ status: 'approved' }).eq('id', selectedRequest.id);
              alert('✅ Request approved!');
              handleBack();
            }}
            style={{ background: '#10b981', color: 'white', border: 'none', padding: '.75rem 1.5rem', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
          >
            ✅ Approve Request
          </button>
          
          <button 
            onClick={async () => {
              await supabase.from('pending_requests').update({ status: 'rejected' }).eq('id', selectedRequest.id);
              alert('❌ Request rejected!');
              handleBack();
            }}
            style={{ background: '#ef4444', color: 'white', border: 'none', padding: '.75rem 1.5rem', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
          >
            ❌ Reject Request
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="request-detail">
      <h2>Pending Approvals Queue</h2>
      
      {loading ? (
        <p>Loading pending requests...</p>
      ) : requests.length === 0 ? (
        <p>No pending requests. All requests have been approved or rejected.</p>
      ) : (
        <div style={{ background: '#f8fafc', borderRadius: '8px', overflow: 'hidden' }}>
          <table className="data-table" style={{ width: '100%' }}>
            <thead style={{ background: '#f1f5f9' }}>
              <tr>
                <th>ID</th>
                <th>Action Hash</th>
                <th>Type</th>
                <th>Status</th>
                <th>Risk Level</th>
                <th>Submitted At</th>
                <th style={{ width: '100px' }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((req, idx) => (
                <tr key={idx} onClick={() => handleSelectRequest(req.id)} style={{ cursor: 'pointer', padding: '.5rem' }}>
                  <td><code>{req.id}</code></td>
                  <td style={{ fontFamily: 'monospace', wordBreak: 'break-all' }}>{req.action_hash || req.id}</td>
                  <td>{req.request_type}</td>
                  <td>
                    <span style={{ 
                      background: req.status === 'pending' ? '#fef3c7' : (req.status === 'approved' ? '#d1fae5' : '#fee2e2'),
                      color: req.status === 'pending' ? '#92400e' : (req.status === 'approved' ? '#065f46' : '#b91c1c'),
                      padding: '.25rem .5rem', borderRadius: '4px', fontSize: '0.875rem' 
                    }}>
                      {req.status}
                    </span>
                  </td>
                  <td>{req.risk_level}</td>
                  <td>{new Date(req.submitted_at).toLocaleString()}</td>
                  <td>👁️</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default Approvals;
