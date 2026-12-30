import { useMutation, useQueryClient } from "@tanstack/react-query";

export type Client = { id: string; name: string; slug: string; is_demo: boolean; vehicles: number; users: number; created_at: string };
export type Tracker = {
  device_id: number;
  imei: string | null;
  name: string | null;
  model: string | null;
  last_update: string | null;
  status: string | null;
  client: { id: string; name: string } | null;
  vehicle: { id: string; registration: string } | null;
  /** a tested relay lets the client cut off this vehicle's engine */
  engine_cutoff: boolean;
};
export type ClientVehicle = { id: string; registration: string; name: string | null; traccar_device_id: number | null };

export const inviteLink = (token: string) => `${window.location.origin}/invite/${token}`;

/** A write that refreshes the admin lists it can change. */
export function useAdminWrite<T, R = unknown>(fn: (body: T) => Promise<R>, onDone?: (r: R) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["platform"] });
      onDone?.(r);
    },
  });
}
