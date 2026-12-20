import { useState } from "react";
import directory from "./stations.json";

const names: Record<string, string> = directory;
const popular = ["NDLS", "CSMT", "PUNE", "HWH", "SBC", "MAS", "JP", "SUR"];
const aliases: Record<string, string> = {
  SBC: "bangalore",
  YPR: "bangalore",
  SMVB: "bangalore",
  HWH: "kolkata",
  SDAH: "kolkata",
  CSMT: "bombay chhatrapati shivaji maharaj terminus",
  MMCT: "bombay",
  MAS: "madras",
  MAO: "goa margao",
  VSG: "goa",
  ERS: "kochi cochin",
  TVC: "trivandrum",
};
const entries = Object.entries(names).map(([code, name]) => ({
  code,
  name: name.toLowerCase(),
  alias: aliases[code] || "",
}));
function suggestions(text: string) {
  const query = text.trim().toLowerCase();
  if (!query) return popular;
  const exact = query.toUpperCase();
  const groups: string[][] = [[], [], [], []];
  for (const { code, name, alias } of entries) {
    if (code === exact) groups[0].push(code);
    else if (name.startsWith(query)) groups[1].push(code);
    else if (code.startsWith(exact)) groups[2].push(code);
    else if (name.includes(query) || alias.includes(query))
      groups[3].push(code);
  }
  return groups.flat().slice(0, 8);
}

export function Station({
  label,
  value,
  change,
}: {
  label: string;
  value: string;
  change: (code: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [active, highlight] = useState(-1);
  const id = "station-" + label;
  const options = open ? suggestions(value) : [];
  function choose(code: string) {
    change(code);
    setOpen(false);
    highlight(-1);
  }
  return (
    <div className="stationField">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-controls={id + "-list"}
        aria-expanded={open}
        aria-activedescendant={
          options[active] ? id + "-" + options[active] : undefined
        }
        value={value}
        name={label.toLowerCase()}
        required
        placeholder="City or station code"
        maxLength={70}
        onFocus={(e) => {
          e.target.select();
          setOpen(true);
          highlight(-1);
        }}
        onBlur={() => setOpen(false)}
        onChange={(e) => {
          change(e.target.value);
          setOpen(true);
          highlight(-1);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape" && open) {
            e.preventDefault();
            setOpen(false);
          }
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            setOpen(true);
            const list = open ? options : suggestions(value);
            const next =
              e.key === "ArrowDown"
                ? Math.min(active + 1, list.length - 1)
                : Math.max(active - 1, 0);
            highlight(next);
            requestAnimationFrame(() =>
              document
                .getElementById(id + "-" + list[next])
                ?.scrollIntoView({ block: "nearest" }),
            );
          }
          if (open && e.key === "Enter" && options.length) {
            e.preventDefault();
            choose(options[active] || options[0]);
          }
        }}
      />
      <small>{names[value.toUpperCase()] || " "}</small>
      {open && (
        <div
          className="stationList"
          id={id + "-list"}
          role="listbox"
          aria-label={label + " stations"}
        >
          {options.map((code, i) => (
            <button
              type="button"
              tabIndex={-1}
              role="option"
              key={code}
              id={id + "-" + code}
              aria-selected={active === i}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(code)}
            >
              <span>{names[code] || "Station code"}</span>
              <b>{code}</b>
            </button>
          ))}
          {!options.length && (
            <p>Try another spelling or enter the exact station code.</p>
          )}
        </div>
      )}
    </div>
  );
}
export function resolveStation(value: string) {
  const raw = value.trim().toUpperCase();
  if (Object.hasOwn(names, raw)) return raw;
  const matches = entries.filter((s) => s.name === raw.toLowerCase());
  if (matches.length === 1) return matches[0].code;
  if (
    /^[A-Z]{1,5}$/.test(raw) &&
    !entries.some(
      (s) =>
        s.name.startsWith(raw.toLowerCase()) || s.alias === raw.toLowerCase(),
    )
  )
    return raw;
  return "";
}
