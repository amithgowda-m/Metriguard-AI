import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Package, Search } from "lucide-react";
import { get } from "../lib/api";
import { Card, CardHeader, Empty, ErrorState, KV, PageHeader, Spinner, cx } from "../components/ui";
import { DemoTag, ScoreInline, SeverityBadge, VerdictBadge, ViolationStatusBadge } from "../components/status";
import { RankedBars, ScoreHistory } from "../components/charts";
import { fmtDate, titleCase } from "../lib/format";

interface ProductRow {
  id: number; product: string; brand_name: string; generic_name: string; manufacturer: string; category: string;
  is_imported: boolean; country_of_origin: string; net_quantity: string; last_mrp: number | null;
  inspections: number; avg_score: number | null; last_inspected: string | null; is_demo: boolean;
}
interface ProductDetail {
  product: ProductRow;
  history: { id: number; reference: string; created_at: string; verdict: string; compliance_score: number; location: string; inspector: string }[];
  violations: { rule_id: string; rule_title: string; severity: string; status: string; created_at: string; inspection_ref: string }[];
  recurring: { rule_id: string; title: string; count: number }[];
}

export default function Products() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const q = useQuery({ queryKey: ["products"], queryFn: () => get<ProductRow[]>("/products") });
  const rows = (q.data ?? []).filter((p) => !query || `${p.product} ${p.manufacturer}`.toLowerCase().includes(query.toLowerCase()));
  const selected = id ? Number(id) : rows[0]?.id;
  return (
    <>
      <PageHeader title="Products" description="Product identities accumulate inspection history across visits, so repeat breaches and trends are visible per product." />
      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <Card padded={false} className="flex max-h-[calc(100vh-180px)] flex-col">
          <div className="border-b border-slate-100 p-3">
            <div className="relative">
              <Search className="absolute top-2.5 left-3 size-4 text-slate-400" />
              <input className="input !pl-9" placeholder="Search products" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
          </div>
          <div className="flex-1 overflow-y-auto">
            {q.isLoading ? <Spinner /> : !rows.length ? <Empty icon={Package} title="No products" /> : (
              <ul className="divide-y divide-slate-100">
                {rows.map((p) => (
                  <li key={p.id}>
                    <button onClick={() => navigate(`/products/${p.id}`)} className={cx("block w-full px-4 py-3 text-left", selected === p.id ? "bg-brand-50" : "hover:bg-slate-50")}>
                      <div className="flex items-center gap-2 text-[13px] font-medium text-slate-900">{p.product}{p.is_demo && <DemoTag />}</div>
                      <div className="truncate text-[12px] text-slate-500">{p.manufacturer || "Manufacturer not identified"}</div>
                      <div className="mt-1.5 flex items-center justify-between text-[12px] text-slate-500">
                        <span>{p.inspections} inspection(s)</span>
                        {p.avg_score !== null && <ScoreInline score={p.avg_score} />}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
        <div>{selected ? <ProductPanel id={selected} /> : <Card><Empty icon={Package} title="Select a product" /></Card>}</div>
      </div>
    </>
  );
}

function ProductPanel({ id }: { id: number }) {
  const q = useQuery({ queryKey: ["product", id], queryFn: () => get<ProductDetail>(`/products/${id}`) });
  if (q.isLoading) return <Card><Spinner /></Card>;
  if (q.error) return <ErrorState error={q.error} />;
  const { product: p, history, violations, recurring } = q.data!;
  return (
    <div className="space-y-5">
      <Card>
        <CardHeader title={p.product} description={p.manufacturer || "Manufacturer not identified"} />
        <KV cols={3} items={[
          ["Brand", p.brand_name], ["Generic name", p.generic_name], ["Category", titleCase(p.category)],
          ["Net quantity", p.net_quantity], ["Last MRP", p.last_mrp != null ? `Rs ${p.last_mrp}` : ""],
          ["Origin", p.is_imported ? `Imported (${p.country_of_origin || "country not stated"})` : p.country_of_origin || "Domestic"],
          ["Inspections", String(p.inspections)], ["Mean indicator", p.avg_score != null ? `${p.avg_score} / 100` : ""], ["Last inspected", fmtDate(p.last_inspected)],
        ]} />
      </Card>
      <div className="grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader title="Compliance indicator over time" />
          {history.length ? <ScoreHistory data={history} /> : <Empty title="No history" />}
        </Card>
        <Card>
          <CardHeader title="Recurring breaches" description="Rules breached across this product's inspections" />
          {recurring.length ? <RankedBars color="#dc3c3d" data={recurring.slice(0, 6).map((r) => ({ label: r.title.length > 30 ? r.title.slice(0, 29) + "…" : r.title, value: r.count, sub: `${r.rule_id} · ${r.title}` }))} />
            : <Empty title="No findings recorded" />}
        </Card>
      </div>
      <Card padded={false}>
        <div className="px-5 pt-5"><CardHeader title="Inspection history" /></div>
        <table className="w-full">
          <thead><tr><th className="th">Reference</th><th className="th">Verdict</th><th className="th">Indicator</th><th className="th">Officer</th><th className="th">Date</th></tr></thead>
          <tbody>
            {[...history].reverse().map((h) => (
              <tr key={h.id}>
                <td className="td"><Link className="link font-mono text-[12.5px]" to={`/inspections/${h.id}`}>{h.reference}</Link></td>
                <td className="td"><VerdictBadge verdict={h.verdict} /></td>
                <td className="td"><ScoreInline score={h.compliance_score} /></td>
                <td className="td">{h.inspector || "—"}</td>
                <td className="td">{fmtDate(h.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {violations.length > 0 && (
        <Card padded={false}>
          <div className="px-5 pt-5"><CardHeader title="Findings" /></div>
          <table className="w-full">
            <thead><tr><th className="th">Rule</th><th className="th">Severity</th><th className="th">Status</th><th className="th">Inspection</th><th className="th">Date</th></tr></thead>
            <tbody>
              {violations.slice(0, 40).map((v, i) => (
                <tr key={i}>
                  <td className="td"><div className="font-medium text-slate-900">{v.rule_title}</div><div className="font-mono text-[11.5px] text-slate-500">{v.rule_id}</div></td>
                  <td className="td"><SeverityBadge severity={v.severity} /></td>
                  <td className="td"><ViolationStatusBadge status={v.status} /></td>
                  <td className="td font-mono text-[12px]">{v.inspection_ref}</td>
                  <td className="td">{fmtDate(v.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
