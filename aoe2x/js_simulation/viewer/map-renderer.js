import { NATIVE_REFERENCE_HEIGHT, NATIVE_SPRITE_HEIGHTS } from "./unit-sprite-geometry.js";
import {
  compareMapDepth,
  createProjection,
  objectAtTile,
  sortObjectsForRender,
} from "../src/map-model.js";


const TILE_WIDTH = 86;
const TILE_HEIGHT = 43;
const MAP_CENTRE_WORLD = { x: 0, y: 16 * TILE_HEIGHT / 2 };
const VIEW_ORIENTATION = "counterclockwise";
const PROJECTILE_GROUND_ELEVATION = 0.18;

// Visual-only classification for units whose projectile is a bow or crossbow
// arrow. Keeping this as an allow-list prevents ranged-but-thrown weapons
// (axes, javelins, knives, darts, bolas, and bullets) from inheriting an arrow
// arc just because the combat engine represents all of them as ranged attacks.
// Markers cover the generic lines and every bow/crossbow family registered by
// the V3 engine. This classification never feeds back into combat resolution.
const ARROW_ARC_MARKERS = Object.freeze([
  "arbalester",
  "archer",
  "crossbow",
  "longbow",
  "chu_ko_nu",
  "kipchak",
  "mangudai",
  "ratha_(ranged)",
  "xianbei_raider",
]);

const BULLET_PROJECTILE_MARKERS = Object.freeze([
  "hand cannon",
  "janissary",
  "organ gun",
  "conquistador",
]);

const SIEGE_VISUAL_MARKERS = Object.freeze([
  "scorpion",
  "onager",
  "mangonel",
  "trebuchet",
  "bombard cannon",
  "rocket cart",
  "siege tower",
  "battering ram",
  "capped ram",
  "siege ram",
  "hussite wagon",
  "war wagon",
  "war chariot",
]);

const MOUNTED_VISUAL_MARKERS = Object.freeze([
  "cavalry",
  "cavalier",
  "knight",
  "paladin",
  "hussar",
  "camel",
  "rider",
  "mounted",
  "cataphract",
  "boyar",
  "konnik",
  "keshik",
  "mangudai",
  "kipchak",
  "arambai",
  "ratha",
  "coustillier",
  "shrivamsha",
  "steppe lancer",
]);

const TERRAIN = Object.freeze({
  DIRT_1: { top: "#788b50", edge: "#53633a", grain: "#91a760" },
  FOREST_DRY_SOUTH_AMERICAN: { top: "#49643a", edge: "#2e472c", grain: "#66804d" },
  FOREST_JUNGLE: { top: "#315a38", edge: "#1f3d29", grain: "#4d7548" },
  FOREST_OAK: { top: "#3f5b36", edge: "#2b432b", grain: "#587246" },
  FOREST_AUTUMN: { top: "#75633d", edge: "#51442f", grain: "#987a47" },
  FOREST_BIRCH: { top: "#586b46", edge: "#3b4d35", grain: "#74875a" },
  FOREST_RAINFOREST: { top: "#31503a", edge: "#1f392c", grain: "#4d6d4c" },
});


export function fittedMapZoom({ width, height, spanX, spanY, compact = false }) {
  for (const [name, value] of Object.entries({ width, height, spanX, spanY })) {
    if (!Number.isFinite(value) || value <= 0) {
      throw new RangeError(`${name} must be a positive finite number`);
    }
  }
  const padding = compact ? 24 : 48;
  const horizontalFit = Math.max(1, width - padding) / spanX;
  const verticalFit = Math.max(1, height - padding) / spanY;
  // The production battle view frames the long combat corridor instead of
  // shrinking the entire 2:1 isometric diamond to fit by width. Fitting by
  // height preserves both army ends and intentionally crops decorative scenery
  // at the sides on both landscape and portrait screens.
  return compact ? verticalFit : Math.min(horizontalFit, verticalFit);
}


export function productionCorridorZoom({
  width,
  height,
  map,
  orientation = VIEW_ORIENTATION,
}) {
  if (!Number.isFinite(width) || width <= 0 || !Number.isFinite(height) || height <= 0) {
    throw new RangeError("viewport width and height must be positive finite numbers");
  }
  const proj = createProjection({
    mapWidth: map.width,
    mapHeight: map.height,
    tileWidth: TILE_WIDTH,
    tileHeight: TILE_HEIGHT,
    originX: 0,
    originY: 0,
    orientation,
    projection: "isometric",
  });
  const clearingTiles = (map.tiles || []).filter((t) => t.terrain_name === "DIRT_1");
  const tiles = clearingTiles.length > 0 ? clearingTiles : (map.tiles || []);
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const t of tiles) {
    for (const [cx, cy] of [[t.x, t.y], [t.x + 1, t.y], [t.x + 1, t.y + 1], [t.x, t.y + 1]]) {
      const pt = proj.tileToScreen(cx, cy, t.elevation ?? 0);
      if (pt.x < minX) minX = pt.x;
      if (pt.x > maxX) maxX = pt.x;
      if (pt.y < minY) minY = pt.y;
      if (pt.y > maxY) maxY = pt.y;
    }
  }
  const dirtSpanX = Math.max(TILE_WIDTH, maxX - minX);
  const dirtSpanY = Math.max(TILE_HEIGHT, maxY - minY);
  const isHorizontal = orientation === "default";
  const frameSpanX = isHorizontal ? dirtSpanX + TILE_WIDTH * 1.1 : dirtSpanX + TILE_WIDTH * 0.65;
  const frameSpanY = isHorizontal ? dirtSpanY + TILE_HEIGHT * 3.5 : dirtSpanY + TILE_HEIGHT * 2.2;
  const padX = isHorizontal ? 20 : 12;
  const padY = isHorizontal ? 20 : 16;
  const zoom = Math.min(
    Math.max(1, width - padX) / frameSpanX,
    Math.max(1, height - padY) / frameSpanY,
  );
  return {
    zoom,
    centre: { x: (minX + maxX) / 2, y: (minY + maxY) / 2 },
  };
}


export function productionUnitVisualClass(unit) {
  const identity = [
    unit?.slug,
    unit?.name,
    unit?.label,
    unit?.mechanics?.unit_slug,
    unit?.mechanics?.unit_name,
  ].filter(Boolean).join(" ").toLowerCase().replace(/[_()-]+/g, " ");
  if (identity.includes("elephant")) return "elephant";
  if (unit?.mechanics?.behavior_class === "siege_ranged"
      || SIEGE_VISUAL_MARKERS.some((marker) => identity.includes(marker))) {
    return "siege";
  }
  if (MOUNTED_VISUAL_MARKERS.some((marker) => identity.includes(marker))) return "mounted";
  return "foot";
}


function fallbackUnitVisualScale(unit) {
  const visualClass = productionUnitVisualClass(unit);
  if (visualClass === "elephant") return 1.32;
  if (visualClass === "siege") return 1.18;
  if (visualClass === "mounted") return 1.14;
  return 1;
}


export function productionUnitVisualScale(unit) {
  // Web sprites are individually resized during publishing. Restore the
  // original common pixel scale, anchored to the existing halberdier height.
  // Native crop heights include weapons: a taller pike therefore expands the
  // image instead of forcing the person carrying it into a smaller body.
  for (const identity of [unit?.slug, unit?.mechanics?.unit_slug,
    unit?.label, unit?.name, unit?.mechanics?.unit_name]) {
    const slug = String(identity ?? "").toLowerCase()
      .replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
    const height = Object.hasOwn(NATIVE_SPRITE_HEIGHTS, slug)
      ? NATIVE_SPRITE_HEIGHTS[slug] : null;
    if (height) return height / NATIVE_REFERENCE_HEIGHT;
  }
  return fallbackUnitVisualScale(unit);
}


