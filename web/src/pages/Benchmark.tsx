import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, ChevronLeft, ChevronRight, Minus, Search, X } from "lucide-react";
import { get } from "../lib/api";
import { Button, Card, CardHeader, Empty, ErrorState, PageHeader, Spinner, Stat, cx } from "../components/ui";
import { Distribution, GroupedBars, PlausibilityHistogram } from "../components/charts";
import { Badge } from "../components/status";
import { fmtPct } from "../lib/format";

interface EngineSummary {
  label: string; available: boolean; images: number; processed: number; readable_pct: number; plausibility: number;
  brand_recall: number | null; brand_n: number; netq_accuracy: number | null; netq_n: number; decl_per_image: number;
  gate_pct: number; ms: number; corrections: number;
}
interface BenchRow {
  item_id: string; panel: string; product: string; brand: string; ms: number; plausibility: number; gate_tripped: boolean;
  verdict: string; score: number; panel_type: string; netq_truth: string; netq_extracted: string; netq_match: boolean | null;
  brand_read: boolean | null; ocr_excerpt: string; error: string;
}
interface BenchData {
  dataset: { total: number; front: number; back: number; brands: number; with_quantity: number };
  engines: Record<string, EngineSummary>;
  gallery_engine: string;
  rows: BenchRow[];
  panel_mix: { key: string; count: number }[];
  plausibility_histogram: Record<string, number[]>;
  gate_threshold: number;
}

const NAMES: Record<string, string> = { custom: "Custom MLP", rapidocr: "RapidOCR" };
const COLORS: Record<string, string> = { custom: "#2370cd", rapidocr: "#f47230" };

function Tick({ v }: { v: boolean | null }) {
  if (v === null) return <Minus className="size-3.5 text-slate-300" />;
  return v ? <Check className="size-3.5 text-green-700" /> : <X className="size-3.5 text-red-600" />;
}

export default function Benchmark() {
  const [engine, setEngine] = useState("");
  const q = useQuery({ queryKey: ["benchmark", engine], queryFn: () => get<BenchData>(`/benchmark?engine=${engine}`) });
  return (
    <>
      <PageHeader title="Field benchmark"
        description="The live inspection pipeline measured on real photographs of Indian packaged products from Open Food Facts, against crowd-sourced brand and net quantity." />
      {q.isLoading && <Spinner label="Loading benchmark" />}
      {q.error && <ErrorState error={q.error} />}
      {q.data && <Body d={q.data} engine={engine || q.data.gallery_engine} setEngine={setEngine} />}
    </>
  );
}

