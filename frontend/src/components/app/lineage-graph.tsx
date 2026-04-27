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
import {
  buildLineageGraph,
  layoutLR,
  type FlowNodeData,
} from "@/lib/lineage-graph";
import type { components } from "@/types/api";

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
        className="!h-2 !w-2 !border-none !bg-slate-300 dark:!bg-slate-600"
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
              ? "cursor-pointer border-slate-200 bg-white hover:border-slate-400 hover:shadow-md dark:border-slate-700 dark:bg-slate-900 dark:hover:border-slate-500"
              : "border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900",
        )}
      >
        <div
          className={cn(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-md",
            isFocus
              ? "bg-emerald-500 text-white dark:bg-emerald-600"
              : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
          )}
        >
          {isFocus ? <Eye className="h-4 w-4" /> : <Database className="h-4 w-4" />}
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
        className="!bottom-3 !left-3 !rounded-md !border !border-slate-200 !bg-white !shadow-sm dark:!border-slate-700 dark:!bg-slate-900"
      />
    </ReactFlow>
  );
}

export function LineageGraph(props: LineageGraphProps) {
  if (props.incoming.length === 0 && props.outgoing.length === 0) {
    return (
      <div className="flex h-[320px] flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-slate-200 bg-slate-50/50 dark:border-slate-800 dark:bg-slate-900/30">
        <Network className="h-8 w-8 text-slate-400" />
        <p className="text-sm text-slate-500 dark:text-slate-400">Chưa có lineage cho dataset này</p>
        <p className="text-xs text-slate-400">Import từ CSV hoặc đăng ký lineage qua API để hiển thị sơ đồ</p>
      </div>
    );
  }

  const totalEdges = props.incoming.length + props.outgoing.length;
  const nodeCount = countLineageNodes(props.incoming, props.outgoing);

  return (
    <div className="relative h-[520px] overflow-hidden rounded-lg border border-slate-200 bg-gradient-to-br from-slate-50 to-white dark:border-slate-800 dark:from-slate-950 dark:to-slate-900">
      <ReactFlowProvider>
        <LineageGraphInner key={`lineage-${props.datasetId}`} {...props} />
      </ReactFlowProvider>
      <div className="pointer-events-none absolute right-3 top-3 rounded-full border border-slate-200 bg-white/90 px-2.5 py-1 text-[10px] font-medium text-slate-600 backdrop-blur-sm dark:border-slate-700 dark:bg-slate-900/90 dark:text-slate-300">
        {totalEdges} cạnh · {nodeCount} nút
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