export function productionSpriteDrawScale({ box, width, height,
  idleWidth = width, idleHeight = height, playing = false, animationScale = 1 }) {
  if (!(width > 0 && height > 0)) return 1;
  if (!playing) return box / height;
  // Existing sheet metadata relates attack union crops to the published idle
  // image. Apply the SAME native pixel correction to idle and attack so the
  // body does not change size when the unit starts swinging its weapon.
  const idleHeightCorrection = idleHeight > 0
    ? Math.max(idleWidth, idleHeight) / idleHeight : 1;
  return box / Math.max(width, height) * animationScale * idleHeightCorrection;
}


export function productionUnitBoxSize(_radius, zoom, unitScale = 1, visualScale = 1) {
  if (!Number.isFinite(unitScale) || unitScale <= 0) {
    throw new RangeError("production unit scale must be positive");
  }
  if (!Number.isFinite(visualScale) || visualScale <= 0) {
    throw new RangeError("production visual class scale must be positive");
  }
  // Baseline display height, independent of collision radius. The call site
  // restores the native sprite proportions with visualScale.
  return Math.max(34, 50 * zoom) * unitScale * visualScale;
}


export function productionSpriteGroundOffset(drawHeight, playing = false) {
  if (!Number.isFinite(drawHeight) || drawHeight < 0) {
    throw new RangeError("sprite draw height must be a non-negative finite number");
  }
  // Idle sprites are tightly cropped with a small transparent foot margin.
  // Attack sheets use a union crop across the whole animation, leaving more
  // space below individual poses. Lower the image by that visual inset so the
  // visible feet—not the transparent frame edge—meet the world-space shadow.
  return drawHeight * (playing ? 0.07 : 0.025);
}


export function productionProjectileStyle(unit) {
  const slug = String(unit?.slug ?? "").toLowerCase();
  const label = String(unit?.label ?? unit?.name ?? "").toLowerCase();
  const identity = `${slug} ${label}`;
  const words = identity.replace(/[_()-]+/g, " ");
  const ranged = unit?.mechanics?.ranged;
  if ((ranged?.projectile_arc ?? 0) >= 0.25 || slug.includes("onager")) {
    return { kind: "stone", flight: "linear", color: "#6d665b", width: 5 };
  }
  if (slug.includes("scorpion") || slug.includes("ballista")) {
    return { kind: "bolt", flight: "linear", color: "#c9944a", width: 3.2 };
  }
  if (BULLET_PROJECTILE_MARKERS.some((marker) => words.includes(marker))) {
    return {
      kind: "bullet",
      flight: "linear",
      color: "#666c70",
      rimColor: "#15191c",
      highlightColor: "#b8bec1",
      width: 1.15,
    };
  }
  if (slug.includes("cannon") || slug.includes("grenadier") || slug.includes("arambai")) {
    return { kind: "shot", flight: "linear", color: "#242321", width: 4 };
  }
  const flight = ARROW_ARC_MARKERS.some((marker) => identity.includes(marker))
    ? "arc"
    : "linear";
  return {
    kind: "arrow",
    flight,
    color: "#3d2818",
    width: 0.78,
    shaftColor: "#3d2818",
    headColor: "#d0a552",
    headOutline: "#4a321e",
    fletchingColor: "#74352b",
  };
}


export function productionProjectileElevation(projectile, progress) {
  if (!Number.isFinite(progress)) throw new TypeError("projectile progress must be finite");
  const normalized = Math.min(1, Math.max(0, progress));
  if (projectile?.style?.flight !== "arc") return PROJECTILE_GROUND_ELEVATION;

  const dx = (projectile?.end?.x ?? 0) - (projectile?.start?.x ?? 0);
  const dy = (projectile?.end?.y ?? 0) - (projectile?.start?.y ?? 0);
  const distance = Math.hypot(dx, dy);
  // Scale the apex with shot length, while keeping short arrows readable and
  // long-range arrows below the unit-name/health overlays. The parabola is
  // exactly zero at launch and impact, so the established visual endpoint and
  // flight duration remain unchanged.
  const apex = Math.min(2.15, Math.max(0.6, distance * 0.28));
  return PROJECTILE_GROUND_ELEVATION + apex * 4 * normalized * (1 - normalized);
}


export function productionProjectileTrailPoints(projectile, progress, sampleCount = 12) {
  if (!Number.isFinite(progress)) throw new TypeError("projectile progress must be finite");
  if (!Number.isInteger(sampleCount) || sampleCount < 2) {
    throw new RangeError("projectile trail sample count must be an integer of at least 2");
  }
  const normalized = Math.min(1, Math.max(0, progress));
  const startProgress = 0;
  return Array.from({ length: sampleCount }, (_, index) => {
    const sampleProgress = startProgress
      + (normalized - startProgress) * index / (sampleCount - 1);
    return {
      progress: sampleProgress,
      x: projectile.start.x + (projectile.end.x - projectile.start.x) * sampleProgress,
      y: projectile.start.y + (projectile.end.y - projectile.start.y) * sampleProgress,
      elevation: productionProjectileElevation(projectile, sampleProgress),
    };
  });
}


export function productionProjectileScreenBend(projectile, progress) {
  if (!Number.isFinite(progress)) throw new TypeError("projectile progress must be finite");
  const normalized = Math.min(1, Math.max(0, progress));
  if (normalized === 0 || normalized === 1) return 0;
  const identity = String(projectile?.id ?? "arrow");
  let hash = 0;
  for (let index = 0; index < identity.length; index += 1) {
    hash = ((hash << 5) - hash + identity.charCodeAt(index)) | 0;
  }
  const side = (hash & 1) === 0 ? 1 : -1;
  return side * 4 * normalized * (1 - normalized);
}


function playerTeam(playerId) {
  if (playerId === 2) return "p2";
  if (playerId === 4) return "p4";
  return "p3";
}


function objectKind(name) {
  if (name === "PANDA_ROCK") return "rock";
  if (name === "BUSH_B") return "bush";
  if (name.includes("ITALIAN_PINE")) return "pine";
  if (name.includes("MONKEY_PUZZLE")) return "monkey-puzzle";
  if (name.includes("ACACIA")) return "acacia";
  if (name.includes("OLIVE")) return "olive";
  if (name.includes("RAINFOREST")) return "rainforest";
  if (name.includes("JUNGLE")) return "jungle";
  if (name.includes("BIRCH")) return "birch";
  if (name.includes("AUTUMN")) return "autumn";
  return "oak";
}


export function buildRenderScene(map, { orientation = "default" } = {}) {
  const depthOptions = { mapWidth: map.width, orientation };
  return Object.freeze({
    tiles: Object.freeze([...map.tiles].sort(
      (a, b) => compareMapDepth(a, b, depthOptions),
    )),
    objects: Object.freeze(sortObjectsForRender(map.gaia_objects, depthOptions).map(
      (object) => Object.freeze({ ...object, kind: objectKind(object.name) }),
    )),
  });
}


export function buildFormationScene(units, {
  mapWidth = 16,
  orientation = VIEW_ORIENTATION,
} = {}) {
  return Object.freeze(units
    .map((unit) => Object.freeze({
      ...unit,
      team: playerTeam(unit.player_id),
    }))
    .sort((a, b) => compareMapDepth(
      { x: a.position.x, y: a.position.y },
      { x: b.position.x, y: b.position.y },
      { mapWidth, orientation },
    )));
}


