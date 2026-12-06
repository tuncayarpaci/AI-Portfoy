import React from 'react';

export interface ToastMessage {
  id: number;
  text: string;
  variant: 'success' | 'error';
}

interface ToastProps {
  toast: ToastMessage | null;
}

export const Toast: React.FC<ToastProps> = ({ toast }) => {
  if (!toast) return null;

  const isError = toast.variant === 'error';

  return (
    <div
      className={`toast ${isError ? 'toast-error' : ''}`}
      role={isError ? 'alert' : 'status'}
      aria-live={isError ? 'assertive' : 'polite'}
    >
      <span aria-hidden="true">{isError ? '⚠' : '✓'}</span>
      <span>{toast.text}</span>
    </div>
  );
};
