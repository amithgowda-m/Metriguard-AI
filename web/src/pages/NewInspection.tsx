import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Camera, Check, ChevronLeft, ChevronRight, Database, ImagePlus, Layers, Loader2, Search, Trash2, Upload,
} from "lucide-react";
import { get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { DatasetItem, Meta, Scenario } from "../lib/types";
import {
  Alert, Button, Card, CardHeader, Empty, Field, PageHeader, Segmented, Spinner, Toggle, cx,
} from "../components/ui";
import { Badge } from "../components/status";

const CATEGORIES = [
  { key: "FRONT", label: "Front panel" },
  { key: "BACK", label: "Back panel" },
  { key: "SIDE", label: "Side panel" },
  { key: "TOP", label: "Top" },
  { key: "BOTTOM", label: "Bottom" },
  { key: "MRP_CLOSEUP", label: "MRP / label close-up" },
  { key: "ECOMMERCE_LISTING", label: "E-commerce listing" },
  { key: "OTHER", label: "Other" },
];

const STAGES = [
  "Image validation and preprocessing",
  "Optical character recognition",
  "Domain OCR repair",
  "Declaration extraction",
  "Applicability and rule evaluation",
  "Scoring and evidence capture",
];

const TABLE_I: [number | null, number, number, string][] = [
  [50, 1.0, 1.5, "A ≤ 50 cm²"], [100, 1.5, 3.0, "50 < A ≤ 100 cm²"], [500, 2.5, 4.0, "100 < A ≤ 500 cm²"],
  [2500, 4.0, 6.0, "500 < A ≤ 2500 cm²"], [null, 6.0, 6.0, "A > 2500 cm²"],
];

const CAL_DEFAULT = {
  enabled: false, shape: "RECTANGULAR", package_width_mm: 100, width_cm: 10, height_cm: 15,
  diameter_cm: 7, total_surface_sqcm: 300, is_moulded: false,
};
type Cal = typeof CAL_DEFAULT;

interface Staged {
  id: string;
  file: File;
  url: string;
  category: string;
  source: string;
}

type Source = "upload" | "camera" | "demo" | "dataset";

let seq = 0;
const stageFile = (file: File, category: string, source: string): Staged => ({
  id: `s${++seq}`, file, url: URL.createObjectURL(file), category, source,
});

async function fetchAsFile(url: string, filename: string): Promise<File> {
  const res = await fetch(url, { credentials: "same-origin" });
  if (!res.ok) throw new Error(`Could not load ${filename}`);
  const blob = await res.blob();
  return new File([blob], filename, { type: blob.type });
}

export default function NewInspection() {
  const navigate = useNavigate();
  const { can } = useAuth();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta") });

  const [source, setSource] = useState<Source>("upload");
  const [staged, setStaged] = useState<Staged[]>([]);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [location, setLocation] = useState("");
  const [remarks, setRemarks] = useState("");
  const [engine, setEngine] = useState<string>("");
  const [useLlm, setUseLlm] = useState(false);
  const [cal, setCal] = useState<Cal>(CAL_DEFAULT);
  const [stage, setStage] = useState(0);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    if (meta.data && !engine) setEngine(meta.data.default_engine);
  }, [meta.data, engine]);

  useEffect(() => () => staged.forEach((s) => URL.revokeObjectURL(s.url)), []); // eslint-disable-line react-hooks/exhaustive-deps

  const add = (items: Staged[], replace = false) =>
    setStaged((prev) => {
      if (replace) prev.forEach((s) => URL.revokeObjectURL(s.url));
      return [...(replace ? [] : prev), ...items].slice(0, 8);
    });

  const run = useMutation({
    mutationFn: async () => {
      const fd = new FormData();
      staged.forEach((s) => {
        fd.append("files", s.file, s.file.name);
        fd.append("categories", s.category);
      });
      fd.append("location", location);
      fd.append("remarks", remarks);
      fd.append("engine", engine);
      fd.append("use_llm", String(useLlm));
      fd.append("calibration", JSON.stringify(cal));
      if (scenario) fd.append("demo_scenario", scenario.key);
      return post<{ id: number; reference: string }>("/inspections/analyze", fd);
    },
    onSuccess: (r) => navigate(`/inspections/${r.id}`, { state: { justCreated: true } }),
  });

  // Advance the stage indicator while the single analysis request runs.
  useEffect(() => {
    if (!run.isPending) return;
    setStage(0);
    const t = setInterval(() => setStage((s) => Math.min(STAGES.length - 1, s + 1)), engine === "rapidocr" ? 900 : 450);
    return () => clearInterval(t);
  }, [run.isPending, engine]);

  const hasFront = staged.some((s) => s.category === "FRONT");

  if (!can("inspection.create")) {
    return <Alert tone="warning" title="Not permitted">Your role does not include creating inspections.</Alert>;
  }

  return (
    <>
      <PageHeader
        eyebrow="Inspection"
        title="New inspection"
        description="Add photographs of every panel of the package, record the inspection particulars, and run the analysis. The inspection is recorded with its evidence for officer review."
      />

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <div className="space-y-6">
          <Card>
            <CardHeader
              title="1. Photographs"
              description="JPEG, PNG, WebP or BMP, up to 8 images. Each image is validated by its content, not its file name."
              actions={<Segmented<Source> value={source} onChange={setSource} options={[
                { key: "upload", label: "Upload" }, { key: "camera", label: "Camera" },
                { key: "demo", label: "Demo scenarios" }, { key: "dataset", label: "Real products" },
              ]} />}
            />
            {loadError && <Alert tone="error" className="mb-4">{loadError}</Alert>}
            {source === "upload" && <UploadZone onFiles={(files) => add(files.map((f) => stageFile(f, staged.length === 0 ? "FRONT" : "BACK", "upload")))} />}
            {source === "camera" && <CameraCapture onFile={(f) => add([stageFile(f, staged.length === 0 ? "FRONT" : "BACK", "camera")])} />}
            {source === "demo" && (
              <ScenarioPicker
                active={scenario?.key}
                onLoad={async (s) => {
                  setLoadError("");
                  try {
                    const files = await Promise.all(s.images.map((im) =>
                      fetchAsFile(`/api/demo/scenarios/${s.key}/images/${im.index}`, im.filename)));
                    add(files.map((f, i) => stageFile(f, s.images[i].category, "demo")), true);
                    setScenario(s);
                    if (s.calibration) setCal({ ...CAL_DEFAULT, ...(s.calibration as Partial<Cal>), enabled: true });
                  } catch (e) {
                    setLoadError(e instanceof Error ? e.message : String(e));
                  }
                }}
              />
            )}
            {source === "dataset" && (
              <DatasetPicker
                onLoad={async (it) => {
                  setLoadError("");
                  try {
                    const f = await fetchAsFile(`/api/dataset/${encodeURIComponent(it.item_id)}/image`, it.filename);
                    add([stageFile(f, it.panel === "back" ? "BACK" : "FRONT", "dataset")], true);
                    setScenario(null);
                    if (meta.data?.engines.some((e) => e.key === "rapidocr")) setEngine("rapidocr");
                  } catch (e) {
                    setLoadError(e instanceof Error ? e.message : String(e));
                  }
                }}
              />
            )}
          </Card>

          <Card>
            <CardHeader
              title={`Staged photographs (${staged.length})`}
              description="Assign each photograph to the panel it shows. Placement checks rely on the front panel."
              actions={staged.length > 0 && (
                <Button size="sm" variant="ghost" icon={Trash2} onClick={() => { add([], true); setScenario(null); }}>Clear all</Button>
              )}
            />
            {staged.length === 0 ? (
              <Empty icon={ImagePlus} title="No photographs staged" description="Upload or capture photographs, or load a demo scenario." />
            ) : (
              <>
                {!hasFront && (
                  <Alert tone="warning" className="mb-4">
                    No photograph is marked as the front panel. The placement check under Rule 8(1) will be referred for field verification.
                  </Alert>
                )}
                <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {staged.map((s) => (
                    <li key={s.id} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                      <div className="aspect-[4/3] bg-slate-100">
                        <img src={s.url} alt={s.file.name} className="h-full w-full object-contain" />
                      </div>
                      <div className="space-y-2 p-3">
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate text-[12.5px] font-medium text-slate-800" title={s.file.name}>{s.file.name}</span>
                          <button className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-red-600" aria-label="Remove"
                            onClick={() => setStaged((p) => p.filter((x) => x.id !== s.id))}>
                            <Trash2 className="size-3.5" />
                          </button>
                        </div>
                        <select className="input !py-1.5 text-[12.5px]" value={s.category}
                          onChange={(e) => setStaged((p) => p.map((x) => (x.id === s.id ? { ...x, category: e.target.value } : x)))}>
                          {CATEGORIES.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
                        </select>
                      </div>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader title="2. Particulars" />
            <div className="space-y-4">
              <Field label="Location / premises">
                <input className="input" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Metro Retail, Koramangala, Bengaluru" />
              </Field>
              <Field label="Officer's remarks">
                <textarea className="input min-h-20" value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="Optional notes for the report" />
              </Field>
            </div>
          </Card>

          <Card>
            <CardHeader title="3. Analysis options" />
            <div className="space-y-5">
              <div>
                <span className="label">OCR engine</span>
                <div className="space-y-2">
                  {meta.data?.engines.map((e) => (
                    <label key={e.key} className={cx(
                      "flex cursor-pointer gap-3 rounded-md border px-3 py-2.5 transition-colors",
                      engine === e.key ? "border-brand-500 bg-brand-50/60" : "border-slate-200 hover:bg-slate-50",
                    )}>
                      <input type="radio" className="mt-0.5 accent-brand-700" checked={engine === e.key} onChange={() => setEngine(e.key)} />
                      <span className="text-[13px]">
                        <span className="block font-medium text-slate-900">{e.key === "custom" ? "Custom MLP" : "RapidOCR"}</span>
                        <span className="block text-[12px] text-slate-500">{e.label.replace(/^[^(]*\(/, "").replace(/\)$/, "")}</span>
                      </span>
                    </label>
                  ))}
                </div>
                {meta.data && meta.data.engines.length === 1 && (
                  <p className="mt-2 text-[12px] text-slate-500">Install requirements-extras.txt to enable the pretrained engine for real photographs.</p>
                )}
              </div>
              {meta.data?.llm_enabled && (
                <Toggle checked={useLlm} onChange={setUseLlm} label="Extraction assist model"
                  description="May only propose values that appear verbatim in the OCR text. It never decides compliance." />
              )}
              <div className="border-t border-slate-100 pt-4">
                <Toggle checked={cal.enabled} onChange={(v) => setCal({ ...cal, enabled: v })} label="Physical calibration (Rule 7)"
                  description="A photograph has no physical scale. Provide package dimensions to estimate character height in millimetres." />
                {cal.enabled && <CalibrationFields cal={cal} setCal={setCal} />}
              </div>
            </div>
          </Card>

          <Card>
            {run.isPending ? (
              <div>
                <div className="mb-3 text-[13.5px] font-semibold">Analysing {staged.length} photograph(s)</div>
                <ol className="space-y-2">
                  {STAGES.map((label, i) => (
                    <li key={label} className="flex items-center gap-2.5 text-[13px]">
                      {i < stage ? <Check className="size-4 text-green-600" />
                        : i === stage ? <Loader2 className="size-4 animate-spin text-brand-600" />
                          : <span className="mx-1 size-2 rounded-full bg-slate-300" />}
                      <span className={i <= stage ? "text-slate-800" : "text-slate-400"}>{label}</span>
                    </li>
                  ))}
                </ol>
              </div>
            ) : (
              <>
                {run.error && <Alert tone="error" className="mb-4">{(run.error as Error).message}</Alert>}
                <Button variant="primary" className="w-full" icon={Layers} disabled={!staged.length} onClick={() => run.mutate()}>
                  Run analysis
                </Button>
                <p className="mt-2 text-center text-[12px] text-slate-500">
                  {scenario ? `Demo scenario: ${scenario.title}` : "The inspection is recorded under your name."}
                </p>
              </>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

function UploadZone({ onFiles }: { onFiles: (files: File[]) => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    onFiles(Array.from(e.dataTransfer.files).filter((f) => f.type.startsWith("image/")));
  };
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      onClick={() => ref.current?.click()}
      className={cx(
        "flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors",
        over ? "border-brand-500 bg-brand-50" : "border-slate-300 hover:border-slate-400 hover:bg-slate-50",
      )}
    >
      <Upload className="mb-2 size-6 text-slate-400" strokeWidth={1.75} />
      <div className="text-[13.5px] font-medium text-slate-800">Drop photographs here, or click to browse</div>
      <div className="mt-1 text-[12px] text-slate-500">The first photograph is marked as the front panel; adjust below.</div>
      <input ref={ref} type="file" accept="image/*" multiple hidden
        onChange={(e) => { onFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
    </div>
  );
}

function CameraCapture({ onFile }: { onFile: (f: File) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [error, setError] = useState("");
  const fallback = useRef<HTMLInputElement>(null);

  useEffect(() => () => stream?.getTracks().forEach((t) => t.stop()), [stream]);

  const start = async () => {
    setError("");
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 } } });
      setStream(s);
      if (video.current) video.current.srcObject = s;
    } catch {
      setError("Camera access is unavailable. Use your device camera through the file picker instead.");
    }
  };
  const capture = () => {
    const v = video.current;
    if (!v) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")!.drawImage(v, 0, 0);
    canvas.toBlob((b) => b && onFile(new File([b], `capture_${Date.now()}.jpg`, { type: "image/jpeg" })), "image/jpeg", 0.92);
  };

  return (
    <div className="space-y-3">
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-slate-900">
        <video ref={video} autoPlay playsInline muted className={cx("max-h-80 w-full object-contain", !stream && "hidden")} />
        {!stream && (
          <div className="flex h-48 flex-col items-center justify-center text-slate-400">
            <Camera className="mb-2 size-6" strokeWidth={1.75} />
            <span className="text-[13px]">Camera is off</span>
          </div>
        )}
      </div>
      {error && <Alert tone="warning">{error}</Alert>}
      <div className="flex flex-wrap gap-2">
        {stream ? <Button variant="primary" icon={Camera} onClick={capture}>Capture photograph</Button>
          : <Button icon={Camera} onClick={start}>Start camera</Button>}
        <Button variant="ghost" onClick={() => fallback.current?.click()}>Use device camera app</Button>
        <input ref={fallback} type="file" accept="image/*" capture="environment" hidden
          onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
      </div>
    </div>
  );
}

function ScenarioPicker({ onLoad, active }: { onLoad: (s: Scenario) => Promise<void>; active?: string }) {
  const q = useQuery({ queryKey: ["scenarios"], queryFn: () => get<Scenario[]>("/demo/scenarios") });
  const [loading, setLoading] = useState<string | null>(null);
  if (q.isLoading) return <Spinner />;
  return (
    <div>
      <p className="mb-3 text-[12.5px] text-slate-500">Synthetic labels that exercise specific rules. Results are marked as demonstration data.</p>
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {q.data?.map((s) => (
          <li key={s.key} className="flex items-start justify-between gap-4 px-4 py-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-[13.5px] font-medium text-slate-900">
                {s.title}{active === s.key && <Badge tone="blue">Loaded</Badge>}
              </div>
              <div className="mt-0.5 text-[12.5px] text-slate-500">{s.description}</div>
              <div className="mt-1 text-[12px] text-slate-600">Expected: {s.expected}</div>
            </div>
            <Button size="sm" loading={loading === s.key} onClick={async () => { setLoading(s.key); await onLoad(s); setLoading(null); }}>Load</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function DatasetPicker({ onLoad }: { onLoad: (it: DatasetItem) => Promise<void> }) {
  const [query, setQuery] = useState("");
  const [panel, setPanel] = useState("");
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState<string | null>(null);
  const size = 9;
  const params = useMemo(() => new URLSearchParams({ q: query, panel, offset: String(page * size), limit: String(size) }), [query, panel, page]);
  const q = useQuery({ queryKey: ["dataset", params.toString()], queryFn: () => get<{ total: number; items: DatasetItem[] }>(`/dataset?${params}`) });
  const pages = Math.max(1, Math.ceil((q.data?.total ?? 0) / size));
  return (
    <div>
      <p className="mb-3 text-[12.5px] text-slate-500">
        Photographs of Indian packaged products from Open Food Facts, with crowd-sourced brand and net quantity for comparison.
      </p>
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-56 flex-1">
          <Search className="absolute top-2.5 left-3 size-4 text-slate-400" />
          <input className="input !pl-9" placeholder="Search brand or product" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} />
        </div>
        <select className="input !w-44" value={panel} onChange={(e) => { setPanel(e.target.value); setPage(0); }}>
          <option value="">All panels</option>
          <option value="front">Front / packaging</option>
          <option value="back">Back of pack</option>
        </select>
      </div>
      {q.isLoading ? <Spinner /> : !q.data?.items.length ? (
        <Empty icon={Database} title="No photographs found" description="Run import_json_front.py and import_json_back.py to download the dataset." />
      ) : (
        <>
          <ul className="grid gap-3 sm:grid-cols-3">
            {q.data.items.map((it) => (
              <li key={it.item_id} className="overflow-hidden rounded-lg border border-slate-200">
                <img src={`/api/dataset/${encodeURIComponent(it.item_id)}/image?thumb=true`} alt={it.title} loading="lazy" className="aspect-[4/3] w-full bg-slate-100 object-cover" />
                <div className="p-2.5">
                  <div className="truncate text-[12.5px] font-medium text-slate-900" title={it.title}>{it.title}</div>
                  <div className="mb-2 text-[11.5px] text-slate-500">{it.panel === "back" ? "Back of pack" : "Front"} · {it.net_quantity || "quantity unknown"}</div>
                  <Button size="sm" className="w-full" loading={loading === it.item_id}
                    onClick={async () => { setLoading(it.item_id); await onLoad(it); setLoading(null); }}>Load</Button>
                </div>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex items-center justify-between text-[12.5px] text-slate-500">
            <span>{q.data.total} photographs</span>
            <div className="flex items-center gap-2">
              <Button size="sm" variant="ghost" icon={ChevronLeft} disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
              <span className="tnum">Page {page + 1} of {pages}</span>
              <Button size="sm" variant="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next<ChevronRight className="size-4" /></Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function CalibrationFields({ cal, setCal }: { cal: Cal; setCal: (c: Cal) => void }) {
  const set = <K extends keyof Cal>(k: K, v: Cal[K]) => setCal({ ...cal, [k]: v });
  const num = (k: "package_width_mm" | "width_cm" | "height_cm" | "diameter_cm" | "total_surface_sqcm", label: string) => (
    <Field label={label}>
      <input className="input" type="number" min={0} step={0.5} value={Number(cal[k])} onChange={(e) => set(k, Number(e.target.value))} />
    </Field>
  );
  const area = cal.shape === "RECTANGULAR" ? Number(cal.width_cm) * Number(cal.height_cm)
    : cal.shape === "CYLINDRICAL" ? 0.4 * Number(cal.height_cm) * Math.PI * Number(cal.diameter_cm)
      : 0.4 * Number(cal.total_surface_sqcm);
  const band = TABLE_I.find(([upper]) => upper === null || area <= upper)!;
  const minH = cal.is_moulded ? band[2] : band[1];
  return (
    <div className="mt-4 space-y-3">
      <Field label="Package shape">
        <select className="input" value={cal.shape} onChange={(e) => set("shape", e.target.value)}>
          <option value="RECTANGULAR">Rectangular</option>
          <option value="CYLINDRICAL">Cylindrical</option>
          <option value="OTHER">Other</option>
        </select>
      </Field>
      {num("package_width_mm", "Photographed face width (mm)")}
      <div className="grid grid-cols-2 gap-3">
        {cal.shape === "RECTANGULAR" && <>{num("width_cm", "Panel width (cm)")}{num("height_cm", "Panel height (cm)")}</>}
        {cal.shape === "CYLINDRICAL" && <>{num("diameter_cm", "Diameter (cm)")}{num("height_cm", "Height (cm)")}</>}
      </div>
      {cal.shape === "OTHER" && num("total_surface_sqcm", "Total surface area (cm²)")}
      <label className="flex items-center gap-2 text-[13px] text-slate-700">
        <input type="checkbox" className="accent-brand-700" checked={cal.is_moulded} onChange={(e) => set("is_moulded", e.target.checked)} />
        Declarations are blown, formed or moulded
      </label>
      {area > 0 && (
        <div className="rounded-md bg-slate-50 px-3 py-2 text-[12.5px] text-slate-600">
          Principal display panel {area.toFixed(0)} cm² ({band[3]}). Table I minimum character height: <span className="font-semibold text-slate-900">{minH.toFixed(1)} mm</span>.
        </div>
      )}
    </div>
  );
}
