import React from 'react';
import ReactDOMServer from 'react-dom/server';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null, errorInfo: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    this.setState({ errorInfo });
    console.error('ErrorBoundary caught an error', error);
    console.error('Error info:', errorInfo);
    // Log to Supabase if available
    // If you have a logs table, you could store these here
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{
          padding: '2rem',
          background: '#fee2e2',
          border: '1px solid #ef4444',
          borderRadius: '8px',
          margin: '1rem 0'
        }}>
          <h3 style={{ color: '#b91c1c' }}>Error occurred</h3>
          <p style={{ margin: '0.5rem 0' }}>{String(this.state.error)}</p>
          <p style={{ fontSize: '0.875rem', color: '#6b7280' }}>
            If this persists, please refresh the page or contact support.
          </p>
        </div>
      );
    }

    return this.props.children;
  }
}
