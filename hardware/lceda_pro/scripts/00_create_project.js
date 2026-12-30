// Create the native LCEDA Pro project "IEE-1819B-Replica" with 3 boards:
//   1. Backplane_Cascade
//   2. Master_ESP32C3_TypeC
//   3. AIO_ESP32C3_TypeC
// Run via: LCEDA-Pro invoke --session <SESSION_ID> --code-file 00_create_project.js --timeout 120000

const sleep = (ms) => new Promise((res) => {
  if (!eda.sys_Timer.setTimeoutTimer('slp-' + Math.random().toString(36).slice(2), ms, res)) {
    setTimeout(res, ms);
  }
});

// Check if a project named IEE-1819B-Replica already exists so we don't duplicate unnecessarily
const existingUuids = await eda.dmt_Project.getAllProjectsUuid();
let existingProj = null;
for (const u of existingUuids) {
  const info = await eda.dmt_Project.getProjectInfo(u);
  if (info && info.friendlyName === 'IEE-1819B-Replica') {
    existingProj = info;
    break;
  }
}

let projectUuid;
if (existingProj) {
  projectUuid = existingProj.uuid;
  await eda.dmt_Project.openProject(projectUuid);
  await eda.dmt_Project.waitForReady();
} else {
  projectUuid = await eda.dmt_Project.createProject(
    'IEE-1819B-Replica',
    'iee-1819b-replica-' + Date.now().toString(36),
    undefined,
    undefined,
    'IEE 1819-B Modern Rear-Projection Display Replica: Backplane_Cascade (25x38mm), Master_ESP32C3_TypeC (72x32mm), and AIO_ESP32C3_TypeC (25x38mm)'
  );
  if (!projectUuid) throw new Error('Failed to create LCEDA Pro project');
  await eda.dmt_Project.openProject(projectUuid);
  await eda.dmt_Project.waitForReady();
}

const targetBoards = [
  'Backplane_Cascade',
  'Master_ESP32C3_TypeC',
  'AIO_ESP32C3_TypeC'
];

let existingBoards = await eda.dmt_Board.getAllBoardsInfo();
const boardMap = {};
for (const b of existingBoards) {
  boardMap[b.name] = b;
}

const created = [];
for (const bName of targetBoards) {
  if (boardMap[bName]) {
    created.push({ name: bName, status: 'existing', info: boardMap[bName] });
    continue;
  }
  const schUuid = await eda.dmt_Schematic.createSchematic();
  await eda.dmt_Project.waitForReady();
  const pcbUuid = await eda.dmt_Pcb.createPcb();
  await eda.dmt_Project.waitForReady();
  const rawBoardName = await eda.dmt_Board.createBoard(schUuid, pcbUuid);
  await eda.dmt_Project.waitForReady();

  // Rename board
  if (rawBoardName && rawBoardName !== bName) {
    await eda.dmt_Board.modifyBoardName(rawBoardName, bName);
    await eda.dmt_Project.waitForReady();
  }

  // Open schematic page and rename schematic
  const schInfo = await eda.dmt_Schematic.getSchematicInfo(schUuid);
  if (schInfo && schInfo.page && schInfo.page.length > 0) {
    const tabId = await eda.dmt_EditorControl.openDocument(schInfo.page[0].uuid);
    if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId);
    await eda.dmt_Schematic.modifySchematicName(schUuid, 'SCH_' + bName);
    await eda.dmt_Project.waitForReady();
  }

  // Open PCB and rename PCB
  const pcbTabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
  if (pcbTabId) await eda.dmt_EditorControl.waitForDocumentReady(pcbTabId);
  await eda.dmt_Pcb.modifyPcbName(pcbUuid, 'PCB_' + bName);
  await eda.dmt_Project.waitForReady();

  await sleep(300);
  created.push({ name: bName, status: 'created', schUuid, pcbUuid });
}

await eda.dmt_Project.waitForReady();
const projInfo = await eda.dmt_Project.getCurrentProjectInfo();
const allBoards = await eda.dmt_Board.getAllBoardsInfo();
const allSch = await eda.dmt_Schematic.getAllSchematicsInfo();
const allPcb = await eda.dmt_Pcb.getAllPcbsInfo();

return {
  projectUuid,
  friendlyName: projInfo?.friendlyName,
  created,
  boards: allBoards,
  schematics: allSch,
  pcbs: allPcb
};
