// Layers and ready-made teaching views of the 3-D model. Pure module: no imports.

export const DEFAULTS = { exaggeration: 50, deformation: 20, arrowsLevel: 300, trajCount: 60 };

// isosurfaces: field of the FW3D frame, value, which side is selected, colour, opacity
export const LAYERS = [
  { id: "terrain", kind: "terrain", labelKey: "layer.terrain" },
  { id: "coast", kind: "coast", labelKey: "layer.coast" },
  { id: "isobars", kind: "isobars", labelKey: "layer.isobars" },
  { id: "sheets", kind: "sheets", labelKey: "layer.sheets", colorBy: "tanom" },
  { id: "arrows", kind: "arrows", labelKey: "layer.arrows" },
  { id: "warm", kind: "iso", field: "tanom", iso: 3, sense: "above", color: "#d7301f", opacity: 0.55,
    unit: "unit.K", labelKey: "layer.warm", min: 0.5, max: 10, step: 0.5 },
  { id: "cold", kind: "iso", field: "tanom", iso: -3, sense: "below", color: "#2c7fb8", opacity: 0.55,
    unit: "unit.K", labelKey: "layer.cold", min: -10, max: -0.5, step: 0.5 },
  { id: "pv", kind: "iso", field: "pv", iso: 2, sense: "above", colorBy: "height", opacity: 0.8,
    unit: "unit.PVU", labelKey: "layer.pv", min: 0.5, max: 6, step: 0.5 },
  { id: "jet", kind: "iso", field: "wspd", iso: 50, sense: "above", color: "#7b3294", opacity: 0.6,
    unit: "unit.ms", labelKey: "layer.jet", min: 20, max: 90, step: 5 },
  { id: "cloud", kind: "iso", field: "rh", iso: 90, sense: "above", color: "#ffffff", opacity: 0.45,
    unit: "unit.pct", labelKey: "layer.cloud", min: 60, max: 100, step: 1 },
  { id: "ascent", kind: "iso", field: "omega", iso: -0.5, sense: "below", color: "#1a9850", opacity: 0.6,
    unit: "unit.Pas", labelKey: "layer.ascent", min: -3, max: -0.1, step: 0.1 },
  { id: "wcb", kind: "traj", stream: "wcb", color: "#d7301f", labelKey: "layer.traj.wcb" },
  { id: "ccb", kind: "traj", stream: "ccb", color: "#2c7fb8", labelKey: "layer.traj.ccb" },
  { id: "di", kind: "traj", stream: "di", color: "#8c510a", labelKey: "layer.traj.di" },
  { id: "descent", kind: "iso", field: "omega", iso: 0.3, sense: "above", color: "#e66101", opacity: 0.5,
    unit: "unit.Pas", labelKey: "layer.descent", min: 0.1, max: 2, step: 0.1 },
];

export const VIEWS = [
  { id: "geral", titleKey: "view.geral.title", captionKey: "view.geral.caption", camera: "oblique",
    layers: { terrain: true, coast: true, isobars: true, sheets: true } },
  { id: "nucleo", titleKey: "view.nucleo.title", captionKey: "view.nucleo.caption", camera: "oblique",
    layers: { terrain: true, warm: true, cold: true, coast: true } },
  { id: "tropopausa", titleKey: "view.tropopausa.title", captionKey: "view.tropopausa.caption", camera: "south",
    layers: { terrain: true, pv: true, coast: true, isobars: true } },
  { id: "jato", titleKey: "view.jato.title", captionKey: "view.jato.caption", camera: "oblique",
    layers: { terrain: true, jet: true, arrows: { level: 300 }, coast: true } },
  { id: "nuvem", titleKey: "view.nuvem.title", captionKey: "view.nuvem.caption", camera: "oblique",
    layers: { terrain: true, cloud: true, coast: true, isobars: true } },
  { id: "vertical", titleKey: "view.vertical.title", captionKey: "view.vertical.caption", camera: "oblique",
    layers: { terrain: true, ascent: true, descent: true, coast: true } },
  { id: "correntes", titleKey: "view.correntes.title", captionKey: "view.correntes.caption", camera: "oblique",
    layers: { terrain: true, coast: true, isobars: true, wcb: true, ccb: true, di: true } },
];
