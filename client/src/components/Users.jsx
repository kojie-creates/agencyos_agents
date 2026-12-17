import React from 'react';
import { supabase } from '../supabaseClient';

function Users() {
  const [users, setUsers] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [showAddForm, setShowAddForm] = React.useState(false);
  const [newUser, setNewUser] = React.useState({ username: '', email: '', role: 'system_actor', department: 'Model Service' });
  const [showDeleteConfirm, setShowDeleteConfirm] = React.useState(null);

  React.useEffect(() => {
    async function loadUsers() {
      try {
        const { data, error } = await supabase.from('users').select('*');
        if (!error && Array.isArray(data)) {
          setUsers(data);
        } else if (error) {
          console.error('Error loading users:', error);
        }
      } catch (err) {
        console.error('Error loading users:', err);
      } finally {
        setLoading(false);
      }
    }
    loadUsers();
  }, []);

  const handleAddUser = async () => {
    try {
      const { error } = await supabase.from('users').insert([{
        username: newUser.username,
        email: newUser.email,
        role: newUser.role,
        department: newUser.department,
        status: 'active'
      }]);
      
      if (!error) {
        alert('✅ User added successfully!');
        setShowAddForm(false);
        setNewUser({ username: '', email: '', role: 'system_actor', department: 'Model Service' });
        loadUsers();
      } else {
        alert('❌ Error adding user: ' + error.message);
      }
    } catch (err) {
      alert('Error: ' + err.message);
    }
  };

  const handleDeleteUser = async (userId, shouldDelete) => {
    if (!shouldDelete) return;

    try {
      const { error } = await supabase.from('users').delete().eq('id', userId);
      if (!error) {
        alert('✅ User deleted!');
        loadUsers();
      } else {
        alert('❌ Error deleting user: ' + error.message);
      }
    } catch (err) {
      alert('Error: ' + err.message);
    }
  };

  return (
    <div className="user-management">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <h2>User Management</h2>
        <button 
          onClick={() => setShowAddForm(true)}
          style={{ background: '#3b82f6', color: 'white', border: 'none', padding: '.5rem 1rem', borderRadius: '4px', cursor: 'pointer' }}
        >
          ➕ Add User
        </button>
      </div>

      {showAddForm && (
        <div style={{ background: '#eff6ff', padding: '1.5rem', borderRadius: '8px', marginBottom: '1rem' }}>
          <h3>Add New User</h3>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '0.75rem', marginTop: '1rem' }}>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem' }}>Username</label>
              <input 
                type="text" 
                placeholder="e.g., bio.qwen-byte" 
                value={newUser.username}
                onChange={(e) => setNewUser({...newUser, username: e.target.value})}
                style={{ width: '100%', padding: '.5rem', borderRadius: '4px', border: '1px solid #ccc' }}
              />
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem' }}>Email</label>
              <input 
                type="email" 
                placeholder="e.g., bio.qwen-byte@agencyos.com" 
                value={newUser.email}
                onChange={(e) => setNewUser({...newUser, email: e.target.value})}
                style={{ width: '100%', padding: '.5rem', borderRadius: '4px', border: '1px solid #ccc' }}
              />
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem' }}>Role</label>
              <select 
                value={newUser.role}
                onChange={(e) => setNewUser({...newUser, role: e.target.value})}
                style={{ width: '100%', padding: '.5rem', borderRadius: '4px', border: '1px solid #ccc' }}
              >
                <option value="system_actor">system_actor</option>
                <option value="admin">admin</option>
                <option value="operator">operator</option>
              </select>
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem' }}>Department</label>
              <input 
                type="text" 
                placeholder="e.g., Model Service" 
                value={newUser.department}
                onChange={(e) => setNewUser({...newUser, department: e.target.value})}
                style={{ width: '100%', padding: '.5rem', borderRadius: '4px', border: '1px solid #ccc' }}
              />
            </div>
          </div>
          <div style={{ marginTop: '1rem', display: 'flex', gap: '.75rem' }}>
            <button 
              onClick={handleAddUser}
              style={{ background: '#10b981', color: 'white', border: 'none', padding: '.5rem 1rem', borderRadius: '4px', cursor: 'pointer' }}
            >
              ✅ Add User
            </button>
            <button 
              onClick={() => setShowAddForm(false)}
              style={{ background: '#6b7280', color: 'white', border: 'none', padding: '.5rem 1rem', borderRadius: '4px', cursor: 'pointer' }}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {showDeleteConfirm && (() => {
        const user = users.find(u => u.id === showDeleteConfirm);
        return (
          <div style={{ 
            background: '#fef2f2', 
            border: '1px solid #ef4444', 
            borderRadius: '8px', 
            padding: '1.5rem',
            margin: '1rem 0' 
          }}>
            <h3>Confirm Delete</h3>
            <p>Are you sure you want to delete user <code>{user?.username || showDeleteConfirm}</code>?</p>
            <div style={{ marginTop: '1rem', display: 'flex', gap: '.75rem' }}>
              <button 
                onClick={() => handleDeleteUser(showDeleteConfirm, true)}
                style={{ background: '#dc2626', color: 'white', border: 'none', padding: '.5rem 1rem', borderRadius: '4px', cursor: 'pointer' }}
              >
                ✅ Yes, Delete
              </button>
              <button 
                onClick={() => setShowDeleteConfirm(null)}
                style={{ background: '#6b7280', color: 'white', border: 'none', padding: '.5rem 1rem', borderRadius: '4px', cursor: 'pointer' }}
              >
                ❌ Cancel
              </button>
            </div>
          </div>
        );
      })()}

      {loading ? (
        <p>Loading users...</p>
      ) : users.length === 0 ? (
        <p>No users found in the database.</p>
      ) : (
        <div style={{ background: '#f8fafc', borderRadius: '8px', overflow: 'hidden' }}>
          <table className="data-table" style={{ width: '100%' }}>
            <thead style={{ background: '#f1f5f9' }}>
              <tr>
                <th>Username</th>
                <th>Email</th>
                <th>Role</th>
                <th>Department</th>
                <th>Status</th>
                <th style={{ width: '120px' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((user, idx) => (
                <tr key={idx}>
                  <td><code>{user.username || user.id}</code></td>
                  <td>{user.email}</td>
                  <td>
                    <span style={{ background: user.role === 'admin' ? '#fee2e2' : '#d1fae5', padding: '.25rem .5rem', borderRadius: '4px', fontSize: '0.875rem' }}>
                      {user.role}
                    </span>
                  </td>
                  <td>{user.department}</td>
                  <td>
                    <span style={{ 
                      background: user.status === 'active' ? '#d1fae5' : '#fee2e2',
                      color: user.status === 'active' ? '#065f46' : '#b91c1c',
                      padding: '.25rem .5rem', borderRadius: '4px', fontSize: '0.875rem' 
                    }}>
                      {user.status}
                    </span>
                  </td>
              <td>
                <button 
                  onClick={() => setShowDeleteConfirm(user.id)}
                  style={{ background: '#ef4444', color: 'white', border: 'none', padding: '.25rem .5rem', borderRadius: '4px', cursor: 'pointer' }}
                    >
                      🗑️ Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default Users;
