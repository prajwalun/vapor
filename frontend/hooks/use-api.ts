/**
 * Vapor API Hooks
 * 
 * React hooks for fetching data from the backend with loading states.
 */

import { useState, useEffect, useCallback, useRef } from 'react';
import { api, createTraceStream, createGlobalTraceStream } from '@/lib/api-client';
import type {
  StatsResponse,
  SpecialistsResponse,
  GoldenPairsResponse,
  HealthResponse,
  TraceEvent,
  DistillRequest,
  DistillResponse,
  CurrentPromptResponse,
} from '@/types';

// ============================================================================
// Generic Hook Types
// ============================================================================

interface UseQueryResult<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  refetch: () => Promise<void>;
}

interface UseMutationResult<T, D> {
  data: T | null;
  loading: boolean;
  error: string | null;
  mutate: (data: D) => Promise<T | null>;
  reset: () => void;
}

// ============================================================================
// Stats Hook
// ============================================================================

export function useStats(pollInterval?: number): UseQueryResult<StatsResponse> {
  const [data, setData] = useState<StatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchStats = useCallback(async () => {
    try {
      const result = await api.stats();
      setData(result);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch stats');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStats();

    if (pollInterval && pollInterval > 0) {
      const interval = setInterval(fetchStats, pollInterval);
      return () => clearInterval(interval);
    }
  }, [fetchStats, pollInterval]);

  return { data, loading, error, refetch: fetchStats };
}

// ============================================================================
// Specialists Hook
// ============================================================================

export function useSpecialists(pollInterval?: number): UseQueryResult<SpecialistsResponse> {
  const [data, setData] = useState<SpecialistsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSpecialists = useCallback(async () => {
    try {
      const result = await api.specialists();
      setData(result);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch specialists');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSpecialists();

    if (pollInterval && pollInterval > 0) {
      const interval = setInterval(fetchSpecialists, pollInterval);
      return () => clearInterval(interval);
    }
  }, [fetchSpecialists, pollInterval]);

  return { data, loading, error, refetch: fetchSpecialists };
}

// ============================================================================
// Golden Pairs Hook
// ============================================================================

interface UseGoldenPairsOptions {
  limit?: number;
  domain?: string;
  pollInterval?: number;
}

export function useGoldenPairs(options: UseGoldenPairsOptions = {}): UseQueryResult<GoldenPairsResponse> {
  const { limit = 10, domain, pollInterval } = options;
  const [data, setData] = useState<GoldenPairsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchGoldenPairs = useCallback(async () => {
    try {
      const result = await api.goldenPairs({ limit, domain });
      setData(result);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch golden pairs');
    } finally {
      setLoading(false);
    }
  }, [limit, domain]);

  useEffect(() => {
    fetchGoldenPairs();

    if (pollInterval && pollInterval > 0) {
      const interval = setInterval(fetchGoldenPairs, pollInterval);
      return () => clearInterval(interval);
    }
  }, [fetchGoldenPairs, pollInterval]);

  return { data, loading, error, refetch: fetchGoldenPairs };
}

// ============================================================================
// Health Hook
// ============================================================================

export function useHealth(): UseQueryResult<HealthResponse> {
  const [data, setData] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHealth = useCallback(async () => {
    try {
      const result = await api.health();
      setData(result);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch health');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth();
  }, [fetchHealth]);

  return { data, loading, error, refetch: fetchHealth };
}

// ============================================================================
// Distill Mutation Hook
// ============================================================================

export function useDistill(): UseMutationResult<DistillResponse, DistillRequest> {
  const [data, setData] = useState<DistillResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const mutate = useCallback(async (request: DistillRequest): Promise<DistillResponse | null> => {
    setLoading(true);
    setError(null);
    
    try {
      const result = await api.distill(request);
      setData(result);
      
      if (result.status === 'error') {
        setError(result.message);
        return null;
      }
      
      return result;
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Failed to start distillation';
      setError(errorMessage);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const reset = useCallback(() => {
    setData(null);
    setError(null);
    setLoading(false);
  }, []);

  return { data, loading, error, mutate, reset };
}

// ============================================================================
// Neural Trace SSE Hook
// ============================================================================

interface UseTraceStreamOptions {
  sessionId?: string;
  maxEvents?: number;
  paused?: boolean;
}

interface UseTraceStreamResult {
  events: TraceEvent[];
  connected: boolean;
  error: string | null;
  clearEvents: () => void;
}

export function useTraceStream(options: UseTraceStreamOptions = {}): UseTraceStreamResult {
  const { sessionId, maxEvents = 100, paused = false } = options;
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);
  const pausedRef = useRef(paused);
  const reconnectAttemptRef = useRef(0);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Keep pausedRef in sync
  useEffect(() => {
    pausedRef.current = paused;
  }, [paused]);

  useEffect(() => {
    const MAX_RECONNECT_ATTEMPTS = 5;
    const RECONNECT_DELAY_BASE = 1000; // 1 second base delay, exponential backoff

    const connect = () => {
      // Close existing connection
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }

      // Create new connection
      try {
        const eventSource = sessionId 
          ? createTraceStream(sessionId)
          : createGlobalTraceStream();
        
        eventSourceRef.current = eventSource;

        eventSource.onopen = () => {
          setConnected(true);
          setError(null);
          reconnectAttemptRef.current = 0; // Reset on successful connection
        };

        eventSource.onmessage = (event) => {
          if (pausedRef.current) return;

          try {
            const data = JSON.parse(event.data) as TraceEvent;
            setEvents((prev) => [data, ...prev].slice(0, maxEvents));
          } catch (err) {
            console.error('[useTraceStream] Failed to parse event:', err);
          }
        };

        eventSource.onerror = () => {
          setConnected(false);
          
          // Check if we should attempt reconnection
          if (reconnectAttemptRef.current < MAX_RECONNECT_ATTEMPTS) {
            const delay = RECONNECT_DELAY_BASE * Math.pow(2, reconnectAttemptRef.current);
            reconnectAttemptRef.current += 1;
            
            setError(`Reconnecting... (attempt ${reconnectAttemptRef.current}/${MAX_RECONNECT_ATTEMPTS})`);
            
            // Schedule reconnection
            reconnectTimeoutRef.current = setTimeout(() => {
              connect();
            }, delay);
          } else {
            setError('Connection lost. Click to retry.');
          }
        };
      } catch (err) {
        setError('Failed to connect to trace stream');
      }
    };

    connect();

    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }
    };
  }, [sessionId, maxEvents]);

  const clearEvents = useCallback(() => {
    setEvents([]);
  }, []);

  return { events, connected, error, clearEvents };
}

// ============================================================================
// Trigger Fine-Tune Hook
// ============================================================================

export function useTriggerFineTune() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const trigger = useCallback(async (domain?: string) => {
    setLoading(true);
    setError(null);

    try {
      const result = await api.triggerFineTune(domain);
      
      if (!result.triggered) {
        setError(result.message || result.error || 'Failed to trigger fine-tuning');
        return null;
      }
      
      return result;
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Failed to trigger fine-tuning';
      setError(errorMessage);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  return { trigger, loading, error };
}

// ============================================================================
// Current Prompt Version Hook
// ============================================================================

export function useCurrentPrompt(pollInterval?: number): UseQueryResult<CurrentPromptResponse> {
  const [data, setData] = useState<CurrentPromptResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchPrompt = useCallback(async () => {
    try {
      const result = await api.currentPrompt();
      setData(result);
      setError(null);
    } catch (err) {
      // Don't show error for prompt version - it's optional
      setData({ version: 0, rules: [], rules_count: 0, accuracy: 0, prompt_preview: '' });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchPrompt();

    if (pollInterval && pollInterval > 0) {
      const interval = setInterval(fetchPrompt, pollInterval);
      return () => clearInterval(interval);
    }
  }, [fetchPrompt, pollInterval]);

  return { data, loading, error, refetch: fetchPrompt };
}
