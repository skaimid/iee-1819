// Clear the final 2 Hole<->Hole violations on AIO_ESP32C3_TypeC (vias next to J1.1/J1.4 shell holes),
// rebuild pours, save, verify drcBool===true & ratlines===0, and re-export all 4 manufacturing artifacts!
const MM = 1000 / 25.4;
const CX = 2000, CY = 2000;
const toX = (mm) => Math.round((CX + mm * MM) * 1000) / 1000;
const toY = (mm) => Math.round((CY + mm * MM) * 1000) / 1000;
const fromX = (mil) => Math.round(((mil - CX) / MM) * 1000) / 1000;
const fromY = (mil) => Math.round(((mil - CY) / MM) * 1000) / 1000;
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

const pcbUuid = '8c21de579ce228ed';
const pcbTabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
if (pcbTabId) await eda.dmt_EditorControl.waitForDocumentReady(pcbTabId);
await sleep(300);

const badIds = new Set(['76f1fe817ecf451d', 'b1e6f83b570d2aba']);
const vias = await eda.pcb_PrimitiveVia.getAll();
const inspected = [];
const delIds = [];
for (const v of vias) {
  const id = v.getState_PrimitiveId();
  if (badIds.has(id)) {
    const net = v.getState_Net();
    const x = fromX(v.getState_X()), y = fromY(v.getState_Y());
    inspected.push({ id, net, x, y });
    if (net === 'GND') {
      delIds.push(id);
    }
  }
}
if (delIds.length > 0) {
  await eda.pcb_PrimitiveVia.delete(delIds);
}

await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer([1, 2]).catch(() => {});
await sleep(800);
await eda.pcb_Document.save();
await sleep(500);

const drcBool = await eda.pcb_Drc.check(true, false, false);
const drcDetail = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const ratlines = await eda.pcb_Document.getRatlines().catch(() => null);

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

const files = [];
await eda.pcb_Document.zoomToBoardOutline();
await sleep(400);
const img = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(pcbTabId);
if (img) files.push({ name: 'AIO_ESP32C3_TypeC_PCB.png', b64: await toB64(img) });
const gerber = await eda.pcb_ManufactureData.getGerberFile('AIO_ESP32C3_TypeC_Gerber');
if (gerber) files.push({ name: 'AIO_ESP32C3_TypeC_Gerber.zip', b64: await toB64(gerber) });
const pnp = await eda.pcb_ManufactureData.getPickAndPlaceFile('AIO_ESP32C3_TypeC_CPL', 'csv', 'mm');
if (pnp) files.push({ name: 'AIO_ESP32C3_TypeC_CPL.csv', b64: await toB64(pnp) });
const bom = await eda.pcb_ManufactureData.getBomFile('AIO_ESP32C3_TypeC_PCB_BOM', 'csv');
if (bom) files.push({ name: 'AIO_ESP32C3_TypeC_PCB_BOM.csv', b64: await toB64(bom) });

return {
  boardName: 'AIO_ESP32C3_TypeC',
  inspected,
  deletedViaIds: delIds,
  lineCount: allLines.length,
  drcBool,
  drcDetail,
  ratlines,
  netLengthsMm,
  _files: files,
};
