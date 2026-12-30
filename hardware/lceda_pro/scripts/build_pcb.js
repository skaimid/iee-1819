// Generic, idempotent LCEDA Pro PCB Builder + Autorouter + Copper Pour + DRC + Manufacturing Exporter
// Input (__CLI__.args):
//   {
//     boardName, pcbUuid,
//     widthMm, heightMm,
//     centerXMil (default 2000), centerYMil (default 2000),
//     placements: [ { ref, xMm, yMm, layer (1=Top, 2=Bottom), rotation } ],
//     mountingHoles: [ { name, xMm, yMm, drillMm, keepoutRadiusMm } ],
//     keepoutRegions: [ { name, layer (12=MULTI), x0Mm, y0Mm, x1Mm, y1Mm, rules: [2,5,6,7] } ],
//     diffPairs: [ { name, p, n } ],
//     manualTracks: [ { net, layer, widthMm, pts: [[xMm, yMm], ...] } ], // optional pre-routed tracks
//     pours: [ { name, net, layer, x0Mm, y0Mm, x1Mm, y1Mm, priority } ],
//     routeConfig: { ... }, // IPCB_AutoRouteEngineConfig overrides
//     skipRouting: false,
//     exportArtifacts: true
//   }

const args = __CLI__.args;
const MM = 1000 / 25.4; // 39.37007874015748 mil/mm
const CX = args.centerXMil ?? 2000;
const CY = args.centerYMil ?? 2000;
const toX = (mm) => Math.round((CX + mm * MM) * 1000) / 1000;
const toY = (mm) => Math.round((CY + mm * MM) * 1000) / 1000;
const fromX = (mil) => Math.round(((mil - CX) / MM) * 10000) / 10000;
const fromY = (mil) => Math.round(((mil - CY) / MM) * 10000) / 10000;

const sleep = (ms) => new Promise((res) => {
  if (!eda.sys_Timer.setTimeoutTimer('slp-' + Math.random().toString(36).slice(2), ms, res)) setTimeout(res, ms);
});

function toB64(blob) {
  return new Promise((res, rej) => {
    const fr = new FileReader();
    fr.onload = () => res(String(fr.result).split(',')[1] || '');
    fr.onerror = (e) => rej(e);
    fr.readAsDataURL(blob);
  });
}

// 1. Open target PCB
const pcbTabId = await eda.dmt_EditorControl.openDocument(args.pcbUuid);
if (pcbTabId) await eda.dmt_EditorControl.waitForDocumentReady(pcbTabId);
await sleep(500);

// 2. Clear existing routes, pours, regions, free pads, board outlines (keep components for clean update or delete all)
await eda.pcb_Document.clearRouting().catch(() => {});
const oldPours = await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => []);
if (oldPours && oldPours.length) await eda.pcb_PrimitivePour.delete(oldPours).catch(() => {});
const oldRegions = await eda.pcb_PrimitiveRegion.getAllPrimitiveId().catch(() => []);
if (oldRegions && oldRegions.length) await eda.pcb_PrimitiveRegion.delete(oldRegions).catch(() => {});
const oldPolys = await eda.pcb_PrimitivePolyline.getAllPrimitiveId().catch(() => []);
if (oldPolys && oldPolys.length) await eda.pcb_PrimitivePolyline.delete(oldPolys).catch(() => {});
const oldPads = await eda.pcb_PrimitivePad.getAllPrimitiveId().catch(() => []);
if (oldPads && oldPads.length) await eda.pcb_PrimitivePad.delete(oldPads).catch(() => {});
const oldLines = await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => []);
if (oldLines && oldLines.length) await eda.pcb_PrimitiveLine.delete(oldLines).catch(() => {});
const oldVias = await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => []);
if (oldVias && oldVias.length) await eda.pcb_PrimitiveVia.delete(oldVias).catch(() => {});

