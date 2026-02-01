"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Cpu,
  Rocket,
  Database,
  Activity,
  ChevronRight,
  Loader2,
  AlertTriangle,
  GitBranch,
  CheckCircle2,
} from "lucide-react";
import { useSpecialists, useCurrentPrompt } from "@/hooks/use-api";
import type { Specialist } from "@/types";

export function SpecialistLab() {
  const [deployingId, setDeployingId] = useState<string | null>(null);
  
  // Fetch specialists from API with 30s polling
  const { data, loading, error, refetch } = useSpecialists(30000);
  
  // Fetch current prompt version
  const { data: promptData, loading: promptLoading } = useCurrentPrompt(60000);
  
  const specialists = data?.specialists || [];
  const promptVersion = promptData?.version || 0;
  const rulesCount = promptData?.rules_count || 0;

  const handleDeploy = async (modelId: string) => {
    setDeployingId(modelId);
    setTimeout(() => setDeployingId(null), 2000);
  };

  const getStatusBadge = (specialist: Specialist) => {
    if (specialist.status === "ready") {
      return (
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald opacity-75" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald" />
        </span>
      );
    }
    if (specialist.status === "training") {
      return <Loader2 className="h-3 w-3 animate-spin text-amber" />;
    }
    return null;
  };

  return (
    <aside className="flex h-full w-72 flex-col border-r border-zinc-800 bg-zinc-950/80 backdrop-blur-xl">
      {/* Header */}
      <div className="border-b border-zinc-800 p-4">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-zinc-400" />
          <h2 className="font-mono text-sm font-medium text-zinc-300">Specialist Lab</h2>
        </div>
        <p className="mt-1 font-mono text-[10px] uppercase tracking-wider text-zinc-600">Fine-tuned Models</p>
      </div>

      {/* Specialist List */}
      <div className="flex-1 overflow-y-auto p-3">
        {/* Error State */}
        {error && (
          <div className="mb-3 flex items-center gap-2 rounded-lg border border-amber/30 bg-amber/5 p-3 font-mono text-[10px] text-amber backdrop-blur-md">
            <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0" />
            <span className="flex-1">{error}</span>
            <Button
              variant="ghost"
              size="sm"
              className="h-5 px-1.5 text-[10px] text-amber hover:text-amber"
              onClick={() => refetch()}
            >
              Retry
            </Button>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="space-y-2">
            {[1, 2, 3].map((i) => (
              <div key={i} className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 backdrop-blur-md">
                <div className="flex items-center justify-between">
                  <Skeleton className="h-4 w-24 bg-zinc-800" />
                  <Skeleton className="h-4 w-12 bg-zinc-800" />
                </div>
                <div className="mt-2 flex items-center justify-between">
                  <Skeleton className="h-3 w-16 bg-zinc-800" />
                  <Skeleton className="h-6 w-16 bg-zinc-800" />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Empty State */}
        {!loading && specialists.length === 0 && (
          <div className="rounded-lg border border-dashed border-zinc-700 bg-zinc-900/30 p-6 text-center backdrop-blur-md">
            <Cpu className="mx-auto h-6 w-6 text-zinc-700" />
            <p className="mt-2 font-mono text-xs text-zinc-500">No specialists yet</p>
            <p className="mt-1 font-mono text-[10px] text-zinc-600">
              Capture 20 learning pairs to train
            </p>
          </div>
        )}

        {/* Specialists List */}
        {!loading && specialists.length > 0 && (
          <div className="space-y-2">
            {specialists.map((specialist) => (
              <div
                key={specialist.model_id}
                className="group rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 backdrop-blur-md transition-all hover:border-emerald/30 hover:bg-zinc-800/50"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    {getStatusBadge(specialist)}
                    <span className="font-mono text-xs font-medium text-zinc-300">
                      {specialist.domain || "General"}
                    </span>
                  </div>
                  {specialist.status === "ready" ? (
                    <span className="text-[10px] text-emerald font-medium">Ready</span>
                  ) : specialist.status === "training" ? (
                    <span className="text-[10px] text-amber animate-pulse">Training...</span>
                  ) : null}
                </div>
                {specialist.total_uses > 0 && (
                  <div className="mt-1.5 text-[10px] text-zinc-500 font-mono">
                    {specialist.total_uses} task{specialist.total_uses > 1 ? 's' : ''} completed
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Registry Status */}
      <div className="border-t border-zinc-800 p-4">
        {/* Prompt Version Card */}
        <div className="mb-3 rounded-lg border border-emerald/20 bg-emerald/5 p-3 backdrop-blur-md">
          <div className="flex items-center gap-2">
            <GitBranch className="h-3.5 w-3.5 text-emerald" />
            <span className="font-mono text-[10px] uppercase tracking-wider text-emerald">
              Prompt Evolution
            </span>
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className="font-mono text-[10px] text-zinc-500">Generation</span>
            {promptLoading ? (
              <Skeleton className="h-5 w-8 bg-zinc-800" />
            ) : (
              <span className="rounded border border-emerald/30 bg-emerald/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald">
                v{promptVersion}
              </span>
            )}
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span className="font-mono text-[10px] text-zinc-500">Learned Rules</span>
            {promptLoading ? (
              <Skeleton className="h-4 w-6 bg-zinc-800" />
            ) : (
              <span className="font-mono text-xs text-zinc-300">{rulesCount}</span>
            )}
          </div>
        </div>

        {/* Registry Stats */}
        <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 backdrop-blur-md">
          <div className="flex items-center gap-2">
            <Database className="h-3.5 w-3.5 text-zinc-500" />
            <span className="font-mono text-[10px] uppercase tracking-wider text-zinc-500">
              Registry
            </span>
          </div>
          <div className="mt-3 space-y-2">
            {loading ? (
              <>
                <Skeleton className="h-4 w-full bg-zinc-800" />
                <Skeleton className="h-4 w-full bg-zinc-800" />
                <Skeleton className="h-4 w-full bg-zinc-800" />
              </>
            ) : (
              <>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] text-zinc-500">Trained</span>
                  <span className="font-mono text-xs font-semibold text-emerald">
                    {data?.total || 0}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] text-zinc-500">Ready</span>
                  <div className="flex items-center gap-1">
                    <CheckCircle2 className="h-3 w-3 text-cyan" />
                    <span className="font-mono text-xs font-semibold text-cyan">
                      {data?.ready || 0}
                    </span>
                  </div>
                </div>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] text-zinc-500">Training</span>
                  <span className="font-mono text-xs font-semibold text-amber">
                    {data?.training || 0}
                  </span>
                </div>
              </>
            )}
          </div>
        </div>
        <Button
          variant="ghost"
          className="mt-3 w-full justify-between font-mono text-[10px] text-zinc-500 hover:text-zinc-300"
        >
          View All Specialists
          <ChevronRight className="h-3 w-3" />
        </Button>
      </div>
    </aside>
  );
}
