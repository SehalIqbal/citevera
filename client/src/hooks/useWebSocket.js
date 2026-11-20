import { useState, useRef, useCallback, useEffect } from 'react';

export function useWebSocket() {
  const [status, setStatus] = useState('disconnected'); // disconnected | connecting | connected
  const [events, setEvents] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const wsRef = useRef(null);

  const connect = useCallback((query, deepResearch = false) => {
    // Reset state
    setEvents([]);
    setResult(null);
    setError(null);
    setStatus('connecting');

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/research`;

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setStatus('connected');
      ws.send(JSON.stringify({ type: 'start', query, deep_research: deepResearch }));
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        if (data.type === 'pipeline_complete') {
          setResult(data.data);
          setStatus('disconnected');
        } else if (data.type === 'error') {
          setError(data.message);
        } else {
          setEvents(prev => [...prev, data]);
        }
      } catch (e) {
        console.error('WebSocket parse error:', e);
      }
    };

    ws.onerror = () => {
      setError('WebSocket connection error');
      setStatus('disconnected');
    };

    ws.onclose = () => {
      setStatus('disconnected');
    };
  }, []);

  const disconnect = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setStatus('disconnected');
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  return { status, events, result, error, connect, disconnect };
}
