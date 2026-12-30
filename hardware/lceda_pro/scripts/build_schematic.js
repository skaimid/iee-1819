// Generic, idempotent LCEDA Pro Schematic Builder using official SCH_Source* APIs.
// Input (__CLI__.args):
//   {
//     projectId, schematicName, pageName, pageUuid, systemLibraryUuid,
//     boardName,
//     components: [ { ref, name, x, y, rotation, mirror, pins: { "1": "NET", ... } } ]
//   }
// Steps:
//   1. Open schematic page & clear any prior components/wires/netflags (keeps sheet frame).
//   2. Place all components with SCH_SourcePrimitiveComponent.add().
//   3. Read exact pin geometry via SCH_SourcePin.getGeometry().
//   4. For every pin:
//      - If net === "NC": call SCH_SourcePin.setNoConnect({ ...ctx, primitiveId, pinId, noConnect: true }).
//      - Otherwise: draw outward orthogonal wire stub with net name attached;
//        attach Power/Ground net flags on cleanly spaced single-ended power/ground pins if requested.
//   5. Wait for persist & canvas rebuild, save, run SCH_Drc.check(true, false, true).
//   6. Export BOM CSV, Protel2 Netlist, and PNG screenshot via Base64.

const args = __CLI__.args;
const ctx = {
  projectId: args.projectId,
  schematicName: args.schematicName,
  pageName: args.pageName,
};

function toB64(blob) {
  return new Promise((res, rej) => {
    const fr = new FileReader();
    fr.onload = () => res(String(fr.result).split(',')[1] || '');
    fr.onerror = (e) => rej(e);
    fr.readAsDataURL(blob);
  });
}

const sleep = (ms) => new Promise((res) => {
  if (!eda.sys_Timer.setTimeoutTimer('slp-' + Math.random().toString(36).slice(2), ms, res)) setTimeout(res, ms);
});

// 1. Open schematic page & clear existing user primitives for idempotent rebuild
const tabId = await eda.dmt_EditorControl.openDocument(args.pageUuid);
if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 }).catch(() => {});

const existingWires = await eda.sch_PrimitiveWire.getAllPrimitiveId().catch(() => []);
if (existingWires && existingWires.length > 0) {
  await eda.sch_PrimitiveWire.delete(existingWires).catch(() => {});
}
const existingComps = await eda.sch_PrimitiveComponent.getAll().catch(() => []);
const toDeleteComps = [];
for (const c of existingComps) {
  const ctype = c.getState_ComponentType ? c.getState_ComponentType() : '';
  const des = c.getState_Designator ? c.getState_Designator() : '';
  // Keep drawing sheet/frame!
  if (ctype === 'sheet' || ctype === 'DrawingSymbol' || String(des).toLowerCase().includes('sheet')) continue;
  toDeleteComps.push(c.getState_PrimitiveId());
}
if (toDeleteComps.length > 0) {
  await eda.sch_PrimitiveComponent.delete(toDeleteComps).catch(() => {});
}
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 30000 }).catch(() => {});

// 2. Place components and wire pins
const placedReport = [];
const wireErrors = [];
const ncErrors = [];
const STUB = 20; // 20 * 10mil = 200mil clean stub

