import cytoscape from "cytoscape";
import { useEffect, useMemo, useRef, useState } from "react";
import { Maximize2, Minus, Plus } from "lucide-react";
import { useCase } from "./api";
import { Empty } from "./common";

export default function Relationships() {
  const { data, inspect } = useCase();
  const el = useRef<HTMLDivElement>(null);
  const graph = useRef<cytoscape.Core | null>(null);
  const [hover, describe] = useState("");
  const [query, filter] = useState(""),
    [node, select] = useState("");
  const records = useMemo(
    () =>
      data.evidence
        .filter(
          (e) =>
            e.valid &&
            e.object !== "No matching record" &&
            [e.subject, e.object, e.relation]
              .join(" ")
              .toLowerCase()
              .includes(query.toLowerCase()),
        )
        .reverse()
        .slice(0, 150),
    [query, data],
  );
  const names = useMemo(
    () => [...new Set(records.flatMap((r) => [r.subject, r.object]))],
    [records],
  );
  useEffect(() => {
    if (!el.current || !records.length) return;
    const id = (name: string) => "n" + names.indexOf(name);
    const cy = cytoscape({
      container: el.current,
      minZoom: 0.08,
      maxZoom: 5,
      elements: [
        ...names.map((name) => ({
          data: {
            id: id(name),
            label: name.length > 28 ? name.slice(0, 25) + "…" : name,
          },
          classes: records.some((e) => e.subject === name) ? "subject" : "",
        })),
        ...records.map((e) => ({
          data: {
            id: "e" + e.id,
            source: id(e.subject),
            target: id(e.object),
            label: e.relation.slice(0, 25),
          },
        })),
      ],
      style: [
        {
          selector: "node",
          style: {
            "background-color": "#0f938b",
            label: "data(label)",
            "font-size": 12,
            "text-margin-y": -7,
            color: "#243854",
            "min-zoomed-font-size": 7,
          },
        },
        {
          selector: ".subject",
          style: { "background-color": "#285dc7", width: 38, height: 38 },
        },
        {
          selector: "edge",
          style: {
            "curve-style": "bezier",
            "line-color": "#a0b4cc",
            "target-arrow-color": "#a0b4cc",
            "target-arrow-shape": "triangle",
            width: 1.6,
            label: "data(label)",
            "font-size": 10,
            "min-zoomed-font-size": 8,
            "text-background-color": "#ffffff",
            "text-background-opacity": 1,
            color: "#455a79",
          },
        },
        {
          selector: ":selected",
          style: { "background-color": "#e98323", "line-color": "#e98323" },
        },
      ],
      layout: {
        name: "cose",
        animate: false,
        padding: 48,
        nodeRepulsion: () => 140000,
        idealEdgeLength: () => 115,
      },
    });
    graph.current = cy;
    cy.on("mouseover", "node", (e) =>
      describe(names[Number(e.target.id().slice(1))]),
    );
    cy.on("mouseout", "node", () => describe(""));
    cy.on("tap", "node", (e) => select(names[Number(e.target.id().slice(1))]));
    cy.on("tap", "edge", (e) =>
      inspect(records.find((r) => "e" + r.id === e.target.id())!),
    );
    cy.on("tap", (e) => {
      if (e.target === cy) select("");
    });
    return () => {
      graph.current = null;
      cy.destroy();
    };
  }, [names, records, inspect]);
  useEffect(() => {
    const cy = graph.current;
    if (!cy) return;
    cy.elements().unselect();
    if (node) cy.getElementById("n" + names.indexOf(node)).select();
  }, [node, names]);
  function zoom(factor: number) {
    const cy = graph.current;
    if (cy)
      cy.zoom({
        level: cy.zoom() * factor,
        renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
      });
  }
  return (
    <div className="panel">
      <div className="between">
        <h2>Entity graph</h2>
        <div className="row">
          <button
            aria-label="Zoom out"
            onClick={() => zoom(0.75)}
            disabled={!records.length}
          >
            <Minus />
          </button>
          <button
            aria-label="Zoom in"
            onClick={() => zoom(1.33)}
            disabled={!records.length}
          >
            <Plus />
          </button>
          <button
            onClick={() => graph.current?.fit(undefined, 45)}
            disabled={!records.length}
          >
            <Maximize2 />
            Fit
          </button>
        </div>
      </div>
      <p>
        Drag nodes, select an entity or open an edge to see its source. Showing
        up to 150 recent intact links. Shared values alone do not establish
        attribution.
      </p>
      <div className="row filters">
        <input
          type="search"
          aria-label="Filter graph"
          placeholder="Filter entities or relationships"
          value={query}
          onChange={(e) => {
            filter(e.target.value);
            select("");
          }}
        />
        <select
          aria-label="Selected entity"
          value={node}
          onChange={(e) => select(e.target.value)}
        >
          <option value="">All entities ({names.length})</option>
          {names.map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </div>
      {records.length ? (
        <>
          <div className="row">
            <span className="badge">Subject</span>
            <span className="badge good">Related value</span>
            <small>{hover || node || "Zoom in for labels"}</small>
          </div>
          <div className="graph" ref={el} />
        </>
      ) : (
        <Empty text="No matching links." />
      )}
      <div className="scroll">
        {records
          .filter((e) => !node || e.subject === node || e.object === node)
          .map((e) => (
            <button className="list-item" key={e.id} onClick={() => inspect(e)}>
              <span className="badge">E{e.id}</span>
              {e.subject} · {e.relation} → {e.object}
            </button>
          ))}
      </div>
    </div>
  );
}
