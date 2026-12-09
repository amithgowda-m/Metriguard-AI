import { useQuery } from "@tanstack/react-query";
import { get } from "../lib/api";
import { useIncludeDemo } from "../lib/useDemoToggle";
import type { RiskRow } from "../lib/types";
import { Card, CardHeader, Empty, ErrorState, PageHeader, Spinner, Stat } from "../components/ui";
import { RISK_COLORS, RiskMap } from "../components/charts";
import { DemoToggle } from "../components/common";
import { RiskBadge, ScoreInline } from "../components/status";

interface RiskData { rows: RiskRow[]; weights: Record<string, number>; bands: Record<string, number>; repeat_offenders: number }

const WEIGHT_LABELS: Record<string, string> = {
  gap: "Compliance gap (100 minus mean indicator)", severity: "Critical and high findings per inspection",
  density: "Findings per inspection", repeat: "Same rule breached in two or more inspections", recency: "Recency of the last finding",
};

export default function Risk() {
  const [includeDemo, setIncludeDemo] = useIncludeDemo();
  const q = useQuery({ queryKey: ["risk", includeDemo], queryFn: () => get<RiskData>(`/risk?include_demo=${includeDemo}`) });
  return (
    <>
      <PageHeader title="Risk-based targeting"
        description="Manufacturers ranked by compliance gap, severity, repeat offences and recency, so limited field capacity goes where it matters most. A targeting aid, not evidence."
        actions={<DemoToggle value={includeDemo} onChange={setIncludeDemo} />} />
      {q.isLoading && <Spinner />}
      {q.error && <ErrorState error={q.error} />}
      {q.data && (!q.data.rows.length ? <Card><Empty title="No inspections recorded" /></Card> : <Body d={q.data} />)}
    </>
  );
}

function Body({ d }: { d: RiskData }) {
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Entities tracked" value={d.rows.length} hint="Manufacturers, or brands where unknown" />
        <Stat label="High risk" value={d.bands.High} tone="bad" hint="Score 70 or above" />
        <Stat label="Elevated risk" value={d.bands.Elevated} tone="warn" hint="Score 50 to 69" />
        <Stat label="Repeat offenders" value={d.repeat_offenders} hint="Same rule breached in two or more inspections" />
      </div>
      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <Card>
          <CardHeader title="Risk map" description="Each point is an entity; point size reflects the number of inspections" />
          <RiskMap rows={d.rows} />
          <div className="mt-2 flex flex-wrap gap-4 text-[12px] text-slate-600">
            {Object.entries(RISK_COLORS).map(([k, c]) => <span key={k} className="flex items-center gap-1.5"><span className="size-2.5 rounded-full" style={{ background: c }} />{k}</span>)}
          </div>
        </Card>
        <Card>
          <CardHeader title="Recommended next inspections" description="Top five by risk score" />
          <ol className="space-y-3">
            {d.rows.slice(0, 5).map((r, i) => (
              <li key={r.entity} className="rounded-md border border-slate-200 p-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-[13.5px] font-semibold text-slate-900"><span className="tnum text-slate-400">{i + 1}.</span>{r.entity}</div>
                  <div className="flex items-center gap-2"><span className="tnum text-[13.5px] font-semibold">{r.risk_score}</span><RiskBadge band={r.risk_band} /></div>
                </div>
                <div className="mt-1 text-[12.5px] text-slate-600">{r.why.charAt(0).toUpperCase() + r.why.slice(1)}.</div>
                <div className="mt-1 text-[12px] text-slate-500">{r.inspections} inspection(s) · {r.findings} finding(s) · last seen {Math.round(r.days_since)} day(s) ago</div>
              </li>
            ))}
          </ol>
        </Card>
      </div>
      <Card padded={false}>
        <div className="px-5 pt-5"><CardHeader title="Risk register" /></div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[880px]">
            <thead><tr><th className="th">Entity</th><th className="th">Risk</th><th className="th text-right">Inspections</th><th className="th">Mean indicator</th><th className="th text-right">Findings</th><th className="th text-right">Critical / high</th><th className="th">Repeat breaches</th></tr></thead>
            <tbody>
              {d.rows.map((r) => (
                <tr key={r.entity}>
                  <td className="td font-medium text-slate-900">{r.entity}</td>
                  <td className="td"><div className="flex items-center gap-2"><span className="tnum font-semibold">{r.risk_score}</span><RiskBadge band={r.risk_band} /></div></td>
                  <td className="td tnum text-right">{r.inspections}</td>
                  <td className="td"><ScoreInline score={r.avg_score} /></td>
                  <td className="td tnum text-right">{r.findings}</td>
                  <td className="td tnum text-right">{r.critical_high}</td>
                  <td className="td font-mono text-[12px] text-slate-600">{r.repeat_rules || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card>
        <CardHeader title="Methodology" description="Each component is normalised to 0 to 1 and weighted; the total is out of 100." />
        <table className="w-full max-w-2xl">
          <tbody>
            {Object.entries(d.weights).map(([k, w]) => (
              <tr key={k}><td className="td">{WEIGHT_LABELS[k] ?? k}</td><td className="td tnum text-right font-medium">{w}</td></tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-[12.5px] text-slate-500">Bands: High 70 and above, Elevated 50 to 69, Moderate 30 to 49, Low below 30.</p>
      </Card>
    </div>
  );
}
