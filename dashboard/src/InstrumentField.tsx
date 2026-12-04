import type { SearchField } from "./api";

type Props = {
  field: SearchField;
  values: Record<string, string>;
  onChange: (values: Record<string, string>) => void;
};

export default function InstrumentField({ field, values, onChange }: Props) {
  const subclasses = field.subclasses || [];
  const facility = values.facility || "";
  const chosen = subclasses.find((item) => item.facility === facility);
  const beamlines = chosen ? chosen.beamline : [];

  return (
    <>
      <div className="xfm-group-title area-instrument">{field.label}</div>
      <label className="xfm-field area-facility">
        Facility
        <select
          value={facility}
          onChange={(event) =>
            onChange({ ...values, facility: event.target.value, beamline: "" })
          }
        >
          <option value="">Any</option>
          {subclasses.map((item) => (
            <option key={item.name} value={item.facility}>
              {item.name}
            </option>
          ))}
        </select>
      </label>
      <label className="xfm-field area-beamline">
        Beamline
        <select
          value={values.beamline || ""}
          onChange={(event) => onChange({ ...values, beamline: event.target.value })}
        >
          <option value="">Any</option>
          {beamlines.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}
