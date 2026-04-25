import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/types/api";

type LineageEdge = components["schemas"]["LineageEdge"];

export function LineageList({
  incoming,
  outgoing,
}: {
  incoming: LineageEdge[];
  outgoing: LineageEdge[];
}) {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Đầu vào ({incoming.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {incoming.length === 0 ? (
            <div className="text-sm text-slate-500">—</div>
          ) : (
            <ul className="space-y-2 text-sm">
              {incoming.map((e) => (
                <li
                  key={e.id}
                  className="flex items-center gap-2 rounded border border-slate-200 p-2 dark:border-slate-700"
                >
                  <Badge variant="outline" className="font-normal">
                    {e.source_system ?? "external"}
                  </Badge>
                  <span className="text-slate-400">→</span>
                  <span>{e.source_dataset_name ?? e.source_reference ?? "—"}</span>
                  <Badge variant="secondary" className="ml-auto text-[10px] font-normal">
                    {e.edge_type}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Đầu ra ({outgoing.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {outgoing.length === 0 ? (
            <div className="text-sm text-slate-500">—</div>
          ) : (
            <ul className="space-y-2 text-sm">
              {outgoing.map((e) => (
                <li
                  key={e.id}
                  className="flex items-center gap-2 rounded border border-slate-200 p-2 dark:border-slate-700"
                >
                  <span>{e.target_dataset_name ?? "—"}</span>
                  <Badge variant="secondary" className="ml-auto text-[10px] font-normal">
                    {e.edge_type}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
