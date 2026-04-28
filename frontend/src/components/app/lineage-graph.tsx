"use client";

import { useMemo, useEffect, memo } from "react";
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
import { Database, Eye, Network, Server } from "lucide-react";

import { cn } from "@/lib/utils";
import { EmptyState } from "@/components/app/empty-state";
import {
  buildLineageGraph,
  layoutLR,
  type FlowNodeData,
} from "@/lib/lineage-graph";
import type { components } from "@/types/api";
import { useTranslations } from "@/lib/i18n";

type LineageEdge = components["schemas"]["LineageEdge"];

type DatasetNodeData = FlowNodeData & { onOpen?: (id: number) => void };

const DatasetNode = memo(function DatasetNode({
  data,
}: NodeProps<RFNode<DatasetNodeData, "dataset">>) {
  const { label, datasetId, isFocus, onOpen } = data;
  const clickable = !isFocus && datasetId != null && onOpen != null;

  return (
    <>
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-none !bg-border"
      />
      <div
        role={clickable ? "button" : undefined}
        tabIndex={clickable ? 0 : undefined}
        onClick={() => {
          if (clickable && onOpen && datasetId != null) onOpen(datasetId);
        }}
        onKeyDown={(e) => {
          if ((e.key === "Enter" || e.key === " ") && clickable && onOpen && datasetId != null) {
            e.preventDefault();
            onOpen(datasetId);
          }
        }}
        className={cn(
          "flex h-14 w-[220px] items-center gap-2.5 rounded-lg border px-3 text-sm shadow-sm transition-colors",
          isFocus
            ? "border-emerald-400 bg-emerald-50 text-emerald-900 ring-2 ring-emerald-400/50 dark:border-emerald-500 dark:bg-emerald-950/60 dark:text-emerald-100"
            : clickable
              ? "cursor-pointer border-border bg-card text-card-foreground hover:border-foreground/30 hover:shadow-md"
              : "border-border bg-card text-card-foreground",
        )}
      >
        <div
          className={cn(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-md",
            isFocus
              ? "bg-emerald-500 text-white dark:bg-emerald-600"
              : "bg-muted text-muted-foreground",
          )}
        >
          {isFocus ? <Eye className="h-4 w-4" /> : <Database className="h-4 w-4" />}
        </div>
        <div className="min-w-0 flex-1 truncate font-medium">{label}</div>
      </div>
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-none !bg-border"
      />
    </>
  );
});

const SourceSystemNode = memo(function SourceSystemNode({
  data,
}: NodeProps<RFNode<FlowNodeData, "source_system">>) {
  return (
    <>
      <div
        className={cn(
          "flex h-11 w-[160px] items-center gap-2 rounded-full border px-3 text-xs font-medium shadow-sm",
          "border-sky-200 bg-sky-50 text-sky-900",
          "dark:border-sky-800 dark:bg-sky-950/50 dark:text-sky-100",
        )}
      >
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

type LineageGraphProps = {
  datasetId: number;
  datasetName: string;
  incoming: LineageEdge[];
  outgoing: LineageEdge[];
};

const FIT_VIEW_OPTIONS = { padding: 0.2, minZoom: 0.2, maxZoom: 1.4, duration: 200 };

function LineageGraphInner({
  datasetId,
  datasetName,
  incoming,
  outgoing,
}: LineageGraphProps) {
  const router = useRouter();
  const nodesInitialized = useNodesInitialized();
  const { fitView } = useReactFlow();

  const { nodes, edges } = useMemo(() => {
    const graph = buildLineageGraph({
      focusDatasetId: datasetId,
      focusDatasetName: datasetName,
      incoming,
      outgoing,
    });
    const positioned = layoutLR(graph.nodes, graph.edges);
    const openDataset = (id: number) => router.push(`/catalog/${id}`);
    const rfNodes: RFNode[] = positioned.map((n) =>
      n.type === "dataset"
        ? { ...n, data: { ...n.data, onOpen: openDataset } }
        : { ...n },
    );
    const rfEdges: RFEdge[] = graph.edges.map((e) => {
      const confidence = e.data.confidence ?? 0.85;
      const opacity = Math.max(0.55, confidence);
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label,
        labelBgPadding: [6, 3],
        labelBgBorderRadius: 6,
        labelStyle: {
          fontSize: 10,
          fontWeight: 500,
          fill: "rgb(71 85 105)",
        },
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
        },
        data: e.data,
      };
    });
    return { nodes: rfNodes, edges: rfEdges };
  }, [datasetId, datasetName, incoming, outgoing, router]);

  // Re-fit whenever node set actually changes — fitView prop only fires once on mount,
  // but our useMemo can re-emit after data refetch. Wait for measured DOM via
  // useNodesInitialized so fitView sees real node sizes.
  useEffect(() => {
    if (!nodesInitialized) return;
    // Two-phase fit: immediate then after a frame. The first call covers the
    // common case; the rAF call covers cases where the container width is
    // still stabilizing (tab switch, parent layout shift).
    fitView(FIT_VIEW_OPTIONS);
    const raf = requestAnimationFrame(() => fitView(FIT_VIEW_OPTIONS));
    return () => cancelAnimationFrame(raf);
  }, [nodesInitialized, nodes.length, edges.length, fitView]);

  return (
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
    >
      <Background
        gap={20}
        size={1}
        color="rgb(203 213 225)"
        className="dark:opacity-30"
      />
      <Controls
        showInteractive={false}
        className="!bottom-3 !left-3 !rounded-md !border !border-border !bg-card !text-card-foreground !shadow-sm [&_button]:!bg-card [&_button]:!text-card-foreground [&_button]:!border-border"
      />
    </ReactFlow>
  );
}

export function LineageGraph(props: LineageGraphProps) {
  const t = useTranslations();

  if (props.incoming.length === 0 && props.outgoing.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border bg-muted/30">
        <EmptyState
          icon={Network}
          title={t("lineage.empty.title")}
          description={t("lineage.empty.desc")}
        />
      </div>
    );
  }

  const totalEdges = props.incoming.length + props.outgoing.length;
  const nodeCount = countLineageNodes(props.incoming, props.outgoing);

  return (
    <div className="relative h-[520px] overflow-hidden rounded-xl border border-border bg-gradient-to-br from-muted/40 to-card shadow-sm">
      <ReactFlowProvider>
        <LineageGraphInner key={`lineage-${props.datasetId}`} {...props} />
      </ReactFlowProvider>
      <div className="pointer-events-none absolute right-3 top-3 rounded-full border border-border bg-card/85 px-2.5 py-1 text-[10px] font-medium text-muted-foreground backdrop-blur-sm">
        {t("detail.lineage.nodes_edges", { edges: totalEdges, nodes: nodeCount })}
      </div>
    </div>
  );
}

function countLineageNodes(incoming: LineageEdge[], outgoing: LineageEdge[]): number {
  const keys = new Set<string>(["focus"]);
  for (const e of incoming) {
    keys.add(e.source_dataset_id != null ? `ds:${e.source_dataset_id}` : `sys:${e.source_system}`);
  }
  for (const e of outgoing) {
    keys.add(`ds:${e.target_dataset_id}`);
  }
  return keys.size;
}
