import type { components } from "@/types/api";

type LineageEdge = components["schemas"]["LineageEdge"];

export type FlowNodeData = {
  label: string;
  datasetId?: number;
  system?: string;
  isFocus?: boolean;
};

export type FlowNode = {
  id: string;
  type: "dataset" | "source_system";
  data: FlowNodeData;
  position: { x: number; y: number };
};

export type FlowEdgeData = {
  edgeType: string;
  confidence?: number | null;
};

export type FlowEdge = {
  id: string;
  source: string;
  target: string;
  label?: string;
  data: FlowEdgeData;
};

export type BuildLineageGraphInput = {
  focusDatasetId: number;
  focusDatasetName: string;
  incoming: LineageEdge[];
  outgoing: LineageEdge[];
};

const DATASET_NODE_SIZE = { width: 220, height: 56 };
const SOURCE_SYSTEM_NODE_SIZE = { width: 160, height: 44 };

const datasetNodeId = (id: number) => `ds:${id}`;
const systemNodeId = (system: string) => `sys:${system}`;

/**
 * Convert 1-hop lineage edges (from DatasetDetail) into React Flow nodes + edges.
 *
 * Dedupe rules:
 *   - Same dataset referenced across multiple edges → single node (id `ds:<id>`)
 *   - Same source_system referenced across edges with null source_dataset_id →
 *     single pill node (id `sys:<name>`)
 *   - The focus dataset appears exactly once with `isFocus: true`
 */
export function buildLineageGraph(input: BuildLineageGraphInput): {
  nodes: FlowNode[];
  edges: FlowEdge[];
} {
  const { focusDatasetId, focusDatasetName, incoming, outgoing } = input;

  const nodeMap = new Map<string, FlowNode>();

  const focusId = datasetNodeId(focusDatasetId);
  nodeMap.set(focusId, {
    id: focusId,
    type: "dataset",
    data: { label: focusDatasetName, datasetId: focusDatasetId, isFocus: true },
    position: { x: 0, y: 0 },
  });

  const addDatasetNode = (id: number, label: string | null | undefined) => {
    const key = datasetNodeId(id);
    if (nodeMap.has(key)) return key;
    nodeMap.set(key, {
      id: key,
      type: "dataset",
      data: { label: label ?? `dataset #${id}`, datasetId: id },
      position: { x: 0, y: 0 },
    });
    return key;
  };

  const addSystemNode = (system: string, reference?: string | null) => {
    const key = systemNodeId(system);
    if (nodeMap.has(key)) return key;
    nodeMap.set(key, {
      id: key,
      type: "source_system",
      data: {
        label: reference ? `${system} · ${reference}` : system,
        system,
      },
      position: { x: 0, y: 0 },
    });
    return key;
  };

  // Dedupe edges by (source, target) so multiple edges between the same pair
  // merge into one visually — avoids overlapping lines. Merged label = "type1, type2".
  const edgeByPair = new Map<string, FlowEdge>();
  const mergeEdge = (key: string, edge: FlowEdge) => {
    const prev = edgeByPair.get(key);
    if (!prev) {
      edgeByPair.set(key, edge);
      return;
    }
    const existingTypes = (prev.data.edgeType || "").split(",").map((s) => s.trim());
    if (!existingTypes.includes(edge.data.edgeType)) {
      existingTypes.push(edge.data.edgeType);
      prev.data.edgeType = existingTypes.join(", ");
      prev.label = prev.data.edgeType;
    }
    if (edge.data.confidence != null) {
      prev.data.confidence = Math.max(prev.data.confidence ?? 0, edge.data.confidence);
    }
  };

  for (const e of incoming) {
    const sourceKey =
      e.source_dataset_id != null
        ? addDatasetNode(e.source_dataset_id, e.source_dataset_name)
        : addSystemNode(e.source_system, e.source_reference);
    mergeEdge(`${sourceKey}→${focusId}`, {
      id: `e:${e.id}`,
      source: sourceKey,
      target: focusId,
      label: e.edge_type,
      data: { edgeType: e.edge_type, confidence: e.confidence },
    });
  }

  for (const e of outgoing) {
    const targetKey = addDatasetNode(e.target_dataset_id, e.target_dataset_name);
    mergeEdge(`${focusId}→${targetKey}`, {
      id: `e:${e.id}`,
      source: focusId,
      target: targetKey,
      label: e.edge_type,
      data: { edgeType: e.edge_type, confidence: e.confidence },
    });
  }

  return { nodes: Array.from(nodeMap.values()), edges: Array.from(edgeByPair.values()) };
}

/**
 * Manual 3-column LR layout: sources on left, focus in middle, targets on right.
 *
 * Replaces dagre because the 1-hop graph is simple enough that we don't need a
 * general-purpose layered layout, and dagre has been producing positions where
 * fitView fails to include all nodes in some cases.
 */
export function layoutLR(nodes: FlowNode[], edges: FlowEdge[]): FlowNode[] {
  const focusId = nodes.find((n) => n.data.isFocus)?.id;

  const sourceIds = new Set<string>();
  const targetIds = new Set<string>();
  for (const e of edges) {
    if (e.target === focusId) sourceIds.add(e.source);
    if (e.source === focusId) targetIds.add(e.target);
  }

  const sourcesList = nodes.filter((n) => sourceIds.has(n.id));
  const targetsList = nodes.filter((n) => targetIds.has(n.id));

  const COL_X = { source: 0, focus: 420, target: 840 };
  const ROW_GAP = 32;

  const stackY = (
    list: FlowNode[],
    index: number,
  ): number => {
    // Center the stack around y=0
    const heights = list.map((n) =>
      n.type === "source_system" ? SOURCE_SYSTEM_NODE_SIZE.height : DATASET_NODE_SIZE.height,
    );
    const totalHeight = heights.reduce((sum, h) => sum + h, 0) + ROW_GAP * (list.length - 1);
    let y = -totalHeight / 2;
    for (let i = 0; i < index; i++) y += heights[i] + ROW_GAP;
    return y;
  };

  return nodes.map((node) => {
    if (node.id === focusId) {
      return {
        ...node,
        position: { x: COL_X.focus, y: -DATASET_NODE_SIZE.height / 2 },
      };
    }
    if (sourceIds.has(node.id)) {
      const idx = sourcesList.findIndex((n) => n.id === node.id);
      return {
        ...node,
        position: { x: COL_X.source, y: stackY(sourcesList, idx) },
      };
    }
    if (targetIds.has(node.id)) {
      const idx = targetsList.findIndex((n) => n.id === node.id);
      return {
        ...node,
        position: { x: COL_X.target, y: stackY(targetsList, idx) },
      };
    }
    return { ...node, position: { x: 0, y: 0 } };
  });
}
