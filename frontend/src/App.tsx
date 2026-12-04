import { useCallback, useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
  dashboard?: DashboardPayload;
};

type DashboardRow = {
  voucherId: string;
  invoiceNumber: string;
  vendorName: string;
  disbursingOffice?: string;
  bankName?: string;
  project?: string;
  bureau?: string;
  agencyBureau?: string;
  organization?: string;
  appropriation?: string;
  allotment?: string;
  opAllowance?: string;
  functionCode?: string;
  objectCode?: string;
  reportingCategory?: string;
  voucherTypeName?: string;
  status: string;
  currency: string;
  paymentMethod: string;
  transactionDate: string;
  amount: number;
  isOutlier?: boolean;
  zScore?: number;
  [key: string]: string | number | boolean | undefined;
};

type DashboardFilter = {
  id: string;
  label: string;
  type: 'select' | 'number' | 'date';
};

type DashboardChart = {
  id: string;
  type: 'bar' | 'line' | 'scatter' | 'box';
  title: string;
  xKey?: keyof DashboardRow;
  yKey?: keyof DashboardRow;
  aggregation?: 'sum' | 'count';
  dateGrain?: 'month';
  limit?: number;
  stats?: {
    min: number;
    q1: number;
    median: number;
    q3: number;
    max: number;
  };
};

type AnalysisMetadata = {
  statistics: {
    mean: number;
    median: number;
    stdDev: number;
    q1: number;
    q3: number;
    iqr: number;
    lowerFence: number;
    upperFence: number;
    min: number;
    max: number;
  };
  outlierCount: number;
  timeSeriesAnomalies: Array<{ month: string; total: number; zScore: number }>;
  groupAnalysis: Array<{ group: string; count: number; total: number; mean: number; min: number; max: number }>;
};

type DashboardPayload = {
  title: string;
  description: string;
  rowCount: number;
  rows: DashboardRow[];
  filters?: DashboardFilter[];
  charts: DashboardChart[];
  analysis?: AnalysisMetadata;
};

const CHAT_API_URL = import.meta.env.VITE_CHAT_API_URL || 'http://localhost:7071/api/chat';
const CHAT_ATTACHMENTS_URL = import.meta.env.VITE_CHAT_ATTACHMENTS_URL || 'http://localhost:7071/api/chat/attachments';
const CGFS_LOGO_URL = (import.meta.env.VITE_CGFS_LOGO_URL as string | undefined) || '/branding/cgfs-logo.png';
const STATE_SEAL_URL = import.meta.env.VITE_STATE_SEAL_URL as string | undefined;
const HEADER_IMAGE_URL = (import.meta.env.VITE_HEADER_IMAGE_URL as string | undefined) || '/branding/cgfs-banner.jpg';

type ChatOperationResponse = {
  conversationId: string;
  operationId: string;
  status: 'in_progress' | 'completed' | 'failed';
  statusUrl: string;
};

type ChatOperationStatus = {
  id: string;
  status: 'in_progress' | 'completed' | 'failed';
  reply?: string;
  error?: string;
  dashboard?: DashboardPayload;
};

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = reader.result as string;
      const split = value.split(',');
      resolve(split[1] || '');
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function toMonth(value: string): string {
  if (!value) return 'Unknown';
  return value.slice(0, 7);
}

function formatCurrency(value: number): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value || 0);
}

function percentile(values: number[], p: number): number {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const idx = (sorted.length - 1) * p;
  const low = Math.floor(idx);
  const high = Math.min(low + 1, sorted.length - 1);
  const weight = idx - low;
  return sorted[low] * (1 - weight) + sorted[high] * weight;
}