// 3. Draw exact closed Board Outline on EPCB_LayerId.BOARD_OUTLINE = 11
const hw = args.widthMm / 2;
const hh = args.heightMm / 2;
const bx0 = toX(-hw), bx1 = toX(hw), by0 = toY(-hh), by1 = toY(hh);
const outlinePoly = eda.pcb_MathPolygon.createPolygon([
  bx0, by0, 'L', bx1, by0, bx1, by1, bx0, by1, bx0, by0
]);
const outlinePrim = await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, 6, false);

// 4. Import changes from bound schematic (force=true)
const impOk = await eda.pcb_Document.importChanges(undefined, true);
await sleep(800);

// 5. Place every component at exact target coordinates
const allComps = await eda.pcb_PrimitiveComponent.getAll();
const compByRef = {};
for (const c of allComps) {
  compByRef[c.getState_Designator()] = c;
}

const placementReport = [];
for (const p of args.placements) {
  const c = compByRef[p.ref];
  if (!c) throw new Error(`Component ${p.ref} not found on PCB after importChanges!`);
  const cid = c.getState_PrimitiveId();
  await eda.pcb_PrimitiveComponent.modify(cid, {
    layer: p.layer,
    x: toX(p.xMm),
    y: toY(p.yMm),
    rotation: p.rotation || 0,
  });
  const refreshed = await eda.pcb_PrimitiveComponent.get(cid);
  placementReport.push({
    ref: p.ref,
    layer: refreshed.getState_Layer(),
    xMm: fromX(refreshed.getState_X()),
    yMm: fromY(refreshed.getState_Y()),
    rotation: refreshed.getState_Rotation(),
  });
}

// 6. Create M2 NPTH Mounting Holes + Keepout Regions
const holeIds = [];
for (const h of (args.mountingHoles || [])) {
  const dMil = Math.round(h.drillMm * MM * 1000) / 1000;
  // NPTH: metallization=false, pad shape == hole diameter, net=''
  const pad = await eda.pcb_PrimitivePad.create(
    12, h.name, toX(h.xMm), toY(h.yMm), 0,
    ['ELLIPSE', dMil, dMil], '', ['ROUND', dMil], 0, 0, 0, false, 0
  );
  holeIds.push(pad.getState_PrimitiveId());

  if (h.keepoutRadiusMm && h.keepoutRadiusMm > 0) {
    const r = h.keepoutRadiusMm;
    const kx0 = toX(h.xMm - r), kx1 = toX(h.xMm + r);
    const ky0 = toY(h.yMm - r), ky1 = toY(h.yMm + r);
    const krPoly = eda.pcb_MathPolygon.createPolygon([
      kx0, ky0, 'L', kx1, ky0, kx1, ky1, kx0, ky1, kx0, ky0
    ]);
    await eda.pcb_PrimitiveRegion.create(12, krPoly, [5, 6, 7], 'KEEPOUT_' + h.name, 6, false);
  }
}

// 7. Create Antenna / Mechanical Keepout Regions
const keepoutIds = [];
for (const kr of (args.keepoutRegions || [])) {
  const x0 = toX(kr.x0Mm), y0 = toY(kr.y0Mm);
  const x1 = toX(kr.x1Mm), y1 = toY(kr.y1Mm);
  const poly = eda.pcb_MathPolygon.createPolygon([
    x0, y0, 'L', x1, y0, x1, y1, x0, y1, x0, y0
  ]);
  const reg = await eda.pcb_PrimitiveRegion.create(
    kr.layer ?? 12, poly, kr.rules || [2, 5, 6, 7], kr.name, 6, false
  );
  keepoutIds.push(reg.getState_PrimitiveId());
}

// 8. Register Differential Pairs in PCB DRC
const diffPairResults = [];
const existingDPs = await eda.pcb_Drc.getAllDifferentialPairs().catch(() => []);
const existingDPNames = new Set((existingDPs || []).map(d => d.name));
for (const dp of (args.diffPairs || [])) {
  if (!existingDPNames.has(dp.name)) {
    const ok = await eda.pcb_Drc.createDifferentialPair(dp.name, dp.p, dp.n).catch((e) => String(e));
    diffPairResults.push({ ...dp, created: ok });
  } else {
    diffPairResults.push({ ...dp, created: 'existing' });
  }
}