for (const comp of args.components) {
  const addRes = await eda.sch_SourcePrimitiveComponent.add({
    ...ctx,
    libraryUuid: args.systemLibraryUuid,
    name: comp.name,
    x: comp.x,
    y: comp.y,
    designator: comp.ref,
    rotation: comp.rotation || 0,
    mirror: Boolean(comp.mirror),
  });
  if (!addRes || !addRes.ok) {
    throw new Error(`Failed to place ${comp.ref} (${comp.name}): ${JSON.stringify(addRes)}`);
  }
  const primitiveId = addRes.value.primitiveId;
  const geoRes = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId });
  let pins = (geoRes && geoRes.ok && Array.isArray(geoRes.value)) ? geoRes.value : [];
  if (pins.length === 0) {
    // Fallback to sch_SourcePrimitiveComponent.get() for symbols where getGeometry returns [] (e.g. CL21A226MAQNNNE)
    const srcRes = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId });
    if (srcRes && srcRes.ok && srcRes.value && Array.isArray(srcRes.value.pins)) {
      pins = srcRes.value.pins.map((p) => {
        const ddx = p.x - comp.x;
        const ddy = p.y - comp.y;
        let side = 'unknown';
        if (Math.abs(ddx) >= Math.abs(ddy)) side = ddx >= 0 ? 'right' : 'left';
        else side = ddy >= 0 ? 'top' : 'bottom';
        return { ...p, side, bodyBBox: { minX: comp.x - 10, maxX: comp.x + 10, minY: comp.y - 10, maxY: comp.y + 10 } };
      });
    }
  }
  if (pins.length === 0) {
    throw new Error(`Zero pins found for ${comp.ref} (${comp.name})`);
  }
  const pinSummary = [];

  for (const pin of pins) {
    const pnum = String(pin.pinNumber);
    const net = comp.pins[pnum];
    if (net === undefined) {
      throw new Error(`Unmapped pin ${comp.ref}.${pnum} (${pin.pinName})`);
    }
    if (net === 'NC') {
      const ncRes = await eda.sch_SourcePin.setNoConnect({
        ...ctx,
        primitiveId,
        pinId: pin.pinId,
        noConnect: true,
      });
      if (!ncRes || !ncRes.ok) {
        ncErrors.push({ ref: comp.ref, pin: pnum, error: ncRes });
      }
      pinSummary.push({ pin: pnum, net: 'NC' });
      continue;
    }

    // Determine outward direction from pin.side (fallback using bodyBBox)
    let dx = 0, dy = 0;
    const side = String(pin.side || '').toLowerCase();
    if (side === 'left') dx = -1;
    else if (side === 'right') dx = 1;
    else if (side === 'top') dy = 1;
    else if (side === 'bottom') dy = -1;
    else {
      const bb = pin.bodyBBox;
      const cx = (bb.minX + bb.maxX) / 2;
      const cy = (bb.minY + bb.maxY) / 2;
      if (Math.abs(pin.x - cx) >= Math.abs(pin.y - cy)) {
        dx = pin.x >= cx ? 1 : -1;
      } else {
        dy = pin.y >= cy ? 1 : -1;
      }
    }

    const len = comp.stubLen || (dx !== 0 ? 50 : 25);
    const x2 = Math.round((pin.x + dx * len) * 100) / 100;
    const y2 = Math.round((pin.y + dy * len) * 100) / 100;

    // Add wire stub with net label directly (cleanest, zero overlaps)
    const wRes = await eda.sch_SourcePrimitiveWire.add({
      ...ctx,
      line: [pin.x, pin.y, x2, y2],
      net: net,
    });
    if (!wRes || !wRes.ok) {
      wireErrors.push({ ref: comp.ref, pin: pnum, net, error: wRes });
    }

    // Optionally add visual Power/Ground net flags when pin points cleanly up/down
    if (comp.addPowerFlags !== false) {
      if (net === 'GND' && dy === -1) {
        await eda.sch_SourcePrimitiveComponent.addNetFlag({
          ...ctx, type: 'Ground', net: 'GND', x: x2, y: y2, rotation: 0, mirror: false
        }).catch(() => {});
      } else if ((net === '+5V' || net === '+3V3' || net === 'VBUS') && dy === 1) {
        await eda.sch_SourcePrimitiveComponent.addNetFlag({
          ...ctx, type: 'Power', net: net, x: x2, y: y2, rotation: 0, mirror: false
        }).catch(() => {});
      }
    }

    pinSummary.push({ pin: pnum, name: pin.pinName, net, side, x: pin.x, y: pin.y });
  }

  placedReport.push({ ref: comp.ref, name: comp.name, primitiveId, pinCount: pins.length });
}

// 3. Wait for persist & canvas rebuild, apply optional BOM/comment metadata overrides, then save
await eda.sch_SourceDocument.waitForPersistReady({ projectId: ctx.projectId, timeoutMs: 60000 }).catch(() => {});
await sleep(1500);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }).catch(() => {});

const compsWithOverrides = args.components.filter((c) => c.modifyProps && Object.keys(c.modifyProps).length > 0);
if (compsWithOverrides.length > 0) {
  const canvasComps = await eda.sch_PrimitiveComponent.getAll().catch(() => []);
  const byDes = {};
  for (const cc of canvasComps) {
    const d = cc.getState_Designator ? cc.getState_Designator() : '';
    if (d) byDes[d] = cc.getState_PrimitiveId();
  }
  for (const c of compsWithOverrides) {
    const pid = byDes[c.ref];
    if (pid) {
      await eda.sch_PrimitiveComponent.modify(pid, c.modifyProps).catch((e) => {
        wireErrors.push({ ref: c.ref, modifyProps: String(e) });
      });
    }
  }
  await sleep(500);
}

await eda.sch_Document.save();
await sleep(1000);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }).catch(() => {});

// 4. Run Schematic DRC
const drcVerbose = await eda.sch_Drc.check(true, false, true);
const drcBool = await eda.sch_Drc.check(true, false, false);

// 5. Export Netlist, BOM CSV, and PNG Screenshot
const files = [];
try {
  const netFile = await eda.sch_ManufactureData.getNetlistFile(args.boardName + '_netlist', 'Protel2');
  if (netFile) {
    files.push({ name: args.boardName + '_netlist.net', b64: await toB64(netFile) });
  }
} catch (e) {
  wireErrors.push({ export: 'netlist', error: String(e) });
}

try {
  const bomFile = await eda.sch_ManufactureData.getBomFile(args.boardName + '_BOM', 'csv');
  if (bomFile) {
    files.push({ name: args.boardName + '_SCH_BOM.csv', b64: await toB64(bomFile) });
  }
} catch (e) {
  wireErrors.push({ export: 'bom', error: String(e) });
}

try {
  await eda.dmt_EditorControl.zoomToAllPrimitives();
  await sleep(500);
  const pngFile = await eda.sch_ManufactureData.getPngFile(args.boardName + '_SCH', { width: 2400 });
  if (pngFile) {
    files.push({ name: args.boardName + '_SCH.png', b64: await toB64(pngFile) });
  }
} catch (e) {
  wireErrors.push({ export: 'png', error: String(e) });
}

return {
  boardName: args.boardName,
  placedCount: placedReport.length,
  wireErrors,
  ncErrors,
  drcBool,
  drcViolationCount: Array.isArray(drcVerbose) ? drcVerbose.length : -1,
  drcViolations: Array.isArray(drcVerbose) ? drcVerbose : drcVerbose,
  _files: files,
};