export function buildSelectionPreviewUnits(selections, placementByOwner, counts = {}) {
  const units = [];
  for (const [teamNumber, owner] of [[1, 2], [2, 3]]) {
    const selection = selections?.[teamNumber];
    if (!selection?.unitName) continue;
    const slots = placementByOwner?.[owner] ?? placementByOwner?.[String(owner)] ?? [];
    const requested = Number.isSafeInteger(counts?.[teamNumber])
      ? counts[teamNumber]
      : slots.length;
    const count = Math.max(0, Math.min(slots.length, requested));
    const referenceBase = owner === 2 ? 9000 : 9500;
    for (let index = 0; index < count; index += 1) {
      const slot = slots[index];
      units.push({
        reference_id: referenceBase + index,
        player_id: owner,
        unit_const: 0,
        name: selection.unitName,
        position: { x: slot.x, y: slot.y, z: 0 },
        rotation: Number.isFinite(slot.rotation) ? slot.rotation : 0,
        alive: true,
        action: "idle",
      });
    }
  }
  return units;
}


export function pickFormationUnit(units, x, y, radius = 0.42) {
  const radiusSquared = radius * radius;
  let nearest = null;
  let nearestDistance = Infinity;
  for (const unit of units) {
    const dx = unit.position.x - x;
    const dy = unit.position.y - y;
    const distance = dx * dx + dy * dy;
    if (distance <= radiusSquared && distance < nearestDistance) {
      nearest = unit;
      nearestDistance = distance;
    }
  }
  return nearest;
}


export function buildSimulationScene(snapshot, {
  mapWidth = 16,
  orientation = VIEW_ORIENTATION,
} = {}) {
  if (!immutableSimulationSnapshot(snapshot)) {
    throw new TypeError("simulation scene requires an immutable simulation snapshot");
  }
  return Object.freeze(snapshot.units
    .map((unit) => Object.freeze({
      ...unit,
      reference_id: unit.referenceId,
      player_id: unit.owner,
      unit_const: unit.unitMaster,
      name: unit.label,
      position: Object.freeze({ x: unit.x, y: unit.y }),
      rotation: unit.facing,
      team: playerTeam(unit.owner),
      maxHp: unit.mechanics.hp,
    }))
    .sort((a, b) => compareMapDepth(
      { x: a.position.x, y: a.position.y },
      { x: b.position.x, y: b.position.y },
      { mapWidth, orientation },
    )));
}


function deeplyFrozen(value, visited = new Set()) {
  if (!value || typeof value !== "object" || visited.has(value)) return true;
  if (!Object.isFrozen(value)) return false;
  visited.add(value);
  return Object.values(value).every((child) => deeplyFrozen(child, visited));
}


function immutableSimulationSnapshot(snapshot) {
  return (
    deeplyFrozen(snapshot)
    && Number.isInteger(snapshot.tick)
    && snapshot.tick >= 0
    && Array.isArray(snapshot.units)
    && Object.isFrozen(snapshot.units)
    && Array.isArray(snapshot.events)
    && Object.isFrozen(snapshot.events)
  );
}


export function createSimulationPresenter({ present }) {
  if (typeof present !== "function") throw new TypeError("present must be a function");
  let snapshot = null;
  return Object.freeze({
    setSimulationSnapshot(value) {
      if (!immutableSimulationSnapshot(value)) {
        throw new TypeError("renderer requires an immutable simulation snapshot");
      }
      snapshot = value;
      present(value);
    },
    getSimulationSnapshot() { return snapshot; },
    getDisplayedTick() { return snapshot?.tick ?? null; },
  });
}


function seeded(referenceId, salt = 0) {
  const value = Math.sin(referenceId * 91.733 + salt * 17.117) * 43758.5453;
  return value - Math.floor(value);
}


function diamond(ctx, points) {
  ctx.beginPath();
  ctx.moveTo(points[0].x, points[0].y);
  for (let index = 1; index < points.length; index += 1) {
    ctx.lineTo(points[index].x, points[index].y);
  }
  ctx.closePath();
}


function drawCanopyBlob(ctx, x, y, radius, color, seed) {
  const lobes = 5;
  ctx.fillStyle = color;
  for (let index = 0; index < lobes; index += 1) {
    const angle = index * Math.PI * 2 / lobes + seeded(seed, index) * 0.5;
    const distance = radius * (0.24 + seeded(seed, index + 8) * 0.18);
    const lobeRadius = radius * (0.56 + seeded(seed, index + 16) * 0.18);
    ctx.beginPath();
    ctx.arc(
      x + Math.cos(angle) * distance,
      y + Math.sin(angle) * distance * 0.58,
      lobeRadius,
      0,
      Math.PI * 2,
    );
    ctx.fill();
  }
}


