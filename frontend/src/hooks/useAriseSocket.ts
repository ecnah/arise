import { useEffect, useRef, useState } from 'react';
import type { AgentTask, ChatResponse, ReminderItem } from '../types/arise';

interface SocketHandlers {
  onChatResponse?: (payload: ChatResponse) => void;
  onReminderDue?: (reminder: ReminderItem, speech: string) => void;
  onConfirmationResult?: (payload: Record<string, unknown>) => void;
  onAgentUpdate?: (task: AgentTask, speech?: string) => void;
}

export function useAriseSocket(handlers: SocketHandlers) {
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const handlersRef = useRef(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    let alive = true;
    let reconnectTimer: number | undefined;

    const connect = () => {
      if (!alive) return;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${proto}//${window.location.host}/ws/assistant`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!alive) return;
        setConnected(true);
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.type === 'chat_response' && data.payload) {
            handlersRef.current.onChatResponse?.(data.payload as ChatResponse);
          } else if (data.type === 'reminder_due' && data.reminder) {
            handlersRef.current.onReminderDue?.(
              data.reminder as ReminderItem,
              String(data.speech || `Reminder: ${data.reminder.title}`)
            );
          } else if (data.type === 'confirmation_result') {
            handlersRef.current.onConfirmationResult?.(data.payload || {});
          } else if (data.type === 'agent_update' && data.task) {
            handlersRef.current.onAgentUpdate?.(data.task as AgentTask, data.speech ? String(data.speech) : undefined);
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (!alive) return;
        setConnected(false);
        reconnectTimer = window.setTimeout(connect, 2800);
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();

    const pingInterval = window.setInterval(() => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: 'ping' }));
      }
    }, 25000);

    return () => {
      alive = false;
      window.clearInterval(pingInterval);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, []);

  return { connected };
}