// Inspect exact pin locations of key components (helpful for manual routing & verification)
const pinCoords = {};
for (const ref of (args.inspectPinRefs || [])) {
  const c = compByRef[ref];
  if (c) {
    const pads = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
    pinCoords[ref] = pads.map((pd) => ({
      num: pd.getState_PadNumber(),
      net: pd.getState_Net(),
      layer: pd.getState_Layer(),
      xMm: fromX(pd.getState_X()),
      yMm: fromY(pd.getState_Y()),
    }));
  }
}

// 9. Optional manual pre-routed tracks (e.g., USB-C pad bridges, USB diff pair, R_EXT Kelvin trace)
const manualLineIds = [];
for (const tr of (args.manualTracks || [])) {
  const wMil = Math.round(tr.widthMm * MM * 1000) / 1000;
  for (let i = 0; i < tr.pts.length - 1; i++) {
    const [x1, y1] = tr.pts[i];
    const [x2, y2] = tr.pts[i + 1];
    const ln = await eda.pcb_PrimitiveLine.create(
      tr.net, tr.layer, toX(x1), toY(y1), toX(x2), toY(y2), wMil, false
    );
    if (ln) manualLineIds.push(ln.getState_PrimitiveId());
  }
}

// 10. Optional manual vias
for (const v of (args.manualVias || [])) {
  await eda.pcb_PrimitiveVia.create(
    v.net, toX(v.xMm), toY(v.yMm), (v.holeMm || 0.30) * MM, (v.diaMm || 0.60) * MM
  );
}

await eda.pcb_Document.save();
await sleep(500);

// 11. Autoroute (optimization: 2=ULTRA_FAST, 1=COMPLETION)
let routeResult = null;
if (!args.skipRouting) {
  const opt = args.optimization ?? 2;
  let routeProps;
  if (opt === 2) {
    const engineCfg = args.routeConfig || {
      rules: {
        clearance: 6,
        padClearance: 6,
        edge: 12,
        holeToHole: 10,
        width: 8,
        via: { d: 24, h: 12 },
      },
      keepExisting: manualLineIds.length > 0,
    };
    routeProps = {
      optimization: 2,
      existingPrimitiveMode: manualLineIds.length > 0 ? 'keep' : 'remove',
      engineConfig: engineCfg,
    };
  } else {
    routeProps = {
      optimization: opt,
      existingPrimitiveMode: manualLineIds.length > 0 ? 'keep' : 'remove',
      layers: [1, 2],
    };
  }

  const handle = await eda.pcb_Document.startAutoRouting(routeProps);

  const jobId = handle.jobId;
  const maxTicks = args.routeTimeoutSec || 120;
  for (let tick = 0; tick < maxTicks; tick++) {
    const status = await eda.pcb_Document.getAutoJobStatus(jobId);
    if (!status) throw new Error('Auto-routing job disappeared: ' + jobId);
    if (status.state === 'completed' || status.state === 'failed' || status.state === 'canceled') {
      const logSnap = await eda.pcb_Document.getAutoJobLog(jobId).catch(() => null);
      routeResult = { jobId, status, logSnap };
      break;
    }
    await sleep(1000);
  }
  await sleep(800);

  // Optional targeted COMPLETION cleanup pass for any skipped/unrouted nets (fast when only a few nets remain!)
  if (args.cleanupPassNets && args.cleanupPassNets.length > 0) {
    const h2 = await eda.pcb_Document.startAutoRouting({
      optimization: 1,
      existingPrimitiveMode: 'keep',
      RoutingNets: args.cleanupPassNets,
      layers: [1, 2],
    });
    for (let tick = 0; tick < 90; tick++) {
      const st = await eda.pcb_Document.getAutoJobStatus(h2.jobId);
      if (!st || st.state === 'completed' || st.state === 'failed' || st.state === 'canceled') {
        routeResult = { primary: routeResult, cleanup: { jobId: h2.jobId, status: st } };
        break;
      }
      await sleep(1000);
    }
    await sleep(800);
  }
}

