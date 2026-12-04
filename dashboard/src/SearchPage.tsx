import { FormEvent, useEffect, useState } from "react";
import { Paper } from "@blueskyproject/finch";
import { fields, pull, search, type Hit, type SearchField } from "./api";
import InstrumentField from "./InstrumentField";

const textAreas: Record<string, string> = {
  sample_code: "area-sample",
  study: "area-study",
  energy_kev: "area-energy",
};

function textArea(name: string): string {
  return textAreas[name] || "";
}

export default function SearchPage() {
  const [inputs, setInputs] = useState<SearchField[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [hits, setHits] = useState<Hit[]>([]);
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  const [message, setMessage] = useState("");
  const [pulled, setPulled] = useState("");
  const [pulling, setPulling] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    fields()
      .then(setInputs)
      .catch((error: Error) => setMessage(error.message))
      .finally(() => setReady(true));
  }, []);

  async function onSearch(event: FormEvent) {
    event.preventDefault();
    setMessage("");
    try {
      const found = await search(values);
      setHits(found);
      setChosen({});
      setPulled("");
      setMessage(found.length + (found.length === 1 ? " scan" : " scans"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Search failed");
    }
  }

  async function onPull() {
    const ids = Object.keys(chosen).filter((id) => chosen[id]);
    if (ids.length === 0 || pulling) return;
    setPulled("");
    setPulling(true);
    try {
      await pull(ids);
      setPulled(ids.length + " pulled");
    } catch (error) {
      setPulled(error instanceof Error ? error.message : "Pull failed");
    } finally {
      setPulling(false);
    }
  }

  return (
    <Paper title="Search" size="full">
      {ready && inputs.length === 0 && (
        <p className="xfm-status">{message || "Connect on Setup to search."}</p>
      )}
      {inputs.length > 0 && (
        <form onSubmit={onSearch}>
          <div className="xfm-search">
          {inputs.map((field) =>
            field.type === "date-range" ? (
              <div key={field.name} style={{ display: "contents" }}>
                <div className="xfm-group-title area-date">{field.label}</div>
                <label className="xfm-field area-from">
                  From
                  <input
                    type="date"
                    value={values[field.name + "_from"] || ""}
                    onChange={(event) =>
                      setValues({ ...values, [field.name + "_from"]: event.target.value })
                    }
                  />
                </label>
                <label className="xfm-field area-to">
                  To
                  <input
                    type="date"
                    value={values[field.name + "_to"] || ""}
                    onChange={(event) =>
                      setValues({ ...values, [field.name + "_to"]: event.target.value })
                    }
                  />
                </label>
              </div>
            ) : field.type === "instrument" ? (
              <InstrumentField
                key={field.name}
                field={field}
                values={values}
                onChange={setValues}
              />
            ) : (
              <label key={field.name} className={"xfm-field " + textArea(field.name)}>
                {field.label}
                <input
                  value={values[field.name] || ""}
                  onChange={(event) =>
                    setValues({ ...values, [field.name]: event.target.value })
                  }
                />
              </label>
            ),
          )}
          </div>
          <div className="xfm-action-row">
            <button className="xfm-action" type="submit">Search</button>
            {message && <p className="xfm-status">{message}</p>}
          </div>
        </form>
      )}
      {hits.length > 0 && (
        <>
          <table>
            <tbody>
              {hits.map((hit) => (
                <tr key={hit.id}>
                  <td>
                    <input
                      type="checkbox"
                      checked={Boolean(chosen[hit.id])}
                      onChange={(event) =>
                        setChosen({ ...chosen, [hit.id]: event.target.checked })
                      }
                    />
                  </td>
                  <td>{hit.properties.scan_name || hit.name}</td>
                  <td>{hit.properties.study}</td>
                  <td>{hit.properties.experiment_date}</td>
                  <td>{hit.properties.energy_kev}</td>
                  <td>{hit.id}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="xfm-action-row">
            <button className="xfm-action" type="button" onClick={onPull} disabled={pulling}>
              {pulling ? "Pulling" : "Pull selected"}
            </button>
            {pulled && <p className="xfm-status">{pulled}</p>}
          </div>
        </>
      )}
    </Paper>
  );
}
