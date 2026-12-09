import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, Search } from "lucide-react";
import { get } from "../lib/api";
import { Badge, SeverityBadge, ScoreInline } from "../components/status";
import { Button, Card, CardHeader, ErrorState, PageHeader, Spinner, Tabs, cx } from "../components/ui";

interface Rule {
  rule_id: string; legal_reference: string; title: string; requirement: string; applicability: string; applicability_mode: string;
  validator: string; fields: string[]; severity: string; category: string; recommended_action: string; source: string; version: string;
  stats: { assessed: number; pass_rate: number | null; fail: number; review: number };
}
interface RulesData {
  ruleset: { ruleset_id: string; version: string; title: string; statute: string; notification: string; amended_upto: string; source_documents: unknown; disclaimer: string };
  rules: Rule[];
  table_i: { upper_sqcm: number | null; normal_mm: number; moulded_mm: number; band: string }[];
}

export default function Rules() {
  const q = useQuery({ queryKey: ["rules"], queryFn: () => get<RulesData>("/rules") });
  const [tab, setTab] = useState<"rules" | "table" | "about">("rules");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  if (q.isLoading) return <Spinner />;
  if (q.error) return <ErrorState error={q.error} />;
  const d = q.data!;
  const rules = d.rules.filter((r) => !query || `${r.rule_id} ${r.title} ${r.legal_reference} ${r.category}`.toLowerCase().includes(query.toLowerCase()));
  return (
    <>
      <PageHeader title="Rule library" description={`${d.ruleset.title}. Ruleset ${d.ruleset.version}, ${d.rules.length} rules. Every assessment cites the rule and its legal reference.`}
        actions={<Button icon={Download} onClick={() => {
          const a = document.createElement("a");
          a.href = URL.createObjectURL(new Blob([JSON.stringify({ ...d.ruleset, rules: d.rules }, null, 2)], { type: "application/json" }));
          a.download = `${d.ruleset.ruleset_id || "ruleset"}.json`; a.click();
        }}>Export JSON</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "rules", label: "Rules", count: d.rules.length }, { key: "table", label: "Rule 7 Table I" }, { key: "about", label: "Sources" }]} />
      {tab === "rules" && (
        <Card padded={false}>
          <div className="border-b border-slate-100 p-4">
            <div className="relative max-w-md"><Search className="absolute top-2.5 left-3 size-4 text-slate-400" /><input className="input !pl-9" placeholder="Search rules" value={query} onChange={(e) => setQuery(e.target.value)} /></div>
          </div>
          <ul className="divide-y divide-slate-100">
            {rules.map((r) => (
              <li key={r.rule_id}>
                <button onClick={() => setOpen(open === r.rule_id ? null : r.rule_id)} className="grid w-full grid-cols-[110px_1fr_auto] items-center gap-4 px-5 py-3 text-left hover:bg-slate-50">
                  <span className="font-mono text-[12.5px] text-slate-700">{r.rule_id}</span>
                  <span className="min-w-0">
                    <span className="block font-medium text-slate-900">{r.title}</span>
                    <span className="block text-[12px] text-slate-500">{r.legal_reference} · {r.category}</span>
                  </span>
                  <span className="flex items-center gap-3">
                    {r.stats.assessed > 0 && r.stats.pass_rate !== null && <span className="flex items-center gap-1" title="Share of assessments that passed"><ScoreInline score={r.stats.pass_rate} /><span className="text-[11.5px] text-slate-500">% pass</span></span>}
                    <SeverityBadge severity={r.severity} />
                  </span>
                </button>
                {open === r.rule_id && (
                  <div className="grid gap-5 bg-slate-50/60 px-5 py-4 text-[13px] md:grid-cols-2">
                    <div><div className="mb-1 text-[12px] font-medium text-slate-500">Requirement</div><p className="leading-relaxed text-slate-800">{r.requirement}</p></div>
                    <div><div className="mb-1 text-[12px] font-medium text-slate-500">Applicability</div><p className="leading-relaxed text-slate-800">{r.applicability}</p>
                      <div className="mt-2"><Badge>{r.applicability_mode}</Badge></div></div>
                    <div><div className="mb-1 text-[12px] font-medium text-slate-500">Recommended action</div><p className="leading-relaxed text-slate-800">{r.recommended_action}</p></div>
                    <div className="space-y-1 text-[12.5px] text-slate-600">
                      <div>Validator: <span className="font-mono">{r.validator}</span></div>
                      <div>Fields: {r.fields?.join(", ") || "—"}</div>
                      <div>Source: {r.source}</div>
                      <div>Assessed {r.stats.assessed} time(s): {r.stats.fail} failed, {r.stats.review} referred for review</div>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
      {tab === "table" && (
        <Card>
          <CardHeader title="Minimum height of numerals and letters" description="Rule 7, Table I: by principal display panel area. Moulded declarations require the larger figure." />
          <table className="w-full max-w-2xl">
            <thead><tr><th className="th">Principal display panel area</th><th className="th text-right">Normal (mm)</th><th className="th text-right">Blown, formed or moulded (mm)</th></tr></thead>
            <tbody>{d.table_i.map((r) => <tr key={r.band}><td className="td">{r.band}</td><td className="td tnum text-right">{r.normal_mm.toFixed(1)}</td><td className="td tnum text-right">{r.moulded_mm.toFixed(1)}</td></tr>)}</tbody>
          </table>
          <p className="mt-4 max-w-2xl text-[12.5px] text-slate-500">A photograph carries no physical scale. Millimetre heights are estimated only when the officer supplies the package dimensions; otherwise the check is referred for field verification.</p>
        </Card>
      )}
      {tab === "about" && (
        <Card className="space-y-4 text-[13px]">
          {[["Statute", d.ruleset.statute], ["Notification", d.ruleset.notification], ["Amended up to", d.ruleset.amended_upto], ["Version", d.ruleset.version]].map(([k, v]) => (
            <div key={k}><div className="text-[12px] text-slate-500">{k}</div><div className="text-slate-900">{String(v ?? "—")}</div></div>
          ))}
          {Array.isArray(d.ruleset.source_documents) && (
            <div><div className="text-[12px] text-slate-500">Source documents</div>
              <ul className="list-disc pl-5 text-slate-800">{(d.ruleset.source_documents as unknown[]).map((s, i) => <li key={i}>{typeof s === "string" ? s : Object.values(s as object).join(" · ")}</li>)}</ul></div>
          )}
          <div className={cx("rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-amber-900")}>{d.ruleset.disclaimer}</div>
        </Card>
      )}
    </>
  );
}
