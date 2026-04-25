"use client";

import { memo, useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useNodesInitialized,
  useReactFlow,
  type Edge as RFEdge,
  type Node as RFNode,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Database, Eye, Loader2, Network, Server } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { endpoints, type LineageGraphResponse } from "@/lib/endpoints";

import { ColumnLineageDrawer } from "./column-lineage-drawer";

const FIT_VIEW_OPTIONS = { padding: 0.2, minZoom: 0.15, maxZoom: 1.4, duration: 200 };
const COL_WIDTH = 360;
const ROW_GAP = 32;
const DATASET_HEIGHT = 56;
const SYSTEM_HEIGHT = 44;

type ImpactNode = LineageGraphResponse["nodes"][number];
type ImpactEdge = LineageGraphResponse["edges"][number];

type FlowNodeData = {
  label: string;
  datasetId?: number | null;
  isRoot?: boolean;
  onOpen?: (id: number) => void;
};

const DatasetNode = memo(function DatasetNode({
  data,
}: NodeProps<RFNode<FlowNodeData, "dataset">>) {
  const { label, datasetId, isRoot, onOpen } = data;
  const clickable = !isRoot && datasetId != null && onOpen != null;
  return (
    <>
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-none !bg-slate-300 dark:!bg-slate-600"
      />
      <div
        role={clickable ? "button" : undefined}
        tabIndex={clickable ? 0 : undefined}
        onClick={() => clickable && onOpen && datasetId != null && onOpen(datasetId)}
        onKeyDown={(e) => {
          if (
            (e.key === "Enter" || e.key === " ") &&
            clickable &&
            onOpen &&
            datasetId != null
          ) {
            e.preventDefault();
            onOpen(datasetId);
          }
        }}
        className={cn(
          "flex h-14 w-[220px] items-center gap-2.5 rounded-lg border px-3 text-sm shadow-sm transition-colors",
          isRoot
            ? "border-emerald-400 bg-emerald-50 text-emerald-900 ring-2 ring-emerald-400/50 dark:border-emerald-500 dark:bg-emerald-950/60 dark:text-emerald-100"
            : clickable
              ? "cursor-pointer border-slate-200 bg-white hover:border-slate-400 hover:shadow-md dark:border-slate-700 dark:bg-slate-900 dark:hover:border-slate-500"
              : "border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900",
        )}
      >
        <div
          className={cn(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-md",
            isRoot
              ? "bg-emerald-500 text-white dark:bg-emerald-600"
              : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
          )}
        >
          {isRoot ? <Eye className="h-4 w-4" /> : <Database className="h-4 w-4" />}
        </div>
        <div className="min-w-0 flex-1 truncate font-medium">{label}</div>
      </div>
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-none !bg-slate-300 dark:!bg-slate-600"
      />
    </>
  );
});

const SourceSystemNode = memo(function SourceSystemNode({
  data,
}: NodeProps<RFNode<FlowNodeData, "source_system">>) {
  return (
    <>
      <div className="flex h-11 w-[160px] items-center gap-2 rounded-full border border-sky-200 bg-sky-50 px-3 text-xs font-medium text-sky-900 shadow-sm dark:border-sky-800 dark:bg-sky-950/50 dark:text-sky-100">
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-sky-500 text-white">
          <Server className="h-3.5 w-3.5" />
        </div>
        <span className="truncate">{data.label}</span>
      </div>
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-none !bg-sky-400"
      />
    </>
  );
});

const nodeTypes = {
  dataset: DatasetNode,
  source_system: SourceSystemNode,
};