function DashboardView({ dashboard }: { dashboard: DashboardPayload }) {
  const filterDefinitions = useMemo<DashboardFilter[]>(() => {
    if (dashboard.filters?.length) {
      return dashboard.filters;
    }
    return [
      { id: 'vendorName', label: 'Vendor', type: 'select' },
      { id: 'status', label: 'Status', type: 'select' },
      { id: 'currency', label: 'Currency', type: 'select' },
      { id: 'amountMin', label: 'Amount Min', type: 'number' },
      { id: 'amountMax', label: 'Amount Max', type: 'number' }
    ];
  }, [dashboard.filters]);

  const [filterValues, setFilterValues] = useState<Record<string, string>>({});

  const availableSelectOptions = useMemo(() => {
    const optionsByFilter = new Map<string, string[]>();
    filterDefinitions.forEach((filter) => {
      if (filter.type !== 'select') return;
      const values = new Set<string>();
      dashboard.rows.forEach((row) => {
        const rawValue = row[filter.id];
        if (rawValue === null || rawValue === undefined) return;
        const asString = String(rawValue).trim();
        if (asString) {
          values.add(asString);
        }
      });
      optionsByFilter.set(filter.id, ['all', ...Array.from(values).sort((a, b) => a.localeCompare(b))]);
    });
    return optionsByFilter;
  }, [dashboard.rows, filterDefinitions]);

  const filteredRows = useMemo(() => {
    return dashboard.rows.filter((row) => {
      for (const filter of filterDefinitions) {
        const selectedValue = (filterValues[filter.id] || '').trim();
        if (!selectedValue || selectedValue === 'all') {
          continue;
        }

        if (filter.id === 'amountMin') {
          if (row.amount < Number(selectedValue)) return false;
          continue;
        }
        if (filter.id === 'amountMax') {
          if (row.amount > Number(selectedValue)) return false;
          continue;
        }
        if (filter.id === 'dateFrom') {
          const rowDate = (row.transactionDate || '').slice(0, 10);
          if (!rowDate || rowDate < selectedValue) return false;
          continue;
        }
        if (filter.id === 'dateTo') {
          const rowDate = (row.transactionDate || '').slice(0, 10);
          if (!rowDate || rowDate > selectedValue) return false;
          continue;
        }

        const rowValue = row[filter.id];
        if (String(rowValue ?? '') !== selectedValue) return false;
      }
      return true;
    });
  }, [dashboard.rows, filterDefinitions, filterValues]);

  const summaryStats = useMemo(() => {
    const amounts = filteredRows
      .map((row) => row.amount)
      .filter((value) => Number.isFinite(value));
    const total = amounts.reduce((sum, value) => sum + value, 0);
    const average = amounts.length ? total / amounts.length : 0;
    const p90 = percentile(amounts, 0.9);
    const max = amounts.length ? Math.max(...amounts) : 0;
    const statusCounts: Record<string, number> = {};
    filteredRows.forEach((r) => { statusCounts[r.status] = (statusCounts[r.status] || 0) + 1; });
    const uniqueVendors = new Set(filteredRows.map((r) => r.vendorName)).size;
    return { total, average, p90, max, statusCounts, uniqueVendors };
  }, [filteredRows]);

  const exportCsv = useCallback(() => {
    if (!filteredRows.length) return;
    const cols = ['voucherId', 'invoiceNumber', 'vendorName', 'status', 'amount', 'currency', 'transactionDate', 'paymentMethod', 'disbursingOffice', 'bureau', 'bankName', 'project', 'organization', 'voucherTypeName'] as const;
    const header = cols.join(',');
    const rows = filteredRows.map((r) => cols.map((c) => {
      const v = r[c];
      const s = String(v ?? '');
      return s.includes(',') || s.includes('"') ? `"${s.replace(/"/g, '""')}"` : s;
    }).join(','));
    const blob = new Blob([header + '\n' + rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `vouchers-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }, [filteredRows]);

  return (
    <section className="dashboard-card">
      <h4>{dashboard.title}</h4>
      <p>{dashboard.description}</p>
      <div className="dashboard-filters">
        {filterDefinitions.map((filter) => {
          const value = filterValues[filter.id] || (filter.type === 'select' ? 'all' : '');
          const selectOptions = availableSelectOptions.get(filter.id) || ['all'];

          return (
            <label key={filter.id}>
              {filter.label}
              {filter.type === 'select' ? (
                <select
                  value={value}
                  onChange={(event) => setFilterValues((prev) => ({ ...prev, [filter.id]: event.target.value }))}
                >
                  {selectOptions.map((option) => (
                    <option key={option} value={option}>{option === 'all' ? 'All' : option}</option>
                  ))}
                </select>
              ) : (
                <input
                  type={filter.type}
                  value={value}
                  onChange={(event) => setFilterValues((prev) => ({ ...prev, [filter.id]: event.target.value }))}
                  placeholder={filter.id.toLowerCase().includes('min') ? '0' : ''}
                />
              )}
            </label>
          );
        })}
      </div>
      <p className="dashboard-meta">
        Showing {filteredRows.length} of {dashboard.rowCount} rows
        <button type="button" className="export-csv-btn" onClick={exportCsv} disabled={!filteredRows.length}>⬇ Export CSV</button>
      </p>
      <div className="dashboard-stats" role="list" aria-label="Dashboard summary statistics">
        <article className="stat-card" role="listitem">
          <span>Total Spend</span>
          <strong>{formatCurrency(summaryStats.total)}</strong>
          <small>{filteredRows.length} vouchers</small>
        </article>
        <article className="stat-card" role="listitem">
          <span>Average</span>
          <strong>{formatCurrency(summaryStats.average)}</strong>
        </article>
        <article className="stat-card" role="listitem">
          <span>Vendors</span>
          <strong>{summaryStats.uniqueVendors}</strong>
        </article>
        <article className="stat-card" role="listitem">
          <span>P90 / Max</span>
          <strong>{formatCurrency(summaryStats.p90)}</strong>
          <small>Max: {formatCurrency(summaryStats.max)}</small>
        </article>
        {Object.entries(summaryStats.statusCounts).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([status, count]) => (
          <article key={status} className={`stat-card stat-card-status stat-card-${status.toLowerCase()}`} role="listitem">
            <span>{status}</span>
            <strong>{count}</strong>
            <small>{((count / filteredRows.length) * 100).toFixed(0)}%</small>
          </article>
        ))}
      </div>
      <div className="dashboard-grid">
        {dashboard.charts.map((chart) => (
          <ChartPanel key={chart.id} chart={chart} rows={filteredRows} />
        ))}
      </div>
      {dashboard.analysis ? <AnalysisSummary analysis={dashboard.analysis} /> : null}
      <DataTable rows={filteredRows} onExport={exportCsv} />
    </section>
  );
}

function ChartPanel({ chart, rows }: { chart: DashboardChart; rows: DashboardRow[] }) {
  if (chart.type === 'bar') return <BarChart chart={chart} rows={rows} />;
  if (chart.type === 'line') return <LineChart chart={chart} rows={rows} />;
  if (chart.type === 'scatter') return <ScatterChart chart={chart} rows={rows} />;
  return <BoxChart chart={chart} rows={rows} />;
}

function BarChart({ chart, rows }: { chart: DashboardChart; rows: DashboardRow[] }) {
  const grouped = useMemo(() => {
    const groupKey: keyof DashboardRow = chart.xKey || 'vendorName';
    const byVendor = new Map<string, { total: number; count: number }>();
    rows.forEach((row) => {
      const rawKey = row[groupKey];
      const key = typeof rawKey === 'string' && rawKey.trim() ? rawKey : 'Unknown';
      const existing = byVendor.get(key) || { total: 0, count: 0 };
      byVendor.set(key, { total: existing.total + row.amount, count: existing.count + 1 });
    });
    return Array.from(byVendor.entries()).sort((a, b) => b[1].total - a[1].total).slice(0, chart.limit || 8);
  }, [rows, chart.limit, chart.xKey]);
  const maxValue = Math.max(...grouped.map((item) => item[1].total), 1);

  return (
    <div className="chart-card">
      <h5>{chart.title}</h5>
      {grouped.map(([label, value]) => (
        <div key={label} className="bar-row" title={`${label}: ${formatCurrency(value.total)} across ${value.count} vouchers`}>
          <span>
            {label}
            <small>{value.count} vouchers</small>
          </span>
          <div className="bar-track"><div className="bar-fill" style={{ width: `${(value.total / maxValue) * 100}%` }} /></div>
          <strong>{formatCurrency(value.total)}</strong>
        </div>
      ))}
    </div>
  );
}

function LineChart({ chart, rows }: { chart: DashboardChart; rows: DashboardRow[] }) {
  const points = useMemo(() => {
    const byMonth = new Map<string, number>();
    rows.forEach((row) => {
      const key = toMonth(row.transactionDate);
      byMonth.set(key, (byMonth.get(key) || 0) + row.amount);
    });
    return Array.from(byMonth.entries()).sort((a, b) => a[0].localeCompare(b[0])).slice(-12);
  }, [rows]);

  const values = points.map((item) => item[1]);
  const maxValue = Math.max(...values, 1);
  const minValue = Math.min(...values, 0);
  const avgValue = values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0;
  const p90Value = percentile(values, 0.9);
  const width = 320;
  const height = 170;
  const mapY = (value: number) => height - ((value - minValue) / (maxValue - minValue || 1)) * (height - 24) - 12;
  const poly = points
    .map((item, index) => {
      const x = points.length > 1 ? (index / (points.length - 1)) * (width - 24) + 12 : width / 2;
      const y = mapY(item[1]);
      return `${x},${y}`;
    })
    .join(' ');

  return (
    <div className="chart-card">
      <h5>{chart.title}</h5>
      <svg viewBox={`0 0 ${width} ${height}`} className="svg-chart">
        <line x1="12" x2={width - 12} y1={mapY(avgValue)} y2={mapY(avgValue)} className="chart-ref-line" />
        <line x1="12" x2={width - 12} y1={mapY(p90Value)} y2={mapY(p90Value)} className="chart-ref-line chart-ref-line-strong" />
        <polyline points={poly} fill="none" stroke="#1f4b82" strokeWidth="2.5" />
        {points.map((item, index) => {
          const x = points.length > 1 ? (index / (points.length - 1)) * (width - 24) + 12 : width / 2;
          const y = mapY(item[1]);
          return (
            <circle key={`${item[0]}-${index}`} cx={x} cy={y} r="3" fill="#1f4b82">
              <title>{`${item[0]}: ${formatCurrency(item[1])}`}</title>
            </circle>
          );
        })}
        <text x="14" y={Math.max(12, mapY(avgValue) - 4)} className="chart-ref-label">Avg {formatCurrency(avgValue)}</text>
        <text x="14" y={Math.max(12, mapY(p90Value) - 4)} className="chart-ref-label">P90 {formatCurrency(p90Value)}</text>
      </svg>
    </div>
  );
}

function ScatterChart({ chart, rows }: { chart: DashboardChart; rows: DashboardRow[] }) {
  const points = rows
    .map((row) => ({
      x: new Date(row.transactionDate || '1970-01-01').getTime(),
      y: row.amount,
      date: row.transactionDate,
      isOutlier: Boolean(row.isOutlier),
      label: row.voucherId || row.invoiceNumber || '',
    }))
    .filter((point) => Number.isFinite(point.x) && Number.isFinite(point.y));
  const xMin = Math.min(...points.map((point) => point.x), 0);
  const xMax = Math.max(...points.map((point) => point.x), 1);
  const yMin = Math.min(...points.map((point) => point.y), 0);
  const yMax = Math.max(...points.map((point) => point.y), 1);
  const yValues = points.map((point) => point.y);
  const avgValue = yValues.length ? yValues.reduce((sum, value) => sum + value, 0) / yValues.length : 0;
  const p90Value = percentile(yValues, 0.9);
  const hasOutliers = points.some((p) => p.isOutlier);
  const width = 320;
  const height = 170;
  const mapY = (value: number) => height - ((value - yMin) / (yMax - yMin || 1)) * (height - 24) - 12;

  return (
    <div className="chart-card">
      <h5>{chart.title}{hasOutliers ? <span className="outlier-badge">outliers highlighted</span> : null}</h5>
      <svg viewBox={`0 0 ${width} ${height}`} className="svg-chart">
        <line x1="12" x2={width - 12} y1={mapY(avgValue)} y2={mapY(avgValue)} className="chart-ref-line" />
        <line x1="12" x2={width - 12} y1={mapY(p90Value)} y2={mapY(p90Value)} className="chart-ref-line chart-ref-line-strong" />
        {points.slice(0, 200).map((point, index) => {
          const x = ((point.x - xMin) / (xMax - xMin || 1)) * (width - 24) + 12;
          const y = mapY(point.y);
          return (
            <circle
              key={index}
              cx={x}
              cy={y}
              r={point.isOutlier ? 5 : 3}
              fill={point.isOutlier ? '#c53030' : '#1f4b82'}
              opacity={point.isOutlier ? 1 : 0.75}
              stroke={point.isOutlier ? '#fff' : 'none'}
              strokeWidth={point.isOutlier ? 1.5 : 0}
            >
              <title>{`${point.date || 'Unknown date'}: ${formatCurrency(point.y)}${point.isOutlier ? ' ⚠ OUTLIER' : ''}${point.label ? ` (${point.label})` : ''}`}</title>
            </circle>
          );
        })}
        <text x="14" y={Math.max(12, mapY(avgValue) - 4)} className="chart-ref-label">Avg {formatCurrency(avgValue)}</text>
        <text x="14" y={Math.max(12, mapY(p90Value) - 4)} className="chart-ref-label">P90 {formatCurrency(p90Value)}</text>
      </svg>
    </div>
  );
}

function BoxChart({ chart, rows }: { chart: DashboardChart; rows: DashboardRow[] }) {
  const amounts = rows.map((row) => row.amount).filter((value) => Number.isFinite(value));
  const sorted = [...amounts].sort((a, b) => a - b);
  const min = sorted[0] || chart.stats?.min || 0;
  const q1 = percentile(sorted, 0.25) || chart.stats?.q1 || 0;
  const median = percentile(sorted, 0.5) || chart.stats?.median || 0;
  const q3 = percentile(sorted, 0.75) || chart.stats?.q3 || 0;
  const max = sorted[sorted.length - 1] || chart.stats?.max || 0;
  const width = 320;
  const height = 170;
  const map = (value: number) => ((value - min) / (max - min || 1)) * (width - 36) + 18;

  return (
    <div className="chart-card">
      <h5>{chart.title}</h5>
      <svg viewBox={`0 0 ${width} ${height}`} className="svg-chart">
        <line x1={map(min)} y1="85" x2={map(max)} y2="85" stroke="#1f4b82" strokeWidth="2" />
        <rect x={map(q1)} y="58" width={Math.max(2, map(q3) - map(q1))} height="54" fill="#d9e6fa" stroke="#1f4b82" />
        <line x1={map(median)} y1="58" x2={map(median)} y2="112" stroke="#1f4b82" strokeWidth="2" />
      </svg>
      <p className="chart-stats">Min {formatCurrency(min)} · Median {formatCurrency(median)} · Max {formatCurrency(max)}</p>
    </div>
  );
}

function DataTable({ rows, onExport }: { rows: DashboardRow[]; onExport: () => void }) {
  const [expanded, setExpanded] = useState(false);
  const [sortCol, setSortCol] = useState<keyof DashboardRow>('transactionDate');
  const [sortAsc, setSortAsc] = useState(false);
  const pageSize = 25;
  const [page, setPage] = useState(0);

  const sorted = useMemo(() => {
    const copy = [...rows];
    copy.sort((a, b) => {
      const va = a[sortCol] ?? '';
      const vb = b[sortCol] ?? '';
      if (typeof va === 'number' && typeof vb === 'number') return sortAsc ? va - vb : vb - va;
      return sortAsc ? String(va).localeCompare(String(vb)) : String(vb).localeCompare(String(va));
    });
    return copy;
  }, [rows, sortCol, sortAsc]);

  const pageRows = sorted.slice(page * pageSize, (page + 1) * pageSize);
  const totalPages = Math.ceil(sorted.length / pageSize);

  function handleSort(col: keyof DashboardRow) {
    if (sortCol === col) setSortAsc(!sortAsc);
    else { setSortCol(col); setSortAsc(false); }
    setPage(0);
  }

  const columns: { key: keyof DashboardRow; label: string; fmt?: (v: unknown) => string }[] = [
    { key: 'transactionDate', label: 'Date' },
    { key: 'voucherId', label: 'Voucher' },
    { key: 'vendorName', label: 'Vendor' },
    { key: 'amount', label: 'Amount', fmt: (v) => formatCurrency(v as number) },
    { key: 'status', label: 'Status' },
    { key: 'paymentMethod', label: 'Method' },
    { key: 'disbursingOffice', label: 'Office' },
    { key: 'bureau', label: 'Bureau' },
  ];

  if (!rows.length) return null;

  return (
    <div className="data-table-section">
      <div className="data-table-header">
        <button type="button" className="data-table-toggle" onClick={() => { setExpanded(!expanded); setPage(0); }}>
          {expanded ? '▼' : '▶'} Data Table ({rows.length} rows)
        </button>
        <button type="button" className="export-csv-btn-sm" onClick={onExport}>⬇ CSV</button>
      </div>
      {expanded && (
        <>
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  {columns.map((col) => (
                    <th key={col.key as string} onClick={() => handleSort(col.key)} className="sortable-th">
                      {col.label} {sortCol === col.key ? (sortAsc ? '↑' : '↓') : ''}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {pageRows.map((row, i) => (
                  <tr key={`${row.voucherId}-${i}`} className={row.isOutlier ? 'outlier-row' : ''}>
                    {columns.map((col) => (
                      <td key={col.key as string}>
                        {col.fmt ? col.fmt(row[col.key]) : String(row[col.key] ?? '')}
                        {col.key === 'status' ? <span className={`status-dot status-${String(row.status).toLowerCase()}`} /> : null}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {totalPages > 1 && (
            <div className="data-table-pagination">
              <button disabled={page === 0} onClick={() => setPage(page - 1)}>← Prev</button>
              <span>Page {page + 1} of {totalPages}</span>
              <button disabled={page >= totalPages - 1} onClick={() => setPage(page + 1)}>Next →</button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function AnalysisSummary({ analysis }: { analysis: AnalysisMetadata }) {
  const { statistics: s, outlierCount, timeSeriesAnomalies, groupAnalysis } = analysis;
  return (
    <section className="analysis-summary">
      <h4>Statistical Analysis</h4>
      <div className="dashboard-stats" role="list">
        <article className="stat-card stat-card-analysis" role="listitem">
          <span>IQR Fences</span>
          <strong>{formatCurrency(s.lowerFence)} – {formatCurrency(s.upperFence)}</strong>
        </article>
        <article className="stat-card stat-card-analysis" role="listitem">
          <span>Std Dev</span>
          <strong>{formatCurrency(s.stdDev)}</strong>
        </article>
        <article className={`stat-card ${outlierCount > 0 ? 'stat-card-alert' : 'stat-card-analysis'}`} role="listitem">
          <span>Outliers</span>
          <strong>{outlierCount}</strong>
        </article>
        <article className="stat-card stat-card-analysis" role="listitem">
          <span>Monthly Anomalies</span>
          <strong>{timeSeriesAnomalies.length}</strong>
        </article>
      </div>
      {timeSeriesAnomalies.length > 0 && (
        <div className="analysis-detail">
          <h5>Monthly Anomalies</h5>
          {timeSeriesAnomalies.map((a) => (
            <p key={a.month} className="anomaly-item">
              <strong>{a.month}</strong>: {formatCurrency(a.total)}{' '}
              <span className={a.zScore > 0 ? 'z-positive' : 'z-negative'}>({a.zScore > 0 ? '+' : ''}{a.zScore.toFixed(2)}σ)</span>
            </p>
          ))}
        </div>
      )}
      {groupAnalysis.length > 0 && (
        <div className="analysis-detail">
          <h5>Vendor Group Statistics</h5>
          <div className="group-table">
            <div className="group-header"><span>Vendor</span><span>Count</span><span>Mean</span><span>Max</span></div>
            {groupAnalysis.slice(0, 8).map((g) => (
              <div key={g.group} className="group-row">
                <span>{g.group}</span>
                <span>{g.count}</span>
                <span>{formatCurrency(g.mean)}</span>
                <span>{formatCurrency(g.max)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

export function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [conversationId, setConversationId] = useState(() => crypto.randomUUID());

  const canSend = useMemo(() => input.trim().length > 0 && !loading, [input, loading]);

  function startNewConversation() {
    setMessages([]);
    setInput('');
    setConversationId(crypto.randomUUID());
  }

  const quickPrompts = [
    'Tell me about the dataset',
    'Show me a bar chart of spending by vendor',
    'Find rejected vouchers over $50,000',
    'Are there any outliers?',
    'Show pending vouchers from Bangkok office',
  ];

  async function waitForOperation(operationId: string): Promise<ChatOperationStatus> {
    for (let attempt = 0; attempt < 40; attempt += 1) {
      const response = await fetch(`${CHAT_API_URL}/operations/${operationId}`);
      if (!response.ok) {
        throw new Error(`Operation polling failed (${response.status})`);
      }

      const operation = (await response.json()) as ChatOperationStatus;
      if (operation.status === 'completed' || operation.status === 'failed') {
        return operation;
      }

      await sleep(1200);
    }

    throw new Error('Timed out waiting for assistant response');
  }

  async function sendMessage() {
    if (!canSend) return;

    const userMessage: ChatMessage = { role: 'user', content: input.trim() };
    setMessages((prev) => [...prev, userMessage]);
    setInput('');
    setLoading(true);

    try {
      const response = await fetch(CHAT_API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          conversationId,
          message: userMessage.content
        })
      });

      if (!response.ok) {
        throw new Error(`Chat API failed (${response.status})`);
      }

      const data = (await response.json()) as ChatOperationResponse;
      const operation = await waitForOperation(data.operationId);

      if (operation.status === 'failed') {
        throw new Error(operation.error || 'Assistant request failed');
      }

      const assistantMessage: ChatMessage = {
        role: 'assistant',
        content: operation.reply || 'No reply returned.',
        dashboard: operation.dashboard
      };
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (error) {
      const errMsg = (error as Error).message;
      const userFriendly = errMsg.includes('fetch') || errMsg.includes('Failed')
        ? 'Unable to reach the CGFS Assistant. Please check that the service is running and try again.'
        : errMsg.includes('Timed out')
          ? 'The assistant is taking longer than expected. Please try again or simplify your query.'
          : `Something went wrong: ${errMsg}`;
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: userFriendly }
      ]);
    } finally {
      setLoading(false);
    }
  }

  async function uploadAttachment() {
    if (!selectedFile || uploading) return;

    setUploading(true);
    try {
      const base64Data = await toBase64(selectedFile);
      const response = await fetch(CHAT_ATTACHMENTS_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          conversationId,
          fileName: selectedFile.name,
          contentType: selectedFile.type || 'application/octet-stream',
          base64Data
        })
      });

      if (!response.ok) {
        throw new Error(`Attachment upload failed (${response.status})`);
      }

      const attachment = await response.json();
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Attachment saved: ${attachment.fileName}`
        }
      ]);
      setSelectedFile(null);
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Attachment error: ${(error as Error).message}`
        }
      ]);
    } finally {
      setUploading(false);
    }
  }

  function applyQuickPrompt(prompt: string) {
    setInput(prompt);
  }

  return (
    <main className="page">
      <section className="gov-banner">
        <span>An official website style demo for the U.S. Government</span>
        <span className="gov-banner-note">Official websites use .gov · Secure websites use HTTPS</span>
      </section>

      <section className="site-shell">
        <header className="site-masthead" aria-label="Site masthead">
          <div className="masthead-top">
            <div className="utility-brand">
              {CGFS_LOGO_URL ? <img className="utility-logo" src={CGFS_LOGO_URL} alt="CGFS wordmark" /> : null}
              <div className="utility-brand-text">
                <strong>U.S. DEPARTMENT OF STATE</strong>
                <span>Bureau of the Comptroller and Global Financial Services</span>
              </div>
            </div>
            <div className="utility-links">
              <a href="https://www.state.gov/help/" target="_blank" rel="noreferrer">Help</a>
              <a href="https://www.state.gov/contact-us/" target="_blank" rel="noreferrer">Contact</a>
              <a href="https://www.state.gov/" target="_blank" rel="noreferrer">State.gov</a>
            </div>
          </div>

          <nav className="primary-nav" aria-label="Primary navigation">
            <a href="https://www.state.gov/" target="_blank" rel="noreferrer">Home</a>
            <a href="https://www.state.gov/bureaus-and-offices-list/" target="_blank" rel="noreferrer">Bureaus &amp; Offices</a>
            <a href="https://www.state.gov/newsroom/" target="_blank" rel="noreferrer">Newsroom</a>
            <a href="https://www.state.gov/business/" target="_blank" rel="noreferrer">Business</a>
            <a href="https://www.state.gov/travelers/" target="_blank" rel="noreferrer">Travelers</a>
            <a href="https://www.state.gov/visas/" target="_blank" rel="noreferrer">Visas</a>
          </nav>
        </header>

        <section
          className="hero-banner"
          style={HEADER_IMAGE_URL ? { backgroundImage: `linear-gradient(rgba(8, 30, 58, 0.56), rgba(8, 30, 58, 0.56)), url(${HEADER_IMAGE_URL})` } : undefined}
        >
          <div className="hero-content">
            <p className="hero-kicker">Bureau of the Comptroller and Global Financial Services</p>
            <h1>Bureau of the Comptroller and Global Financial Services</h1>
            <p className="brand-mission">
              To provide an accountable, efficient, and transparent financial management platform that supports quality stewardship over financial operations and resources.
            </p>
          </div>
        </section>

        <section className="chat-panel">
        <div className="breadcrumb">Home &gt; Bureaus &amp; Offices &gt; Under Secretary for Management &gt; CGFS</div>

          <div className="chat-title-row">
            <h2>CGFS Voucher Assistant</h2>
            <div className="title-actions">
              <button type="button" className="new-conversation-btn" onClick={startNewConversation} disabled={loading}>New Conversation</button>
              {STATE_SEAL_URL ? <img className="brand-mark" src={STATE_SEAL_URL} alt="U.S. Department of State seal" /> : null}
            </div>
          </div>
          <p className="meta">Conversation ID: {conversationId}</p>

          <div className="task-toolbar" aria-label="Voucher assistant quick actions">
            {quickPrompts.map((prompt, index) => (
              <button key={index} type="button" onClick={() => applyQuickPrompt(prompt)}>
                {['Data Profile', 'Vendor Chart', 'Rejected $50K+', 'Outlier Scan', 'Bangkok Pending'][index]}
              </button>
            ))}
          </div>

          <div className="messages" aria-live="polite">
            {messages.length === 0 ? (
              <p className="placeholder">
                Ask for recent vouchers, invoice lookups, vendor filters, date ranges, or amount-based searches.
              </p>
            ) : (
              messages.map((msg, index) => (
                <article key={`${msg.role}-${index}`} className={`msg ${msg.role}`}>
                  <strong>{msg.role === 'user' ? 'You' : 'CGFS Assistant'}</strong>
                  {msg.role === 'assistant' ? (
                    <>
                      <div className="msg-content markdown">
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                      </div>
                      {msg.dashboard ? <DashboardView dashboard={msg.dashboard} /> : null}
                    </>
                  ) : (
                    <p className="msg-content">{msg.content}</p>
                  )}
                </article>
              ))
            )}
            {loading && (
              <article className="msg assistant">
                <strong>CGFS Assistant</strong>
                <div className="typing-indicator">
                  <span></span><span></span><span></span>
                </div>
              </article>
            )}
          </div>

          <div className="composer">
            <input
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Type a message"
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  void sendMessage();
                }
              }}
            />
            <button onClick={() => void sendMessage()} disabled={!canSend}>
              {loading ? 'Sending...' : 'Send'}
            </button>
          </div>

          <div className="attachments">
            <input
              type="file"
              onChange={(event) => setSelectedFile(event.target.files?.[0] || null)}
              disabled={uploading}
            />
            <button onClick={() => void uploadAttachment()} disabled={!selectedFile || uploading}>
              {uploading ? 'Uploading...' : 'Upload Attachment'}
            </button>
          </div>
        </section>
      </section>
    </main>
  );
}