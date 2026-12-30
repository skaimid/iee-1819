// Add 4th board AIO_XIAO_TypeC to existing project IEE-1819B-Replica
// without modifying the 3 existing verified boards, and inspect the XIAO 14P SMD device.

const PROJECT_UUID = '64379e0b7d334e5f8a7c69cd60ff3306';
const SYS_LIB = '0819f05c4eef4c71ace90d822a990e87';
const TARGET = 'AIO_XIAO_TypeC';

const sleep = (ms) => new Promise((res) => {
  if (!eda.sys_Timer.setTimeoutTimer('slp-' + Math.random().toString(36).slice(2), ms, res)) {
    setTimeout(res, ms);
  }
});

const curProj = await eda.dmt_Project.getCurrentProjectInfo().catch(() => null);
if (!curProj || curProj.uuid !== PROJECT_UUID) {
  await eda.dmt_Project.openProject(PROJECT_UUID);
  await eda.dmt_Project.waitForReady();
}

let allBoards = await eda.dmt_Board.getAllBoardsInfo();
let boardInfo = allBoards.find((b) => b.name === TARGET);
let status = 'existing';

if (!boardInfo) {
  status = 'created';
  const schUuid = await eda.dmt_Schematic.createSchematic();
  await eda.dmt_Project.waitForReady();
  const pcbUuid = await eda.dmt_Pcb.createPcb();
  await eda.dmt_Project.waitForReady();
  const rawName = await eda.dmt_Board.createBoard(schUuid, pcbUuid);
  await eda.dmt_Project.waitForReady();

  if (rawName && rawName !== TARGET) {
    await eda.dmt_Board.modifyBoardName(rawName, TARGET);
    await eda.dmt_Project.waitForReady();
  }

  const schInfo = await eda.dmt_Schematic.getSchematicInfo(schUuid);
  if (schInfo && schInfo.page && schInfo.page.length > 0) {
    const tabId = await eda.dmt_EditorControl.openDocument(schInfo.page[0].uuid);
    if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId);
    await eda.dmt_Schematic.modifySchematicName(schUuid, 'SCH_' + TARGET);
    await eda.dmt_Project.waitForReady();
  }

  const pcbTabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
  if (pcbTabId) await eda.dmt_EditorControl.waitForDocumentReady(pcbTabId);
  await eda.dmt_Pcb.modifyPcbName(pcbUuid, 'PCB_' + TARGET);
  await eda.dmt_Project.waitForReady();
  await sleep(300);

  allBoards = await eda.dmt_Board.getAllBoardsInfo();
  boardInfo = allBoards.find((b) => b.name === TARGET);
}

const allSch = await eda.dmt_Schematic.getAllSchematicsInfo();
const allPcb = await eda.dmt_Pcb.getAllPcbsInfo();

// Also inspect the XIAO-RA4M1 (C9900180491) device and 113991054 (C18212168) device metadata
const xiao14 = await eda.lib_Device.get('dad68f9ef615462d907a1894282117fd', SYS_LIB).catch((e) => ({ err: String(e) }));
const xiaoC3 = await eda.lib_Device.get('7aad61223aa5499e82505c9d14818573', SYS_LIB).catch((e) => ({ err: String(e) }));

return {
  status,
  boardInfo,
  boards: allBoards,
  schematics: allSch,
  pcbs: allPcb,
  xiao14,
  xiaoC3,
};
