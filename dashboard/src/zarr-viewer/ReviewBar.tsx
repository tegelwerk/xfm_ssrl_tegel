import { useEffect, useState } from "react";
import { inspectForm, review, saveReview, type ReviewSection } from "../api";

export function ReviewBar({ id, demo }: { id: string; demo: boolean }) {
  const [sections, setSections] = useState<ReviewSection[]>([]);
  const [chosen, setChosen] = useState<Record<string, string[]>>({});
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancel = false;
    inspectForm()
      .then(async (form) => {
        if (cancel) return;
        setSections(form.review);
        if (demo) return;
        const saved = await review(id);
        if (cancel) return;
        setChosen(saved.sections);
        setNote(saved.note);
      })
      .catch((error: Error) => {
        if (!cancel) setMessage(error.message);
      });
    return () => {
      cancel = true;
    };
  }, [id, demo]);

  function toggle(section: ReviewSection, name: string) {
    setChosen((current) => {
      const picked = current[section.name] || [];
      const on = picked.includes(name);
      const next = section.choice === "one"
        ? (on ? [] : [name])
        : (on ? picked.filter((item) => item !== name) : [...picked, name]);
      return { ...current, [section.name]: next };
    });
  }

  async function submit() {
    setBusy(true);
    setMessage("");
    try {
      const saved = await saveReview(id, { sections: chosen, note });
      setChosen(saved.sections);
      setNote(saved.note);
      setMessage("Saved on this scan.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Save failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="xfm-annotations">
        <h3>Annotations</h3>
        {sections.map((section) => (
          <fieldset key={section.name} className="xfm-annotation-group">
            <legend>{section.label}</legend>
            {section.options.map((option) => {
              const on = (chosen[section.name] || []).includes(option.name);
              return (
                <label key={option.name} className="xfm-tick">
                  <input
                    type="checkbox"
                    checked={on}
                    onChange={() => toggle(section, option.name)}
                  />
                  {option.label}
                </label>
              );
            })}
          </fieldset>
        ))}
        <label className="xfm-note-label">
          Note
          <textarea
            className="xfm-note"
            value={note}
            rows={3}
            placeholder="Type a note"
            onChange={(event) => setNote(event.target.value)}
          />
        </label>
        <div className="xfm-annotation-save">
          <button type="button" className="xfm-action" disabled={demo || busy} onClick={submit}>
            Save annotations
          </button>
          {message && <p className="xfm-section-note">{message}</p>}
        </div>
    </section>
  );
}
