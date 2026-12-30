// Re-route only the +3V3 net cleanly after C3 nudge to (-6.15, +10.40),
// rebuild copper pours, verify 0 DRC / 0 ratlines / 0 keepout violations, and export artifacts.

const MM = 1000 / 25.4;
const CX = 2000, CY = 2000;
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

const pcbUuid = 'cbaa8f83acf59afe';
const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId);
await sleep(400);

// 1. Delete existing +3V3 tracks & vias so COMPLETION routes +3V3 cleanly in ~2s
const curLines = await eda.pcb_PrimitiveLine.getAll();
const v3Lines = curLines.filter((l) => l.getState_Net() === '+3V3').map((l) => l.getState_PrimitiveId());
if (v3Lines.length) await eda.pcb_PrimitiveLine.delete(v3Lines);

const curVias = await eda.pcb_PrimitiveVia.getAll();
const v3Vias = curVias.filter((v) => v.getState_Net() === '+3V3').map((v) => v.getState_PrimitiveId());
if (v3Vias.length) await eda.pcb_PrimitiveVia.delete(v3Vias);

// Add clean short C3 Pin 1 (-5.45, +10.40) -> U2 Pin 24 (-3.49, +10.41) +3V3 trace
await eda.pcb_PrimitiveLine.create('+3V3', 2, toX(-5.45), toY(10.40), toX(-3.492), toY(10.415), Math.round(0.35 * MM * 1000) / 1000, false);
await sleep(300);

// 2. Autoroute ONLY +3V3 with COMPLETION keeping all other 200+ clean tracks intact
const handle = await eda.pcb_Document.startAutoRouting({
  optimization: 1,
  existingPrimitiveMode: 'keep',
  RoutingNets: ['+3V3'],
  layers: [1, 2],
});
let routeStatus = null;
for (let tick = 0; tick < 60; tick++) {
  const st = await eda.pcb_Document.getAutoJobStatus(handle.jobId);
  if (!st || st.state === 'completed' || st.state === 'failed' || st.state === 'canceled') {
    routeStatus = st;
    break;
  }
  await sleep(1000);
}
await sleep(600);

// 3. Rebuild copper pours & save
await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 2]).catch(() => {});
await sleep(1000);
await eda.pcb_Document.save();
await sleep(800);

// 4. Full DRC + Ratlines + Keepout audit
const drcBool = await eda.pcb_Drc.check(true, false, false);
const drcDetail = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const ratlines = await eda.pcb_Document.getRatlines().catch(() => null);
const allLines = await eda.pcb_PrimitiveLine.getAll().catch(() => []);
const allVias = await eda.pcb_PrimitiveVia.getAll().catch(() => []);
const comps = await eda.pcb_PrimitiveComponent.getAll().catch(() => []);

const badVias = allVias.filter((v) => {
  const x = fromX(v.getState_X()), y = fromY(v.getState_Y());
  return x > -7.50 && x < 11.50 && y > -9.50 && y < 4.50;
}).length;

const badBotLines = allLines.filter((l) => {
  if (l.getState_Layer() !== 2) return false;
  const x1 = fromX(l.getState_StartX()), y1 = fromY(l.getState_StartY());
  const x2 = fromX(l.getState_EndX()), y2 = fromY(l.getState_EndY());
  return Math.max(x1, x2) > -7.50 && Math.min(x1, x2) < 11.50 && Math.max(y1, y2) > -9.50 && Math.min(y1, y2) < 4.50;
}).length;

const rfBotLines = allLines.filter((l) => {
  if (l.getState_Layer() !== 2) return false;
  const x1 = fromX(l.getState_StartX()), y1 = fromY(l.getState_StartY());
  const x2 = fromX(l.getState_EndX()), y2 = fromY(l.getState_EndY());
  return Math.min(x1, x2) < -8.50 && Math.max(y1, y2) > -11.40 && Math.min(y1, y2) < 6.40;
}).length;

// 5. Re-export PNG, Gerber, CPL, BOM
const files = [];
await eda.pcb_Document.zoomToBoardOutline();
await sleep(1800);
const img = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
if (img) files.push({ name: 'AIO_XIAO_TypeC_PCB.png', b64: await toB64(img) });

const gerber = await eda.pcb_ManufactureData.getGerberFile('AIO_XIAO_TypeC_Gerber');
if (gerber) files.push({ name: 'AIO_XIAO_TypeC_Gerber.zip', b64: await toB64(gerber) });

const pnp = await eda.pcb_ManufactureData.getPickAndPlaceFile('AIO_XIAO_TypeC_CPL', 'csv', 'mm');
if (pnp) files.push({ name: 'AIO_XIAO_TypeC_CPL.csv', b64: await toB64(pnp) });

const bom = await eda.pcb_ManufactureData.getBomFile('AIO_XIAO_TypeC_PCB_BOM', 'csv');
if (bom) files.push({ name: 'AIO_XIAO_TypeC_PCB_BOM.csv', b64: await toB64(bom) });

return {
  boardName: 'AIO_XIAO_TypeC',
  placedCount: comps.length,
  routeStatus,
  drcBool,
  drcDetail,
  ratlines,
  lineCount: allLines.length,
  viaCount: allVias.length,
  keepoutAudit: { badVias, badBotLines, rfBotLines },
  _files: files,
};
