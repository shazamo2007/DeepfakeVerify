import React, { useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { ShieldCheck, ScanSearch, FileCheck2, UploadCloud, Image as ImageIcon, LoaderCircle, AlertTriangle, CheckCircle2, XCircle, RefreshCw, ArrowUpRight, Activity, Fingerprint, FileText } from "lucide-react";
import "./styles.css";

const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
const MAX_MB = 25;
const accepted = [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"];

function App() {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);

  function choose(f) {
    setError(""); setResult(null);
    if (!f) return;
    const ext = "." + (f.name.split(".").pop() || "").toLowerCase();
    if (!accepted.includes(ext)) { setError("Unsupported format. Please choose an image file (JPG, PNG, WEBP, BMP or TIFF)."); return; }
    if (f.size > MAX_MB * 1024 * 1024) { setError(`The file is larger than ${MAX_MB} MB.`); return; }
    setFile(f);
    setPreview(URL.createObjectURL(f));
  }
  async function analyze() {
    if (!file) return;
    setBusy(true); setError(""); setResult(null);
    const data = new FormData(); data.append("file", file);
    try {
      const response = await fetch(`${API}/api/analyze`, { method: "POST", body: data });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Analysis failed. Please try another image.");
      setResult(payload);
    } catch (e) {
      setError(e.message || "Could not connect to the API. Make sure the backend is running.");
    } finally { setBusy(false); }
  }
  function reset() {
    setFile(null); setPreview(""); setResult(null); setError("");
    if (inputRef.current) inputRef.current.value = "";
  }
  const meta = result?.image_forensics?.metadata;
  const ela = result?.image_forensics?.ela;
  const doc = result?.document_analysis;
  const ai = result?.ai_detection;
  const checks = doc?.validation?.checks || [];
  return <div className="app-shell">
    <header className="topbar">
      <a className="brand" href="#"><span className="brand-mark"><ShieldCheck size={22}/></span><span>Deepfake<span className="cyan">Verify</span><small>TRUST THE SIGNAL. VERIFY THE FILE.</small></span></a>
      <nav><a href="#how">How it works</a><a href="#limits">Limitations</a><span className="status-pill"><i/> SYSTEM READY</span></nav>
    </header>
    <main>
      <section className="hero">
        <div className="eyebrow"><span/> DIGITAL CONTENT FORENSICS</div>
        <h1>Look closer.<br/><em>Know what to question.</em></h1>
        <p className="hero-copy">Inspect images for manipulation indicators and check invoice details for inconsistencies — in one simple workflow.</p>
        <div className="trust-row"><span><ShieldCheck size={15}/> Privacy-conscious processing</span><span><Activity size={15}/> Explainable indicators</span><span><Fingerprint size={15}/> No identity claims</span></div>
      </section>

      <section className="workspace">
        <div className="section-heading"><div><div className="eyebrow">01 / UPLOAD</div><h2>Start an analysis</h2></div><span className="format-note">IMAGE FILES · MAX {MAX_MB} MB</span></div>
        <div className={`dropzone ${drag ? "dragging" : ""} ${file ? "has-file" : ""}`}
          onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={()=>setDrag(false)}
          onDrop={e=>{e.preventDefault();setDrag(false);choose(e.dataTransfer.files?.[0])}}>
          {!file ? <><div className="upload-icon"><UploadCloud size={28}/></div><h3>Drop your image here</h3><p>or browse files from your device</p><button className="button secondary" onClick={()=>inputRef.current?.click()}>Choose image <ArrowUpRight size={16}/></button><small>JPG, PNG, WEBP, BMP, TIFF</small></> :
          <div className="selected-file"><img src={preview} alt="Selected preview"/><div className="file-info"><span className="file-tag"><ImageIcon size={13}/> SELECTED IMAGE</span><h3>{file.name}</h3><p>{(file.size/1024/1024).toFixed(2)} MB · Ready to inspect</p><button className="text-button" onClick={reset}><RefreshCw size={14}/> Choose another</button></div></div>}
          <input ref={inputRef} type="file" accept={accepted.join(",")} hidden onChange={e=>choose(e.target.files?.[0])}/>
        </div>
        {error && <div className="error-banner"><AlertTriangle size={17}/>{error}</div>}
        <div className="action-row"><div className="privacy-note"><ShieldCheck size={16}/> Your upload is processed for analysis and temporary files are removed afterwards.</div><button className="button primary" disabled={!file || busy} onClick={analyze}>{busy ? <><LoaderCircle className="spin" size={17}/> Analyzing...</> : <>Analyze file <ArrowUpRight size={17}/></>}</button></div>
      </section>

      {result && <section className="results">
        <div className="section-heading"><div><div className="eyebrow">02 / ANALYSIS</div><h2>Inspection results</h2></div><span className="result-file">{result.file_name}</span></div>
        <div className="notice"><AlertTriangle size={17}/><span><b>Indicators, not a verdict.</b> These automated checks cannot prove authenticity or determine who created or edited a file.</span></div>
        {result.final_assessment && <div className={`assessment ${result.final_assessment.level}`}>
          <div className="assessment-head">{result.final_assessment.level === "review" ? <AlertTriangle size={22}/> : <CheckCircle2 size={22}/>}<h3>{result.final_assessment.label}</h3><span>{result.final_assessment.indicators.length} indicator{result.final_assessment.indicators.length === 1 ? "" : "s"}</span></div>
          {result.final_assessment.indicators.length > 0 && <ol>{result.final_assessment.indicators.map((x,i)=><li key={i}>{x}</li>)}</ol>}
        </div>}
        {(result.evidence_image || result.ela_image) && <div className="evidence-grid">
          {result.evidence_image && <figure className="evidence-card wide"><figcaption><span className="card-kicker">EVIDENCE IMAGE</span><p>Your file with every finding marked on it. Red box: a line that failed a rule. Orange area: compressed differently from the rest.</p></figcaption><a href={result.evidence_image} target="_blank" rel="noreferrer"><img src={result.evidence_image} alt="Uploaded file with the findings marked"/></a></figure>}
          {result.ela_image && <figure className="evidence-card"><figcaption><span className="card-kicker">ELA MAP</span><p>Brighter areas changed more when the image was re-saved. A bright spot on otherwise dim text deserves a closer look.</p></figcaption><img className="ela" src={result.ela_image} alt="Error level analysis map"/></figure>}
        </div>}
        <div className="result-grid">
          <article className="result-card"><div className="card-head"><span className="card-icon"><ScanSearch size={18}/></span><span className="card-kicker">IMAGE FORENSICS</span></div><h3>{ela?.verdict || "Not available"}</h3><p>{ela?.reliable ? `ELA hotspot ratio: ${ela.hotspot_ratio}` : "ELA is not reliable for this image format."}</p><div className="metric-list"><div><span>Format</span><b>{meta?.format || "—"}</b></div><div><span>Dimensions</span><b>{meta ? `${meta.width} × ${meta.height}` : "—"}</b></div><div><span>EXIF metadata</span><b>{meta?.has_exif ? "Present" : "Not found"}</b></div><div><span>Software tag</span><b>{meta?.software || "Not found"}</b></div></div>
            {result.image_forensics?.flags?.length > 0 ? <ul className="flag-list">{result.image_forensics.flags.map((x,i)=><li key={i}><AlertTriangle size={14}/>{x}</li>)}</ul> : <div className="good-note"><CheckCircle2 size={15}/> No metadata/ELA indicators flagged.</div>}
          </article>
          <article className="result-card"><div className="card-head"><span className="card-icon violet"><FileCheck2 size={18}/></span><span className="card-kicker">INVOICE CONSISTENCY</span></div><h3>{doc?.validation?.status || "Not available"}</h3><p>{doc?.validation?.note || (doc?.validation?.status === "Passed" ? "The extracted invoice fields passed the implemented arithmetic and date checks." : "Review the extracted fields and failed checks below.")}</p>
            {doc?.fields && <div className="metric-list"><div><span>Company</span><b>{doc.fields.company_name || "—"}</b></div><div><span>Invoice number</span><b>{doc.fields.invoice_number || "—"}</b></div><div><span>Date</span><b>{doc.fields.date || "—"}</b></div><div><span>Total</span><b>{doc.fields.total ?? "—"}</b></div><div><span>OCR confidence</span><b>{doc.ocr_confidence ?? "—"}</b></div></div>}
            {checks.length > 0 && <div className="checks">{checks.map((c,i)=><div key={i} className="check-row"><span>{c.status === "Passed" ? <CheckCircle2 size={15} className="ok"/> : c.status === "Failed" ? <XCircle size={15} className="bad"/> : <AlertTriangle size={15}/>}</span><div><b>{c.check.replaceAll("_"," ")}</b><small>{c.detail}</small></div><strong>{c.status}</strong></div>)}</div>}
          </article>
          <article className="result-card compact"><div className="card-head"><span className="card-icon amber"><Fingerprint size={18}/></span><span className="card-kicker">AI-GENERATED IMAGE MODEL</span></div><h3>{ai?.status === "ok" ? ai.label.replaceAll("_", " ") : "Not connected"}</h3><p>{ai?.status === "ok" ? `Model confidence: ${(ai.confidence * 100).toFixed(1)}%. ${ai.caveat || ""}` : (ai?.message || "The trained MobileNetV2 weights are not installed, so AI classification is disabled.")}</p><div className="model-note"><FileText size={16}/> {ai?.status === "ok" ? `Real score: ${ai.real_score} · AI-generated score: ${ai.ai_generated_score}` : <>Add <code>deepfake_mobilenetv2.keras</code> to <code>backend/models/</code> and install the optional TensorFlow dependency to enable this module.</>}</div></article>
        </div>
        {doc?.raw_text?.length > 0 && <details className="raw-text"><summary>View OCR extracted text</summary><pre>{doc.raw_text.join("\n")}</pre></details>}
      </section>}

      <section id="how" className="how-section"><div className="eyebrow">03 / METHOD</div><h2>Three layers of inspection</h2><div className="method-grid"><div><span>01</span><h3>Metadata</h3><p>Reads image properties and available EXIF tags, including software hints.</p></div><div><span>02</span><h3>Error Level Analysis</h3><p>Highlights uneven JPEG recompression patterns that may warrant a closer look.</p></div><div><span>03</span><h3>Invoice validation</h3><p>Uses OCR to extract invoice fields and checks date and arithmetic consistency.</p></div></div></section>
      <section id="limits" className="limits"><AlertTriangle size={19}/><div><b>Important limitations</b><p>Missing metadata is common and does not prove manipulation. ELA is meaningful mainly for JPEG files and can produce false positives or miss edits. Invoice checks currently support a defined invoice layout and 14% tax assumptions. A passed check does not establish that an invoice is genuine. Human review is always recommended.</p></div></section>
    </main>
    <footer><div className="brand small-brand"><span className="brand-mark"><ShieldCheck size={18}/></span><span>Deepfake<span className="cyan">Verify</span></span></div><span>Built for responsible digital content review · v1.0.0</span></footer>
  </div>;
}
createRoot(document.getElementById("root")).render(<App/>);