function Body({ d, engine, setEngine }: { d: BenchData; engine: string; setEngine: (e: string) => void }) {
  const keys = Object.keys(d.engines);
  const [query, setQuery] = useState("");
  const [panel, setPanel] = useState("");
  const [page, setPage] = useState(0);
  const size = 12;
  const rows = useMemo(() => d.rows.filter((r) =>
    (!query || `${r.product} ${r.brand}`.toLowerCase().includes(query.toLowerCase())) && (!panel || r.panel_type === panel)), [d.rows, query, panel]);
  const pages = Math.max(1, Math.ceil(rows.length / size));

  if (!keys.length) {
    return <Card><Empty title="No benchmark results yet" description="Download the dataset with the import scripts, then run: python scripts/run_benchmark.py --engine custom --engine rapidocr" /></Card>;
  }
  const comparison = [
    { metric: "Readable photographs", key: "readable_pct" },
    { metric: "Text plausibility", key: "plausibility" },
    { metric: "Brand recall", key: "brand_recall" },
    { metric: "Net quantity accuracy", key: "netq_accuracy" },
  ].map(({ metric, key }) => ({ metric, ...Object.fromEntries(keys.map((k) => [k, Number(d.engines[k][key as keyof EngineSummary] ?? 0)])) }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Real photographs" value={d.dataset.total} hint="Downloaded by the import scripts" />
        <Stat label="Back of pack" value={d.dataset.back} hint="Ingredients, nutrition, declarations" />
        <Stat label="Front / packaging" value={d.dataset.front} hint="Branding and front panels" />
        <Stat label="Distinct brands" value={d.dataset.brands} />
        <Stat label="With quantity truth" value={d.dataset.with_quantity} hint="Net quantity parseable" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {keys.map((k) => {
          const e = d.engines[k];
          return (
            <Card key={k}>
              <CardHeader title={NAMES[k] ?? k} description={e.label}
                actions={<Badge>{e.processed} photographs · median {e.ms} ms</Badge>} />
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                {[["Readable", fmtPct(e.readable_pct)], ["Brand recall", fmtPct(e.brand_recall)], ["Net quantity", fmtPct(e.netq_accuracy, 1)], ["Gate engaged", fmtPct(e.gate_pct, 1)]].map(([l, v]) => (
                  <div key={l}><div className="tnum text-[22px] font-semibold">{v}</div><div className="text-[12px] text-slate-500">{l}</div></div>
                ))}
              </div>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Engine comparison" description="Percentages over every processed photograph" />
          <GroupedBars data={comparison} series={keys.map((k) => ({ key: k, label: NAMES[k] ?? k, color: COLORS[k] ?? "#2370cd" }))} />
        </Card>
        <Card>
          <CardHeader title="OCR text plausibility per photograph" description="Photographs left of the gate are referred for review instead of being assessed" />
          <PlausibilityHistogram bins={d.plausibility_histogram} threshold={d.gate_threshold} labels={NAMES} />
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_1.3fr]">
        <Card>
          <CardHeader title="What the photographs show" description={`Panel classification from ${NAMES[d.gallery_engine]} OCR text`} />
          <Distribution items={d.panel_mix} colors={{ "Declaration block": "#2370cd", "Nutrition panel": "#00b894", "Ingredients panel": "#6a4ce2", "Front / branding": "#94a3b8", Unreadable: "#dc3c3d" }} />
        </Card>
        <Card>
          <CardHeader title="Interpretation" />
          <ul className="list-disc space-y-2 pl-5 text-[13px] leading-relaxed text-slate-700">
            {d.engines.custom && <li>The custom MLP engine read {fmtPct(d.engines.custom.readable_pct)} of real photographs well enough to trust. On the rest the reliability gate referred the photograph for review ({fmtPct(d.engines.custom.gate_pct)} gated) rather than reporting declarations it could not see.</li>}
            {d.engines.rapidocr && <li>The pretrained RapidOCR engine read {fmtPct(d.engines.rapidocr.readable_pct)} of photographs and recovered the brand in {fmtPct(d.engines.rapidocr.brand_recall)} of cases. Real packaging is glossy, curved and multi-script, which favours a pretrained detector.</li>}
            <li>Both engines feed the same deterministic rule engine, so any accuracy gap comes from perception, never from the legal logic.</li>
            <li>Ground truth is crowd-sourced and most photographs do not show the declaration panel, so these figures are a lower bound on performance with guided capture.</li>
          </ul>
        </Card>
      </div>

      <Card padded={false}>
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 p-4">
          <div className="mr-auto"><div className="text-[14.5px] font-semibold">Photograph results</div><div className="text-[12.5px] text-slate-500">What each engine read on every photograph</div></div>
          <div className="relative w-56"><Search className="absolute top-2.5 left-3 size-4 text-slate-400" /><input className="input !pl-9" placeholder="Brand or product" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} /></div>
          <select className="input !w-44" value={panel} onChange={(e) => { setPanel(e.target.value); setPage(0); }}>
            <option value="">All panel types</option>
            {d.panel_mix.map((p) => <option key={p.key} value={p.key}>{p.key}</option>)}
          </select>
          <select className="input !w-36" value={engine} onChange={(e) => { setEngine(e.target.value); setPage(0); }}>
            {keys.map((k) => <option key={k} value={k}>{NAMES[k] ?? k}</option>)}
          </select>
        </div>
        <ul className="grid gap-4 p-4 sm:grid-cols-2 xl:grid-cols-4">
          {rows.slice(page * size, page * size + size).map((r) => (
            <li key={r.item_id} className="overflow-hidden rounded-lg border border-slate-200">
              <img src={`/api/dataset/${encodeURIComponent(r.item_id)}/image?thumb=true`} alt={r.product} loading="lazy" className="aspect-[4/3] w-full bg-slate-100 object-cover" />
              <div className="space-y-1.5 p-3">
                <div className="truncate text-[13px] font-medium text-slate-900" title={r.product}>{r.product || "Unnamed product"}</div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone={r.gate_tripped ? "red" : "green"}>{r.gate_tripped ? "Unreadable" : `${Math.round(r.plausibility * 100)}% plausible`}</Badge>
                  <span className="text-[11.5px] text-slate-500">{r.panel_type}</span>
                </div>
                <div className="flex items-center gap-3 text-[12px] text-slate-600">
                  <span className="flex items-center gap-1"><Tick v={r.brand_read} />Brand</span>
                  <span className="flex items-center gap-1"><Tick v={r.netq_match} />Quantity{r.netq_truth ? ` (${r.netq_truth})` : ""}</span>
                </div>
                {r.ocr_excerpt && <div className={cx("line-clamp-2 font-mono text-[11px] text-slate-500")}>{r.ocr_excerpt}</div>}
              </div>
            </li>
          ))}
        </ul>
        <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-[12.5px] text-slate-500">
          <span>{rows.length} photographs</span>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="ghost" icon={ChevronLeft} disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
            <span className="tnum">Page {page + 1} of {pages}</span>
            <Button size="sm" variant="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next<ChevronRight className="size-4" /></Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
