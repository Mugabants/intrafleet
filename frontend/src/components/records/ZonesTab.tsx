"use client";
import { useState } from "react";
import { Button, Empty, Panel, Table, Td } from "@/components/ops/ui";
import { numOrNull, useIsAdmin, useSave, useZones, type ZoneRec } from "@/lib/records";
import { DeleteButton, ErrorNote, RowButton, Sheet, TextField } from "./form";

const HARARE = { name: "Harare", lat: "-17.8292", lon: "31.0522", radius: "20" };

/** Add or change a zone: a circle around a centre point. */
function ZoneSheet({ editing, onClose }: { editing: ZoneRec | "new"; onClose: () => void }) {
  const z = editing === "new" ? null : editing;
  const [name, setName] = useState(z?.name ?? "");
  const [lat, setLat] = useState(z?.center_lat.toString() ?? "");
  const [lon, setLon] = useState(z?.center_lon.toString() ?? "");
  const [radius, setRadius] = useState(z?.radius_km.toString() ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const save = useSave<{ name: string; center_lat: number; center_lon: number; radius_km: number }>(
    z ? "PATCH" : "POST",
    () => (z ? `/zones/${z.id}` : "/zones"),
  );
  const submit = () => {
    const la = numOrNull(lat), lo = numOrNull(lon), r = numOrNull(radius);
    if (!name.trim()) return setProblem("Give the zone a name.");
    if (la == null || lo == null || !(Math.abs(la) <= 90 && Math.abs(lo) <= 180)) // letters give NaN, which fails here too
      return setProblem("Enter the centre as latitude and longitude, e.g. -17.8292 and 31.0522 for Harare.");
    if (r == null || r <= 0 || r > 500) return setProblem("Set a radius between 0.1 and 500 km.");
    setProblem(null);
    save.mutate({ name: name.trim(), center_lat: la, center_lon: lo, radius_km: r }, { onSuccess: onClose });
  };
  return (
    <Sheet
      open
      title={z ? `Edit zone · ${z.name}` : "Add zone"}
      sub="A zone is a circle: a centre point and how far out it reaches. Vehicles set to stay inside it raise an alert when they leave, at each town they enter while outside it, and again when they come back."
      onClose={onClose}
      onSubmit={submit}
      submitLabel={z ? "Save zone" : "Add zone"}
      busy={save.isPending}
      error={problem ?? save.error?.message}
    >
      <TextField label="Name" required value={name} onChange={setName} placeholder="Harare" maxLength={80} wide />
      <TextField label="Centre latitude" required value={lat} onChange={setLat} placeholder="-17.8292" hint="Right-click a spot in Google Maps to copy its coordinates." />
      <TextField label="Centre longitude" required value={lon} onChange={setLon} placeholder="31.0522" />
      <TextField label="Radius (km)" required type="number" min="0.1" step="0.1" value={radius} onChange={setRadius} />
      {!z && (
        <div className="flex items-end">
          <Button onClick={() => { setName(HARARE.name); setLat(HARARE.lat); setLon(HARARE.lon); setRadius(HARARE.radius); }}>
            Fill in Harare (20 km)
          </Button>
        </div>
      )}
    </Sheet>
  );
}

export default function ZonesTab() {
  const zones = useZones();
  const isAdmin = useIsAdmin();
  const [editing, setEditing] = useState<ZoneRec | "new" | null>(null);
  const remove = useSave<{ id: string }>("DELETE", (b) => `/zones/${b.id}`);
  const rows = zones.data ?? [];
  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Zones"
        title={`${rows.length} zone${rows.length === 1 ? "" : "s"}`}
        sub="Areas your vehicles should stay inside. Pick a vehicle's zones under Vehicles → Alerts."
        actions={isAdmin && <Button variant="primary" onClick={() => setEditing("new")}>Add zone</Button>}
        flush
      >
        <ErrorNote error={zones.error ?? remove.error} />
        {zones.isLoading ? (
          <Empty>Loading zones…</Empty>
        ) : rows.length === 0 ? (
          <Empty>No zones yet.{isAdmin ? " Add one, such as Harare, to get an alert when a vehicle leaves it." : ""}</Empty>
        ) : (
          <Table head={["Name", "Centre", "Radius", "Vehicles", ""]} minWidth={640}>
            {rows.map((z) => (
              <tr key={z.id}>
                <Td className="font-semibold text-ops-ink">{z.name}</Td>
                <Td>
                  <a className="text-ops-blue hover:underline" target="_blank" rel="noreferrer"
                     href={`https://www.openstreetmap.org/?mlat=${z.center_lat}&mlon=${z.center_lon}#map=10/${z.center_lat}/${z.center_lon}`}>
                    {z.center_lat.toFixed(4)}, {z.center_lon.toFixed(4)}
                  </a>
                </Td>
                <Td mono>{z.radius_km} km</Td>
                <Td>{z.vehicle_count}</Td>
                <Td className="text-right">
                  {isAdmin && <RowButton onClick={() => setEditing(z)}>Edit</RowButton>}
                  {isAdmin && <DeleteButton what={z.name} busy={remove.isPending} onConfirm={() => remove.mutate({ id: z.id })} />}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {editing && <ZoneSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
