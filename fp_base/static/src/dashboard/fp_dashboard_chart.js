import { Component, t, useProps } from "@odoo/owl";
import { useChart } from "@web/core/utils/chart_hook";

const PALETTE = [
    "#2f7d4f", "#e0a100", "#c8452c", "#3a78b5", "#7b5ea7", "#2a9d8f",
    "#e07a2f", "#8a9a5b", "#b5657b", "#5c6b73", "#a07f3a", "#4f9bd1",
];

export class FpDashboardChart extends Component {
    static template = "fp_base.DashboardChart";

    props = useProps({
        chart: t.object(),
    });

    chart = useChart(() => this.getChartConfig());

    get hasData() {
        return this.props.chart.values.some((value) => value);
    }

    getChartConfig() {
        const { type, labels, values } = this.props.chart;
        const round = type === "doughnut";
        const colors = labels.map((_label, index) => PALETTE[index % PALETTE.length]);
        const dataset = round
            ? { data: values, backgroundColor: colors, borderColor: "#fff", borderWidth: 2, hoverOffset: 6 }
            : {
                  data: values,
                  backgroundColor: type === "line" ? "rgba(47, 125, 79, 0.15)" : colors,
                  borderColor: type === "line" ? PALETTE[0] : colors,
                  borderWidth: type === "line" ? 2 : 0,
                  borderRadius: type === "bar" ? 4 : 0,
                  maxBarThickness: 38,
                  fill: type === "line",
                  tension: 0.3,
              };
        return {
            type,
            data: { labels, datasets: [dataset] },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: round,
                        position: "right",
                        labels: { usePointStyle: true, boxWidth: 8, padding: 12 },
                    },
                },
                cutout: round ? "62%" : undefined,
                scales: round
                    ? {}
                    : {
                          y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "rgba(0,0,0,0.06)" } },
                          x: { grid: { display: false } },
                      },
            },
        };
    }
}
