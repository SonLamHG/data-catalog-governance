"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Database, Loader2 } from "lucide-react";
import { useAuth } from "@/lib/auth";

export default function Home() {
  const router = useRouter();
  const user = useAuth((s) => s.user);
  const token = useAuth((s) => s.token);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setHydrated(true);
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    if (!token) {
      router.replace("/login");
      return;
    }
    if (!user) return;
    const GOVERNANCE_ROLES = ["admin", "data_steward", "dqo", "auditor"];
    const isViewerOnly =
      user.roles?.includes("viewer") &&
      !user.roles.some((r) => GOVERNANCE_ROLES.includes(r));
    router.replace(isViewerOnly ? "/search" : "/dashboard");
  }, [hydrated, token, user, router]);

  return (
    <div className="fixed inset-0 flex items-center justify-center bg-background">
      <div className="flex flex-col items-center gap-3">
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-blue-600 text-white shadow-md">
          <Database className="h-6 w-6" />
        </div>
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
      </div>
    </div>
  );
}
