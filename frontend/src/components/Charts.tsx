import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";

const PALETTE = ["hsl(var(--primary))", "#0ea5e9", "#f59e0b", "#ec4899", "#14b8a6", "#84cc16", "#ef4444", "#a855f7"];

function groupBy(data: any[], group: string, x: string, y: string) {
  const out: Record<string, any> = {};
  const groups = new Set<string>();
  data.forEach((d) => {
    const key = String(d[x]);
    groups.add(String(d[group]));
    out[key] = { ...(out[key] ?? { [x]: key }), [String(d[group])]: d[y] };
  });
  return { rows: Object.values(out), series: [...groups] };
}

/** Generic renderer for benchmark chart specs produced by the backend. */
export function ChartSpec({ spec }: { spec: any }) {
  let rows = spec.data;
  let series: string[] = spec.series;
  if (spec.group && spec.type === "bar") ({ rows, series } = groupBy(spec.data, spec.group, spec.x, spec.series[0]));
  return (
    <Card>
      <CardHeader><CardTitle className="text-sm">{spec.title}</CardTitle></CardHeader>
      <CardContent className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          {spec.type === "reliability" ? (
            <ScatterChart>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis type="number" dataKey="avg_confidence" domain={[0, 1]} name="confidence" fontSize={11} />
              <YAxis type="number" dataKey="accuracy" domain={[0, 1]} name="accuracy" fontSize={11} />
              <ZAxis dataKey="count" range={[30, 200]} />
              <Tooltip />
              <Legend />
              {[...new Set(spec.data.map((d: any) => d[spec.group]))].slice(0, 8).map((g: any, i) => (
                <Scatter key={g} name={g} data={spec.data.filter((d: any) => d[spec.group] === g)} fill={PALETTE[i % PALETTE.length]} line />
              ))}
            </ScatterChart>
          ) : spec.type === "line" ? (
            <LineChart data={spec.group ? undefined : rows}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey={spec.x} type="number" domain={["auto", "auto"]} fontSize={11} allowDuplicatedCategory={false} />
              <YAxis fontSize={11} />
              <Tooltip />
              <Legend />
              {spec.group
                ? [...new Set(spec.data.map((d: any) => d[spec.group]))].slice(0, 8).map((g: any, i) => (
                  <Line key={g} name={g} data={spec.data.filter((d: any) => d[spec.group] === g)} dataKey={spec.series[0]} stroke={PALETTE[i % PALETTE.length]} dot={false} />
                ))
                : series.map((s, i) => <Line key={s} dataKey={s} stroke={PALETTE[i % PALETTE.length]} />)}
            </LineChart>
          ) : (
            <BarChart data={rows}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
              <XAxis dataKey={spec.x} fontSize={11} />
              <YAxis fontSize={11} />
              <Tooltip />
              <Legend />
              {series.map((s, i) => <Bar key={s} dataKey={s} fill={PALETTE[i % PALETTE.length]} radius={[3, 3, 0, 0]} />)}
            </BarChart>
          )}
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

export function DataTable({ title, columns, rows }: { title?: string; columns: string[]; rows: any[] }) {
  return (
    <Card>
      {title && <CardHeader><CardTitle className="text-sm">{title}</CardTitle></CardHeader>}
      <CardContent>
        <Table>
          <THead><TR>{columns.map((c) => <TH key={c}>{c}</TH>)}</TR></THead>
          <TBody>
            {rows.map((r, i) => (
              <TR key={i}>{columns.map((c) => <TD key={c} className="text-xs tabular-nums">{typeof r[c] === "object" ? JSON.stringify(r[c]) : String(r[c] ?? "–")}</TD>)}</TR>
            ))}
          </TBody>
        </Table>
      </CardContent>
    </Card>
  );
}
