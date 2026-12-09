import { useQuery } from "@tanstack/react-query";
import { get } from "../lib/api";
import { useIncludeDemo } from "../lib/useDemoToggle";
import type { ActivityPoint, CountItem } from "../lib/types";
import { Card, CardHeader, Empty, ErrorState, PageHeader, Spinner } from "../components/ui";
import { ActivityChart, ComponentBars, Distribution, RankedBars, SEVERITY_COLORS, VERDICT_COLORS } from "../components/charts";
import { DemoToggle } from "../components/common";
import { ScoreInline } from "../components/status";

interface AnalyticsData {
  activity: ActivityPoint[];
  components: Record<string, number>;
  verdicts: CountItem[];
  severities: CountItem[];
  statuses: CountItem[];
  product_categories: CountItem[];
  top_rules: { rule_id: string; title: string; count: number }[];
  severity_by_category: Record<string, string | number>[];
  manufacturers: { manufacturer: string; inspections: number; avg_score: number; non_compliant: number; findings: number }[];
  rule_pass_rates: { rule_id: string; title: string; category: string; PASS: number; FAIL: number; REQUIRES_HUMAN_REVIEW: number; assessed: number; pass_rate: number }[];
  totals: { inspections: number; findings: number };
}

const SEVS = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
const STATUS_COLORS: Record<string, string> = {
  AI_FLAGGED: "#6a4ce2", REQUIRES_FIELD_VERIFICATION: "#f2a600", CONFIRMED: "#dc3c3d", DISMISSED: "#94a3b8", UNDER_REVIEW: "#2370cd",
};

export default function Analytics() {
  const [includeDemo, setIncludeDemo] = useIncludeDemo();
  const q = useQuery({ queryKey: ["analytics", includeDemo], queryFn: () => get<AnalyticsData>(`/analytics?include_demo=${includeDemo}`) });
  return (
    <>
      <PageHeader title="Enforcement analytics" description="Patterns across the whole inspection repository, computed live from the recorded inspections and findings."
        actions={<DemoToggle value={includeDemo} onChange={setIncludeDemo} />} />
      {q.isLoading && <Spinner />}
      {q.error && <ErrorState error={q.error} />}
      {q.data && (!q.data.totals.inspections ? <Card><Empty title="No inspections recorded" /></Card> : <Body d={q.data} />)}
    </>
  );
}

function Body({ d }: { d: AnalyticsData }) {
  const maxCell = Math.max(1, ...d.severity_by_category.flatMap((r) => SEVS.map((s) => Number(r[s] ?? 0))));
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Inspection activity" description="Daily inspections by verdict, last 90 days" />
        <ActivityChart data={d.activity} height={260} />
      </Card>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader title="Mean indicator components" />
          <ComponentBars data={Object.entries(d.components).map(([label, value]) => ({ label, value }))} />
        </Card>
        <Card>
          <CardHeader title="Verdicts" />
          <Distribution items={d.verdicts} colors={VERDICT_COLORS} />
          <div className="my-5 h-px bg-slate-100" />
          <CardHeader title="Product categories" className="mb-3" />
          <Distribution items={d.product_categories} />
        </Card>
        <Card>
          <CardHeader title="Findings by severity" />
          <Distribution items={d.severities} colors={SEVERITY_COLORS} />
          <div className="my-5 h-px bg-slate-100" />
          <CardHeader title="Review status" className="mb-3" />
          <Distribution items={d.statuses} colors={STATUS_COLORS} />
        </Card>
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Most frequently breached rules" />
          {d.top_rules.length ? <RankedBars data={d.top_rules.map((r) => ({ label: r.title.length > 38 ? r.title.slice(0, 37) + "…" : r.title, value: r.count, sub: `${r.rule_id} · ${r.title}` }))} /> : <Empty title="No findings" />}
        </Card>
        <Card padded={false}>
          <div className="px-5 pt-5"><CardHeader title="Severity by requirement category" description="Finding counts; darker cells hold more findings" /></div>
          <table className="w-full">
            <thead><tr><th className="th">Category</th>{SEVS.map((s) => <th key={s} className="th text-center">{s.charAt(0) + s.slice(1).toLowerCase()}</th>)}</tr></thead>
            <tbody>
              {d.severity_by_category.map((r) => (
                <tr key={String(r.category)}>
                  <td className="td font-medium text-slate-900">{String(r.category)}</td>
                  {SEVS.map((s) => {
                    const n = Number(r[s] ?? 0);
                    const a = n / maxCell;
                    return (
                      <td key={s} className="td text-center">
                        <span className="tnum inline-block min-w-10 rounded px-2 py-1 text-[12.5px]"
                          style={{ background: n ? `rgba(35,112,205,${0.08 + a * 0.62})` : "transparent", color: a > 0.55 ? "#fff" : "#334155" }}>{n || "·"}</span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
      <Card padded={false}>
        <div className="px-5 pt-5"><CardHeader title="Rule pass rates" description="Share of assessments that passed, per rule, lowest first" /></div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px]">
            <thead><tr><th className="th">Rule</th><th className="th">Category</th><th className="th text-right">Assessed</th><th className="th text-right">Failed</th><th className="th text-right">Review</th><th className="th">Pass rate</th></tr></thead>
            <tbody>
              {d.rule_pass_rates.map((r) => (
                <tr key={r.rule_id}>
                  <td className="td"><div className="font-medium text-slate-900">{r.title}</div><div className="font-mono text-[11.5px] text-slate-500">{r.rule_id}</div></td>
                  <td className="td text-slate-600">{r.category}</td>
                  <td className="td tnum text-right">{r.assessed}</td>
                  <td className="td tnum text-right">{r.FAIL}</td>
                  <td className="td tnum text-right">{r.REQUIRES_HUMAN_REVIEW}</td>
                  <td className="td"><ScoreInline score={r.pass_rate} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      {d.manufacturers.length > 0 && (
        <Card padded={false}>
          <div className="px-5 pt-5"><CardHeader title="Manufacturers" description="Ordered by mean compliance indicator, lowest first" /></div>
          <table className="w-full">
            <thead><tr><th className="th">Manufacturer</th><th className="th text-right">Inspections</th><th className="th text-right">Non-compliant</th><th className="th text-right">Findings</th><th className="th">Mean indicator</th></tr></thead>
            <tbody>
              {d.manufacturers.map((m) => (
                <tr key={m.manufacturer}>
                  <td className="td font-medium text-slate-900">{m.manufacturer}</td>
                  <td className="td tnum text-right">{m.inspections}</td>
                  <td className="td tnum text-right">{m.non_compliant}</td>
                  <td className="td tnum text-right">{m.findings}</td>
                  <td className="td"><ScoreInline score={m.avg_score} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
