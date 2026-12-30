// Ensure project IEE-1819B-Replica has EXACTLY 3 cleanly bound & named boards:
//   Backplane_Cascade, Master_ESP32C3_TypeC, AIO_ESP32C3_TypeC
const sleep = (ms) => new Promise((res) => {
  if (!eda.sys_Timer.setTimeoutTimer('slp-' + Math.random().toString(36).slice(2), ms, res)) setTimeout(res, ms);
});

const proj = await eda.dmt_Project.getCurrentProjectInfo();
if (!proj || proj.friendlyName !== 'IEE-1819B-Replica') {
  throw new Error('Expected IEE-1819B-Replica to be open, got: ' + proj?.friendlyName);
}

// 1. Delete default empty Board1 (Schematic1_1 + PCB1) if present
let boards = await eda.dmt_Board.getAllBoardsInfo();
for (const b of boards) {
  if (b.schematic?.name === 'Schematic1_1' || b.pcb?.name === 'PCB1') {
    await eda.dmt_Board.deleteBoard(b.name);
    await eda.dmt_Project.waitForReady();
    await sleep(500);
    // Also delete orphaned schematic & pcb if they remain
    if (b.schematic?.uuid) await eda.dmt_Schematic.deleteSchematic(b.schematic.uuid).catch(() => {});
    if (b.pcb?.uuid) await eda.dmt_Pcb.deletePcb(b.pcb.uuid).catch(() => {});
    await eda.dmt_Project.waitForReady();
    await sleep(500);
  }
}

// 2. Ensure Master_ESP32C3_TypeC has a board binding its SCH and PCB
boards = await eda.dmt_Board.getAllBoardsInfo();
const allSch = await eda.dmt_Schematic.getAllSchematicsInfo();
const allPcb = await eda.dmt_Pcb.getAllPcbsInfo();

const hasMasterBoard = boards.some(b => b.schematic?.name === 'SCH_Master_ESP32C3_TypeC');
if (!hasMasterBoard) {
  const mSch = allSch.find(s => s.name === 'SCH_Master_ESP32C3_TypeC');
  const mPcb = allPcb.find(p => p.name === 'PCB_Master_ESP32C3_TypeC');
  if (!mSch || !mPcb) throw new Error('Missing Master SCH or PCB');
  await eda.dmt_Board.createBoard(mSch.uuid, mPcb.uuid);
  await eda.dmt_Project.waitForReady();
  await sleep(600);
}

// 3. Rename each board to match its schematic/PCB
const renameTargets = [
  { schName: 'SCH_Backplane_Cascade', target: 'Backplane_Cascade' },
  { schName: 'SCH_Master_ESP32C3_TypeC', target: 'Master_ESP32C3_TypeC' },
  { schName: 'SCH_AIO_ESP32C3_TypeC', target: 'AIO_ESP32C3_TypeC' },
];

for (const rt of renameTargets) {
  boards = await eda.dmt_Board.getAllBoardsInfo();
  const b = boards.find(x => x.schematic?.name === rt.schName);
  if (b && b.name !== rt.target) {
    const ok = await eda.dmt_Board.modifyBoardName(b.name, rt.target);
    await eda.dmt_Project.waitForReady();
    await sleep(600);
  }
}

await eda.dmt_Project.waitForReady();
const finalBoards = await eda.dmt_Board.getAllBoardsInfo();
const meta = {
  projectUuid: proj.uuid,
  friendlyName: proj.friendlyName,
  boards: {}
};
for (const b of finalBoards) {
  meta.boards[b.name] = {
    boardName: b.name,
    boardUuid: b.uuid,
    schematicName: b.schematic?.name,
    schematicUuid: b.schematic?.uuid,
    pageName: b.schematic?.page?.[0]?.name,
    pageUuid: b.schematic?.page?.[0]?.uuid,
    pcbName: b.pcb?.name,
    pcbUuid: b.pcb?.uuid
  };
}
return meta;