// 12. Create Copper Pours & rebuild copper regions
const pourIds = [];
for (const pr of (args.pours || [])) {
  const px0 = toX(pr.x0Mm), py0 = toY(pr.y0Mm);
  const px1 = toX(pr.x1Mm), py1 = toY(pr.y1Mm);
  const poly = eda.pcb_MathPolygon.createPolygon([
    px0, py0, 'L', px1, py0, px1, py1, px0, py1, px0, py0
  ]);
  const pObj = await eda.pcb_PrimitivePour.create(
    pr.net, pr.layer, poly, 'solid', false, pr.name, pr.priority ?? 1, 8, false
  );
  if (pObj) pourIds.push(pObj.getState_PrimitiveId());
}
if (pourIds.length > 0) {
  await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 2]).catch(() => {});
  await sleep(1000);
}

await eda.pcb_Document.save();
await sleep(800);

// 13. Run PCB DRC + Ratlines check + Trace Length audit
const drcBool = await eda.pcb_Drc.check(true, false, false);
const drcDetail = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const ratlines = await eda.pcb_Document.getRatlines().catch(() => null);

// Compute trace lengths per net for differential pair audit
const allLines = await eda.pcb_PrimitiveLine.getAll().catch(() => []);
const netLengthsMm = {};
for (const ln of allLines) {
  const net = ln.getState_Net() || '';
  if (!net) continue;
  const dx = (ln.getState_EndX() - ln.getState_StartX()) / MM;
  const dy = (ln.getState_EndY() - ln.getState_StartY()) / MM;
  netLengthsMm[net] = (netLengthsMm[net] || 0) + Math.hypot(dx, dy);
}
for (const k of Object.keys(netLengthsMm)) {
  netLengthsMm[k] = Math.round(netLengthsMm[k] * 1000) / 1000;
}

// 14. Export Screenshot, Gerber, PnP, BOM
const files = [];
if (args.exportArtifacts !== false) {
  try {
    const activeTab = await eda.dmt_EditorControl.openDocument(args.pcbUuid);
    if (activeTab) await eda.dmt_EditorControl.waitForDocumentReady(activeTab);
    await eda.pcb_Document.zoomToBoardOutline();
    await sleep(2000);
    const img = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(activeTab || pcbTabId);
    if (img) files.push({ name: args.boardName + '_PCB.png', b64: await toB64(img) });
  } catch (e) {}

  try {
    const gerber = await eda.pcb_ManufactureData.getGerberFile(args.boardName + '_Gerber');
    if (gerber) files.push({ name: args.boardName + '_Gerber.zip', b64: await toB64(gerber) });
  } catch (e) {}

  try {
    const pnp = await eda.pcb_ManufactureData.getPickAndPlaceFile(args.boardName + '_CPL', 'csv', 'mm');
    if (pnp) files.push({ name: args.boardName + '_CPL.csv', b64: await toB64(pnp) });
  } catch (e) {}

  try {
    const bom = await eda.pcb_ManufactureData.getBomFile(args.boardName + '_PCB_BOM', 'csv');
    if (bom) files.push({ name: args.boardName + '_PCB_BOM.csv', b64: await toB64(bom) });
  } catch (e) {}
}

return {
  boardName: args.boardName,
  importChangesOk: impOk,
  outlineId: outlinePrim?.getState_PrimitiveId(),
  placedCount: placementReport.length,
  placementReport,
  holeCount: holeIds.length,
  keepoutCount: keepoutIds.length,
  diffPairResults,
  routeResult,
  pourCount: pourIds.length,
  drcBool,
  drcDetail,
  ratlines,
  lineCount: allLines.length,
  netLengthsMm,
  pinCoords,
  _files: files,
};
