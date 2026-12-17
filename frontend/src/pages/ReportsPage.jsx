import React, { useCallback, useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { api } from "../lib/api";
import { extractErrorMessage } from "../lib/formatters";
import { useMode } from "../context/ModeContext";
import {
  Card,
  DataSourceBadge,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from "../components/ui/Primitives";

const REPORT_TYPES = [
  { id: "daily", label: "Daily Energy Report" },
  { id: "weekly", label: "Weekly Energy Report" },
  { id: "monthly", label: "Monthly Energy Report" },
  { id: "consumer", label: "Consumer Report" },
  { id: "meter", label: "Smart Meter Report" },
  { id: "anomaly", label: "Anomaly Indicator Report" },
  { id: "inspection", label: "Inspection & Investigation Report" },
];

export default function ReportsPage() {
  const { operatingMode } = useMode();
  const [reportType, setReportType] = useState("daily");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadPreview = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get("/reports/preview", {
        params: {
          report_type: reportType,
          mode: operatingMode,
          date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
          date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
        },
      });
      setPreview(data);
    } catch (err) {
      setError(extractErrorMessage(err, "Unable to generate report preview."));
    } finally {
      setLoading(false);
    }
  }, [reportType, operatingMode, dateFrom, dateTo]);

  useEffect(() => {
    loadPreview();
  }, [loadPreview]);

  const downloadFile = async (format) => {
    const res = await api.get("/reports/export", {
      params: {
        report_type: reportType,
        format,
        mode: operatingMode,
        date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
        date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
      },
      responseType: "blob",
    });
    const url = window.URL.createObjectURL(res.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = `gridguard_${reportType}_${operatingMode}_report.${format}`;
    link.click();
    window.URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operational & Audit Reports"
        subtitle="Generate downloadable CSV and PDF reports including energy statistics, anomaly summaries, and investigation status."
        badge={<DataSourceBadge mode={operatingMode} />}
        actions={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => downloadFile("csv")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5EAE7] bg-white px-3.5 py-2 text-xs font-semibold text-[#17221D] hover:bg-[#ECFDF5]"
            >
              <FileSpreadsheet className="h-4 w-4 text-[#059669]" /> Export CSV
            </button>
            <button
              type="button"
              onClick={() => downloadFile("pdf")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#059669] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#047857]"
            >
              <FileText className="h-4 w-4" /> Export PDF
            </button>
          </div>
        }
      />

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <select
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] bg-white px-3 py-2 text-sm font-medium"
          >
            {REPORT_TYPES.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))}
          </select>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm"
          />
        </div>
      </Card>

      {loading && !preview ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadPreview} />
      ) : (
        <>
          {preview?.metadata && (
            <Card className="grid grid-cols-1 gap-4 p-5 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <p className="text-xs text-[#5A6D63]">Generated Date</p>
                <p className="mt-1 text-xs font-semibold text-[#17221D]">{preview.metadata.generated_at}</p>
              </div>
              <div>
                <p className="text-xs text-[#5A6D63]">Energy Statistics</p>
                <p className="mt-1 text-xs font-semibold text-[#17221D]">{preview.metadata.energy_summary}</p>
              </div>
              <div>
                <p className="text-xs text-[#5A6D63]">Anomaly Summary</p>
                <p className="mt-1 text-xs font-semibold text-[#17221D]">{preview.metadata.anomaly_summary}</p>
              </div>
              <div>
                <p className="text-xs text-[#5A6D63]">Investigation Status</p>
                <p className="mt-1 text-xs font-semibold text-[#17221D]">{preview.metadata.investigation_summary}</p>
              </div>
            </Card>
          )}

          {preview?.rows?.length > 0 ? (
            <Card className="overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#E5EAE7] px-5 py-3.5">
                <h2 className="text-sm font-semibold text-[#17221D]">{preview.title}</h2>
                <span className="inline-flex items-center gap-1 text-xs text-[#5A6D63]">
                  <Download className="h-3.5 w-3.5" /> {preview.total_rows} records
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#E5EAE7] bg-[#FAFCFB] font-semibold uppercase tracking-wider text-[#5A6D63]">
                    <tr>
                      {preview.columns.map((col) => (
                        <th key={col} className="px-4 py-3">{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5EAE7]">
                    {preview.rows.map((row, idx) => (
                      <tr key={idx} className="hover:bg-[#FAFCFB]">
                        {preview.columns.map((col) => (
                          <td key={col} className="px-4 py-2.5 text-[#17221D]">
                            {String(row[col] ?? "—")}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          ) : (
            <EmptyState
              title="No rows for selected report filter"
              description="Adjust your date range or operating mode to preview records."
            />
          )}
        </>
      )}
    </div>
  );
}
