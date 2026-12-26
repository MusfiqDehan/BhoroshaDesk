"use client";

import React from "react";
import { useTheme } from "next-themes";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface TelemetryPoint {
  label: string;
  latency_ms: number;
  cost_usd_milli: number;
  model: string;
}

export function TelemetryChart({
  series,
  metric,
}: {
  series: TelemetryPoint[];
  metric: "latency_ms" | "cost_usd_milli";
}) {
  const { resolvedTheme } = useTheme();
  const isDark = resolvedTheme === "dark";
  const chartStroke = isDark ? "#4ade80" : "#14532d";
  const chartTick = isDark ? "#d1d6df" : "#373c44";
  const chartGrid = isDark ? "rgba(245,246,248,0.14)" : "rgba(15,17,21,0.12)";

  if (!series.length) {
    return (
      <div className="flex h-[280px] sm:h-[320px] items-center justify-center text-center px-4 text-[13px] text-[var(--app-muted)]">
        No webhook traffic yet. Send a message from the Simulator to populate live telemetry.
      </div>
    );
  }

  return (
    <div className="h-[260px] sm:h-[320px] w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={series} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={chartGrid} vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 11, fill: chartTick }}
            tickLine={false}
            axisLine={false}
            minTickGap={24}
          />
          <YAxis
            tick={{ fontSize: 11, fill: chartTick }}
            tickLine={false}
            axisLine={false}
            width={44}
          />
          <Tooltip
            formatter={(val: any) =>
              metric === "latency_ms" ? [`${val} ms`, "Latency"] : [`${val} m$`, "Cost (milli-USD)"]
            }
            contentStyle={{
              background: "var(--app-card)",
              border: "1px solid var(--app-border)",
              color: "var(--app-ink)",
              borderRadius: "8px",
              fontSize: "13px",
            }}
          />
          <Area
            type="monotone"
            dataKey={metric}
            stroke={chartStroke}
            strokeWidth={2}
            fill={chartStroke}
            fillOpacity={isDark ? 0.16 : 0.12}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
