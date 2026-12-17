import React from 'react';
import { supabase } from '../supabaseClient';

function Evidence() {
  const [evidence, setEvidence] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [selectedFile, setSelectedFile] = React.useState(null);
  const [viewingDetails, setViewingDetails] = React.useState(false);

  // Sort configuration state
  const [sortConfig, setSortConfig] = React.useState({ key: 'created_at', direction: 'desc' });

  async function loadEvidence() {
    try {
      const { data, error } = await supabase.from('evidence_items').select('*');
      if (!error && Array.isArray(data)) {
        setEvidence(data);
      }
    } catch (err) {
      console.error('Error loading evidence:', err);
    } finally {
      setLoading(false);
    }
  }

  React.useEffect(() => {
    loadEvidence();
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
    
    // Update state immediately so useMemo can recalculate sorted data
    setSortConfig({ key, direction });
  };

  // Sort data function - memoized to avoid re-creating on every render
  const displayData = React.useMemo(() => {
    if (!sortConfig.key || evidence.length === 0) return evidence;
    
    return [...evidence].sort((a, b) => {
      let key = sortConfig.key || 'id';
      let aValue = a[key] || '';
      let bValue = b[key] || '';
      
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
  }, [evidence, sortConfig]);

  const handleSelectFile = async (evidenceId) => {
    try {
      const { data, error } = await supabase.from('evidence_items').select('*').eq('id', evidenceId).single();
      if (!error && data) {
        setSelectedFile(data);
        setViewingDetails(true);
      }
    } catch (err) {
      console.error('Error loading evidence:', err);
    }
  };

  const handleBack = () => {
    setViewingDetails(false);
    setSelectedFile(null);
  };

// Normalize status for display
const getUserStatus = (status) => {
  if (!status) return 'pending';
  const normalized = status.replace(/_/g, '-');
  const displayStatus = ['pending', 'approved', 'rejected'].includes(normalized)
    ? normalized
    : status;
  return displayStatus;
};

  if (viewingDetails && selectedFile) {
    return (
      <div className="evidence-viewer">
        <button onClick={handleBack} className="btn-secondary">← Back to List</button>
        
        <h2>Evidence File Details</h2>
        
        <div className="detail-card">
          <h3>Evidence Type</h3>
          <p>{selectedFile.evidence_type}</p>
          
          <h3>Action Hash</h3>
          <pre className="hash">{selectedFile.action_hash || selectedFile.id}</pre>
          
          <h3>Status</h3>
          <span className={`status status-${getUserStatus(selectedFile.status)}`}>
            {getUserStatus(selectedFile.status)}
          </span>
          
          <h3>Size</h3>
          <p>{(selectedFile.size_bytes / 1024).toFixed(2)} KB</p>
        </div>

        {selectedFile.file_path && (
          <div className="info-box info-success">
            <h3>File Path</h3>
            <pre className="hash">{selectedFile.file_path}</pre>
            
            <div style={{ marginTop: '1rem' }}>
              <a href={selectedFile.file_path} target="_blank" rel="noopener noreferrer">
                View File →
              </a>
            </div>
          </div>
        )}

        {selectedFile.description && (
          <div className="info-box info-info">
            <h3>Description</h3>
            <p>{selectedFile.description}</p>
          </div>
        )}

        {selectedFile.checksum && (
          <div className="info-box info-muted">
            <h3>Checksum</h3>
            <pre className="hash">{selectedFile.checksum}</pre>
          </div>
        )}

        <div style={{ marginTop: '1.5rem', display: 'flex', gap: '.75rem' }}>
          <button 
            onClick={async () => {
              await supabase.from('evidence_items').update({ status: 'reviewed' }).eq('id', selectedFile.id);
              alert('✅ Evidence marked as reviewed!');
              handleBack();
            }}
            className="btn-success"
          >
            ✅ Review Complete
          </button>
          
          <button 
            onClick={async () => {
              await supabase.from('evidence_items').update({ status: 'rejected' }).eq('id', selectedFile.id);
              alert('❌ Evidence rejected!');
              handleBack();
            }}
            className="btn-danger"
          >
            ❌ Reject Evidence
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="evidence-viewer">
      <h2>Evidence Files</h2>
      
      {loading ? (
        <p>Loading evidence files...</p>
      ) : evidence.length === 0 ? (
        <p>No evidence files found.</p>
      ) : (
        <div className="table-wrapper">
          <table className="agencyos-table">
            <thead>
              <tr>
                <th onClick={() => handleSort('id')} style={{ cursor: 'pointer' }}>ID {sortConfig.key === 'id' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
                <th onClick={() => handleSort('evidence_type')} style={{ cursor: 'pointer' }}>Type {sortConfig.key === 'evidence_type' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
                <th onClick={() => handleSort('action_hash')} style={{ cursor: 'pointer' }}>Action Hash {sortConfig.key === 'action_hash' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
                <th onClick={() => handleSort('status')} style={{ cursor: 'pointer' }}>Status {sortConfig.key === 'status' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
                <th onClick={() => handleSort('size_bytes')} style={{ cursor: 'pointer' }}>Size {sortConfig.key === 'size_bytes' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
                <th onClick={() => handleSort('created_at') || handleSort('submitted_at')} style={{ cursor: 'pointer', width: '100px' }}>Date {sortConfig.key === 'created_at' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {displayData.map((item, idx) => (
                <tr key={item.id} onClick={() => handleSelectFile(item.id)}>
                  <td className="id-cell">{item.id}</td>
                  <td>{item.evidence_type}</td>
                  <td className="hash">{item.action_hash || item.id}</td>
                  <td>
                    <span className={`status status-${getUserStatus(item.status)}`}>
                      {getUserStatus(item.status)}
                    </span>
                  </td>
                  <td>{(item.size_bytes / 1024).toFixed(2)} KB</td>
                  <td>{new Date(item.created_at || item.submitted_at).toLocaleString()}</td>
                  <td><span className="btn-view">View</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default Evidence;
