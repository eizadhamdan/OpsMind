import { useQuery } from "@tanstack/react-query";

import { Label } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { get } from "@/lib/api";

export const useCatalog = () => useQuery({ queryKey: ["catalog"], queryFn: () => get("/models/catalog/") });

/** Model dropdowns per role. `value` holds overrides; empty = use saved preference. */
export function ModelPicker({ value, onChange, roles }: { value: Record<string, string>; onChange: (v: Record<string, string>) => void; roles?: string[] }) {
  const { data } = useCatalog();
  if (!data) return null;
  const entries = Object.entries<any>(data.roles).filter(([r]) => !roles || roles.includes(r));
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {entries.map(([role, spec]) => (
        <div key={role} className="space-y-1">
          <Label title={spec.description}>{role}</Label>
          <Select value={value[role] ?? spec.effective} onChange={(v) => onChange({ ...value, [role]: v })}
            options={spec.options.map((o: any) => ({ value: o.id, label: o.label, hint: o.free_tier ? "free" : "paid" }))} />
        </div>
      ))}
    </div>
  );
}
