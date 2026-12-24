import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import type { DurationPoint, HeatCell, SeriesPoint } from "./api";

function useChart(option: echarts.EChartsOption | null) {
  const ref = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!ref.current || !option) return;
    const chart = echarts.init(ref.current);
    chart.setOption(option);
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, [option]);
  return ref;
}

export function LoadCurve({ points, grain }: { points: SeriesPoint[]; grain: string }) {
  const option: echarts.EChartsOption = {
    color: ["#0f6e6b", "#b85c38"],
    tooltip: { trigger: "axis" },
    legend: { data: ["Average demand (kW)", "Peak interval demand (kW)"] },
    grid: { left: 52, right: 24, top: 40, bottom: 48 },
    xAxis: {
      type: "category",
      data: points.map((point) => point.bucket_start_local.replace("T", " ").slice(0, grain === "hour" ? 16 : 10)),
      axisLabel: { hideOverlap: true },
    },
    yAxis: { type: "value", name: "kW" },
    series: [
      {
        name: "Average demand (kW)",
        type: "line",
        showSymbol: false,
        data: points.map((point) => point.demand_kw_avg),
        areaStyle: { opacity: 0.08 },
      },
      {
        name: "Peak interval demand (kW)",
        type: "line",
        showSymbol: false,
        data: points.map((point) => point.demand_kw_peak),
      },
    ],
  };
  const ref = useChart(points.length ? option : null);
  if (!points.length) return <p className="empty">No intervals in this window.</p>;
  return <div className="chart" ref={ref} />;
}

export function EnergyBars({ points, grain }: { points: SeriesPoint[]; grain: string }) {
  const option: echarts.EChartsOption = {
    color: ["#0f6e6b"],
    tooltip: { trigger: "axis" },
    grid: { left: 52, right: 24, top: 24, bottom: 48 },
    xAxis: {
      type: "category",
      data: points.map((point) => point.bucket_start_local.replace("T", " ").slice(0, grain === "month" ? 7 : 10)),
    },
    yAxis: { type: "value", name: "kWh" },
    series: [{ type: "bar", data: points.map((point) => point.energy_kwh), name: "Energy (kWh)" }],
  };
  const ref = useChart(points.length ? option : null);
  if (!points.length) return <p className="empty">No energy totals in this window.</p>;
  return <div className="chart" ref={ref} />;
}

export function DurationCurve({ points }: { points: DurationPoint[] }) {
  const option: echarts.EChartsOption = {
    color: ["#9a3412"],
    tooltip: { trigger: "axis" },
    grid: { left: 52, right: 24, top: 24, bottom: 40 },
    xAxis: { type: "value", name: "% of intervals exceeded", min: 0, max: 100 },
    yAxis: { type: "value", name: "kW" },
    series: [
      {
        type: "line",
        showSymbol: false,
        data: points.map((point) => [point.exceedance_pct, point.demand_kw]),
        name: "Demand (kW)",
      },
    ],
  };
  const ref = useChart(points.length ? option : null);
  if (!points.length) return <p className="empty">No duration curve for this window.</p>;
  return <div className="chart" ref={ref} />;
}

export function HourDayHeatmap({ cells }: { cells: HeatCell[] }) {
  const dates = Array.from(new Set(cells.map((cell) => cell.local_date)));
  const option: echarts.EChartsOption = {
    tooltip: {
      formatter: (params: unknown) => {
        const item = params as { data: [number, number, number] };
        const [hour, dateIndex, value] = item.data;
        return `${dates[dateIndex]} ${String(hour).padStart(2, "0")}:00<br/>${value.toFixed(1)} kWh`;
      },
    },
    grid: { left: 72, right: 24, top: 16, bottom: 48 },
    xAxis: { type: "category", data: Array.from({ length: 24 }, (_, hour) => String(hour).padStart(2, "0")), name: "Hour" },
    yAxis: { type: "category", data: dates, name: "Day" },
    visualMap: {
      min: 0,
      max: Math.max(1, ...cells.map((cell) => cell.energy_kwh)),
      orient: "horizontal",
      left: "center",
      bottom: 0,
      inRange: { color: ["#f4efe6", "#e0b089", "#b85c38", "#7a2e12"] },
    },
    series: [
      {
        type: "heatmap",
        data: cells.map((cell) => [cell.hour, dates.indexOf(cell.local_date), cell.energy_kwh]),
      },
    ],
  };
  const ref = useChart(cells.length ? option : null);
  if (!cells.length) return <p className="empty">No heatmap cells for this window.</p>;
  return <div className="chart chart-tall" ref={ref} />;
}
