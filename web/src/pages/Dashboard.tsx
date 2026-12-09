import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ClipboardList, CheckCircle2, XCircle, Clock3, AlertOctagon, Gauge, ArrowRight, ScanLine, Timer, Package,
} from "lucide-react";
import { get } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useIncludeDemo } from "../lib/useDemoToggle";
import type { ActivityPoint, CountItem, RiskRow } from "../lib/types";
import { Button, Card, CardHeader, Empty, ErrorState, PageHeader, Spinner, Stat } from "../components/ui";
import { ActivityChart, Distribution, RankedBars, SEVERITY_COLORS, VERDICT_COLORS } from "../components/charts";
import { DemoToggle, InspectionTable, type InspectionRowLike } from "../components/common";
import { RiskBadge } from "../components/status";
import { fmtNum, fmtPct } from "../lib/format";

interface DashboardData {
  summary: Record<string, number>;
  activity: ActivityPoint[];
  verdicts: CountItem[];
  severities: CountItem[];
  finding_categories: CountItem[];
  product_categories: CountItem[];
  top_rules: { rule_id: string; title: string; count: number }[];
  recent: InspectionRowLike[];
  insights: {
    top_risk: RiskRow | null;
    top_rule: { rule_id: string; title: string; count: number; share: number } | null;
    benchmark: { engine: string; readable_pct: number; images: number; gate_pct: number; brand_recall: number } | null;
  };
}

const VERDICT_LABELS = { COMPLIANT: "Compliant", NON_COMPLIANT: "Non-compliant", REVIEW_REQUIRED: "Review required", INCONCLUSIVE: "Inconclusive" };

export default function Dashboard() {
  const { user, can } = useAuth();
  const [includeDemo, setIncludeDemo] = useIncludeDemo();
  const q = useQuery({ queryKey: ["dashboard", includeDemo], queryFn: () => get<DashboardData>(`/dashboard?include_demo=${includeDemo}`) });

  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  return (
    <>
      <PageHeader
        eyebrow={`${user?.designation} · ${user?.jurisdiction}`}
        title={`${greeting}, ${user?.full_name}`}
        description="Compliance screening overview for packaged commodities under the Legal Metrology (Packaged Commodities) Rules, 2011."
        actions={
          <>
            <DemoToggle value={includeDemo} onChange={setIncludeDemo} />
            {can("inspection.create") && (
              <Link to="/inspections/new"><Button variant="primary" icon={ScanLine}>New inspection</Button></Link>
            )}
          </>
        }
      />
      {q.isLoading && <Spinner />}
      {q.error && <ErrorState error={q.error} />}
      {q.data && <DashboardBody d={q.data} />}
    </>
  );
}

