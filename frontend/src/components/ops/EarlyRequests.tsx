"use client";
import { useAlertList, useBellAlerts, useOpenAlertCount } from "@/lib/alerts";
import { useFleetRecords } from "@/lib/ops/fleetRecords";
import { useFleetTrails } from "@/lib/ops/useOps";
import { useMe, useTrips } from "@/lib/records";
import { FIRST_PERIOD_QUERY, useReplay, useReplayChoice, useUsage } from "@/lib/usage";

function ForMap() {
  useFleetTrails();
  return null;
}
function ForReplay() {
  const { vehicleId, day } = useReplayChoice();
  useReplay(vehicleId, day);
  return null;
}
function ForUsage() {
  useUsage(FIRST_PERIOD_QUERY);
  return null;
}
function ForAlerts() {
  useAlertList("Open");
  return null;
}

const FOR_PAGE: Record<string, () => null> = {
  "/dashboard": ForMap,
  "/dashboard/live": ForMap,
  "/dashboard/replay": ForReplay,
  "/dashboard/usage": ForUsage,
  "/dashboard/alerts": ForAlerts,
};

/** Draws nothing. Shown while the fleet loads, it asks for what the page behind it needs next, so the two waits overlap.
 *  The page uses the same hooks and finds the answers already there or on their way. */
export default function EarlyRequests({ pathname }: { pathname: string }) {
  useMe();
  useFleetRecords();
  useTrips();
  useOpenAlertCount();
  useBellAlerts();
  const ForPage = FOR_PAGE[pathname];
  return ForPage ? <ForPage /> : null;
}