function buildLayered({
  upstream,
  downstream,
  rootDatasetId,
  rootName,
  rootSystem,
}: {
  upstream: LineageGraphResponse | undefined;
  downstream: LineageGraphResponse | undefined;
  rootDatasetId: number;
  rootName: string;
  rootSystem: string | null;
}) {
  // Group nodes into columns by signed depth: upstream nodes get negative depth,
  // root = 0, downstream = positive. Source-system nodes only appear upstream.
  const columns = new Map<number, ImpactNode[]>();
  const allEdges: ImpactEdge[] = [];

  const seenKeys = new Set<string>();

  function addNode(n: ImpactNode, signedDepth: number) {
    if (seenKeys.has(n.key)) return;
    seenKeys.add(n.key);
    const list = columns.get(signedDepth) ?? [];
    list.push(n);
    columns.set(signedDepth, list);
  }

  // Root
  addNode(
    {
      key: `ds:${rootDatasetId}`,
      dataset_id: rootDatasetId,
      name: rootName,
      source_system: rootSystem,
      is_root: true,
      depth: 0,
    },
    0,
  );

  if (upstream) {
    for (const n of upstream.nodes) {
      if (n.is_root) continue;
      addNode(n, -Math.max(1, n.depth));
    }
    allEdges.push(...upstream.edges);
  }
  if (downstream) {
    for (const n of downstream.nodes) {
      if (n.is_root) continue;
      addNode(n, Math.max(1, n.depth));
    }
    allEdges.push(...downstream.edges);
  }

  // Layout: column = signedDepth * COL_WIDTH; rows centered around y=0
  const sortedDepths = [...columns.keys()].sort((a, b) => a - b);
  const minDepth = sortedDepths[0] ?? 0;

  const positioned: RFNode<FlowNodeData>[] = [];
  for (const depth of sortedDepths) {
    const col = columns.get(depth)!;
    const heights = col.map((n) =>
      n.dataset_id == null ? SYSTEM_HEIGHT : DATASET_HEIGHT,
    );
    const totalH = heights.reduce((s, h) => s + h, 0) + ROW_GAP * (col.length - 1);
    let y = -totalH / 2;
    col.forEach((n, idx) => {
      positioned.push({
        id: n.key,
        type: n.dataset_id == null ? "source_system" : "dataset",
        data: {
          label: n.name,
          datasetId: n.dataset_id,
          isRoot: n.is_root,
        },
        position: { x: (depth - minDepth) * COL_WIDTH, y },
      });
      y += heights[idx] + ROW_GAP;
    });
  }

  // Dedupe edges by id (upstream + downstream may include the same edge if a
  // dataset has both a source and target relation — unlikely but defensive)
  const edgeMap = new Map<number, ImpactEdge>();
  for (const e of allEdges) edgeMap.set(e.id, e);

  return { nodes: positioned, edges: [...edgeMap.values()] };
}

function ImpactGraphInner({
  datasetId,
  datasetName,
  rootSystem,
  depth,
  onEdgeClick,
}: {
  datasetId: number;
  datasetName: string;
  rootSystem: string | null;
  depth: number;
  onEdgeClick: (edge: ImpactEdge) => void;
}) {
  const router = useRouter();
  const nodesInitialized = useNodesInitialized();
  const { fitView } = useReactFlow();

  const upstream = useQuery({
    queryKey: ["lineage-upstream", datasetId, depth],
    queryFn: () => endpoints.lineage.upstream(datasetId, depth),
  });
  const downstream = useQuery({
    queryKey: ["lineage-downstream", datasetId, depth],
    queryFn: () => endpoints.lineage.downstream(datasetId, depth),
  });

  const { nodes, edges } = useMemo(() => {
    const layered = buildLayered({
      upstream: upstream.data,
      downstream: downstream.data,
      rootDatasetId: datasetId,
      rootName: datasetName,
      rootSystem,
    });
    const openDataset = (id: number) => router.push(`/catalog/${id}`);
    const rfNodes: RFNode[] = layered.nodes.map((n) =>
      n.type === "dataset"
        ? { ...n, data: { ...n.data, onOpen: openDataset } }
        : { ...n },
    );
    const rfEdges: RFEdge[] = layered.edges.map((e) => {
      const src =
        e.source_dataset_id != null ? `ds:${e.source_dataset_id}` : `sys:${e.source_system}`;
      const tgt = `ds:${e.target_dataset_id}`;
      const opacity = Math.max(0.55, e.confidence ?? 0.85);
      return {
        id: `e:${e.id}`,
        source: src,
        target: tgt,
        label: e.edge_type,
        labelBgPadding: [6, 3],
        labelBgBorderRadius: 6,
        labelStyle: { fontSize: 10, fontWeight: 500, fill: "rgb(71 85 105)" },
        labelBgStyle: {
          fill: "rgba(255,255,255,0.95)",
          stroke: "rgb(226 232 240)",
        },
        type: "default",
        animated: true,
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 16,
          height: 16,
          color: "rgb(100 116 139)",
        },
        style: {
          stroke: "rgb(100 116 139)",
          strokeWidth: 1.5,
          strokeOpacity: opacity,
          cursor: "pointer",
        },
        data: { edge: e },
      };
    });
    return { nodes: rfNodes, edges: rfEdges };
  }, [upstream.data, downstream.data, datasetId, datasetName, rootSystem, router]);

  useEffect(() => {
    if (!nodesInitialized) return;
    fitView(FIT_VIEW_OPTIONS);
    const raf = requestAnimationFrame(() => fitView(FIT_VIEW_OPTIONS));
    return () => cancelAnimationFrame(raf);
  }, [nodesInitialized, nodes.length, edges.length, fitView]);

  const isLoading = upstream.isLoading || downstream.isLoading;

  return (
    <>
      {isLoading && (
        <div className="absolute right-3 top-3 z-10 flex items-center gap-1 rounded-full border border-slate-200 bg-white/90 px-2.5 py-1 text-[10px] font-medium text-slate-600 backdrop-blur-sm dark:border-slate-700 dark:bg-slate-900/90 dark:text-slate-300">
          <Loader2 className="h-3 w-3 animate-spin" /> Đang tải...
        </div>
      )}
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={FIT_VIEW_OPTIONS}
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
        zoomOnDoubleClick={false}
        onEdgeClick={(_, edge) => {
          const e = (edge.data as { edge: ImpactEdge } | undefined)?.edge;
          if (e) onEdgeClick(e);
        }}
      >
        <Background
          gap={20}
          size={1}
          color="rgb(203 213 225)"
          className="dark:opacity-30"
        />
        <Controls
          showInteractive={false}
          className="!bottom-3 !left-3 !rounded-md !border !border-slate-200 !bg-white !shadow-sm dark:!border-slate-700 dark:!bg-slate-900"
        />
      </ReactFlow>
    </>
  );
}

