"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { AdminUserItem, ROLE_OPTIONS, endpoints } from "@/lib/endpoints";
import { useAuth } from "@/lib/auth";
import { useTranslations } from "@/lib/i18n";
import type { TranslationKey } from "@/lib/i18n/locales/vi";

type Props = {
  user: AdminUserItem;
  onSaved: (updated: AdminUserItem) => void;
  trigger?: React.ReactNode;
};

export function UserRoleEditDialog({ user, onSaved, trigger }: Props) {
  const currentUserId = useAuth((s) => s.user?.id);
  const isSelf = currentUserId === user.id;
  const t = useTranslations();

  const [open, setOpen] = useState(false);
  const [role, setRole] = useState(user.role);
  const [isActive, setIsActive] = useState(user.is_active);
  const [submitting, setSubmitting] = useState(false);

  function handleOpenChange(next: boolean) {
    if (!next) {
      setRole(user.role);
      setIsActive(user.is_active);
    }
    setOpen(next);
  }

  async function handleSave() {
    setSubmitting(true);
    try {
      const updated = await endpoints.admin.updateUser(user.id, {
        role: role !== user.role ? role : undefined,
        is_active: isActive !== user.is_active ? isActive : undefined,
      });
      onSaved(updated);
      toast.success(t("admin.users.edit.toast.success", { name: user.full_name }));
      setOpen(false);
    } catch {
      toast.error(t("admin.users.edit.toast.error"));
    } finally {
      setSubmitting(false);
    }
  }

  const initials = user.full_name
    .split(" ")
    .map((n) => n[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger
        render={
          trigger ? (
            <span>{trigger}</span>
          ) : (
            <Button variant="outline" size="sm">
              {t("admin.users.edit.trigger")}
            </Button>
          )
        }
      />
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>{t("admin.users.edit.title")}</DialogTitle>
          <DialogDescription>{t("admin.users.edit.desc")}</DialogDescription>
        </DialogHeader>

        {/* User info */}
        <div className="flex items-center gap-3 py-1">
          {user.avatar_url ? (
            <img
              src={user.avatar_url}
              alt={user.full_name}
              className="size-10 rounded-full object-cover shrink-0"
            />
          ) : (
            <div className="size-10 rounded-full bg-primary/10 flex items-center justify-center text-sm font-semibold text-primary shrink-0">
              {initials}
            </div>
          )}
          <div className="min-w-0">
            <div className="font-medium text-sm truncate">{user.full_name}</div>
            <div className="text-xs text-muted-foreground truncate">{user.email}</div>
          </div>
        </div>

        <div className="space-y-4 py-1">
          {/* Role */}
          <div className="space-y-1.5">
            <Label htmlFor="role-select">{t("admin.users.edit.role")}</Label>
            {isSelf ? (
              <p className="text-xs text-muted-foreground">
                {t("admin.users.edit.role.self")}
              </p>
            ) : (
              <Select value={role} onValueChange={(v) => { if (v !== null) setRole(v); }}>
                <SelectTrigger id="role-select" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {ROLE_OPTIONS.map((r) => (
                    <SelectItem key={r} value={r}>
                      {t(`role.${r}` as TranslationKey)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          </div>

          {/* Active toggle */}
          <div className="space-y-1.5">
            <Label>{t("admin.users.edit.status")}</Label>
            <div className="flex items-center gap-3">
              <button
                type="button"
                role="switch"
                aria-checked={isActive}
                onClick={() => setIsActive((v) => !v)}
                className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 ${
                  isActive ? "bg-primary" : "bg-input"
                }`}
              >
                <span
                  className={`pointer-events-none block size-4 rounded-full bg-background shadow-lg ring-0 transition-transform ${
                    isActive ? "translate-x-4" : "translate-x-0"
                  }`}
                />
              </button>
              <span className="text-sm">
                {isActive
                  ? t("admin.users.status.active")
                  : t("admin.users.status.inactive")}
              </span>
            </div>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)} disabled={submitting}>
            {t("admin.users.edit.cancel")}
          </Button>
          <Button onClick={handleSave} disabled={submitting}>
            {submitting && <Loader2 className="size-4 mr-2 animate-spin" />}
            {t("admin.users.edit.save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
