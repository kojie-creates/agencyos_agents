import React from 'react';
import { supabase } from '../supabaseClient';

function Evidence() {
  const [evidence, setEvidence] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [selectedFile, setSelectedFile] = React.useState(null);
  const [viewingDetails, setViewingDetails] = React.useState(false);

  React.useEffect(() => {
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
    loadEvidence();
  }, []);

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

  if (viewingDetails && selectedFile) {
    return (
      <div className="evidence-viewer">
        <button onClick={handleBack} style={{ marginBottom: '1rem', padding: '.5rem 1rem' }}>← Back to List</button>
        
        <h2>Evidence File Details</h2>
        
        <div style={{ background: '#f8fafc', padding: '1.5rem', borderRadius: '8px', margin: '1rem 0' }}>
          <h3>Evidence Type</h3>
          <p>{selectedFile.evidence_type}</p>
          
          <h3>Action Hash</h3>
          <p style={{ fontFamily: 'monospace', wordBreak: 'break-all' }}>{selectedFile.action_hash || selectedFile.id}</p>
          
          <h3>Status</h3>
          <span style={{ 
            background: selectedFile.status === 'pending' ? '#fef3c7' : (selectedFile.status === 'reviewed' ? '#d1fae5' : '#fee2e2'),
            color: selectedFile.status === 'pending' ? '#92400e' : (selectedFile.status === 'reviewed' ? '#065f46' : '#b91c1c'),
            padding: '.25rem .75rem', borderRadius: '4px', fontSize: '0.875rem' 
          }}>
            {selectedFile.status.toUpperCase()}
          </span>
          
          <h3>Size</h3>
          <p>{(selectedFile.size_bytes / 1024).toFixed(2)} KB</p>
        </div>

        {selectedFile.file_path && (
          <div style={{ background: '#f0fdf4', padding: '1.5rem', borderRadius: '8px', borderLeft: '4px solid #22c55e' }}>
            <h3>File Path</h3>
            <pre style={{ background: '#ecfdf5', padding: '.5rem', borderRadius: '4px', overflow: 'auto' }}>{selectedFile.file_path}</pre>
            
            <div style={{ marginTop: '1rem' }}>
              <a href={selectedFile.file_path} target="_blank" rel="noopener noreferrer" style={{ background: '#22c55e', color: 'white', padding: '.5rem 1rem', borderRadius: '4px', text-decoration: 'none', display: 'inline-block' }}>
                🔗 View File
              </a>
            </div>
          </div>
        )}

        {selectedFile.description && (
          <div style={{ background: '#eff6ff', padding: '1.5rem', borderRadius: '8px', borderLeft: '4px solid #3b82f6' }}>
            <h3>Description</h3>
            <p>{selectedFile.description}</p>
          </div>
        )}

        {selectedFile.checksum && (
          <div style={{ background: '#f5f5f5', padding: '1.5rem', borderRadius: '8px', marginTop: '1rem' }}>
            <h3>Checksum</h3>
            <p style={{ fontFamily: 'monospace', wordBreak: 'break-all' }}>{selectedFile.checksum}</p>
          </div>
        )}

        <div style={{ marginTop: '1.5rem', display: 'flex', gap: '.75rem' }}>
          <button 
            onClick={async () => {
              await supabase.from('evidence_items').update({ status: 'reviewed' }).eq('id', selectedFile.id);
              alert('✅ Evidence marked as reviewed!');
              handleBack();
            }}
            style={{ background: '#10b981', color: 'white', border: 'none', padding: '.75rem 1.5rem', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
          >
            ✅ Review Complete
          </button>
          
          <button 
            onClick={async () => {
              await supabase.from('evidence_items').update({ status: 'rejected' }).eq('id', selectedFile.id);
              alert('❌ Evidence rejected!');
              handleBack();
            }}
            style={{ background: '#ef4444', color: 'white', border: 'none', padding: '.75rem 1.5rem', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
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
        <div style={{ background: '#f8fafc', borderRadius: '8px', overflow: 'hidden' }}>
          <table className="data-table" style={{ width: '100%' }}>
            <thead style={{ background: '#f1f5f9' }}>
              <tr>
                <th>ID</th>
                <th>Type</th>
                <th>Action Hash</th>
                <th>Status</th>
                <th>Size</th>
                <th>Date</th>
                <th style={{ width: '100px' }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {evidence.map((item, idx) => (
                <tr key={idx} onClick={() => handleSelectFile(item.id)} style={{ cursor: 'pointer', padding: '.5rem' }}>
                  <td><code>{item.id}</code></td>
                  <td>{item.evidence_type}</td>
                  <td style={{ fontFamily: 'monospace', wordBreak: 'break-all' }}>{item.action_hash || item.id}</td>
                  <td>
                    <span style={{ 
                      background: item.status === 'pending' ? '#fef3c7' : (item.status === 'reviewed' ? '#d1fae5' : '#fee2e2'),
                      color: item.status === 'pending' ? '#92400e' : (item.status === 'reviewed' ? '#065f46' : '#b91c1c'),
                      padding: '.25rem .5rem', borderRadius: '4px', fontSize: '0.875rem' 
                    }}>
                      {item.status}
                    </span>
                  </td>
                  <td>{(item.size_bytes / 1024).toFixed(2)} KB</td>
                  <td>{new Date(item.created_at || item.submitted_at).toLocaleString()}</td>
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

export default Evidence;
