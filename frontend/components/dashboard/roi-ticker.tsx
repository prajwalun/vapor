"use client";

import React, { useEffect, useState } from "react";
import {
  CircleDot,
  TrendingDown,
  Zap,
  Hash,
  CheckCircle2,
  Cpu,
} from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { useStats, useTraceStream } from "@/hooks/use-api";
import { motion, AnimatePresence } from "framer-motion";

interface MetricCardProps {
  icon: React.ReactNode;
  label: string;
  loading?: boolean;
  children: React.ReactNode;
  highlight?: boolean;
}

function MetricCard({ icon, label, loading, children, highlight }: MetricCardProps) {
  return (
    <div className={`flex items-center gap-4 rounded-lg border px-4 py-3 backdrop-blur-md transition-all ${
      highlight 
        ? "border-emerald/40 bg-emerald/5" 
        : "border-zinc-800 bg-zinc-900/50"
    }`}>
      <div className={`flex h-10 w-10 items-center justify-center rounded-lg ${
        highlight ? "bg-emerald/20 text-emerald" : "bg-zinc-800 text-zinc-400"
      }`}>
        {icon}
      </div>
      <div className="flex-1">
        <p className="font-mono text-[10px] uppercase tracking-wider text-zinc-500">{label}</p>
        <div className="mt-0.5">
          {loading ? <Skeleton className="h-5 w-24 bg-zinc-800" /> : children}
        </div>
      </div>
    </div>
  );
}

interface CircularProgressProps {
  value: number;
  max: number;
  loading?: boolean;
}

function CircularProgress({ value, max, loading }: CircularProgressProps) {
  if (loading) {
    return <Skeleton className="h-10 w-24" />;
  }

  const percentage = max > 0 ? (value / max) * 100 : 0;
  const circumference = 2 * Math.PI * 16;
  const strokeDashoffset = circumference - (percentage / 100) * circumference;

  return (
    <div className="flex items-center gap-2">
      <svg width="40" height="40" className="-rotate-90">
        <circle
          cx="20"
          cy="20"
          r="16"
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          className="text-secondary"
        />
        <circle
          cx="20"
          cy="20"
          r="16"
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          strokeLinecap="round"
          className="text-emerald transition-all duration-500"
        />
      </svg>
      <span className="font-mono text-sm font-semibold text-foreground">
        {value}/{max}
      </span>
    </div>
  );
}

interface ROITickerProps {
  sessionId?: string;  // Optional session for SSE sync
}

