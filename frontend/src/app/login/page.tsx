"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import { GoogleLogin } from "@react-oauth/google";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Logo } from "@/components/app/logo";
import { useAuth } from "@/lib/auth";
import { endpoints } from "@/lib/endpoints";
import { ApiError } from "@/lib/api";
import { useTranslations } from "@/lib/i18n";

type FormValues = { email: string; password: string };

const GOVERNANCE_ROLES = ["admin", "data_steward", "dqo", "auditor"];
function getRedirectPath(roles: string[] = []) {
  const isViewerOnly = roles.includes("viewer") && !roles.some((r) => GOVERNANCE_ROLES.includes(r));
  return isViewerOnly ? "/search" : "/dashboard";
}

export default function LoginPage() {
  const router = useRouter();
  const { setAuth, token, user } = useAuth();
  const t = useTranslations();
  const [hydrated, setHydrated] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => { setHydrated(true); }, []);
  useEffect(() => {
    if (hydrated && token) router.replace(getRedirectPath(user?.roles));
  }, [hydrated, token, user, router]);

  const schema = z.object({
    email: z.string().email(t("login.error.email")),
    password: z.string().min(1, t("login.error.password")),
  });

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      email: "steward@example.com",
      password: "password123",
    },
  });

  async function onGoogleSuccess(resp: { credential?: string }) {
    if (!resp.credential) return;
    setSubmitting(true);
    try {
      const res = await endpoints.auth.googleLogin(resp.credential);
      setAuth(res.access_token, res.user);
      toast.success(t("login.toast.success", { name: res.user.full_name }));
      router.replace(getRedirectPath(res.user.roles));
    } catch {
      toast.error(t("login.google.deactivated"));
    } finally {
      setSubmitting(false);
    }
  }

  async function onSubmit(values: FormValues) {
    setSubmitting(true);
    try {
      const res = await endpoints.auth.login(values.email, values.password);
      setAuth(res.access_token, res.user);
      toast.success(t("login.toast.success", { name: res.user.full_name }));
      router.replace(getRedirectPath(res.user.roles));
    } catch (err) {
      const msg =
        err instanceof ApiError ? String(err.message) : t("login.toast.error.connection");
      toast.error(t("login.toast.error"), { description: msg });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex-1 flex items-center justify-center bg-app-bg p-4 relative overflow-hidden">
      {/* Decorative gradient */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-50 dark:opacity-30"
        style={{
          background:
            "radial-gradient(60% 50% at 30% 20%, oklch(0.85 0.12 264.4 / 0.5), transparent 60%), radial-gradient(50% 40% at 80% 80%, oklch(0.85 0.12 200 / 0.35), transparent 60%)",
        }}
      />

      <Card className="w-full max-w-md relative">
        <CardHeader className="space-y-4">
          <Logo size="lg" />
          <div>
            <CardTitle className="text-xl">{t("login.title")}</CardTitle>
            <CardDescription>{t("login.description")}</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={form.handleSubmit(onSubmit)}
            className="space-y-4"
            noValidate
          >
            <div className="space-y-2">
              <Label htmlFor="email">{t("login.email")}</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                className="h-10"
                {...form.register("email")}
              />
              {form.formState.errors.email && (
                <p className="text-xs text-destructive">
                  {form.formState.errors.email.message}
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">{t("login.password")}</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                className="h-10"
                {...form.register("password")}
              />
              {form.formState.errors.password && (
                <p className="text-xs text-destructive">
                  {form.formState.errors.password.message}
                </p>
              )}
            </div>
            <Button
              type="submit"
              size="lg"
              className="w-full"
              disabled={submitting}
            >
              {submitting && <Loader2 className="size-4 mr-2 animate-spin" />}
              {submitting ? t("login.submitting") : t("login.submit")}
            </Button>

            {/* Divider */}
            <div className="relative flex items-center gap-3">
              <div className="flex-1 border-t border-border" />
              <span className="text-xs text-muted-foreground">{t("login.separator")}</span>
              <div className="flex-1 border-t border-border" />
            </div>

            {/* Google SSO */}
            <div className="w-full">
              <GoogleLogin
                onSuccess={onGoogleSuccess}
                onError={() => toast.error(t("login.google.error"))}
                theme="outline"
                shape="rectangular"
              />
            </div>

            <div className="text-xs text-muted-foreground pt-2 border-t border-border space-y-1">
              <div className="font-medium text-foreground">
                {t("login.demo.heading")}
              </div>
              <div>
                <code className="bg-muted px-1.5 py-0.5 rounded font-mono">
                  steward@example.com
                </code>{" "}
                /{" "}
                <code className="bg-muted px-1.5 py-0.5 rounded font-mono">
                  password123
                </code>
              </div>
              <div>
                <code className="bg-muted px-1.5 py-0.5 rounded font-mono">
                  admin@example.com
                </code>{" "}
                /{" "}
                <code className="bg-muted px-1.5 py-0.5 rounded font-mono">
                  password123
                </code>
              </div>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
