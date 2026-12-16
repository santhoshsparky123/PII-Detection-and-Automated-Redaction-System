import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, KeyRound, LogOut, Trash2, User as UserIcon } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/common/Card";
import { Button } from "@/components/common/Button";
import { analyticsApi, usersApi } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import type { UserProfile } from "@/types";
import { formatBytes } from "@/utils/cn";

export function Profile() {
  const { setUser, logoutAll } = useAuthStore();
  const [profile, setProfile] = useState<UserProfile | null>(null);

  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [emailPassword, setEmailPassword] = useState("");
  const [profileMsg, setProfileMsg] = useState<string | null>(null);
  const [profileErr, setProfileErr] = useState<string | null>(null);

  const [currPw, setCurrPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwErr, setPwErr] = useState<string | null>(null);

  const [deletePw, setDeletePw] = useState("");
  const [showDeleteModal, setShowDeleteModal] = useState(false);

  const load = async () => {
    const p = await usersApi.getProfile();
    setProfile(p);
    setFullName(p.full_name);
    setUsername(p.username);
    setEmail(p.email);
  };

  useEffect(() => {
    load();
  }, []);

  const handleSaveProfile = async () => {
    setProfileErr(null);
    setProfileMsg(null);
    try {
      const updated = await usersApi.updateProfile({
        full_name: fullName,
        username,
        email: email !== profile?.email ? email : undefined,
        current_password: email !== profile?.email ? emailPassword : undefined,
      });
      setProfile(updated);
      setUser(updated);
      setEmailPassword("");
      setProfileMsg("Profile updated successfully.");
    } catch (err: unknown) {
      setProfileErr(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Failed to update profile."
      );
    }
  };

  const handleChangePassword = async () => {
    setPwErr(null);
    setPwMsg(null);
    try {
      await usersApi.changePassword(currPw, newPw);
      setCurrPw("");
      setNewPw("");
      setPwMsg("Password updated. Other refresh sessions have been revoked.");
    } catch (err: unknown) {
      setPwErr(
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          "Failed to change password."
      );
    }
  };

  const handleClearDocuments = async () => {
    await analyticsApi.clearAll();
    load();
  };

  const handleDeleteAccount = async () => {
    await usersApi.deleteAccount(deletePw);
    useAuthStore.getState().clearAuth();
  };

  if (!profile) {
    return <div className="p-8 text-sm text-muted-foreground">Loading profile...</div>;
  }

  const pct = Math.min(100, Math.round((profile.storage_used_bytes / profile.storage_limit_bytes) * 100));

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">My Profile & Account</h1>
        <p className="text-sm text-muted-foreground">Manage your account details, security, and stored data.</p>
      </div>

      {/* Account Overview */}
      <Card>
        <CardContent className="p-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <div className="text-xs text-muted-foreground">Account Created</div>
            <div className="mt-1 text-sm font-semibold">{new Date(profile.created_at).toLocaleDateString()}</div>
          </div>
          <div>
            <div className="text-xs text-muted-foreground">Last Login</div>
            <div className="mt-1 text-sm font-semibold">
              {profile.last_login_at ? new Date(profile.last_login_at).toLocaleString() : "Current session"}
            </div>
          </div>
          <div>
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Encrypted Storage Used</span>
              <span>
                {formatBytes(profile.storage_used_bytes)} / {formatBytes(profile.storage_limit_bytes)}
              </span>
            </div>
            <div className="mt-2 h-2 w-full rounded-full bg-muted overflow-hidden">
              <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
            </div>
            <div className="mt-1 text-[11px] text-muted-foreground">
              {profile.total_documents} documents · {profile.total_analyses} analyses
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Profile Form */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserIcon className="h-4 w-4 text-primary" /> Profile Details
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Full Name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Username</label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Email Address</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2"
              />
            </div>
            {email !== profile.email && (
              <div className="space-y-1">
                <label className="text-xs font-medium text-amber-600">Current Password (required to change email)</label>
                <input
                  type="password"
                  value={emailPassword}
                  onChange={(e) => setEmailPassword(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2"
                />
              </div>
            )}
            {profileErr && <p className="text-xs text-rose-500">{profileErr}</p>}
            {profileMsg && (
              <p className="flex items-center gap-1 text-xs text-emerald-600">
                <CheckCircle2 className="h-3.5 w-3.5" /> {profileMsg}
              </p>
            )}
            <Button onClick={handleSaveProfile}>Save Profile</Button>
          </CardContent>
        </Card>

        {/* Password & Sessions */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" /> Security & Sessions
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">Current Password</label>
              <input
                type="password"
                value={currPw}
                onChange={(e) => setCurrPw(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs font-medium text-muted-foreground">New Password (min 8 chars)</label>
              <input
                type="password"
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2"
              />
            </div>
            {pwErr && <p className="text-xs text-rose-500">{pwErr}</p>}
            {pwMsg && <p className="text-xs text-emerald-600">{pwMsg}</p>}
            <Button onClick={handleChangePassword}>Change Password</Button>

            <div className="border-t border-border pt-3 flex flex-wrap gap-2">
              <Button variant="outline" size="sm" onClick={logoutAll}>
                <LogOut className="h-4 w-4" /> Logout All Sessions
              </Button>
              <Button variant="outline" size="sm" onClick={handleClearDocuments}>
                <Trash2 className="h-4 w-4" /> Delete All Saved Documents
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Danger Zone */}
      <Card className="border-rose-500/30">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-rose-600">
            <AlertTriangle className="h-4 w-4" /> Danger Zone — Delete Account
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 text-sm">
          <p className="text-xs text-muted-foreground max-w-xl">
            Deleting your account permanently removes your profile, preferences, uploaded documents, analyses, PII entities, redacted exports, and refresh sessions from the database.
          </p>
          <Button variant="destructive" size="sm" onClick={() => setShowDeleteModal(true)}>
            Delete My Account
          </Button>
        </CardContent>
      </Card>

      {showDeleteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md">
            <CardContent className="p-5 space-y-4">
              <h3 className="font-semibold text-rose-600">Confirm Account Deletion</h3>
              <p className="text-xs text-muted-foreground">
                Enter your password to confirm deleting your account and all stored documents, analyses, and exports.
              </p>
              <input
                type="password"
                value={deletePw}
                onChange={(e) => setDeletePw(e.target.value)}
                placeholder="Your current password"
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
              />
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setShowDeleteModal(false)}>
                  Cancel
                </Button>
                <Button variant="destructive" onClick={handleDeleteAccount}>
                  Permanently Delete Account
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
