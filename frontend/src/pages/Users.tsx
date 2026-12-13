import { useEffect, useState } from 'react';
import { Pencil, Plus, ShieldCheck, Trash2, UserCog } from 'lucide-react';
import { api } from '../lib/api';
import { useQuery } from '../hooks/useQuery';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, Field, Input, Modal, PageHeader, Select, Skeleton, Toggle } from '../components/ui';
import { useToast } from '../components/ui/toast';
import { useConfirm } from '../components/ui/confirm';
import type { Role, User } from '../lib/types';
import { fmtTime, timeAgo } from '../lib/format';

const ROLE_INFO: Record<Role, { label: string; text: string; cls: string }> = {
  admin: { label: 'Admin', text: 'Everything, including users and system settings', cls: 'bg-brand/15 text-brand-fg ring-brand/30' },
  supervisor: { label: 'Supervisor', text: 'Manage cameras, zones, workers, alerts and handle events', cls: 'bg-sky-500/15 text-sky-300 ring-sky-400/30' },
  viewer: { label: 'Viewer', text: 'Read-only: live view, events and analytics', cls: 'bg-white/5 text-slate-300 ring-white/10' },
};

function UserForm({ open, editing, onClose, onSaved }: { open: boolean; editing: User | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [d, setD] = useState({ username: '', full_name: '', email: '', role: 'supervisor' as Role, password: '', is_active: true });
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (open) setD(editing ? { username: editing.username, full_name: editing.full_name, email: editing.email ?? '', role: editing.role, password: '', is_active: editing.is_active }
      : { username: '', full_name: '', email: '', role: 'supervisor', password: '', is_active: true });
  }, [open, editing]);
  const save = async () => {
    setBusy(true);
    try {
      const body: any = { ...d, email: d.email || null };
      if (editing) {
        if (!body.password) delete body.password;
        delete body.username;
        await api.updateUser(editing.id, body);
      } else await api.createUser(body);
      toast.success('User saved');
      onSaved();
      onClose();
    } catch (e) {
      toast.error('Could not save user', (e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={editing ? `Edit ${editing.username}` : 'Add user'}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Username"><Input value={d.username} disabled={!!editing} onChange={(e) => setD({ ...d, username: e.target.value })} autoComplete="off" /></Field>
          <Field label="Full name"><Input value={d.full_name} onChange={(e) => setD({ ...d, full_name: e.target.value })} /></Field>
          <Field label="Email"><Input type="email" value={d.email} onChange={(e) => setD({ ...d, email: e.target.value })} /></Field>
          <Field label={editing ? 'New password (leave empty to keep)' : 'Password'}><Input type="password" value={d.password} onChange={(e) => setD({ ...d, password: e.target.value })} autoComplete="new-password" /></Field>
        </div>
        <div>
          <span className="label">Role</span>
          <div className="grid gap-2 sm:grid-cols-3">
            {(Object.keys(ROLE_INFO) as Role[]).map((r) => (
              <button key={r} onClick={() => setD({ ...d, role: r })}
                className={`rounded-lg border p-3 text-left transition ${d.role === r ? 'border-brand/60 bg-brand/[0.07]' : 'border-white/[0.07] hover:border-white/15'}`}>
                <div className="text-sm font-medium text-white">{ROLE_INFO[r].label}</div>
                <div className="mt-0.5 text-[11px] leading-snug text-slate-400">{ROLE_INFO[r].text}</div>
              </button>
            ))}
          </div>
        </div>
        {editing && <Toggle checked={d.is_active} onChange={(v) => setD({ ...d, is_active: v })} label="Account active" />}
      </div>
    </Modal>
  );
}

export default function Users() {
  const { user: me } = useAuth();
  const confirm = useConfirm();
  const toast = useToast();
  const list = useQuery(() => api.users(), []);
  const [form, setForm] = useState<{ open: boolean; editing: User | null }>({ open: false, editing: null });
  const remove = async (u: User) => {
    if (!(await confirm({ title: `Delete ${u.username}?`, danger: true, confirmLabel: 'Delete' }))) return;
    try {
      await api.deleteUser(u.id);
      list.refetch(true);
    } catch (e) {
      toast.error('Could not delete', (e as Error).message);
    }
  };
  return (
    <>
      <PageHeader title="Users & roles" subtitle="Role-based access: admins, supervisors and read-only viewers"
        actions={<Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={() => setForm({ open: true, editing: null })}>Add user</Button>} />
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-4 py-3">User</th><th className="px-3 py-3">Role</th><th className="px-3 py-3">Status</th><th className="px-3 py-3">Last sign-in</th><th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04]">
              {list.loading && !list.data && <tr><td colSpan={5} className="p-4"><Skeleton className="h-16" /></td></tr>}
              {list.data?.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-3">
                      <div className="grid h-9 w-9 place-items-center rounded-lg bg-white/[0.05] text-slate-300">{u.role === 'admin' ? <ShieldCheck className="h-4 w-4" /> : <UserCog className="h-4 w-4" />}</div>
                      <div>
                        <div className="font-medium text-white">{u.full_name || u.username}{u.id === me?.id && <span className="ml-2 text-xs text-slate-500">(you)</span>}</div>
                        <div className="text-xs text-slate-500">@{u.username}{u.email ? ` · ${u.email}` : ''}</div>
                      </div>
                    </div>
                  </td>
                  <td className="px-3 py-3"><Badge className={ROLE_INFO[u.role].cls}>{ROLE_INFO[u.role].label}</Badge></td>
                  <td className="px-3 py-3">{u.is_active ? <Badge dot="#34d399">active</Badge> : <Badge dot="#64748b">disabled</Badge>}</td>
                  <td className="px-3 py-3 text-slate-400" title={fmtTime(u.last_login)}>{u.last_login ? timeAgo(u.last_login) : 'never'}</td>
                  <td className="px-4 py-3 text-right">
                    <Button size="icon" variant="ghost" onClick={() => setForm({ open: true, editing: u })}><Pencil className="h-4 w-4" /></Button>
                    {u.id !== me?.id && <Button size="icon" variant="ghost" className="text-red-300" onClick={() => remove(u)}><Trash2 className="h-4 w-4" /></Button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <UserForm open={form.open} editing={form.editing} onClose={() => setForm({ open: false, editing: null })} onSaved={() => list.refetch(true)} />
    </>
  );
}
