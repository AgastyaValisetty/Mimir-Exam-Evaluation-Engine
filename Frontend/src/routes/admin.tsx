import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AppShell, PageHeader } from "@/components/app/AppShell";
import { IconPlus, IconTrash } from "@/components/app/Icons";
import { getUsers, createUser, deleteUser, type User } from "@/api/users";
import { formatDate } from "@/lib/format";

export const Route = createFileRoute("/admin")({
  head: () => ({ meta: [{ title: "User management — KL AI Exam Evaluator" }] }),
  component: Admin,
});

function Admin() {
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [uName, setUName] = useState("");
  const [uPass, setUPass] = useState("");
  const [confirmDel, setConfirmDel] = useState<User | null>(null);
  const [flash, setFlash] = useState<string | null>(null);

  const { data: users = [], isLoading, isError } = useQuery({
    queryKey: ["users"],
    queryFn: getUsers,
  });

  const createMutation = useMutation({
    mutationFn: () => createUser(uName, uPass),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      setUName("");
      setUPass("");
      setShowCreate(false);
      setFlash(`User ${uName} created.`);
      setTimeout(() => setFlash(null), 2500);
    },
    onError: (err: unknown) => {
      const msg =
        err instanceof Error && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
            "Failed to create user."
          : "Failed to create user.";
      setFlash(msg);
      setTimeout(() => setFlash(null), 2500);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (u: User) => deleteUser(u.username),
    onSuccess: (_data, u) => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      setConfirmDel(null);
      setFlash(`User ${u.username} deleted.`);
      setTimeout(() => setFlash(null), 2500);
    },
    onError: (err: unknown) => {
      const msg =
        err instanceof Error && "response" in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ??
            "Failed to delete user."
          : "Failed to delete user.";
      setFlash(msg);
      setTimeout(() => setFlash(null), 2500);
      setConfirmDel(null);
    },
  });

  const handleCreate = () => {
    if (!uName || !uPass) return;
    createMutation.mutate();
  };

  const flashStyle = flash?.toLowerCase().includes("fail") || flash?.toLowerCase().includes("error")
    ? { borderColor: "var(--error)", background: "color-mix(in oklab, var(--error) 8%, var(--surface))" }
    : { borderColor: "var(--success)", background: "color-mix(in oklab, var(--success) 8%, var(--surface))" };

  return (
    <AppShell>
      <PageHeader
        title="User management"
        subtitle="Add and remove faculty accounts."
        actions={
          <button className="btn btn-primary" onClick={() => setShowCreate((s) => !s)}>
            <IconPlus style={{ width: 16, height: 16 }} />
            {showCreate ? "Close" : "New user"}
          </button>
        }
      />

      {flash && (
        <div className="card mb-4" style={flashStyle}>
          {flash}
        </div>
      )}

      {showCreate && (
        <div className="card mb-6">
          <h3 className="card-title mb-4">Create user</h3>
          <div className="field">
            <label className="label">Username</label>
            <input className="input" value={uName} onChange={(e) => setUName(e.target.value)} />
          </div>
          <div className="field">
            <label className="label">Temporary password</label>
            <input
              className="input"
              type="password"
              value={uPass}
              onChange={(e) => setUPass(e.target.value)}
            />
          </div>
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button className="btn btn-secondary" onClick={() => setShowCreate(false)}>
              Cancel
            </button>
            <button className="btn btn-primary" onClick={handleCreate} disabled={!uName || !uPass || createMutation.isPending}>
              {createMutation.isPending ? "Creating…" : "Create user"}
            </button>
          </div>
        </div>
      )}

      {isLoading ? (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Username</th>
                <th>Role</th>
                <th>Force reset</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {[1, 2, 3].map((i) => (
                <tr key={i}>
                  <td colSpan={6}>
                    <div className="skeleton" style={{ width: "100%", height: 20 }} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : isError ? (
        <div className="card">
          <div className="empty">
            <p className="empty-msg">Failed to load users.</p>
            <span className="btn btn-secondary btn-sm" onClick={() => window.location.reload()}>
              Retry
            </span>
          </div>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Username</th>
                <th>Role</th>
                <th>Force reset</th>
                <th>Created</th>
                <th style={{ textAlign: "right" }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u: User) => (
                <tr key={u.id}>
                  <td className="mono">#{u.id}</td>
                  <td>{u.username}</td>
                  <td>
                    {u.is_admin ? (
                      <span className="badge badge-processing">Admin</span>
                    ) : (
                      <span className="badge badge-neutral">Faculty</span>
                    )}
                  </td>
                  <td>
                    {u.force_reset ? (
                      <span className="badge badge-retrying">Required</span>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                  <td className="muted">{formatDate(u.created_at)}</td>
                  <td style={{ textAlign: "right" }}>
                    <button
                      className="btn btn-ghost btn-sm"
                      disabled={u.is_admin}
                      title={u.is_admin ? "Admin users cannot be deleted" : "Delete user"}
                      onClick={() => setConfirmDel(u)}
                    >
                      <IconTrash style={{ width: 14, height: 14 }} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {confirmDel && (
        <div className="overlay" onClick={() => setConfirmDel(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3 className="modal-title">Delete user {confirmDel.username}?</h3>
            <p className="modal-body">
              This will permanently remove the account and revoke access. This can't be undone.
            </p>
            <div className="modal-actions">
              <button className="btn btn-secondary" onClick={() => setConfirmDel(null)}>
                Cancel
              </button>
              <button
                className="btn btn-danger"
                onClick={() => deleteMutation.mutate(confirmDel)}
                disabled={deleteMutation.isPending}
              >
                {deleteMutation.isPending ? "Deleting…" : "Delete user"}
              </button>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}