export function ROITicker({ sessionId }: ROITickerProps = {}) {
  // Fetch stats with 10s polling
  const { data: stats, loading, error, refetch } = useStats(10000);
  
  // Track SSE-based learning pair count for real-time updates
  const { events } = useTraceStream({ sessionId, maxEvents: 50, paused: false });
  const [sseLearningPairs, setSseLearningPairs] = useState(0);
  const [showCelebration, setShowCelebration] = useState(false);

  // Count Learning Pairs from SSE stream
  useEffect(() => {
    const learningPairEvents = events.filter(
      (e) => e.message.toLowerCase().includes("learning pair") || 
             e.message.toLowerCase().includes("golden pair") || 
             e.metadata?.pair_id
    );
    
    const newCount = learningPairEvents.length;
    if (newCount > sseLearningPairs) {
      // New Learning Pair captured - show celebration
      setShowCelebration(true);
      setTimeout(() => setShowCelebration(false), 2000);
      
      // Refetch stats to get accurate totals
      refetch();
    }
    setSseLearningPairs(newCount);
  }, [events, sseLearningPairs, refetch]);

  // Per-domain progress (closest to graduation)
  const closestDomain = stats?.closest_to_graduation;
  const pairsReady = closestDomain?.pairs || 0;
  const threshold = stats?.fine_tuning_threshold || 20;
  const domainName = closestDomain?.domain || "No active domain";
  const pairsRemaining = closestDomain?.remaining || 25;
  
  const specialists = stats?.ready_specialists || 0;
  const trainingSpecialists = stats?.training_specialists || 0;
  const trainingCost = stats?.estimated_training_cost || 0;
  const tasksCompleted = stats?.total_tasks_completed || 0;

  // Real cost data from Weave traces (if available)
  const actualOperatorCost = stats?.operator_cost_usd || 0;
  const actualOptimizerCost = stats?.optimizer_cost_usd || 0;
  const actualSpecialistCost = stats?.specialist_cost_usd || 0;
  const totalActualCost = stats?.total_cost_usd || 0;
  const projectedSavings = stats?.projected_savings_usd || 0;
  const savingsPercent = stats?.savings_percentage || (specialists > 0 ? 99.6 : 0);
  const optimizerInterventions = stats?.optimizer_interventions || 0;
  const healingSuccessRate = stats?.healing_success_rate || 0;

  // Fallback cost estimates if no real data yet
  const O3_MINI_COST_PER_TASK = 4.50;
  const SPECIALIST_COST_PER_TASK = 0.02;
  const hasRealCostData = totalActualCost > 0;

  return (
    <footer className="sticky bottom-0 z-10 border-t border-zinc-800 bg-zinc-950/90 px-4 py-3 backdrop-blur-xl">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {/* Distillation Progress with celebration - shows closest domain to graduation */}
        <MetricCard
          icon={
            <div className="relative">
              <CircleDot className="h-5 w-5" />
              <AnimatePresence>
                {showCelebration && (
                  <motion.div
                    initial={{ scale: 0, opacity: 1 }}
                    animate={{ scale: 2, opacity: 0 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.5 }}
                    className="absolute -inset-2"
                  >
                    <CheckCircle2 className="h-9 w-9 text-emerald" />
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          }
          label={showCelebration ? "Pair Captured" : (
            closestDomain?.domain 
              ? `Next: ${closestDomain.domain.replace(/^(www\.)?/, '').slice(0, 15)}...`
              : "Distillation Progress"
          )}
          loading={loading}
          highlight={showCelebration}
        >
          <div className="flex items-center gap-2">
            <CircularProgress value={pairsReady} max={threshold} loading={loading} />
            {pairsRemaining > 0 && pairsRemaining < 25 && (
              <span className="text-[10px] text-zinc-500">
                {pairsRemaining} more
              </span>
            )}
          </div>
        </MetricCard>

        {/* Cost Arbitrage */}
        <MetricCard
          icon={<TrendingDown className="h-5 w-5" />}
          label={hasRealCostData ? "Actual Cost" : (specialists > 0 ? "Cost Arbitrage (Active)" : "Cost Arbitrage (Projected)")}
          loading={loading}
          highlight={specialists > 0 || hasRealCostData}
        >
          <div className="flex items-center gap-2">
            {hasRealCostData ? (
              // Show actual costs from Weave traces
              <>
                <span className="font-mono text-sm font-semibold text-foreground">
                  ${totalActualCost.toFixed(2)}
                </span>
                {projectedSavings > 0 && (
                  <span className="rounded bg-emerald/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald">
                    Save ${projectedSavings.toFixed(2)}
                  </span>
                )}
              </>
            ) : specialists > 0 ? (
              // Active savings - show actual per-task costs
              <>
                <span className="font-mono text-sm text-muted-foreground line-through">
                  ${O3_MINI_COST_PER_TASK.toFixed(2)}
                </span>
                <span className="text-muted-foreground">→</span>
                <span className="font-mono text-sm font-semibold text-emerald">
                  ${SPECIALIST_COST_PER_TASK.toFixed(2)}
                </span>
                <span className="rounded bg-emerald/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald">
                  -{savingsPercent.toFixed(0)}%
                </span>
              </>
            ) : (
              // No specialists yet - show projected savings
              <>
                <span className="font-mono text-sm text-zinc-500">
                  ${O3_MINI_COST_PER_TASK.toFixed(2)}/task
                </span>
                <span className="text-muted-foreground">→</span>
                <span className="font-mono text-sm text-zinc-400">
                  ${SPECIALIST_COST_PER_TASK.toFixed(2)}
                </span>
                <span className="rounded bg-zinc-700 px-1.5 py-0.5 text-[10px] font-medium text-zinc-400">
                  pending
                </span>
              </>
            )}
          </div>
        </MetricCard>

        {/* Ready Specialists */}
        <MetricCard
          icon={<Zap className="h-5 w-5" />}
          label="Ready Specialists"
          loading={loading}
          highlight={specialists > 0 || trainingSpecialists > 0}
        >
          <div className="flex items-center gap-2">
            <span className={`font-mono text-sm font-semibold ${specialists > 0 ? "text-cyan" : "text-zinc-500"}`}>
              {specialists}
            </span>
            {trainingSpecialists > 0 && (
              <span className="text-amber-400 text-xs">
                +{trainingSpecialists} training
              </span>
            )}
            <span className="text-sm text-muted-foreground">
              {trainingSpecialists > 0 
                ? "" 
                : specialists > 0 
                  ? "Active" 
                  : `Need ${threshold - pairsReady} more pairs`}
            </span>
          </div>
        </MetricCard>

        {/* Training Status */}
        <MetricCard
          icon={<Hash className="h-5 w-5" />}
          label={stats?.ready_for_fine_tuning ? "Ready to Train!" : "Est. Training Cost"}
          loading={loading}
        >
          <div className="flex items-baseline gap-1">
            <span className="font-mono text-sm font-semibold text-foreground">
              ${trainingCost.toFixed(2)}
            </span>
            <span className="text-[10px] text-muted-foreground">USD</span>
            {stats?.ready_for_fine_tuning && (
              <span className="ml-1 animate-pulse rounded bg-emerald/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald">
                Ready!
              </span>
            )}
          </div>
        </MetricCard>
      </div>

      {/* Error indicator */}
      {error && (
        <p className="mt-2 text-center text-xs text-red-400">
          Failed to load stats: {error}
        </p>
      )}
    </footer>
  );
}
