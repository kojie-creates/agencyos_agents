import React, { useEffect, useState, useMemo } from 'react';
import { supabase } from '../supabaseClient';

export default function Users() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [modalType, setModalType] = useState(null); // 'add' or 'edit'
  const [editingUser, setEditingUser] = useState(null);
  const [formData, setFormData] = useState({ username: '', email: '', role: 'user', department: 'General', status: 'active' });
  const [sortConfig, setSortConfig] = useState({ key: null, direction: 'asc' });

  useEffect(() => {
    async function loadUsers() {
      try {
        const { data, error } = await supabase.from('users').select('*');
        if (!error && Array.isArray(data)) {
          setUsers(data);
        } else if (error) {
          console.error('Supabase error:', error);
        }
      } catch (err) {
        console.error('Error loading users:', err);
      } finally {
        setLoading(false);
      }
    }
    loadUsers();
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

// Use useMemo to sort users on every render when sortConfig or users change
const sortedUsers = useMemo(() => {
  if (!sortConfig.key || users.length === 0) return users;
  
  return [...users].sort((a, b) => {
    let aKey = sortConfig.key === 'created_at' ? 'created_at' : sortConfig.key;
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
}, [users, sortConfig]);

const displayUsers = sortedUsers;

  // Helper to get current form data including id for updates
  const getFormData = () => ({ ...formData, id: editingUser?.id });

  async function handleAddUser() {
    try {
      console.log('Adding new user:', formData);
      const { data, error } = await supabase.from('users').insert([formData]);
      if (error) console.error('Insert error:', error);
      if (!error && Array.isArray(data) && data.length > 0) {
        console.log('Added new user to Supabase:', data[0]);
        setUsers([...users, data[0]]);
        resetModal();
      } else if (error) {
        console.error('Insert error:', error);
        alert('Error adding user: ' + (error?.message || error?.toString()));
      }
    } catch (err) {
      console.error('Error adding user:', err);
    }
  }

  async function handleEditUser() {
    try {
      const updateData = getFormData();
      console.log('Updating user:', editingUser.id, 'with data:', updateData);
      const { data, error } = await supabase.from('users').update(updateData).eq('id', editingUser.id).select('*');
      if (error) console.error('Update error:', error);
      if (!error && Array.isArray(data) && data.length > 0) {
        const updatedData = data[0];
        console.log('Supabase response:', updatedData);
        
        // Find the user in our state
        const index = users.findIndex(u => u.id === editingUser.id);
        if (index !== -1) {
          console.log('Replacing users[%d] with Supabase data', index);
          const updatedUsers = [...users];
          updatedUsers[index] = updatedData;
          setUsers(updatedUsers);
        } else {
          console.error('User not found in local state:', editingUser.id);
        }
        resetModal();
      } else if (error) {
        console.error('Supabase error:', error);
        alert('Error updating user: ' + (error?.message || error?.toString()));
      } else {
        console.log('No data returned from Supabase');
      }
    } catch (err) {
      console.error('Error updating user:', err);
      alert('Update failed');
    }
  }

  async function handleDeleteUser(userId) {
    try {
      const { error } = await supabase.from('users').delete().eq('id', userId);
      if (error) console.error('Delete error:', error);
      if (!error) {
        setUsers(users.filter(u => u.id !== userId));
      }
    } catch (err) {
      console.error('Error deleting user:', err);
    }
  }

  function openEditUser(user) {
    setModalType('edit');
    setShowModal(true);
    setEditingUser(user);
    setFormData({ 
      username: user.username || '', 
      email: user.email || '', 
      role: user.role || 'user', 
      department: user.department || 'General',
      status: user.status || 'active'
    });
  }

  function openAddForm() {
    setModalType('add');
    setShowModal(true);
    setFormData({ username: '', email: '', role: 'user', department: 'General', status: 'active' });
  }

  function handleInputChange(field, value) {
    setFormData({ ...formData, [field]: value });
  }

  function resetModal() {
    setShowModal(false);
    setModalType(null);
    setEditingUser(null);
    setFormData({ username: '', email: '', role: 'user', department: 'General', status: 'active' });
  }

  const addForm = showModal && modalType === 'add' && (
    <div className="modal-form">
      <h3>Add New User</h3>
      <form onSubmit={(e) => { e.preventDefault(); handleAddUser(); }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: '.75rem', marginBottom: '1rem' }}>
          <input 
            type="text" 
            value={formData.username} 
            onChange={(e) => handleInputChange('username', e.target.value)} 
            placeholder="Username" 
            className="form-input form-input-left"
          />
          <input 
            type="email" 
            value={formData.email} 
            onChange={(e) => handleInputChange('email', e.target.value)} 
            placeholder="Email" 
            className="form-input"
          />
          <select 
            value={formData.role} 
            onChange={(e) => handleInputChange('role', e.target.value)} 
            className="form-select"
          >
            <option value="user">user</option>
            <option value="admin">admin</option>
            <option value="operator">operator</option>
          </select>
          <input 
            type="text" 
            value={formData.department} 
            onChange={(e) => handleInputChange('department', e.target.value)} 
            placeholder="Department" 
            className="form-input form-input-left"
          />
        </div>
        <div style={{ display: 'flex', gap: '.5rem', marginTop: '1rem' }}>
          <button type="submit" className="btn-primary">+ Add User</button>
          <button type="button" onClick={() => setShowModal(false)} className="btn-secondary">Cancel</button>
        </div>
      </form>
    </div>
  );

  const editForm = showModal && modalType === 'edit' && (
    <div className="modal-form">
      <h3>Edit User</h3>
      <form onSubmit={(e) => { e.preventDefault(); handleEditUser(); }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: '.75rem', marginBottom: '1rem' }}>
          <input 
            type="text" 
            value={formData.username} 
            onChange={(e) => handleInputChange('username', e.target.value)} 
            placeholder="Username" 
            className="form-input form-input-left"
          />
          <input 
            type="email" 
            value={formData.email} 
            onChange={(e) => handleInputChange('email', e.target.value)} 
            placeholder="Email" 
            className="form-input"
          />
          <select 
            value={formData.role} 
            onChange={(e) => handleInputChange('role', e.target.value)} 
            className="form-select"
          >
            <option value="user">user</option>
            <option value="admin">admin</option>
            <option value="operator">operator</option>
          </select>
          <input 
            type="text" 
            value={formData.department} 
            onChange={(e) => handleInputChange('department', e.target.value)} 
            placeholder="Department" 
            className="form-input form-input-left"
          />
        </div>
        <div style={{ display: 'flex', gap: '.5rem', marginTop: '1rem' }}>
          <button type="submit" className="btn-primary">Update User</button>
          <button type="button" onClick={() => setShowModal(false)} className="btn-secondary">Cancel</button>
        </div>
      </form>
    </div>
  );

  const userTable = (
    <div className="management-card">
      <h3>User Management</h3>
      <button onClick={openAddForm} className="btn-primary btn-full-width">+ Add User</button>
      <table className="agencyos-table">
        <thead>
          <tr>
            <th onClick={() => handleSort('id')} style={{ cursor: 'pointer', width: '60px' }}>ID {sortConfig.key === 'id' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('username')} style={{ cursor: 'pointer' }}>Username {sortConfig.key === 'username' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('email')} style={{ cursor: 'pointer' }}>Email {sortConfig.key === 'email' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('role')} style={{ cursor: 'pointer', width: '60px' }}>Role {sortConfig.key === 'role' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('department')} style={{ cursor: 'pointer' }}>Department {sortConfig.key === 'department' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th onClick={() => handleSort('status')} style={{ cursor: 'pointer', width: '70px' }}>Status {sortConfig.key === 'status' && (sortConfig.direction === 'asc' ? ' ↑' : ' ↓')}</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {displayUsers.length > 0 ? displayUsers.map(displayUser => (
            <tr key={displayUser.id}>
              <td className="id-cell">{displayUser.id}</td>
              <td>{displayUser.username || '-'}</td>
              <td>{displayUser.email || 'N/A'}</td>
              <td>{displayUser.role || 'user'}</td>
              <td>{displayUser.department || 'N/A'}</td>
              <td style={{ textAlign: 'center' }}>
                <span className={`status status-${displayUser.status.replace(/_/g, '-')}`}>
                  {displayUser.status || 'active'}
                </span>
              </td>
              <td style={{ textAlign: 'center' }}>
                <button onClick={() => openEditUser(displayUser)} className="btn-action">Edit</button>
                <button onClick={() => handleDeleteUser(displayUser.id)} className="btn-delete btn-action">Delete</button>
              </td>
            </tr>
          )) : (
            <tr>
              <td colSpan="7" style={{ padding: '.75rem', textAlign: 'center' }}>No users found.</td>
            </tr>
          )}
        </tbody>
      </table>
      {addForm}
      {editForm}
    </div>
  );

  return (
    <div className="management-container">
      <h2>User Management</h2>
      {userTable}
    </div>
  );
}
