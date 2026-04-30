"use client";

import { Database, User } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/types/api";
import { useTranslations } from "@/lib/i18n";

type LineageEdge = components["schemas"]["LineageEdge"];

function EdgeMeta({ edge }: { edge: LineageEdge }) {
  const hasMeta = edge.created_by_name || edge.transformation_sql || edge.job_name;
  if (!hasMeta) return null;
  return (
    <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px] text-muted-foreground">
      {edge.created_by_name && (
        <span className="inline-flex items-center gap-1">
          <User className="h-3 w-3" />
          {edge.created_by_name}
        </span>
      )}
      {edge.job_name && (
        <span className="inline-flex items-center gap-1">
          <Database className="h-3 w-3" />
          {edge.job_namespace ? `${edge.job_namespace}.` : ""}
          {edge.job_name}
        </span>
      )}
      {edge.transformation_sql && (
        <code
          className="max-w-[260px] truncate rounded bg-muted px-1 py-0.5 font-mono"
          title={edge.transformation_sql}
        >
          {edge.transformation_sql}
        </code>
      )}
    </div>
  );
}

export function LineageList({
  incoming,
  outgoing,
}: {
  incoming: LineageEdge[];
  outgoing: LineageEdge[];
}) {
  const t = useTranslations();
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">{t("lineage.list.incoming", { count: incoming.length })}</CardTitle>
        </CardHeader>
        <CardContent>
          {incoming.length === 0 ? (
            <div className="text-sm text-muted-foreground">—</div>
          ) : (
            <ul className="space-y-2 text-sm">
              {incoming.map((e) => (
                <li
                  key={e.id}
                  className="rounded-md border border-border p-2 transition-colors hover:bg-muted/40"
                >
                  <div className="flex items-center gap-2">
                    <Badge variant="outline" className="font-normal">
                      {e.source_system ?? "external"}
                    </Badge>
                    <span className="text-muted-foreground">→</span>
                    <span>{e.source_dataset_name ?? e.source_reference ?? "—"}</span>
                    <Badge variant="secondary" className="ml-auto text-[10px] font-normal">
                      {e.edge_type}
                    </Badge>
                  </div>
                  <EdgeMeta edge={e} />
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">{t("lineage.list.outgoing", { count: outgoing.length })}</CardTitle>
        </CardHeader>
        <CardContent>
          {outgoing.length === 0 ? (
            <div className="text-sm text-muted-foreground">—</div>
          ) : (
            <ul className="space-y-2 text-sm">
              {outgoing.map((e) => (
                <li
                  key={e.id}
                  className="rounded-md border border-border p-2 transition-colors hover:bg-muted/40"
                >
                  <div className="flex items-center gap-2">
                    <span>{e.target_dataset_name ?? "—"}</span>
                    <Badge variant="secondary" className="ml-auto text-[10px] font-normal">
                      {e.edge_type}
                    </Badge>
                  </div>
                  <EdgeMeta edge={e} />
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
