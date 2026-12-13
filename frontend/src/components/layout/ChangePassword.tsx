import { useState } from 'react';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { Button, Field, Input, Modal } from '../ui';
import { useToast } from '../ui/toast';

export function ChangePasswordModal({ open, onClose, forced }: { open: boolean; onClose: () => void; forced?: boolean }) {
  const { refresh } = useAuth();
  const toast = useToast();
  const [cur, setCur] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (next.length < 6) return setError('New password must be at least 6 characters.');
    if (next !== confirm) return setError('Passwords do not match.');
    setBusy(true);
    try {
      await api.changePassword(cur, next);
      toast.success('Password changed');
      setCur(''); setNext(''); setConfirm('');
      await refresh();
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={forced ? () => {} : onClose} size="sm" dismissible={!forced}
      title={forced ? 'Set your own password' : 'Change password'}
      subtitle={forced ? 'You are using the default password. Choose a new one to secure the system.' : undefined}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Current password"><Input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} required /></Field>
        <Field label="New password"><Input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required /></Field>
        <Field label="Confirm new password"><Input type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required /></Field>
        {error && <p className="text-sm text-red-300">{error}</p>}
        <div className="flex justify-end gap-2">
          {!forced && <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>}
          <Button type="submit" variant="primary" loading={busy}>Save password</Button>
        </div>
      </form>
    </Modal>
  );
}
