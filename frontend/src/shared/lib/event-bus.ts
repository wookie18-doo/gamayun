type Listener<T> = (payload: T) => void;

export interface ToastEvent {
  kind: 'error' | 'success' | 'info';
  message: string;
}

const listeners = new Set<Listener<ToastEvent>>();

export function onToast(listener: Listener<ToastEvent>): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function publishToast(event: ToastEvent): void {
  listeners.forEach((listener) => listener(event));
}
