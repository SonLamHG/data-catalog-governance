"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { toast } from "sonner";
import { Sparkles, Loader2 } from "lucide-react";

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
import { useAuth } from "@/lib/auth";
import { endpoints } from "@/lib/endpoints";
import { ApiError } from "@/lib/api";

const schema = z.object({
  email: z.string().email("Email không hợp lệ"),
  password: z.string().min(1, "Nhập mật khẩu"),
});

type FormValues = z.infer<typeof schema>;

export default function LoginPage() {
  const router = useRouter();
  const { setAuth, token } = useAuth();
  const [hydrated, setHydrated] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => { setHydrated(true); }, []);
  useEffect(() => {
    if (hydrated && token) router.replace("/dashboard");
  }, [hydrated, token, router]);

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      email: "steward@example.com",
      password: "password123",
    },
  });

  async function onSubmit(values: FormValues) {
    setSubmitting(true);
    try {
      const res = await endpoints.auth.login(values.email, values.password);
      setAuth(res.access_token, res.user);
      toast.success(`Xin chào, ${res.user.full_name}`);
      router.replace("/dashboard");
    } catch (err) {
      const msg =
        err instanceof ApiError ? String(err.message) : "Lỗi kết nối";
      toast.error("Đăng nhập thất bại", { description: msg });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex-1 flex items-center justify-center bg-slate-50 p-4">
      <Card className="w-full max-w-md">
        <CardHeader className="space-y-4">
          <div className="size-10 rounded-lg bg-primary text-primary-foreground flex items-center justify-center">
            <Sparkles className="size-5" />
          </div>
          <div>
            <CardTitle className="text-xl">AI20K Data Catalog</CardTitle>
            <CardDescription>Đăng nhập để truy cập hệ thống</CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={form.handleSubmit(onSubmit)}
            className="space-y-4"
            noValidate
          >
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                {...form.register("email")}
              />
              {form.formState.errors.email && (
                <p className="text-xs text-red-600">
                  {form.formState.errors.email.message}
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">Mật khẩu</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                {...form.register("password")}
              />
              {form.formState.errors.password && (
                <p className="text-xs text-red-600">
                  {form.formState.errors.password.message}
                </p>
              )}
            </div>
            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting && <Loader2 className="size-4 mr-2 animate-spin" />}
              Đăng nhập
            </Button>

            <div className="text-xs text-slate-500 pt-2 border-t space-y-1">
              <div className="font-medium text-slate-700">
                Tài khoản demo:
              </div>
              <div>
                <code className="bg-slate-100 px-1 rounded">
                  steward@example.com
                </code>{" "}
                / <code className="bg-slate-100 px-1 rounded">password123</code>
              </div>
              <div>
                <code className="bg-slate-100 px-1 rounded">
                  admin@example.com
                </code>{" "}
                / <code className="bg-slate-100 px-1 rounded">password123</code>
              </div>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
