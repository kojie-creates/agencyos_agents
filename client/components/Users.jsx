import React from 'react';
import { supabase } from '../supabaseClient';

function Users() {
  const [users, setUsers] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [showAddForm, setShowAddForm] = React.useState(false);
  const [editUser, setEditUser] = React.useState(null);
  const [newUser, setNewUser] = React.useState({ username: '', email: '', role: 'system_actor', department: 'Model Service' });
  const [saving, setSaving] = React.useState(false);
  const [errors, setErrors] = React.useState({});

  // Fetch users whenever the component mounts or when showAddForm changes
  React.useEffect(() => {
    async function loadUsers() {
      try {
        const { data, error } = await supabase.from('users').select('*');
        
        if (!error && Array.isArray(data)) {
          setUsers(data);
        } else if (error) {
          console.error('Error loading users:', error);
          alert(`Failed to load users: ${error.message}`);
        }
      } catch (err) {
        console.error('Error loading users:', err);
        alert(`Unexpected error: ${err.message}`);
      } finally {
        setLoading(false);
      }
    }

    // Initial load
    loadUsers();
  }, []);

  const validateForm = () => {
    const newErrors = {};
    
    if (!newUser.username || newUser.username.trim().length < 3) {
      newErrors.username = 'Username must be at least 3 characters';
    } 
    // In add mode: check for duplicate username (not in edit mode)
    else if (showAddForm && !editUser) {
      if (users.some(u => u.username && u.username.toLowerCase() === newUser.username.toLowerCase())) {
        newErrors.username = 'Username already exists';
      }
    }

    if (!newUser.email || !/\S+@\S+\.\S+/.test(newUser.email)) {
      newErrors.email = 'Please enter a valid email address';
    } 
    // In add mode: check for duplicate email (not in edit mode)
    else if (showAddForm && !editUser) {
      if (users.some(u => u.email && u.email.toLowerCase() === newUser.email.toLowerCase())) {
        newErrors.email = 'Email already exists';
      }
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleAddUser = async () => {
    if (!validateForm()) {
      alert('Please fix the form errors above');
      return;
    }

    setSaving(true);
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
        setErrors({});
        loadUsers();
      } else {
        // Show more detailed Supabase error
        if (error.details) {
          alert('❌ Failed to add user:\n\n' + error.message + '\n\nDetails:\n' + error.details);
        } else if (error.code === 'PGRST301') { // RLS policy error
          alert('❌ Cannot add user: Row Level Security policy prevents this operation. Please check Supabase RLS policies.');
        } else {
          alert('❌ Error: ' + error.message);
        }
      }
    } catch (err) {
      // Detailed error handling
      if (err.code === 'PGRST301') { // RLS policy error
        alert('❌ Cannot add user: Row Level Security policy prevents this operation. Please check Supabase RLS policies.');
      } else {
        alert('❌ Error adding user:\n\n' + err.message);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleEditClick = async (userItem) => {
    try {
      setShowAddForm(true);
      setEditUser(userItem);
      
      // Pre-fill form with existing user data
      const userData = userItem.username ? { username: userItem.username } : {};
      const emailData = userItem.email ? { email: userItem.email } : {};
      const roleData = userItem.role ? { role: userItem.role } : {};
      const deptData = userItem.department ? { department: userItem.department } : {};

      setNewUser({ 
        username: userData.username || '',
        email: emailData.email || '',
        role: roleData.role || 'system_actor',
        department: deptData.department || 'Model Service'
      });
    } catch (err) {
      console.error('Error preparing edit form:', err);
      setShowAddForm(false);
    }
  };

  const handleSaveEdit = async () => {
    if (!validateForm()) {
      alert('Please fix the form errors above');
      return;
    }

    setSaving(true);
    try {
      const { error } = await supabase.from('users').update({
        username: newUser.username,
        email: newUser.email,
        role: newUser.role,
        department: newUser.department
      }).eq('id', editUser.id);

      if (!error) {
        alert('✅ User updated successfully!');
        setShowAddForm(false);
        setEditUser(null);
        setNewUser({ username: '', email: '', role: 'system_actor', department: 'Model Service' });
        setErrors({});
        loadUsers();
      } else {
        // Show detailed Supabase error for updates
        if (error.details) {
          alert('❌ Failed to update user:\n\n' + error.message + '\n\nDetails:\n' + error.details);
        } else if (error.code === 'PGRST301') { // RLS policy error
          alert('❌ Cannot update user: Row Level Security policy prevents this operation. Please check Supabase RLS policies.');
        } else {
          alert('❌ Error: ' + error.message);
        }
      }
    } catch (err) {
      // Handle unexpected errors with RLS checks
      if (err.code === 'PGRST301') {
        alert('❌ Cannot update user: Row Level Security policy prevents this operation. Please check Supabase RLS policies.');
      } else {
        alert('❌ Error updating user:\n\n' + err.message);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteUser = async (userId, userName) => {
    if (!confirm(`Are you sure you want to delete user "${userName}"? This action cannot be undone.`)) {
      return;
    }

    try {
      const { error } = await supabase.from('users').delete().eq('id', userId);

      if (!error) {
        alert('✅ User deleted!');
        loadUsers();
      } else {
        // Show detailed Supabase error for deletes
        if (error.details) {
          alert('❌ Failed to delete user:\n\n' + error.message + '\n\nDetails:\n' + error.details);
        } else if (error.code === 'PGRST301') { // RLS policy error
          alert('❌ Cannot delete user: Row Level Security policy prevents this operation.');
        } else {
          alert('❌ Error deleting user: ' + error.message);
        }
      }
    } catch (err) {
      // Handle unexpected errors with RLS checks
      if (err.code === 'PGRST301') {
        alert('❌ Cannot delete user: Row Level Security policy prevents this operation.');
      } else {
        alert('❌ Error deleting user:\n\n' + err.message);
      }
    }
  };

  const handleToggleStatus = async (userId, currentStatus) => {
    try {
      const newStatus = currentStatus === 'active' ? 'inactive' : 'active';
      const { error } = await supabase.from('users').update({ status: newStatus }).eq('id', userId);

      if (!error) {
        alert(`✅ User status changed to ${newStatus}`);
        loadUsers();
      } else {
        // Show detailed Supabase error for status updates
        if (error.details) {
          alert('❌ Failed to change status:\n\n' + error.message + '\n\nDetails:\n' + error.details);
        } else if (error.code === 'PGRST301') { // RLS policy error
          alert('❌ Cannot change user status: Row Level Security policy prevents this operation.');
        } else {
          alert('❌ Error updating status: ' + error.message);
        }
      }
    } catch (err) {
      // Handle unexpected errors with RLS checks
      if (err.code === 'PGRST301') {
        alert('❌ Cannot change user status: Row Level Security policy prevents this operation.');
      } else {
        alert('❌ Error changing status:\n\n' + err.message);
      }
    }
  };

  const handleCancel = () => {
    setShowAddForm(false);
    setEditUser(null);
    setNewUser({ username: '', email: '', role: 'system_actor', department: 'Model Service' });
    setErrors({});
  };

  // Determine if we're in add mode or edit mode
  const isEditMode = !!editUser;
  const currentFormData = isEditMode ? newUser : { ...newUser, status: 'active' };

  return (
    <div className="user-management">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <h2>User Management</h2>
        <button 
          onClick={() => { setShowAddForm(true); setEditUser(null); }}
          disabled={saving}
          style={{ 
            background: '#3b82f6', 
            color: 'white', 
            border: 'none', 
            padding: '.5rem 1rem', 
            borderRadius: '4px', 
            cursor: saving ? 'not-allowed' : 'pointer',
            opacity: saving ? 0.6 : 1
          }}
        >
          ➕ Add User
        </button>
      </div>

      {showAddForm && (
        <div style={{ background: '#eff6ff', padding: '1.5rem', borderRadius: '8px', marginBottom: '1rem' }}>
          <h3>{isEditMode ? 'Edit User' : 'Add New User'}</h3>
          
          {errors.username && <p style={{ color: '#ef4444', fontSize: '0.875rem', marginTop: '.25rem' }}>{errors.username}</p>}
          {errors.email && <p style={{ color: '#ef4444', fontSize: '0.875rem', marginTop: '.25rem' }}>{errors.email}</p>}
          
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '0.75rem', marginTop: '1rem' }}>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem', fontWeight: 500 }}>Username</label>
              <input 
                type="text" 
                placeholder={isEditMode ? 'e.g., bio.qwen-byte' : 'e.g., bio.qwen-byte'}
                value={newUser.username}
                onChange={(e) => setNewUser({...newUser, username: e.target.value})}
                disabled={!isEditMode}
                style={{ 
                  width: '100%', 
                  padding: '.5rem', 
                  borderRadius: '4px', 
                  border: isEditMode && errors.username ? '2px solid #ef4444' : (newUser.username || editUser?.username ? '1px solid #ccc' : '2px solid #ef4444'),
                  opacity: !isEditMode ? 0.6 : 1 
                }}
              />
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem', fontWeight: 500 }}>Email</label>
              <input 
                type="email" 
                placeholder={isEditMode ? 'e.g., bio.qwen-byte@agencyos.com' : 'e.g., bio.qwen-byte@agencyos.com'}
                value={newUser.email}
                onChange={(e) => setNewUser({...newUser, email: e.target.value})}
                disabled={!isEditMode}
                style={{ 
                  width: '100%', 
                  padding: '.5rem', 
                  borderRadius: '4px', 
                  border: isEditMode && errors.email ? '2px solid #ef4444' : (newUser.email || editUser?.email ? '1px solid #ccc' : '2px solid #ef4444'),
                  opacity: !isEditMode ? 0.6 : 1 
                }}
              />
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem', fontWeight: 500 }}>Role</label>
              <select 
                value={newUser.role}
                onChange={(e) => setNewUser({...newUser, role: e.target.value})}
                disabled={!isEditMode}
                style={{ width: '100%', padding: '.5rem', borderRadius: '4px', border: '1px solid #ccc' }}
              >
                <option value="system_actor">System Actor</option>
                <option value="admin">Admin</option>
                <option value="operator">Operator</option>
              </select>
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: '.25rem', fontWeight: 500 }}>Department</label>
              <input 
                type="text" 
                placeholder={isEditMode ? newUser.department || editUser?.department : 'e.g., Model Service'}
                value={newUser.department}
                onChange={(e) => setNewUser({...newUser, department: e.target.value})}
                disabled={!isEditMode}
                style={{ width: '100%', padding: '.5rem', borderRadius: '4px', border: '1px solid #ccc' }}
              />
            </div>
          </div>

          {isEditMode && (
            <div style={{ marginTop: '1.25rem' }}>
              <label style={{ display: 'block', marginBottom: '.25rem', fontWeight: 500 }}>Status</label>
              <select 
                value={currentFormData.status}
                onChange={(e) => setNewUser({...newUser, status: e.target.value})}
                disabled={!isEditMode}
                style={{ width: '100%', padding: '.5rem', borderRadius: '4px', border: '1px solid #ccc' }}
              >
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
            </div>
          )}

          <div style={{ marginTop: '1.25rem', display: 'flex', gap: '.75rem' }}>
            {isEditMode ? (
              <button 
                onClick={handleSaveEdit}
                disabled={saving}
                style={{ background: saving ? '#9ca3af' : '#10b981', color: 'white', border: 'none', padding: '.6rem 1.2rem', borderRadius: '4px', cursor: saving ? 'not-allowed' : 'pointer', fontWeight: 500 }}
              >
                {saving ? '⏳ Saving...' : '✅ Save Changes'}
              </button>
            ) : (
              <button 
                onClick={handleAddUser}
                disabled={saving}
                style={{ background: saving ? '#9ca3af' : '#10b981', color: 'white', border: 'none', padding: '.6rem 1.2rem', borderRadius: '4px', cursor: saving ? 'not-allowed' : 'pointer', fontWeight: 500 }}
              >
                {saving ? '⏳ Saving...' : '✅ Add User'}
              </button>
            )}
            <button 
              onClick={handleCancel}
              disabled={saving}
              style={{ background: saving ? '#9ca3af' : '#6b7280', color: 'white', border: 'none', padding: '.6rem 1.2rem', borderRadius: '4px', cursor: saving ? 'not-allowed' : 'pointer', fontWeight: 500 }}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <p style={{ textAlign: 'center', padding: '2rem', color: '#6b7280' }}>Loading users...</p>
      ) : users.length === 0 ? (
        <p style={{ textAlign: 'center', padding: '2rem', color: '#6b7280' }}>No users found. Click "Add User" to create your first account.</p>
      ) : (
        <div style={{ background: '#f8fafc', borderRadius: '8px', overflow: 'hidden' }}>
          <table className="data-table" style={{ width: '100%' }}>
            <thead style={{ background: '#f1f5f9', fontSize: '0.75rem', letterSpacing: '0.05em' }}>
              <tr>
                <th style={{ textAlign: 'left' }}>Username</th>
                <th>Email</th>
                <th>Role</th>
                <th>Department</th>
                <th>Status</th>
                <th style={{ width: '120px', textAlign: 'center' }}>Actions</th>
              </tr>
            </thead>
            <tbody style={{ fontSize: '0.875rem' }}>
              {users.map((userItem, idx) => (
                <tr 
                  key={idx} 
                  onClick={() => handleEditClick(userItem)} 
                  style={{ 
                    cursor: 'pointer', 
                    padding: '.5rem', 
                    transition: 'background 0.2s', 
                    borderBottom: '1px solid #e5e7eb',
                    opacity: saving ? 0.6 : 1
                  }}
                >
                  <td style={{ fontFamily: 'monospace', wordBreak: 'break-all' }}>{userItem.username || userItem.id}</td>
                  <td>{userItem.email || '-'}</td>
                  <td>
                    <span style={{ 
                      background: userItem.role === 'admin' ? '#fee2e2' : '#d1fae5',
                      color: userItem.role === 'admin' ? '#b91c1c' : '#065f46',
                      padding: '.3rem .6rem', borderRadius: '4px', fontSize: '0.75rem' 
                    }}>
                      {userItem.role}
                    </span>
                  </td>
                  <td>{userItem.department || '-'}</td>
                  <td>
                    <span style={{ 
                      background: userItem.status === 'active' ? '#d1fae5' : '#fee2e2',
                      color: userItem.status === 'active' ? '#065f46' : '#b91c1c',
                      padding: '.3rem .6rem', borderRadius: '4px', fontSize: '0.75rem' 
                    }}>
                      {userItem.status}
                    </span>
                  </td>
                  <td style={{ textAlign: 'center' }}>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '.25rem' }}>
                      <button 
                        onClick={(e) => { e.stopPropagation(); handleToggleStatus(userItem.id, userItem.status); }}
                        disabled={saving}
                        title={`Toggle user status (currently ${userItem.status})`}
                        style={{ background: userItem.status === 'active' ? '#fef3c7' : '#d1fae5', color: userItem.status === 'active' ? '#92400e' : '#065f46', border: 'none', padding: '.3rem .5rem', borderRadius: '4px', cursor: saving ? 'not-allowed' : 'pointer', fontSize: '0.75rem', fontWeight: 500 }}
                      >
                        {userItem.status === 'active' ? '⏸️ Inactivate' : '▶️ Activate'}
                      </button>
                      <button 
                        onClick={(e) => { e.stopPropagation(); handleDeleteUser(userItem.id, userItem.username || userItem.id); }}
                        disabled={saving}
                        title="Delete this user"
                        style={{ background: '#fee2e2', color: '#b91c1c', border: 'none', padding: '.3rem .5rem', borderRadius: '4px', cursor: saving ? 'not-allowed' : 'pointer', fontSize: '0.75rem' }}
                      >
                        🗑️ Delete
                      </button>
                    </div>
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
