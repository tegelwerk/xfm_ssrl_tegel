import { useEffect, useState } from "react";
import {
  applyClassifier,
  fitClassifier,
  inspectForm,
  saveClassifier,
  saveMask,
  type FittedMask,
  type MaskClass,
  type MaskRegion,
} from "../api";
import { useClassifiers } from "../classifiers";
import { blurScore, maskFromScore } from "./maskMath";
import type { LassoPolygon } from "./HeatmapCanvas";

export function MaskPanel({
  id,
  demo,
  lasso,
  setLasso,
  polygons,
  setPolygons,
  activeClass,
  setActiveClass,
  onLabels,
}: {
  id: string;
  demo: boolean;
  lasso: boolean;
  setLasso: (value: boolean) => void;
  polygons: LassoPolygon[];
  setPolygons: (value: LassoPolygon[]) => void;
  activeClass: string;
  setActiveClass: (value: string) => void;
  onLabels: (labels: Uint8Array | null) => void;
}) {
  const { refresh, retrieve } = useClassifiers();
  const [classes, setClasses] = useState<MaskClass[]>([]);
  const [name, setName] = useState("");
  const [sigma, setSigma] = useState(1);
  const [threshold, setThreshold] = useState(0);
  const [dilate, setDilate] = useState(0);
  const [span, setSpan] = useState({ min: 0, max: 1 });
  const [score, setScore] = useState<Float32Array | null>(null);
  const [size, setSize] = useState({ height: 0, width: 0 });
  const [fitted, setFitted] = useState<FittedMask | null>(null);
  const [message, setMessage] = useState("");
  const [trainNote, setTrainNote] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    inspectForm()
      .then((form) => {
        setClasses(form.classes);
        if (form.classes[0]) setActiveClass(form.classes[0].name);
      })
      .catch((error: Error) => setMessage(error.message));
  }, [setActiveClass]);

  useEffect(() => {
    if (!score) return;
    onLabels(maskFromScore(score, size.height, size.width, sigma, threshold, dilate));
  }, [score, sigma, threshold, dilate, size.height, size.width, onLabels]);

  useEffect(() => {
    if (!score) return;
    const smooth = blurScore(score, size.height, size.width, sigma);
    let min = Infinity;
    let max = -Infinity;
    for (let index = 0; index < smooth.length; index += 1) {
      const value = smooth[index];
      if (value < min) min = value;
      if (value > max) max = value;
    }
    if (!Number.isFinite(min) || !Number.isFinite(max) || min === max) {
      setSpan({ min: threshold, max: threshold + 1 });
      return;
    }
    setSpan({ min, max });
  }, [score, sigma, size.height, size.width]);

  function regions(): MaskRegion[] {
    return polygons.map((polygon) => ({ class: polygon.className, points: polygon.points }));
  }

  async function classify() {
    setBusy(true);
    setTrainNote("Training…");
    try {
      const next = await fitClassifier(id, regions());
      setFitted(next);
      setScore(next.score);
      setSize({ height: next.height, width: next.width });
      setThreshold(next.threshold);
      setDilate(0);
      setTrainNote("Classifier fitted.");
    } catch (error) {
      setTrainNote(error instanceof Error ? error.message : "Training failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveNamed() {
    if (!fitted) return;
    setBusy(true);
    setMessage("");
    try {
      const saved = await saveClassifier(id, {
        weights: fitted.weights,
        intercept: fitted.intercept,
        threshold,
        sigma,
        dilate,
      }, name);
      await refresh();
      retrieve({
        name: saved.name,
        slug: saved.slug,
        scan_id: saved.scan_id,
        classes: fitted.classes,
        channels: 0,
        threshold,
        sigma,
        dilate,
      });
      setMessage(`Saved classifier ${saved.name}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  async function apply(scanId: string, slug: string) {
    setBusy(true);
    setMessage("");
    try {
      const next = await applyClassifier(id, scanId, slug);
      setScore(next.score);
      setSize({ height: next.height, width: next.width });
      setThreshold(next.threshold);
      setSigma(next.sigma ?? 1);
      setDilate(next.dilate ?? 0);
      setMessage(`Applied ${next.name}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Apply failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveLabels() {
    if (!score) return;
    const labels = maskFromScore(score, size.height, size.width, sigma, threshold, dilate);
    setBusy(true);
    setMessage("");
    try {
      await saveMask(id, size.height, size.width, labels);
      setMessage("Saved mask.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Mask save failed");
    } finally {
      setBusy(false);
    }
  }

  const ready = polygons.some((item) => item.className === "background")
    && polygons.some((item) => item.className === "foreground");

  const low = Math.min(span.min, threshold);
  const high = Math.max(span.max, threshold);
  const step = (high - low) / 200 || 0.1;

  return (
    <div className="xfm-mask">
      <section className="xfm-mask-col">
        <h3>Areas</h3>
        <div className="xfm-mask-row">
          <label>
            Class
            <select value={activeClass} onChange={(event) => setActiveClass(event.target.value)}>
              {classes.map((item) => (
                <option key={item.name} value={item.name}>{item.label}</option>
              ))}
            </select>
          </label>
          <button type="button" className={lasso ? "xfm-action is-on" : "xfm-action"} onClick={() => setLasso(!lasso)}>
            {lasso ? "Lasso is on" : "Lasso is off"}
          </button>
        </div>
        <ul className="xfm-lasso-list">
          {polygons.map((polygon, index) => (
            <li key={index}>
              {polygon.className}
              <button type="button" onClick={() => setPolygons(polygons.filter((_, item) => item !== index))}>
                Remove
              </button>
            </li>
          ))}
          {polygons.length === 0 && <li>Draw a background area and a foreground area.</li>}
        </ul>
      </section>
      <section className="xfm-mask-col">
        <h3>Classifier</h3>
        <div className="xfm-mask-pair">
          <button type="button" className="xfm-action" disabled={demo || busy || !ready} onClick={classify}>
            {trainNote === "Training…" ? "Training…" : "Train"}
          </button>
          <ApplyButton demo={demo} busy={busy} onApply={apply} />
        </div>
        {trainNote ? <p className="xfm-section-note">{trainNote}</p> : <RetrievedNote />}
      </section>
      <section className="xfm-mask-col">
        <h3>Mask</h3>
        <label>
          Sigma {sigma.toFixed(1)}
          <input type="range" min={0} max={8} step={0.1} value={sigma} onChange={(event) => setSigma(Number(event.target.value))} />
        </label>
        <p className="xfm-section-note">Smooths the score before the cutoff.</p>
        <label>
          Threshold {formatScore(threshold)}
          <input
            type="range"
            min={low}
            max={high}
            step={step}
            value={Math.min(high, Math.max(low, threshold))}
            disabled={!score}
            onChange={(event) => setThreshold(Number(event.target.value))}
          />
        </label>
        <p className="xfm-section-note">Foreground where the smoothed score reaches this. It starts halfway between the two classes.</p>
        <div className="xfm-mask-row">
          <button type="button" className="xfm-action" disabled={!score} onClick={() => setDilate((count) => count + 1)}>
            Dilate foreground
          </button>
          <button type="button" className="xfm-action" disabled={!score || dilate === 0} onClick={() => setDilate((count) => count - 1)}>
            Undo
          </button>
          <span className="xfm-mask-count">{dilate === 1 ? "1 time" : `${dilate} times`}</span>
        </div>
        <p className="xfm-section-note">Each click grows foreground by one pixel, using a 3×3 neighborhood.</p>
      </section>
      <section className="xfm-mask-col">
        <h3>Keep</h3>
        <label>
          Name
          <input value={name} onChange={(event) => setName(event.target.value)} placeholder="classifier name" />
        </label>
        <div className="xfm-mask-row">
          <button type="button" className="xfm-action" disabled={demo || busy || !fitted || !name.trim()} onClick={saveNamed}>
            Save classifier
          </button>
          <button type="button" className="xfm-action" disabled={demo || busy || !score} onClick={saveLabels}>
            Save mask
          </button>
        </div>
        <p className="xfm-section-note">Saves the LDA row together with sigma, the threshold, and the dilation count.</p>
        {message && <p className="xfm-section-note">{message}</p>}
      </section>
    </div>
  );
}

function formatScore(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 100) return value.toFixed(0);
  if (abs >= 10) return value.toFixed(1);
  return value.toFixed(2);
}

function RetrievedNote() {
  const { active } = useClassifiers();
  return (
    <p className="xfm-section-note">
      {active
        ? `Apply uses ${active.name}, retrieved under Projects.`
        : "Train fits the drawn areas. Retrieve a classifier under Projects to apply one."}
    </p>
  );
}

function ApplyButton({
  demo,
  busy,
  onApply,
}: {
  demo: boolean;
  busy: boolean;
  onApply: (scanId: string, slug: string) => void;
}) {
  const { active } = useClassifiers();
  return (
    <button
      type="button"
      className="xfm-action"
      disabled={demo || busy || !active}
      onClick={() => active && onApply(active.scan_id, active.slug)}
    >
      Apply
    </button>
  );
}
