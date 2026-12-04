import { FormEvent, useEffect, useState } from "react";
import { Paper } from "@blueskyproject/finch";
import { catalog, fields, saveLink, setup, type SetupSection } from "./api";

export default function SetupPage() {
  const [sections, setSections] = useState<SetupSection[]>([]);
  const [values, setValues] = useState<Record<string, Record<string, string>>>({});
  const [messages, setMessages] = useState<Record<string, string>>({});

  useEffect(() => {
    setup()
      .then(async (found) => {
        setSections(found);
        const next: Record<string, Record<string, string>> = {};
        for (const section of found) {
          next[section.name] = {};
          for (const field of section.fields) next[section.name][field.name] = field.value;
        }
        setValues(next);
        const status: Record<string, string> = {};
        if (found.some((section) => section.name === "source" && section.connect)) {
          try {
            await fields();
            status.source = "Connected";
          } catch (error) {
            status.source = error instanceof Error ? error.message : "Save failed";
          }
        }
        if (found.some((section) => section.name === "project" && section.connect)) {
          try {
            await catalog();
            status.project = "Connected";
          } catch (error) {
            status.project = error instanceof Error ? error.message : "Save failed";
          }
        }
        setMessages(status);
      })
      .catch((error: Error) => setMessages({ source: error.message }));
  }, []);

  function setField(section: string, field: string, value: string) {
    setValues({
      ...values,
      [section]: { ...values[section], [field]: value },
    });
  }

  async function onSave(section: SetupSection, event: FormEvent) {
    event.preventDefault();
    setMessages({ ...messages, [section.name]: "" });
    const current = values[section.name] || {};
    try {
      await saveLink({
        name: section.name,
        url: current.url || "",
        token_file: current.token_file || "",
        records: current.records || "",
      });
      setMessages({ ...messages, [section.name]: section.connect ? "Connected" : "Saved" });
    } catch (error) {
      setMessages({
        ...messages,
        [section.name]: error instanceof Error ? error.message : "Save failed",
      });
    }
  }

  return (
    <Paper size="full">
      {sections.map((section) => (
        <form
          key={section.name}
          className="xfm-setup-section"
          onSubmit={(event) => onSave(section, event)}
        >
          <h3 className="xfm-section-title">{section.title}</h3>
          {section.description && <p className="xfm-section-note">{section.description}</p>}
          <div className="xfm-fields">
            {section.fields.map((field) => (
              <label
                key={field.name}
                className={field.wide ? "xfm-field xfm-field-wide" : "xfm-field"}
              >
                {field.label}
                <input
                  value={(values[section.name] || {})[field.name] || ""}
                  onChange={(event) => setField(section.name, field.name, event.target.value)}
                />
              </label>
            ))}
          </div>
          <div className="xfm-action-row">
            <button className="xfm-action" type="submit">
              Save
            </button>
            {messages[section.name] && <p className="xfm-status">{messages[section.name]}</p>}
          </div>
        </form>
      ))}
    </Paper>
  );
}