function DashboardBody({ d }: { d: DashboardData }) {
  const s = d.summary;
  if (!s.total) {
    return (
      <Card><Empty icon={ClipboardList} title="No inspections yet" description="Run an inspection to populate the dashboard." /></Card>
    );
  }
  const { top_risk, top_rule, benchmark } = d.insights;
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Inspections" value={fmtNum(s.total)} hint={`${s.last_7_days} in the last 7 days`} icon={ClipboardList} />
        <Stat label="Compliant" value={fmtNum(s.compliant)} tone="good" hint={`${fmtPct((100 * s.compliant) / s.total)} of inspections`} icon={CheckCircle2} />
        <Stat label="Non-compliant" value={fmtNum(s.non_compliant)} tone="bad" hint={`${fmtPct((100 * s.non_compliant) / s.total)} of inspections`} icon={XCircle} />
        <Stat label="Awaiting review" value={fmtNum(s.pending_review)} tone="warn" hint="Findings without an officer decision" icon={Clock3} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Mean compliance indicator" value={fmtNum(s.avg_score, 1)} hint="Across all inspections" icon={Gauge} />
        <Stat label="Critical and high findings" value={fmtNum(s.high_severity)} hint={`${fmtNum(s.total_violations)} findings in total, ${s.confirmed} confirmed`} icon={AlertOctagon} />
        <Stat label="Products tracked" value={fmtNum(s.products)} hint="Distinct product identities" icon={Package} />
        <Stat label="Mean analysis time" value={`${(s.avg_processing_ms / 1000).toFixed(1)} s`} hint="Upload to rule evaluation" icon={Timer} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <InsightCard
          title="Highest-risk entity"
          to="/risk" cta="Open risk targeting"
          body={top_risk ? (
            <>
              <div className="flex items-center gap-2"><span className="font-semibold text-slate-900">{top_risk.entity}</span><RiskBadge band={top_risk.risk_band} /></div>
              <div className="mt-1 text-slate-600">Risk score {top_risk.risk_score} / 100. {capital(top_risk.why)}.</div>
            </>
          ) : "No risk data yet."}
        />
        <InsightCard
          title="Most-breached requirement"
          to="/findings" cta="Open findings review"
          body={top_rule ? (
            <>
              <div className="font-semibold text-slate-900">{top_rule.title}</div>
              <div className="mt-1 text-slate-600"><span className="font-mono text-[12px]">{top_rule.rule_id}</span> · {top_rule.count} findings, {top_rule.share}% of all findings.</div>
            </>
          ) : "No findings recorded."}
        />
        <InsightCard
          title="Field benchmark"
          to="/benchmark" cta="Open field benchmark"
          body={benchmark ? (
            <>
              <div className="font-semibold text-slate-900">{fmtPct(benchmark.readable_pct)} of {benchmark.images} real photographs readable</div>
              <div className="mt-1 text-slate-600">Engine: {benchmark.engine === "rapidocr" ? "RapidOCR" : "Custom MLP"}. The reliability gate held back {fmtPct(benchmark.gate_pct, 1)} of photographs.</div>
            </>
          ) : "Run scripts/run_benchmark.py to benchmark the pipeline on real photographs."}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Inspection activity" description="Daily inspections by verdict, last 30 days" />
          <ActivityChart data={d.activity} />
        </Card>
        <Card>
          <CardHeader title="Verdict distribution" description="All inspections in scope" />
          <Distribution items={d.verdicts} colors={VERDICT_COLORS} labels={VERDICT_LABELS} />
          <div className="my-5 h-px bg-slate-100" />
          <CardHeader title="Findings by severity" className="mb-3" />
          <Distribution items={d.severities} colors={SEVERITY_COLORS} />
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader title="Most frequently breached rules" description="Findings per rule across all inspections" />
          {d.top_rules.length
            ? <RankedBars data={d.top_rules.map((r) => ({ label: r.title.length > 38 ? r.title.slice(0, 37) + "…" : r.title, value: r.count, sub: `${r.rule_id} · ${r.title}` }))} />
            : <Empty title="No findings recorded" />}
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title="Findings by requirement category" />
          <Distribution items={d.finding_categories.slice(0, 7)} />
        </Card>
      </div>

      <Card padded={false}>
        <div className="flex items-center justify-between px-5 pt-5">
          <CardHeader title="Recent inspections" className="mb-3" />
          <Link to="/inspections" className="link mb-3 flex items-center gap-1 text-[12.5px]">View all <ArrowRight className="size-3.5" /></Link>
        </div>
        <InspectionTable rows={d.recent} compact />
      </Card>
    </div>
  );
}

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function InsightCard({ title, body, to, cta }: { title: string; body: React.ReactNode; to: string; cta: string }) {
  return (
    <Card className="flex flex-col">
      <div className="mb-2 text-[12px] font-medium text-slate-500">{title}</div>
      <div className="flex-1 text-[13.5px]">{body}</div>
      <Link to={to} className="link mt-4 flex items-center gap-1 text-[12.5px]">{cta} <ArrowRight className="size-3.5" /></Link>
    </Card>
  );
}
