"use client";

import { Bell, Settings, User, Cpu } from "lucide-react";
import { Button } from "@/components/ui/button";

export function DashboardHeader() {
  return (
    <header className="sticky top-0 z-20 flex h-12 items-center justify-between border-b border-zinc-800 bg-zinc-950/90 px-4 backdrop-blur-xl">
      {/* Logo */}
      <div className="flex items-center gap-3">
        <div className="flex h-7 w-7 items-center justify-center rounded border border-zinc-700 bg-zinc-800">
          <Cpu className="h-3.5 w-3.5 text-zinc-300" />
        </div>
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-sm font-semibold tracking-tight text-zinc-200">
            VAPOR
          </span>
          <span className="hidden rounded border border-zinc-700 bg-zinc-800/50 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-widest text-zinc-500 sm:inline">
            Model Distillation
          </span>
        </div>
      </div>

      {/* Actions */}
      <div className="flex items-center gap-1">
        <Button
          variant="ghost"
          size="sm"
          className="relative h-7 w-7 p-0 text-zinc-500 hover:text-zinc-300"
        >
          <Bell className="h-3.5 w-3.5" />
          <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-emerald" />
        </Button>
        <Button
          variant="ghost"
          size="sm"
          className="h-7 w-7 p-0 text-zinc-500 hover:text-zinc-300"
        >
          <Settings className="h-3.5 w-3.5" />
        </Button>
        <div className="ml-2 flex h-7 w-7 items-center justify-center rounded border border-zinc-700 bg-zinc-800">
          <User className="h-3.5 w-3.5 text-zinc-400" />
        </div>
      </div>
    </header>
  );
}
