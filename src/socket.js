// Simple WebSocket connection for live updates (optional - can be disabled if not needed)
let socket = null;

export function initSocket() {
  try {
    // Try to connect with proper Supabase endpoint
    const wsUrl = 'wss://upqbjkgdiohyfoqzamkh.supabase.co/realtime/v1/websocket';
    socket = new WebSocket(wsUrl);
    
    socket.onopen = () => {
      console.log('WebSocket connected to Supabase');
    };
    
    socket.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        // Handle incoming messages here if needed
      } catch (e) {
        // Ignore parse errors
      }
    };
    
    socket.onerror = (error) => {
      console.warn('WebSocket error:', error);
    };
    
    socket.onclose = () => {
      console.log('WebSocket disconnected');
    };
  } catch (err) {
    // WebSocket not available - silently fail
    console.debug('WebSocket initialization failed (non-critical):', err.message);
  }
}

// Gracefully handle missing WebSocket functionality
if (typeof WebSocket === 'undefined') {
  initSocket = () => {
    // Do nothing, WebSocket not supported
  };
}
