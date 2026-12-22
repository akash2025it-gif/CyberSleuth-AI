import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, UserPlus } from "lucide-react";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  EmptyState,
  Input,
  Panel,
  type DataTableColumn,
} from "../ui";
import {
  createAdminUser,
  fetchAdminUsers,
  updateAdminUserStatus,
} from "../../lib/api";
import type { AdminUserRow, UserRole, UserSummary } from "../../types/auth";

interface UserManagementViewProps {
  token: string;
  currentUser: UserSummary;
}

export const UserManagementView: React.FC<UserManagementViewProps> = ({
  token,
  currentUser,
}) => {
  const [users, setUsers] = useState<AdminUserRow[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create user form state
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [badgeNumber, setBadgeNumber] = useState("");
  const [rankTitle, setRankTitle] = useState("");
  const [role, setRole] = useState<UserRole>("investigating_officer");
  const [password, setPassword] = useState("");
  const [isCreating, setIsCreating] = useState(false);

  const loadUsers = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const list = await fetchAdminUsers(token);
      setUsers(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load users.");
    } finally {
      setIsLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleCreateUser = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setNotice(null);

    if (!username.trim() || !fullName.trim() || !password) {
      setError("Username, full name, and password are required.");
      return;
    }

    setIsCreating(true);
    try {
      const created = await createAdminUser(token, {
        username: username.trim(),
        full_name: fullName.trim(),
        password,
        role,
        badge_number: badgeNumber.trim() || undefined,
        rank_title: rankTitle.trim() || undefined,
      });
      setNotice(`Account '@${created.username}' provisioned as ${created.role}.`);
      setUsername("");
      setFullName("");
      setBadgeNumber("");
      setRankTitle("");
      setPassword("");
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create account.");
    } finally {
      setIsCreating(false);
    }
  };

  const handleToggleStatus = async (row: AdminUserRow) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await updateAdminUserStatus(token, row.id, !row.is_active);
      setNotice(
        `Account '@${updated.username}' is now ${
          updated.is_active ? "ACTIVE" : "DEACTIVATED"
        }.`,
      );
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status.");
    }
  };

  const columns: DataTableColumn<AdminUserRow>[] = [
    {
      key: "username",
      header: "Operator",
      render: (row) => (
        <div>
          <p className="font-semibold text-white">{row.full_name}</p>
          <p className="font-mono text-[11px] text-slate-400">
            @{row.username}
            {row.badge_number ? ` • ${row.badge_number}` : ""}
          </p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role",
      mono: true,
      render: (row) => (
        <Badge tone="ivory" mono>
          {row.role === "administrator" ? "ADMIN" : "IO"}
        </Badge>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge tone={row.is_active ? "ivory" : "critical"} mono>
          {row.is_active ? "ACTIVE" : "INACTIVE"}
        </Badge>
      ),
    },
    {
      key: "action",
      header: "Control",
      align: "right",
      render: (row) => {
        const isSelf = row.id === currentUser.id;
        return (
          <Button
            variant={row.is_active ? "danger" : "secondary"}
            size="sm"
            disabled={isSelf}
            onClick={() => void handleToggleStatus(row)}
          >
            {isSelf
              ? "Current Operator"
              : row.is_active
                ? "Deactivate"
                : "Activate"}
          </Button>
        );
      },
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-sans font-bold text-white">
            User Management
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Provision Investigating Officer and Administrator accounts with
            bcrypt hashing and auditable role separation.
          </p>
        </div>
        <Button
          variant="ivory"
          size="sm"
          isLoading={isLoading}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => void loadUsers()}
        >
          Refresh Directory
        </Button>
      </div>

      {error && (
        <AlertBanner tone="critical" title="Operation Error" message={error} />
      )}
      {notice && (
        <AlertBanner tone="success" title="Account Updated" message={notice} />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <Panel
            surface="ivory"
            title="Workstation Accounts"
            subtitle="All changes immediately take effect and revoke sessions on deactivation."
          >
            <DataTable
              caption="CyberSleuth AI user directory"
              columns={columns}
              rows={users}
              getRowKey={(row) => row.id}
              isLoading={isLoading && users.length === 0}
              emptyState={
                <EmptyState
                  title="No Accounts Found"
                  description="Provision an Investigating Officer or Administrator using the form."
                />
              }
            />
          </Panel>
        </div>

        <div>
          <Panel
            title="Provision New Account"
            subtitle="Assign explicit role and temporary initial password."
            surface="ivory"
          >
            <form onSubmit={handleCreateUser} className="space-y-3.5">
              <Input
                label="Username"
                surface="ivory"
                placeholder="e.g. io_karthik"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
              <Input
                label="Full Name"
                surface="ivory"
                placeholder="e.g. Inspector Karthik M"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="new-user-role"
                  className="text-xs font-medium tracking-wide uppercase text-slate-300"
                >
                  Assigned Role
                </label>
                <select
                  id="new-user-role"
                  value={role}
                  onChange={(e) => setRole(e.target.value as UserRole)}
                  className="h-10 px-3 rounded-md text-sm bg-navy-950 text-white border border-slate-700 focus:border-forensic-cyan"
                >
                  <option value="investigating_officer">
                    Investigating Officer
                  </option>
                  <option value="administrator">Police Administrator</option>
                </select>
              </div>
              <Input
                label="Rank / Title (Optional)"
                surface="ivory"
                placeholder="e.g. Inspector of Police"
                value={rankTitle}
                onChange={(e) => setRankTitle(e.target.value)}
              />
              <Input
                label="Badge / Service ID (Optional)"
                surface="ivory"
                placeholder="e.g. CYB-112"
                value={badgeNumber}
                onChange={(e) => setBadgeNumber(e.target.value)}
              />
              <Input
                label="Initial Password"
                surface="ivory"
                type="password"
                placeholder="Min 10 chars (upper, lower, digit)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={isCreating}
                leftIcon={<UserPlus className="h-4 w-4" aria-hidden="true" />}
                className="w-full"
              >
                Create User Account
              </Button>
            </form>
          </Panel>
        </div>
      </div>
    </div>
  );
};