export function LineageImpactView({
  datasetId,
  datasetName,
  rootSystem,
}: {
  datasetId: number;
  datasetName: string;
  rootSystem: string | null;
}) {
  const [depth, setDepth] = useState(3);
  const [drawerEdge, setDrawerEdge] = useState<ImpactEdge | null>(null);

  const upstream = useQuery({
    queryKey: ["lineage-upstream", datasetId, depth],
    queryFn: () => endpoints.lineage.upstream(datasetId, depth),
  });
  const downstream = useQuery({
    queryKey: ["lineage-downstream", datasetId, depth],
    queryFn: () => endpoints.lineage.downstream(datasetId, depth),
  });

  const isInitialLoading = upstream.isLoading || downstream.isLoading;
  const totalEdges = (upstream.data?.edges.length ?? 0) + (downstream.data?.edges.length ?? 0);

  if (isInitialLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-8 w-32" />
        <Skeleton className="h-[520px] w-full" />
      </div>
    );
  }

  if (totalEdges === 0) {
    return (
      <div className="flex h-[320px] flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-slate-200 bg-slate-50/50 dark:border-slate-800 dark:bg-slate-900/30">
        <Network className="h-8 w-8 text-slate-400" />
        <p className="text-sm text-slate-500 dark:text-slate-400">Không có lineage trên/dưới dòng</p>
        <p className="text-xs text-slate-400">Tăng độ sâu hoặc thêm lineage qua API</p>
      </div>
    );
  }

  const edgeLabel = drawerEdge
    ? `${drawerEdge.source_dataset_name ?? drawerEdge.source_system} → ${drawerEdge.target_dataset_name}`
    : null;

  return (
    <>
      <div className="mb-3 flex items-center gap-2 text-xs">
        <span className="text-slate-500">Độ sâu:</span>
        {[1, 2, 3, 5].map((d) => (
          <Button
            key={d}
            size="sm"
            variant={depth === d ? "default" : "outline"}
            className="h-6 px-2 text-[10px]"
            onClick={() => setDepth(d)}
          >
            {d}
          </Button>
        ))}
        <span className="ml-auto text-[10px] text-slate-400">
          {totalEdges} cạnh — Click vào edge để xem column lineage
        </span>
      </div>

      <div className="relative h-[520px] overflow-hidden rounded-lg border border-slate-200 bg-gradient-to-br from-slate-50 to-white dark:border-slate-800 dark:from-slate-950 dark:to-slate-900">
        <ReactFlowProvider>
          <ImpactGraphInner
            datasetId={datasetId}
            datasetName={datasetName}
            rootSystem={rootSystem}
            depth={depth}
            onEdgeClick={(e) => setDrawerEdge(e)}
          />
        </ReactFlowProvider>
      </div>

      <ColumnLineageDrawer
        edgeId={drawerEdge?.id ?? null}
        edgeLabel={edgeLabel}
        open={drawerEdge != null}
        onOpenChange={(open) => !open && setDrawerEdge(null)}
      />
    </>
  );
}
