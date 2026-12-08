import React, { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, ApiError } from '../api/client';
import type { AdminUserItem } from '../types/api';

export interface AdminUsersDrawerProps {
  open: boolean;
  onClose: () => void;
  onPendingCountChanged?: (pendingCount: number) => void;
  onSuccess?: (message: string) => void;
  onError?: (message: string) => void;
}

function formatDateShort(iso?: string | null): string {
  if (!iso) return '—';
  return iso.replace('T', ' ').slice(0, 16);
}

function getStatusBadge(status: AdminUserItem['status']): { label: string; cls: string } {
  switch (status) {
    case 'pending':
      return { label: 'Onay Bekliyor', cls: 'pill-amber' };
    case 'active':
      return { label: 'Aktif', cls: 'pill-live' };
    default:
      return { label: 'Reddedildi', cls: 'pill-rose' };
  }
}

function getInitial(user: AdminUserItem): string {
  const src = (user.name || user.email || '?').trim();
  return src ? src[0].toUpperCase() : '?';
}

export const AdminUsersDrawer: React.FC<AdminUsersDrawerProps> = ({
  open,
  onClose,
  onPendingCountChanged,
  onSuccess,
  onError,
}) => {
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busyUserId, setBusyUserId] = useState<number | null>(null);

  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onPendingCountChangedRef = useRef(onPendingCountChanged);
  onPendingCountChangedRef.current = onPendingCountChanged;

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getAdminUsers();
      const list = Array.isArray(res.users) ? res.users : [];
      setUsers(list);
      const pendingCount =
        typeof res.pending_count === 'number'
          ? res.pending_count
          : list.filter((u) => u.status === 'pending').length;
      onPendingCountChangedRef.current?.(pendingCount);
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Kullanıcı listesi yüklenemedi.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    void loadUsers();
  }, [open, loadUsers]);

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseRef.current();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [open]);

  if (!open) return null;

  const pendingUsers = users.filter((u) => u.status === 'pending');
  const otherUsers = users.filter((u) => u.status !== 'pending');

  const handleApprove = async (user: AdminUserItem) => {
    if (busyUserId !== null) return;
    setBusyUserId(user.id);
    try {
      await apiClient.approveAdminUser(user.id);
      onSuccess?.(`${user.name || user.email} onaylandı ve sanal portföyleri oluşturuldu.`);
      await loadUsers();
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Kullanıcı onaylanamadı.';
      onError?.(msg);
    } finally {
      setBusyUserId(null);
    }
  };

  const handleReject = async (user: AdminUserItem) => {
    if (busyUserId !== null) return;
    setBusyUserId(user.id);
    try {
      await apiClient.rejectAdminUser(user.id);
      onSuccess?.(`${user.name || user.email} başvurusu reddedildi.`);
      await loadUsers();
    } catch (err: unknown) {
      const msg = err instanceof ApiError ? err.message : 'Kullanıcı reddedilemedi.';
      onError?.(msg);
    } finally {
      setBusyUserId(null);
    }
  };

  return (
    <div
      className="admin-drawer-backdrop"
      role="presentation"
      data-testid="admin-users-drawer-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside
        className="admin-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="admin-drawer-title"
        data-testid="admin-users-drawer"
      >
        <div className="admin-drawer-handle" aria-hidden="true" />

        <div className="admin-drawer-head">
          <div>
            <h2 id="admin-drawer-title" className="admin-drawer-title">
              👥 Kullanıcı Yönetimi
            </h2>
            <p className="admin-drawer-sub">
              {pendingUsers.length > 0
                ? `${pendingUsers.length} onay bekleyen başvuru • Toplam ${users.length} kullanıcı`
                : `Toplam ${users.length} kayıtlı kullanıcı`}
            </p>
          </div>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
            <button
              type="button"
              className="btn"
              onClick={() => void loadUsers()}
              disabled={loading || busyUserId !== null}
              aria-label="Kullanıcı listesini yenile"
              style={{ minHeight: 36, fontSize: 12 }}
            >
              ↻ Yenile
            </button>
            <button
              type="button"
              className="asset-detail-close"
              onClick={onClose}
              aria-label="Kullanıcı yönetim çekmecesini kapat"
            >
              ✕
            </button>
          </div>
        </div>

        <div className="admin-drawer-body">
          {error && (
            <div className="asset-detail-error" role="alert">
              <p>{error}</p>
              <button
                type="button"
                className="btn asset-detail-retry-btn"
                onClick={() => void loadUsers()}
              >
                Tekrar Dene
              </button>
            </div>
          )}

          {loading && users.length === 0 ? (
            <div className="asset-detail-skeleton" aria-label="Kullanıcılar yükleniyor">
              <div className="skeleton-box" />
              <div className="skeleton-box" />
            </div>
          ) : (
            <>
              <section className="admin-users-section" aria-label="Onay Bekleyen Başvurular">
                <div className="admin-users-section-head">
                  <h3 className="asset-detail-section-title">Onay Bekleyenler</h3>
                  <span className="pill pill-amber mono">{pendingUsers.length}</span>
                </div>

                {pendingUsers.length === 0 ? (
                  <div className="asset-detail-empty-note">
                    Onay bekleyen yeni kullanıcı başvurusu yok.
                  </div>
                ) : (
                  <div className="admin-users-list">
                    {pendingUsers.map((u) => {
                      const isBusy = busyUserId === u.id;
                      return (
                        <article
                          key={u.id}
                          className="admin-user-card is-pending"
                          data-testid={`admin-user-card-${u.id}`}
                        >
                          <div className="admin-user-top">
                            <div className="admin-user-ident">
                              {u.avatar_url ? (
                                <img
                                  src={u.avatar_url}
                                  alt={u.name || u.email}
                                  className="admin-user-avatar"
                                  referrerPolicy="no-referrer"
                                />
                              ) : (
                                <div className="admin-user-avatar admin-user-avatar-fallback" aria-hidden="true">
                                  {getInitial(u)}
                                </div>
                              )}
                              <div className="admin-user-meta">
                                <strong className="admin-user-name">{u.name || 'İsimsiz Kullanıcı'}</strong>
                                <span className="admin-user-email mono">{u.email}</span>
                                <span className="admin-user-date mono">
                                  Başvuru: {formatDateShort(u.created_at)}
                                </span>
                              </div>
                            </div>
                            <span className="pill pill-amber">Bekliyor</span>
                          </div>

                          <div className="admin-user-actions">
                            <button
                              type="button"
                              className="admin-btn-approve"
                              disabled={busyUserId !== null}
                              onClick={() => void handleApprove(u)}
                              data-testid={`approve-user-${u.id}`}
                            >
                              {isBusy ? 'İşleniyor...' : 'Onayla'}
                            </button>
                            <button
                              type="button"
                              className="admin-btn-reject"
                              disabled={busyUserId !== null}
                              onClick={() => void handleReject(u)}
                              data-testid={`reject-user-${u.id}`}
                            >
                              Reddet
                            </button>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}
              </section>

              <section className="admin-users-section" aria-label="Diğer Kullanıcılar">
                <div className="admin-users-section-head">
                  <h3 className="asset-detail-section-title">Kayıtlı Kullanıcılar</h3>
                  <span className="pill pill-neutral mono">{otherUsers.length}</span>
                </div>

                {otherUsers.length === 0 ? (
                  <div className="asset-detail-empty-note">Kayıtlı kullanıcı bulunamadı.</div>
                ) : (
                  <div className="admin-users-list">
                    {otherUsers.map((u) => {
                      const badge = getStatusBadge(u.status);
                      return (
                        <article
                          key={u.id}
                          className="admin-user-card"
                          data-testid={`admin-user-card-${u.id}`}
                        >
                          <div className="admin-user-top">
                            <div className="admin-user-ident">
                              {u.avatar_url ? (
                                <img
                                  src={u.avatar_url}
                                  alt={u.name || u.email}
                                  className="admin-user-avatar"
                                  referrerPolicy="no-referrer"
                                />
                              ) : (
                                <div className="admin-user-avatar admin-user-avatar-fallback" aria-hidden="true">
                                  {getInitial(u)}
                                </div>
                              )}
                              <div className="admin-user-meta">
                                <div className="admin-user-name-row">
                                  <strong className="admin-user-name">
                                    {u.name || 'İsimsiz Kullanıcı'}
                                  </strong>
                                  {u.is_admin && <span className="pill pill-ai">Yönetici</span>}
                                </div>
                                <span className="admin-user-email mono">{u.email}</span>
                                <span className="admin-user-date mono">
                                  Son giriş: {formatDateShort(u.last_login_at)}
                                </span>
                              </div>
                            </div>
                            <span className={`pill ${badge.cls}`}>{badge.label}</span>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </aside>
    </div>
  );
};
