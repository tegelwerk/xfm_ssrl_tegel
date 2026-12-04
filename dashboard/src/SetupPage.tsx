import { FormEvent, useState } from "react";
import { Paper } from "@blueskyproject/finch";
import { connect, fields, pull, search, type Hit, type SearchField } from "./api";

export default function SetupPage() {
  const [url, setUrl] = useState("http://127.0.0.1:8002");
  const [token, setToken] = useState("");
  const [inputs, setInputs] = useState<SearchField[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [hits, setHits] = useState<Hit[]>([]);
  const [chosen, setChosen] = useState<Record<string, boolean>>({});
  const [message, setMessage] = useState("");

  async function onConnect(event: FormEvent) {
    event.preventDefault();
    setMessage("");
    try {
      await connect(url, token);
      const found = await fields();
      setInputs(found);
      setMessage("Connected");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Connect failed");
    }
  }

  async function onSearch(event: FormEvent) {
    event.preventDefault();
    setMessage("");
    try {
      const found = await search(values);
      setHits(found);
      setChosen({});
      setMessage(found.length + " scan(s)");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Search failed");
    }
  }

  async function onPull() {
    const ids = Object.keys(chosen).filter((id) => chosen[id]);
    setMessage("");
    try {
      await pull(ids);
      setMessage("Pulled " + ids.length + " scan(s) onto the local server");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Pull failed");
    }
  }

  return (
    <Paper title="Setup" size="full">
      <form onSubmit={onConnect} style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
        <label>
          Server
          <input value={url} onChange={(event) => setUrl(event.target.value)} size={40} />
        </label>
        <label>
          Token
          <input
            value={token}
            onChange={(event) => setToken(event.target.value)}
            type="password"
            size={40}
          />
        </label>
        <button type="submit">Connect</button>
      </form>
      {inputs.length > 0 && (
        <form onSubmit={onSearch} style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", marginTop: "1rem" }}>
          {inputs.map((field) => (
            <label key={field.name}>
              {field.label}
              <input
                value={values[field.name] || ""}
                onChange={(event) =>
                  setValues({ ...values, [field.name]: event.target.value })
                }
              />
            </label>
          ))}
          <button type="submit">Search</button>
        </form>
      )}
      <p>{message}</p>
      {hits.length > 0 && (
        <>
          <button type="button" onClick={onPull}>
            Pull selected
          </button>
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
                  <td>{hit.properties.energy_kev}</td>
                  <td>{hit.id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Paper>
  );
}
