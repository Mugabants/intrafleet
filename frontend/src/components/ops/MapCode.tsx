"use client";
import "maplibre-gl";

/** Draws nothing. Its place in the page's HTML makes the browser fetch the map library (the largest download) at once,
 *  instead of after signing in and loading the fleet. See the dashboard layout. */
export default function MapCode() {
  return null;
}
