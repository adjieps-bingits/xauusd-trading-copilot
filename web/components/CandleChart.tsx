import React, { useEffect, useRef } from "react";
import {
  createChart,
  ColorType,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type Time,
} from "lightweight-charts";
import type { Bar } from "../engine/types";

export interface ChartPriceLine {
  price: number;
  color: string;
  title: string;
  lineStyle?: number;
}

interface CandleChartProps {
  bars: Bar[];
  height?: number;
  priceLines?: ChartPriceLine[];
}

export const CandleChart: React.FC<CandleChartProps> = ({
  bars,
  height = 380,
  priceLines = [],
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const linesRef = useRef<IPriceLine[]>([]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      width: el.clientWidth,
      height,
      layout: {
        background: { type: ColorType.Solid, color: "#0f1419" },
        textColor: "#b8c4d0",
      },
      grid: {
        vertLines: { color: "#1c242c" },
        horzLines: { color: "#1c242c" },
      },
      rightPriceScale: {
        borderColor: "#26303a",
      },
      timeScale: {
        borderColor: "#26303a",
        timeVisible: true,
        secondsVisible: false,
      },
    });

    const series = chart.addCandlestickSeries({
      upColor: "#26a69a",
      downColor: "#ef5350",
      borderVisible: false,
      wickUpColor: "#26a69a",
      wickDownColor: "#ef5350",
    });

    chartRef.current = chart;
    seriesRef.current = series;
    linesRef.current = [];

    const onResize = () => {
      if (containerRef.current && chartRef.current) {
        chartRef.current.applyOptions({
          width: containerRef.current.clientWidth,
        });
      }
    };
    window.addEventListener("resize", onResize);

    return () => {
      window.removeEventListener("resize", onResize);
      linesRef.current = [];
      seriesRef.current = null;
      chartRef.current = null;
      chart.remove();
    };
  }, [height]);

  useEffect(() => {
    const series = seriesRef.current;
    const chart = chartRef.current;
    if (!series || !chart) return;

    const data = bars.slice(-220).map((b) => ({
      time: b.time as Time,
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
    }));

    series.setData(data);

    for (const oldLine of linesRef.current) {
      series.removePriceLine(oldLine);
    }
    linesRef.current = [];

    for (const pl of priceLines) {
      if (Number.isFinite(pl.price)) {
        const line = series.createPriceLine({
          price: pl.price,
          color: pl.color,
          lineWidth: 1,
          lineStyle: pl.lineStyle ?? 2,
          axisLabelVisible: true,
          title: pl.title,
        });
        linesRef.current.push(line);
      }
    }

    chart.timeScale().fitContent();
  }, [bars, priceLines]);

  return <div ref={containerRef} className="chart-box" data-testid="candle-chart" />;
};