function drawTree(ctx, object, x, y, scale) {
  const size = Math.max(11, 22 * scale);
  const trunkHeight = size * (object.kind === "monkey-puzzle" ? 1.45 : 0.9);
  ctx.save();
  ctx.globalAlpha = 0.22;
  ctx.fillStyle = "#101a12";
  ctx.beginPath();
  ctx.ellipse(x + size * 0.18, y + 4, size * 0.75, size * 0.25, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  ctx.strokeStyle = "#4a3322";
  ctx.lineWidth = Math.max(2, scale * 4);
  ctx.beginPath();
  ctx.moveTo(x, y + 1);
  ctx.lineTo(x, y - trunkHeight);
  ctx.stroke();

  if (object.kind === "pine") {
    for (let index = 0; index < 3; index += 1) {
      const top = y - trunkHeight - size * 0.65 + index * size * 0.38;
      ctx.fillStyle = ["#173d2f", "#24533a", "#2e6543"][index];
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x - size * (0.62 + index * 0.12), top + size * 0.95);
      ctx.lineTo(x + size * (0.62 + index * 0.12), top + size * 0.95);
      ctx.closePath();
      ctx.fill();
    }
    return;
  }

  if (object.kind === "monkey-puzzle") {
    ctx.strokeStyle = "#244c31";
    ctx.lineWidth = Math.max(2, scale * 3);
    for (let index = 0; index < 4; index += 1) {
      const branchY = y - trunkHeight * (0.35 + index * 0.16);
      const span = size * (0.95 - index * 0.12);
      ctx.beginPath();
      ctx.moveTo(x - span, branchY + size * 0.12);
      ctx.quadraticCurveTo(x, branchY - size * 0.22, x + span, branchY + size * 0.12);
      ctx.stroke();
    }
    drawCanopyBlob(ctx, x, y - trunkHeight, size * 0.62, "#2c6640", object.reference_id);
    return;
  }

  if (object.kind === "acacia") {
    ctx.fillStyle = "#3e6e39";
    ctx.beginPath();
    ctx.ellipse(x, y - trunkHeight, size * 1.15, size * 0.47, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#628346";
    ctx.beginPath();
    ctx.ellipse(x - size * 0.2, y - trunkHeight - size * 0.1, size * 0.72, size * 0.3, 0, 0, Math.PI * 2);
    ctx.fill();
    return;
  }

  const palette = {
    olive: ["#6d8056", "#8d9d6c"],
    rainforest: ["#174c38", "#2f6a48"],
    jungle: ["#1d5531", "#367747"],
    birch: ["#537349", "#789266"],
    autumn: ["#80562f", "#a8793f"],
    oak: ["#285b36", "#3e7545"],
  }[object.kind] || ["#285b36", "#3e7545"];
  drawCanopyBlob(ctx, x, y - trunkHeight, size, palette[0], object.reference_id);
  drawCanopyBlob(ctx, x - size * 0.1, y - trunkHeight - size * 0.16, size * 0.72, palette[1], object.reference_id + 1);
}


function drawBush(ctx, object, x, y, scale) {
  const size = Math.max(7, 12 * scale);
  drawCanopyBlob(ctx, x, y - size * 0.25, size, "#416c36", object.reference_id);
  ctx.fillStyle = "#95ad58";
  for (let index = 0; index < 5; index += 1) {
    ctx.beginPath();
    ctx.arc(
      x + (seeded(object.reference_id, index) - 0.5) * size * 1.2,
      y - size * (0.3 + seeded(object.reference_id, index + 5) * 0.45),
      Math.max(1.5, scale * 2),
      0,
      Math.PI * 2,
    );
    ctx.fill();
  }
}


function drawRock(ctx, x, y, scale) {
  const size = Math.max(12, 20 * scale);
  ctx.fillStyle = "#2d312d";
  ctx.beginPath();
  ctx.moveTo(x - size, y);
  ctx.lineTo(x - size * 0.62, y - size * 0.72);
  ctx.lineTo(x + size * 0.12, y - size);
  ctx.lineTo(x + size * 0.95, y - size * 0.32);
  ctx.lineTo(x + size * 0.75, y + size * 0.18);
  ctx.closePath();
  ctx.fill();
  ctx.fillStyle = "#62675f";
  ctx.beginPath();
  ctx.moveTo(x - size * 0.55, y - size * 0.67);
  ctx.lineTo(x + size * 0.12, y - size);
  ctx.lineTo(x + size * 0.54, y - size * 0.46);
  ctx.lineTo(x - size * 0.05, y - size * 0.28);
  ctx.closePath();
  ctx.fill();
}


export function createMapRenderer(canvas, map, {
  presentation = "diagnostic",
  unitScale = 1,
} = {}) {
  if (!["diagnostic", "production"].includes(presentation)) {
    throw new RangeError(`unknown map presentation ${presentation}`);
  }
  if (!Number.isFinite(unitScale) || unitScale <= 0) {
    throw new RangeError("production unit scale must be positive");
  }
  const ctx = canvas.getContext("2d");
  let activeOrientation = VIEW_ORIENTATION;
  let mirrorX = false;
  let productionCentre = null;
  let scene = buildRenderScene(map, { orientation: activeOrientation });
  function buildProjection(mode, orientation = activeOrientation) {
    return createProjection({
      mapWidth: map.width,
      mapHeight: map.height,
      tileWidth: TILE_WIDTH,
      tileHeight: TILE_HEIGHT,
      originX: 0,
      originY: 0,
      orientation,
      projection: mode,
    });
  }
  let projectionMode = "isometric";
  let projection = buildProjection(projectionMode, activeOrientation);

  // Centre of the projected map, in world units. The isometric footprint is a
  // diamond centred on x = 0; the top-down footprint is a square whose centre
  // is half the map span on both axes.
  function mapCentreWorld() {
    if (projectionMode === "orthographic") {
      return { x: map.width * TILE_WIDTH / 4, y: map.height * TILE_WIDTH / 4 };
    }
    if (state.presentation === "production" && productionCentre) {
      return productionCentre;
    }
    return MAP_CENTRE_WORLD;
  }
  const state = {
    width: 1,
    height: 1,
    fitZoom: 1,
    zoom: 1,
    panX: 0,
    panY: 0,
    selected: null,
    selectedUnit: null,
    hovered: null,
    formationUnits: Object.freeze([]),
    units: Object.freeze([]),
    simulationSnapshot: null,
    presentation,
    unitScale,
    unitAssets: new Map(),
    visualProjectiles: [],
    mode: "formation",
    options: {
      grid: false,
      objects: true,
      footprints: false,
      labels: false,
      navigation: true,
    },
  };

  const simulationPresenter = createSimulationPresenter({
    present(snapshot) {
      state.simulationSnapshot = snapshot;
      state.mode = "simulation";
      state.units = buildSimulationScene(snapshot, {
        mapWidth: map.width,
        orientation: activeOrientation,
      });
      if (state.selectedUnit) {
        state.selectedUnit = state.units.find(
          ({ reference_id: id }) => id === state.selectedUnit.reference_id,
        ) ?? null;
      }
      draw();
    },
  });

  function worldToCanvas(point) {
    const dx = (point.x - mapCentreWorld().x) * state.zoom;
    return {
      x: state.width / 2 + state.panX + (mirrorX ? -dx : dx),
      y: state.height / 2 + state.panY + (point.y - mapCentreWorld().y) * state.zoom,
    };
  }

  function canvasToWorld(x, y) {
    const dx = (x - state.width / 2 - state.panX) / state.zoom;
    return {
      x: (mirrorX ? -dx : dx) + mapCentreWorld().x,
      y: (y - state.height / 2 - state.panY) / state.zoom + mapCentreWorld().y,
    };
  }

  function tilePolygon(tile) {
    return [
      projection.tileToScreen(tile.x, tile.y, tile.elevation),
      projection.tileToScreen(tile.x + 1, tile.y, tile.elevation),
      projection.tileToScreen(tile.x + 1, tile.y + 1, tile.elevation),
      projection.tileToScreen(tile.x, tile.y + 1, tile.elevation),
    ].map(worldToCanvas);
  }

  function drawTile(tile) {
    const points = tilePolygon(tile);
    const style = TERRAIN[tile.terrain_name] || TERRAIN.DIRT_1;
    diamond(ctx, points);
    ctx.fillStyle = style.top;
    ctx.fill();
    ctx.strokeStyle = state.options.grid ? "rgba(224, 215, 174, .36)" : style.edge;
    ctx.lineWidth = state.options.grid ? 0.8 : 0.35;
    ctx.stroke();

    if (seeded(tile.x * 31 + tile.y * 71, tile.terrain_id) > 0.44) {
      const centre = worldToCanvas(
        projection.tileToScreen(tile.x + 0.5, tile.y + 0.5, tile.elevation),
      );
      ctx.fillStyle = style.grain;
      ctx.globalAlpha = 0.18;
      ctx.beginPath();
      ctx.arc(centre.x, centre.y, Math.max(0.8, state.zoom * 1.4), 0, Math.PI * 2);
      ctx.fill();
      ctx.globalAlpha = 1;
    }
  }

  function drawObjectCell(object) {
    const tile = { x: Math.floor(object.x), y: Math.floor(object.y), elevation: 0 };
    const points = tilePolygon(tile);
    diamond(ctx, points);
    ctx.fillStyle = "rgba(211, 151, 72, .16)";
    ctx.fill();
    ctx.strokeStyle = "rgba(235, 178, 85, .85)";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }

  function drawObject(object) {
    const base = worldToCanvas(projection.tileToScreen(object.x, object.y, object.z));
    if (object.kind === "rock") drawRock(ctx, base.x, base.y, state.zoom);
    else if (object.kind === "bush") drawBush(ctx, object, base.x, base.y, state.zoom);
    else drawTree(ctx, object, base.x, base.y, state.zoom);

    if (state.options.labels && state.zoom >= 0.45) {
      ctx.font = `${Math.max(9, 10 * state.zoom)}px Verdana, sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.lineWidth = 3;
      ctx.strokeStyle = "rgba(12, 18, 13, .86)";
      ctx.fillStyle = "#f3e9c8";
      const label = object.name.replaceAll("_", " ");
      ctx.strokeText(label, base.x, base.y - Math.max(18, 45 * state.zoom));
      ctx.fillText(label, base.x, base.y - Math.max(18, 45 * state.zoom));
    }
  }

  function drawMarker(object, color) {
    if (!object) return;
    const base = worldToCanvas(projection.tileToScreen(object.x, object.y, object.z));
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(base.x, base.y - Math.max(10, 18 * state.zoom), Math.max(10, 18 * state.zoom), 0, Math.PI * 2);
    ctx.stroke();
  }

  function unitBase(unit) {
    const { x, y, z = 0 } = unit.position;
    return worldToCanvas(projection.tileToScreen(x, y, z));
  }

  function drawWorldCircle(unit, radius, color, dash = []) {
    if (!(radius > 0)) return;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.15;
    ctx.setLineDash(dash);
    ctx.beginPath();
    for (let index = 0; index <= 40; index += 1) {
      const angle = index / 40 * Math.PI * 2;
      const projected = worldToCanvas(projection.tileToScreen(
        unit.position.x + Math.cos(angle) * radius,
        unit.position.y + Math.sin(angle) * radius,
        0,
      ));
      if (index === 0) ctx.moveTo(projected.x, projected.y);
      else ctx.lineTo(projected.x, projected.y);
    }
    ctx.stroke();
    ctx.restore();
  }

  function drawTargetLine(unit, target, color, dash, width) {
    if (!target) return;
    const start = unitBase(unit);
    const finish = unitBase(target);
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.moveTo(start.x, start.y - 5 * state.zoom);
    ctx.lineTo(finish.x, finish.y - 5 * state.zoom);
    ctx.stroke();
    ctx.restore();
  }

  function drawSimulationOverlays() {
    if (!state.simulationSnapshot || state.presentation === "production") return;
    const byReference = new Map(state.units.map((unit) => [unit.reference_id, unit]));
    for (const unit of state.units) {
      if (!unit.alive) continue;
      const radius = unit.mechanics.collision_size_tiles.x;
      const targetRadius = radius;
      drawWorldCircle(unit, radius, "rgba(241, 226, 178, .54)");
      drawWorldCircle(
        unit,
        radius + targetRadius + unit.mechanics.attack_range_tiles,
        "rgba(241, 226, 178, .22)",
        [3, 4],
      );
      drawTargetLine(
        unit,
        byReference.get(unit.attackTargetId),
        unit.team === "p2"
          ? "rgba(240, 102, 78, .92)"
          : "rgba(105, 201, 255, .92)",
        [],
        2.2,
      );
    }

    const navigation = state.simulationSnapshot.navigation;
    if (!state.options.navigation || !navigation) return;
    const point = (value) => worldToCanvas(projection.tileToScreen(value.x, value.y, 0));
    const anchor = point(navigation.anchor);
    const route = point(navigation.routeWaypoint);
    const ai = point(navigation.aiWaypoint);
    const centre = point(navigation.centroid);
    const firstFormation = navigation.firstFormationTarget
      ? point(navigation.firstFormationTarget)
      : null;
    ctx.save();
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    // Anchor -> route subgoal -> current tape-derived AI waypoint.
    ctx.strokeStyle = "rgba(105, 201, 255, .92)";
    ctx.lineWidth = 2.2;
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.moveTo(anchor.x, anchor.y);
    ctx.lineTo(route.x, route.y);
    ctx.stroke();
    ctx.strokeStyle = "rgba(244, 202, 91, .78)";
    ctx.setLineDash([5, 5]);
    ctx.beginPath();
    ctx.moveTo(route.x, route.y);
    ctx.lineTo(ai.x, ai.y);
    ctx.stroke();

    // Each unit's effective formation slot. Thin lines make lag and crossing
    // immediately visible while the circles show the actual target positions.
    const byId = new Map(state.units.map((unit) => [unit.reference_id, unit]));
    ctx.setLineDash([2, 4]);
    ctx.lineWidth = 0.8;
    for (const destination of navigation.unitDestinations) {
      const unit = byId.get(destination.referenceId);
      if (!unit) continue;
      const start = unitBase(unit);
      const finish = point(destination);
      ctx.strokeStyle = "rgba(133, 226, 194, .32)";
      ctx.beginPath();
      ctx.moveTo(start.x, start.y);
      ctx.lineTo(finish.x, finish.y);
      ctx.stroke();
      ctx.fillStyle = "rgba(133, 226, 194, .9)";
      ctx.beginPath();
      ctx.arc(finish.x, finish.y, Math.max(2, 2.8 * state.zoom), 0, Math.PI * 2);
      ctx.fill();
    }

    const marker = (position, color, radius, label) => {
      ctx.setLineDash([]);
      ctx.lineWidth = 2;
      ctx.strokeStyle = color;
      ctx.beginPath();
      ctx.arc(position.x, position.y, radius, 0, Math.PI * 2);
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.font = `${Math.max(8, 9 * state.zoom)}px Consolas, monospace`;
      ctx.textAlign = "left";
      ctx.fillText(label, position.x + radius + 3, position.y - radius - 1);
    };
    marker(ai, "#f4ca5b", 6, "AI order");
    if (firstFormation) marker(firstFormation, "#ff9b73", 6, "first formation");
    marker(route, "#69c9ff", 5, "route");
    marker(anchor, "#ffffff", 4, "anchor");
    marker(centre, "#85e2c2", 3, "group");
    ctx.restore();
  }

  function updateProductionEffects(snapshot) {
    if (state.presentation !== "production") return;
    const previousTick = state.simulationSnapshot?.tick ?? -1;
    if (snapshot.tick < previousTick) state.visualProjectiles = [];
    const previousByReference = new Map(
      (state.simulationSnapshot?.units ?? []).map((unit) => [unit.referenceId, unit]),
    );
    const byReference = new Map(snapshot.units.map((unit) => [unit.referenceId, unit]));

    const addProjectile = (actor, target, {
      id,
      launchTick,
      index = 0,
      count = 1,
    }) => {
      if (!actor || !target) return;
      const ranged = actor.mechanics?.ranged;
      const charge = actor.mechanics?.charge;
      const speed = Math.max(
        0.1,
        ranged?.projectile_speed_tiles_per_second
          ?? charge?.projectile_speed_tiles_per_second
          ?? 7,
      );
      const distance = Math.hypot(target.x - actor.x, target.y - actor.y);
      const dx = target.x - actor.x;
      const dy = target.y - actor.y;
      const length = Math.max(0.001, Math.hypot(dx, dy));
      const spread = count > 1 ? (index - (count - 1) / 2) * 0.08 : 0;
      const offsetX = -dy / length * spread;
      const offsetY = dx / length * spread;
      state.visualProjectiles.push({
        id,
        launchTick,
        endTick: launchTick + Math.max(2, Math.ceil(distance / speed * 60)),
        start: { x: actor.x + offsetX, y: actor.y + offsetY },
        end: { x: target.x + offsetX, y: target.y + offsetY },
        style: productionProjectileStyle(actor),
      });
    };

    // A regular one-projectile shot has no dedicated event in the combat log.
    // Its attack-state edge and DAT-derived release delay are sufficient to
    // animate it without feeding any visual concern back into combat logic.
    for (const actor of snapshot.units) {
      const previous = previousByReference.get(actor.referenceId);
      if (!actor.alive || !actor.mechanics?.ranged || actor.action !== "attacking"
          || previous?.action === "attacking") continue;
      const target = byReference.get(actor.attackTargetId ?? actor.engagedTargetId);
      const launchTick = snapshot.tick
        + Math.max(0, Math.round((actor.mechanics.attack_delay_seconds ?? 0) * 60));
      addProjectile(actor, target, {
        id: `${snapshot.tick}:visual-shot:${actor.referenceId}`,
        launchTick,
      });
    }

    for (const event of snapshot.events) {
      const actor = byReference.get(event.actorId);
      const target = byReference.get(event.targetId);
      if (event.type === "ranged-volley") {
        const count = Math.min(8, Math.max(1, event.projectiles ?? 1));
        // The primary is already supplied by the attack-state edge above.
        for (let index = 1; index < count; index += 1) {
          addProjectile(actor, target, {
            id: `${event.eventId}:extra:${index}`,
            launchTick: snapshot.tick + index * (event.releaseIntervalTicks ?? 0),
            index,
            count,
          });
        }
      } else if (event.type === "charge-volley") {
        const count = Math.min(8, Math.max(1, event.projectiles ?? 1));
        for (let index = 0; index < count; index += 1) {
          addProjectile(actor, target, {
            id: `${event.eventId}:charge:${index}`,
            launchTick: snapshot.tick,
            index,
            count,
          });
        }
      }
    }
    state.visualProjectiles = state.visualProjectiles.filter(
      ({ endTick }) => endTick >= snapshot.tick,
    );
  }

  function drawProductionProjectiles() {
    const tick = state.simulationSnapshot?.tick;
    if (state.presentation !== "production" || !Number.isFinite(tick)) return;
    for (const projectile of state.visualProjectiles) {
      if (tick < projectile.launchTick || tick > projectile.endTick) continue;
      const progress = Math.min(1, Math.max(0,
        (tick - projectile.launchTick) / Math.max(1, projectile.endTick - projectile.launchTick)));
      const x = projectile.start.x + (projectile.end.x - projectile.start.x) * progress;
      const y = projectile.start.y + (projectile.end.y - projectile.start.y) * progress;
      const prior = Math.max(0, progress - 0.07);
      const px = projectile.start.x + (projectile.end.x - projectile.start.x) * prior;
      const py = projectile.start.y + (projectile.end.y - projectile.start.y) * prior;
      const pointElevation = productionProjectileElevation(projectile, progress);
      const tailElevation = productionProjectileElevation(projectile, prior);
      const point = worldToCanvas(projection.tileToScreen(x, y, pointElevation));
      const tail = worldToCanvas(projection.tileToScreen(px, py, tailElevation));
      ctx.save();
      if (projectile.style.kind === "bullet") {
        const radius = Math.max(2.1, Math.min(2.9, projectile.style.width * state.zoom * 2));
        ctx.shadowColor = "rgba(22, 25, 27, 0.48)";
        ctx.shadowBlur = Math.max(1, 1.6 * state.zoom);
        ctx.fillStyle = projectile.style.color;
        ctx.strokeStyle = projectile.style.rimColor;
        ctx.lineWidth = Math.max(0.4, 0.5 * state.zoom);
        ctx.beginPath();
        ctx.arc(point.x, point.y, radius, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.shadowBlur = 0;
        ctx.fillStyle = projectile.style.highlightColor;
        ctx.beginPath();
        ctx.arc(
          point.x - radius * 0.28,
          point.y - radius * 0.3,
          Math.max(0.28, radius * 0.26),
          0,
          Math.PI * 2,
        );
        ctx.fill();
      } else if (projectile.style.kind === "arrow" && projectile.style.flight === "arc") {
        const groundStart = worldToCanvas(projection.tileToScreen(
          projectile.start.x,
          projectile.start.y,
          PROJECTILE_GROUND_ELEVATION,
        ));
        const groundEnd = worldToCanvas(projection.tileToScreen(
          projectile.end.x,
          projectile.end.y,
          PROJECTILE_GROUND_ELEVATION,
        ));
        const groundDx = groundEnd.x - groundStart.x;
        const groundDy = groundEnd.y - groundStart.y;
        const groundLength = Math.max(0.001, Math.hypot(groundDx, groundDy));
        const curveNormalX = -groundDy / groundLength;
        const curveNormalY = groundDx / groundLength;
        const bendPixels = Math.max(16, Math.min(28, 24 * state.zoom));
        const applyPerspectiveBend = (screenPoint, sampleProgress) => ({
          x: screenPoint.x
            + curveNormalX * bendPixels
              * productionProjectileScreenBend(projectile, sampleProgress),
          y: screenPoint.y
            + curveNormalY * bendPixels
              * productionProjectileScreenBend(projectile, sampleProgress),
        });
        const bentPoint = applyPerspectiveBend(point, progress);
        const bentTail = applyPerspectiveBend(tail, prior);
        point.x = bentPoint.x;
        point.y = bentPoint.y;
        tail.x = bentTail.x;
        tail.y = bentTail.y;

        const groundPoint = worldToCanvas(projection.tileToScreen(
          x,
          y,
          PROJECTILE_GROUND_ELEVATION,
        ));
        ctx.fillStyle = "rgba(21, 26, 19, 0.2)";
        ctx.beginPath();
        ctx.ellipse(
          groundPoint.x,
          groundPoint.y,
          Math.max(2, 3.2 * state.zoom),
          Math.max(0.7, 1.05 * state.zoom),
          0,
          0,
          Math.PI * 2,
        );
        ctx.fill();

        const trail = productionProjectileTrailPoints(projectile, progress).map((sample) => {
          const projected = worldToCanvas(projection.tileToScreen(
            sample.x,
            sample.y,
            sample.elevation,
          ));
          return applyPerspectiveBend(projected, sample.progress);
        });
        ctx.lineCap = "round";
        ctx.lineWidth = Math.max(0.9, 1.15 * state.zoom);
        for (let index = 1; index < trail.length; index += 1) {
          const alpha = 0.08 + 0.34 * index / (trail.length - 1);
          ctx.strokeStyle = `rgba(91, 55, 27, ${alpha})`;
          ctx.beginPath();
          ctx.moveTo(trail[index - 1].x, trail[index - 1].y);
          ctx.lineTo(trail[index].x, trail[index].y);
          ctx.stroke();
        }

        const tangentX = point.x - tail.x;
        const tangentY = point.y - tail.y;
        const tangentLength = Math.max(0.001, Math.hypot(tangentX, tangentY));
        const directionX = tangentX / tangentLength;
        const directionY = tangentY / tangentLength;
        const normalX = -directionY;
        const normalY = directionX;
        const arrowLength = Math.max(13, Math.min(20, 18 * state.zoom));
        const headLength = Math.max(4.8, arrowLength * 0.38);
        const headWidth = Math.max(2.2, headLength * 0.44);
        const rearX = point.x - directionX * arrowLength;
        const rearY = point.y - directionY * arrowLength;
        const headBaseX = point.x - directionX * headLength;
        const headBaseY = point.y - directionY * headLength;

        ctx.shadowColor = "rgba(7, 10, 8, 0.55)";
        ctx.shadowBlur = Math.max(1, 1.8 * state.zoom);
        ctx.strokeStyle = projectile.style.shaftColor;
        ctx.lineWidth = Math.max(0.72, projectile.style.width * state.zoom);
        ctx.beginPath();
        ctx.moveTo(rearX, rearY);
        ctx.lineTo(headBaseX, headBaseY);
        ctx.stroke();

        ctx.fillStyle = projectile.style.headColor;
        ctx.strokeStyle = projectile.style.headOutline;
        ctx.lineWidth = Math.max(0.45, 0.55 * state.zoom);
        ctx.beginPath();
        ctx.moveTo(point.x, point.y);
        ctx.lineTo(
          headBaseX + normalX * headWidth / 2,
          headBaseY + normalY * headWidth / 2,
        );
        ctx.lineTo(
          headBaseX - normalX * headWidth / 2,
          headBaseY - normalY * headWidth / 2,
        );
        ctx.closePath();
        ctx.fill();
        ctx.stroke();

        const featherLength = Math.max(3, arrowLength * 0.24);
        const featherWidth = Math.max(0.7, arrowLength * 0.055);
        ctx.strokeStyle = projectile.style.fletchingColor;
        ctx.lineWidth = Math.max(0.58, 0.68 * state.zoom);
        ctx.beginPath();
        ctx.moveTo(rearX + directionX, rearY + directionY);
        ctx.lineTo(
          rearX + directionX * featherLength + normalX * featherWidth,
          rearY + directionY * featherLength + normalY * featherWidth,
        );
        ctx.moveTo(rearX + directionX, rearY + directionY);
        ctx.lineTo(
          rearX + directionX * featherLength - normalX * featherWidth,
          rearY + directionY * featherLength - normalY * featherWidth,
        );
        ctx.stroke();
      } else {
        ctx.strokeStyle = projectile.style.color;
        ctx.fillStyle = projectile.style.color;
        ctx.lineCap = "round";
        ctx.lineWidth = Math.max(1.2, projectile.style.width * state.zoom);
        ctx.beginPath();
        ctx.moveTo(tail.x, tail.y);
        ctx.lineTo(point.x, point.y);
        ctx.stroke();
      }
      if (projectile.style.kind === "stone" || projectile.style.kind === "shot") {
        ctx.beginPath();
        ctx.arc(point.x, point.y, Math.max(2, projectile.style.width * state.zoom), 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  function drawProductionUnit(unit) {
    const base = unitBase(unit);
    const asset = state.unitAssets.get(unit.player_id);
    const idle = asset?.img;
    const sheet = asset?.sheet;
    const idleReady = idle?.complete && idle.naturalWidth > 0;
    const sheetReady = sheet?.img?.complete && sheet.img.naturalWidth > 0;
    const playing = unit.alive !== false && unit.action === "attacking" && sheetReady;
    let image = playing ? sheet.img : idle;
    let sx = 0;
    let sy = 0;
    let sw = image?.naturalWidth ?? 0;
    let sh = image?.naturalHeight ?? 0;
    if (playing) {
      const meta = sheet.meta;
      const phase = Math.abs(unit.reference_id ?? 0) % Math.max(1, meta.frames);
      const frame = (Math.floor((state.simulationSnapshot.tick * 1000 / 60) / meta.dur)
        + phase) % meta.frames;
      sx = frame * meta.fw;
      sw = meta.fw;
      sh = meta.fh;
    }
    const radius = unit.mechanics?.collision_size_tiles?.x ?? 0.2;
    const visualScale = productionUnitVisualScale(unit);
    const box = productionUnitBoxSize(radius, state.zoom, state.unitScale, visualScale);
    const idleWidth = idleReady ? idle.naturalWidth : 0;
    const idleHeight = idleReady ? idle.naturalHeight : 0;
    const scale = productionSpriteDrawScale({
      box, width: sw, height: sh, idleWidth, idleHeight, playing,
      animationScale: sheet?.meta?.scale ?? 1,
    });
    // UI markers describe the unit, not the full weapon silhouette. Keeping
    // them separate prevents the Kamayuk's pike from doubling its HP bar and
    // ground shadow along with the image.
    const markerBox = productionUnitBoxSize(radius, state.zoom, state.unitScale,
      fallbackUnitVisualScale(unit));
    const dw = sw * scale;
    const dh = sh * scale;
    const groundOffset = productionSpriteGroundOffset(dh, playing);
    const spriteBottom = base.y + groundOffset;
    const facingWorld = projection.tileToScreen(
      unit.position.x + Math.cos(unit.rotation) * 0.45,
      unit.position.y + Math.sin(unit.rotation) * 0.45,
      0,
    );
    const facing = worldToCanvas(facingWorld);
    const faceRight = facing.x > base.x;
    const teamColor = unit.team === "p2" ? "#4a9fd4"
      : unit.team === "p4" ? "#e0bb43" : "#cf5a4b";

    ctx.save();
    if (unit.alive === false) ctx.globalAlpha = 0.22;
    ctx.fillStyle = "rgba(8, 14, 10, .38)";
    ctx.beginPath();
    ctx.ellipse(base.x + markerBox * 0.08, base.y, markerBox * 0.34, markerBox * 0.11, 0, 0, Math.PI * 2);
    ctx.fill();
    if ((playing || idleReady) && image) {
      ctx.save();
      if (playing) {
        ctx.shadowColor = "rgba(255, 212, 104, .55)";
        ctx.shadowBlur = Math.max(3, 12 * state.zoom * state.unitScale);
      }
      if (faceRight) {
        ctx.translate(base.x, 0);
        ctx.scale(-1, 1);
        ctx.drawImage(image, sx, sy, sw, sh, -dw / 2, spriteBottom - dh, dw, dh);
      } else {
        ctx.drawImage(image, sx, sy, sw, sh, base.x - dw / 2, spriteBottom - dh, dw, dh);
      }
      ctx.restore();
    } else {
      ctx.fillStyle = teamColor;
      ctx.beginPath();
      ctx.arc(base.x, base.y - box * 0.35, box * 0.22, 0, Math.PI * 2);
      ctx.fill();
    }
    if (unit.alive !== false && Number.isFinite(unit.hp) && Number.isFinite(unit.maxHp)) {
      const barWidth = Math.max(10, markerBox * 0.72);
      const barHeight = Math.max(1, 3 * state.zoom * state.unitScale);
      const barY = base.y - Math.max(dh, box * 0.7) - 5 * state.unitScale;
      ctx.globalAlpha = 1;
      ctx.fillStyle = "rgba(5, 8, 6, .76)";
      ctx.fillRect(base.x - barWidth / 2, barY, barWidth, barHeight);
      ctx.fillStyle = teamColor;
      ctx.fillRect(base.x - barWidth / 2, barY,
        barWidth * Math.max(0, unit.hp / unit.maxHp), barHeight);
    }
    ctx.restore();
  }

  function drawUnit(unit) {
    if (state.presentation === "production") {
      drawProductionUnit(unit);
      return;
    }
    const { x, y, z = 0 } = unit.position;
    const base = worldToCanvas(projection.tileToScreen(x, y, z));
    const size = Math.max(7, 13 * state.zoom);
    const palette = unit.team === "p2"
      ? { fill: "#d65d50", rim: "#ffab83", dark: "#602d2a" }
      : unit.team === "p4"
        ? { fill: "#d6ad36", rim: "#ffe58a", dark: "#6d5318" }
        : { fill: "#4b9b72", rim: "#9ed5a8", dark: "#214b39" };

    ctx.save();
    if (unit.alive === false) ctx.globalAlpha = 0.36;
    ctx.fillStyle = "rgba(8, 14, 10, .42)";
    ctx.beginPath();
    ctx.ellipse(base.x + size * 0.18, base.y + size * 0.3, size * 0.85, size * 0.35, 0, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = palette.dark;
    ctx.beginPath();
    ctx.arc(base.x, base.y - size * 0.3, size * 0.72, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = palette.fill;
    ctx.beginPath();
    ctx.arc(base.x, base.y - size * 0.42, size * 0.58, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = palette.rim;
    ctx.lineWidth = Math.max(1.2, state.zoom * 2);
    ctx.stroke();

    if (unit.alive === false) {
      ctx.strokeStyle = "#d9cba6";
      ctx.lineWidth = Math.max(1.2, state.zoom * 2);
      ctx.beginPath();
      ctx.moveTo(base.x - size * 0.55, base.y - size * 0.85);
      ctx.lineTo(base.x + size * 0.55, base.y + size * 0.15);
      ctx.moveTo(base.x + size * 0.55, base.y - size * 0.85);
      ctx.lineTo(base.x - size * 0.55, base.y + size * 0.15);
      ctx.stroke();
    }

    if (Number.isFinite(unit.hp) && Number.isFinite(unit.maxHp)) {
      const barWidth = Math.max(18, 28 * state.zoom);
      const barY = base.y - size * 1.55;
      ctx.globalAlpha = 1;
      ctx.fillStyle = "rgba(8, 12, 10, .9)";
      ctx.fillRect(base.x - barWidth / 2, barY, barWidth, Math.max(2, 3 * state.zoom));
      ctx.fillStyle = unit.hp / unit.maxHp > 0.4 ? "#b8d56e" : "#ee8b5c";
      ctx.fillRect(
        base.x - barWidth / 2,
        barY,
        barWidth * Math.max(0, unit.hp / unit.maxHp),
        Math.max(2, 3 * state.zoom),
      );
    }

    const facingWorld = projection.tileToScreen(
      x + Math.cos(unit.rotation) * 0.45,
      y + Math.sin(unit.rotation) * 0.45,
      z,
    );
    const facing = worldToCanvas(facingWorld);
    ctx.strokeStyle = "#f5e7bd";
    ctx.lineWidth = Math.max(1.4, state.zoom * 2.3);
    ctx.beginPath();
    ctx.moveTo(base.x, base.y - size * 0.42);
    ctx.lineTo(facing.x, facing.y - size * 0.42);
    ctx.stroke();

    if (state.selectedUnit?.reference_id === unit.reference_id) {
      ctx.strokeStyle = "#ffe08a";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.arc(base.x, base.y - size * 0.35, size * 1.05, 0, Math.PI * 2);
      ctx.stroke();
    }

    if (state.options.labels && state.simulationSnapshot && state.zoom >= 0.5) {
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#f3e7c1";
      ctx.font = `${Math.max(8, 9 * state.zoom)}px Consolas, monospace`;
      ctx.textAlign = "center";
      ctx.fillText(
        `${unit.reference_id} · ${unit.action}`,
        base.x,
        base.y + size * 1.25,
      );
    }
    ctx.restore();
  }

  function draw() {
    const pixelRatio = window.devicePixelRatio || 1;
    ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    ctx.clearRect(0, 0, state.width, state.height);
    const gradient = ctx.createRadialGradient(
      state.width * 0.5,
      state.height * 0.42,
      20,
      state.width * 0.5,
      state.height * 0.5,
      Math.max(state.width, state.height) * 0.7,
    );
    gradient.addColorStop(0, "#28372c");
    gradient.addColorStop(1, "#111a17");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, state.width, state.height);

    ctx.save();
    ctx.shadowColor = "rgba(0, 0, 0, .48)";
    ctx.shadowBlur = 28;
    ctx.shadowOffsetY = 20;
    const border = [
      projection.tileToScreen(0, 0),
      projection.tileToScreen(map.width, 0),
      projection.tileToScreen(map.width, map.height),
      projection.tileToScreen(0, map.height),
    ].map(worldToCanvas);
    diamond(ctx, border);
    ctx.fillStyle = "#1b251f";
    ctx.fill();
    ctx.restore();

    for (const tile of scene.tiles) drawTile(tile);
    if (state.options.footprints) {
      for (const object of scene.objects) drawObjectCell(object);
    }
    if (state.options.objects) {
      for (const object of scene.objects) drawObject(object);
    }
    drawSimulationOverlays();
    drawProductionProjectiles();
    for (const unit of state.units) drawUnit(unit);
    drawMarker(state.hovered, "rgba(239, 205, 112, .75)");
    drawMarker(state.selected, "#f3c55a");
  }

  function resize() {
    const rectangle = canvas.getBoundingClientRect();
    const pixelRatio = window.devicePixelRatio || 1;
    state.width = Math.max(1, rectangle.width);
    state.height = Math.max(1, rectangle.height);
    canvas.width = Math.round(state.width * pixelRatio);
    canvas.height = Math.round(state.height * pixelRatio);
    // Top-down uses square cells of TILE_WIDTH / 2, so the map is far taller
    // on screen than the 2:1 isometric footprint and needs its own fit.
    const spanX = projectionMode === "orthographic"
      ? map.width * TILE_WIDTH / 2
      : map.width * TILE_WIDTH;
    const spanY = projectionMode === "orthographic"
      ? map.height * TILE_WIDTH / 2
      : map.height * TILE_HEIGHT;
    const compactCorridor = state.presentation === "production";
    if (compactCorridor && projectionMode === "isometric") {
      const nextOrientation = state.width > state.height ? "default" : VIEW_ORIENTATION;
      mirrorX = nextOrientation === "default";
      if (nextOrientation !== activeOrientation) {
        activeOrientation = nextOrientation;
        scene = buildRenderScene(map, { orientation: activeOrientation });
        projection = buildProjection(projectionMode, activeOrientation);
        state.formationUnits = buildFormationScene(state.formationUnits, {
          mapWidth: map.width,
          orientation: activeOrientation,
        });
        state.units = state.simulationSnapshot
          ? buildSimulationScene(state.simulationSnapshot, {
            mapWidth: map.width,
            orientation: activeOrientation,
          })
          : state.formationUnits;
      }
      const fit = productionCorridorZoom({
        width: state.width,
        height: state.height,
        map,
        orientation: activeOrientation,
      });
      productionCentre = fit.centre;
      state.fitZoom = fit.zoom;
      state.zoom = state.fitZoom;
      state.panX = 0;
      state.panY = 0;
    } else {
      activeOrientation = VIEW_ORIENTATION;
      mirrorX = false;
      productionCentre = null;
      state.fitZoom = fittedMapZoom({
        width: state.width,
        height: state.height,
        spanX,
        spanY,
        compact: compactCorridor,
      });
      if (state.presentation === "production") {
        // Production has no pan/zoom controls. Keep its framing responsive as
        // rails collapse, the phone rotates, or the canvas changes dimensions.
        state.zoom = state.fitZoom;
        state.panX = 0;
        state.panY = 0;
      } else if (!Number.isFinite(state.zoom) || state.zoom === 1) {
        state.zoom = state.fitZoom;
      }
    }
    draw();
  }

  function screenToTile(x, y) {
    const world = canvasToWorld(x, y);
    return projection.screenToTile(world.x, world.y);
  }

  return Object.freeze({
    resize,
    draw,
    setProjection(mode) {
      if (!["isometric", "orthographic"].includes(mode)) {
        throw new RangeError(`unknown projection ${mode}`);
      }
      if (mode === projectionMode) return;
      projectionMode = mode;
      projection = buildProjection(mode);
      state.zoom = 1;
      state.panX = 0;
      state.panY = 0;
      resize();
    },
    getProjection() { return projectionMode; },
    resetView() {
      state.zoom = state.fitZoom;
      state.panX = 0;
      state.panY = 0;
      draw();
    },
    panBy(dx, dy) {
      state.panX += dx;
      state.panY += dy;
      draw();
    },
    zoomAt(factor, x, y) {
      const oldZoom = state.zoom;
      const nextZoom = Math.min(state.fitZoom * 5, Math.max(state.fitZoom * 0.75, oldZoom * factor));
      const relativeX = (x - state.width / 2 - state.panX) / oldZoom;
      const relativeY = (y - state.height / 2 - state.panY) / oldZoom;
      state.zoom = nextZoom;
      state.panX = x - state.width / 2 - relativeX * nextZoom;
      state.panY = y - state.height / 2 - relativeY * nextZoom;
      draw();
    },
    setOption(name, value) {
      if (!(name in state.options)) throw new Error(`unknown map overlay: ${name}`);
      state.options[name] = Boolean(value);
      draw();
    },
    inspectAt(x, y) {
      const tile = screenToTile(x, y);
      return {
        tile,
        unit: pickFormationUnit(state.units, tile.x, tile.y),
        object: objectAtTile(scene.objects, tile.x, tile.y, 0.48),
      };
    },
    setUnits(units) {
      state.formationUnits = buildFormationScene(units, {
        mapWidth: map.width,
        orientation: activeOrientation,
      });
      state.units = state.formationUnits;
      state.simulationSnapshot = null;
      state.mode = "formation";
      draw();
    },
    setSimulationSnapshot(snapshot) {
      updateProductionEffects(snapshot);
      simulationPresenter.setSimulationSnapshot(snapshot);
    },
    getSimulationSnapshot() {
      return simulationPresenter.getSimulationSnapshot();
    },
    getDisplayedTick() {
      return simulationPresenter.getDisplayedTick();
    },
    showFormation() {
      state.simulationSnapshot = null;
      state.mode = "formation";
      state.units = state.formationUnits;
      state.selectedUnit = null;
      draw();
    },
    setSelectedUnit(unit) {
      state.selectedUnit = unit;
      draw();
    },
    setHovered(object) {
      state.hovered = object;
      draw();
    },
    setSelected(object) {
      state.selected = object;
      draw();
    },
    setUnitAssets(owner, assets) {
      if (!Number.isSafeInteger(owner)) throw new TypeError("unit asset owner must be an integer");
      state.unitAssets.set(owner, assets ?? {});
      draw();
    },
  });
}
