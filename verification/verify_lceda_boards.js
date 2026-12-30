// Independent READ-ONLY LCEDA Pro Verification Script for IEE 1819-B Replica
// Owner: @pcb-verifier
// Audits ALL 3 boards (Backplane_Cascade, Master_ESP32C3_TypeC, AIO_ESP32C3_TypeC)
// in project IEE-1819B-Replica without modifying any project data.

const MIL_TO_MM = 0.0254;
const r3 = (v) => (typeof v === 'number' && Number.isFinite(v) ? Math.round(v * 1000) / 1000 : v);

function distMm(x1, y1, x2, y2) {
  return Math.hypot((x2 - x1) * MIL_TO_MM, (y2 - y1) * MIL_TO_MM);
}

// Compute bounding box of any polygon/path array returned by LCEDA MathPolygon
function extractPolyBBoxMm(poly) {
  if (!poly) return null;
  const raw = typeof poly.getSource === 'function' ? poly.getSource() : poly;
  const xs = [];
  const ys = [];
  function walk(arr) {
    if (!Array.isArray(arr)) return;
    let i = 0;
    while (i < arr.length) {
      const item = arr[i];
      if (Array.isArray(item)) {
        walk(item);
        i++;
      } else if (typeof item === 'string') {
        if (item === 'R' && typeof arr[i + 1] === 'number' && typeof arr[i + 2] === 'number' && typeof arr[i + 3] === 'number' && typeof arr[i + 4] === 'number') {
          const rx = arr[i + 1], ry = arr[i + 2], rw = arr[i + 3], rh = arr[i + 4];
          xs.push(rx, rx + rw);
          ys.push(ry, ry - rh, ry + rh);
          i += 5;
        } else if (item === 'C' && typeof arr[i + 1] === 'number' && typeof arr[i + 2] === 'number' && typeof arr[i + 3] === 'number') {
          const cx = arr[i + 1], cy = arr[i + 2], cr = arr[i + 3];
          xs.push(cx - cr, cx + cr);
          ys.push(cy - cr, cy + cr);
          i += 4;
        } else if ((item === 'ARC' || item === 'CARC') && typeof arr[i + 1] === 'number' && typeof arr[i + 2] === 'number') {
          // ARC: angle, endX, endY
          if (typeof arr[i + 3] === 'number') {
            xs.push(arr[i + 2]);
            ys.push(arr[i + 3]);
            i += 4;
          } else {
            i++;
          }
        } else {
          i++;
        }
      } else if (typeof item === 'number' && typeof arr[i + 1] === 'number') {
        xs.push(item);
        ys.push(arr[i + 1]);
        i += 2;
      } else {
        i++;
      }
    }
  }
  walk(raw);
  if (xs.length === 0) return { rawType: typeof raw, sample: JSON.stringify(raw).slice(0, 200) };
  const minX = Math.min(...xs) * MIL_TO_MM;
  const maxX = Math.max(...xs) * MIL_TO_MM;
  const minY = Math.min(...ys) * MIL_TO_MM;
  const maxY = Math.max(...ys) * MIL_TO_MM;
  return {
    minX: r3(minX), maxX: r3(maxX),
    minY: r3(minY), maxY: r3(maxY),
    width: r3(maxX - minX), height: r3(maxY - minY),
    cx: r3((minX + maxX) / 2), cy: r3((minY + maxY) / 2),
  };
}

function safeCall(obj, fn) {
  try {
    return typeof obj[fn] === 'function' ? obj[fn]() : undefined;
  } catch (e) {
    return undefined;
  }
}

const args = (__CLI__ && __CLI__.args) || {};
const targetBoard = args.board || null; // optional filter for single board

const projInfo = await eda.dmt_Project.getCurrentProjectInfo();
const boardsInfo = await eda.dmt_Board.getAllBoardsInfo();

const result = {
  projectUuid: projInfo.uuid,
  projectName: projInfo.friendlyName || projInfo.name,
  boardCount: boardsInfo.length,
  boards: {},
};

for (const b of boardsInfo) {
  const bName = b.name;
  if (targetBoard && bName !== targetBoard) continue;

  const schInfo = b.schematic;
  const pcbInfo = b.pcb;
  const boardReport = {
    boardName: bName,
    schematicUuid: schInfo ? schInfo.uuid : null,
    pcbUuid: pcbInfo ? pcbInfo.uuid : null,
    schematic: {},
    pcb: {},
  };

  // --- 1. SCHEMATIC AUDIT ---
  if (schInfo && schInfo.page && schInfo.page.length > 0) {
    const pageUuid = schInfo.page[0].uuid;
    const schTab = await eda.dmt_EditorControl.openDocument(pageUuid);
    await eda.dmt_EditorControl.waitForDocumentReady(schTab);
    await eda.sch_Document.waitForAllDocsConsistent();

    const drcVerbose = await eda.sch_Drc.check(true, false, true);
    const drcPassed = await eda.sch_Drc.check(true, false, false);
    const schComps = await eda.sch_PrimitiveComponent.getAll();

    const compList = [];
    for (const c of schComps) {
      const cType = safeCall(c, 'getState_ComponentType');
      const des = safeCall(c, 'getState_Designator');
      const addBom = safeCall(c, 'getState_AddIntoBom');
      if (!des && cType && cType !== 'part') continue;
      compList.push({
        designator: des || '',
        componentType: cType || '',
        name: safeCall(c, 'getState_Name') || '',
        supplierId: safeCall(c, 'getState_SupplierId') || '',
        manufacturerId: safeCall(c, 'getState_ManufacturerId') || '',
        manufacturer: safeCall(c, 'getState_Manufacturer') || '',
        addIntoBom: addBom,
        addIntoPcb: safeCall(c, 'getState_AddIntoPcb'),
        footprint: safeCall(c, 'getState_Footprint'),
      });
    }

    boardReport.schematic = {
      drcPassed,
      drcViolationCount: Array.isArray(drcVerbose) ? drcVerbose.length : -1,
      drcViolations: Array.isArray(drcVerbose) ? drcVerbose.slice(0, 50) : drcVerbose,
      componentCount: compList.length,
      components: compList,
    };
  }

  // --- 2. PCB AUDIT ---
  if (pcbInfo && pcbInfo.uuid) {
    const pcbTab = await eda.dmt_EditorControl.openDocument(pcbInfo.uuid);
    await eda.dmt_EditorControl.waitForDocumentReady(pcbTab);

    const drcPassed = await eda.pcb_Drc.check(true, false, false);
    let drcDetailed = null;
    try {
      drcDetailed = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
    } catch (e) {
      drcDetailed = { error: String(e) };
    }

    // Board outline polylines (layerId = 11)
    const outlinePolys = await eda.pcb_PrimitivePolyline.getAll(undefined, 11);
    const outlines = outlinePolys.map((p) => {
      const poly = safeCall(p, 'getState_Polygon');
      return {
        id: safeCall(p, 'getState_PrimitiveId'),
        layer: safeCall(p, 'getState_Layer'),
        bboxMm: extractPolyBBoxMm(poly),
      };
    });

    // Determine board center from first outline
    let boardCenterX = 0;
    let boardCenterY = 0;
    let boardWidthMm = 0;
    let boardHeightMm = 0;
    if (outlines.length > 0 && outlines[0].bboxMm && typeof outlines[0].bboxMm.width === 'number') {
      boardCenterX = outlines[0].bboxMm.cx;
      boardCenterY = outlines[0].bboxMm.cy;
      boardWidthMm = outlines[0].bboxMm.width;
      boardHeightMm = outlines[0].bboxMm.height;
    }

    // All PCB components
    const pcbComps = await eda.pcb_PrimitiveComponent.getAll();
    const comps = [];
    for (const c of pcbComps) {
      const xMm = safeCall(c, 'getState_X') * MIL_TO_MM;
      const yMm = safeCall(c, 'getState_Y') * MIL_TO_MM;
      const pads = safeCall(c, 'getState_Pads');
      comps.push({
        id: safeCall(c, 'getState_PrimitiveId'),
        designator: safeCall(c, 'getState_Designator') || '',
        name: safeCall(c, 'getState_Name') || '',
        layer: safeCall(c, 'getState_Layer'),
        xAbsMm: r3(xMm),
        yAbsMm: r3(yMm),
        xRelMm: r3(xMm - boardCenterX),
        yRelMm: r3(yMm - boardCenterY),
        rotation: safeCall(c, 'getState_Rotation'),
        supplierId: safeCall(c, 'getState_SupplierId') || '',
        manufacturerId: safeCall(c, 'getState_ManufacturerId') || '',
        footprint: safeCall(c, 'getState_Footprint'),
        padCount: Array.isArray(pads) ? pads.length : null,
      });
    }

    // Standalone Pads (e.g. M2 mounting holes!)
    const allPads = await eda.pcb_PrimitivePad.getAll();
    const standalonePads = allPads.map((p) => {
      const xMm = safeCall(p, 'getState_X') * MIL_TO_MM;
      const yMm = safeCall(p, 'getState_Y') * MIL_TO_MM;
      return {
        id: safeCall(p, 'getState_PrimitiveId'),
        padNumber: safeCall(p, 'getState_PadNumber'),
        layer: safeCall(p, 'getState_Layer'),
        net: safeCall(p, 'getState_Net'),
        xAbsMm: r3(xMm),
        yAbsMm: r3(yMm),
        xRelMm: r3(xMm - boardCenterX),
        yRelMm: r3(yMm - boardCenterY),
        hole: safeCall(p, 'getState_Hole'),
        pad: safeCall(p, 'getState_Pad'),
        metallization: safeCall(p, 'getState_Metallization'),
        padType: safeCall(p, 'getState_PadType'),
      };
    });

    // All traces (lines + arcs)
    const allLines = await eda.pcb_PrimitiveLine.getAll();
    const allArcs = await eda.pcb_PrimitiveArc.getAll();
    const allVias = await eda.pcb_PrimitiveVia.getAll();
    const allPours = await eda.pcb_PrimitivePour.getAll();
    const allRegions = await eda.pcb_PrimitiveRegion.getAll();

    // Net lengths & differential pairs
    const allNetNames = await eda.pcb_Net.getAllNetsName();
    let diffPairs = [];
    try {
      diffPairs = await eda.pcb_Drc.getAllDifferentialPairs();
    } catch (e) {}

    // Compute per-net trace metrics for USB nets and critical nets
    const usbNets = (allNetNames || []).filter((n) => /USB|DP|DN|D\+|D-|CC1|CC2|REXT|\+5V|\+3V3|OE_N|SPI_/i.test(n));
    const netMetrics = {};
    for (const net of usbNets) {
      let apiLenMil = null;
      try {
        apiLenMil = await eda.pcb_Net.getNetLength(net);
      } catch (e) {}
      const segs = allLines.filter((l) => safeCall(l, 'getState_Net') === net);
      const arcs = allArcs.filter((a) => safeCall(a, 'getState_Net') === net);
      const vias = allVias.filter((v) => safeCall(v, 'getState_Net') === net);
      let manualLenMm = 0;
      const widthsMm = new Set();
      const layers = new Set();
      const segCoords = [];
      for (const l of segs) {
        const sx = safeCall(l, 'getState_StartX') * MIL_TO_MM;
        const sy = safeCall(l, 'getState_StartY') * MIL_TO_MM;
        const ex = safeCall(l, 'getState_EndX') * MIL_TO_MM;
        const ey = safeCall(l, 'getState_EndY') * MIL_TO_MM;
        const w = safeCall(l, 'getState_LineWidth') * MIL_TO_MM;
        const lay = safeCall(l, 'getState_Layer');
        manualLenMm += Math.hypot(ex - sx, ey - sy);
        widthsMm.add(r3(w));
        layers.add(lay);
        segCoords.push({
          layer: lay,
          wMm: r3(w),
          x1: r3(sx - boardCenterX), y1: r3(sy - boardCenterY),
          x2: r3(ex - boardCenterX), y2: r3(ey - boardCenterY),
        });
      }
      netMetrics[net] = {
        apiLengthMm: typeof apiLenMil === 'number' ? r3(apiLenMil * MIL_TO_MM) : null,
        manualLineLenMm: r3(manualLenMm),
        lineCount: segs.length,
        arcCount: arcs.length,
        viaCount: vias.length,
        widthsMm: Array.from(widthsMm),
        layers: Array.from(layers),
        segments: segCoords,
      };
    }

    // Check copper pours & keepout regions
    const pours = allPours.map((p) => ({
      id: safeCall(p, 'getState_PrimitiveId'),
      net: safeCall(p, 'getState_Net'),
      layer: safeCall(p, 'getState_Layer'),
      name: safeCall(p, 'getState_PourName'),
      bboxMm: extractPolyBBoxMm(safeCall(p, 'getState_ComplexPolygon')),
    }));

    const regions = allRegions.map((rg) => ({
      id: safeCall(rg, 'getState_PrimitiveId'),
      layer: safeCall(rg, 'getState_Layer'),
      name: safeCall(rg, 'getState_RegionName'),
      ruleType: safeCall(rg, 'getState_RuleType'),
      bboxMm: extractPolyBBoxMm(safeCall(rg, 'getState_ComplexPolygon')),
    }));

    // Antenna keepout audit if U1 is ESP32-C3-MINI-1-N4
    const esp32 = comps.find((c) => c.supplierId === 'C2838502' || /ESP32-C3-MINI/i.test(c.name));
    let antennaAudit = null;
    if (esp32) {
      // LCEDA Bottom-layer (layerId=2) mirror flips across X axis (y -> -y) before rotation,
      // so rot=180 on Bottom keeps +Y_local pointing toward +Y_board.
      // Verify directly from U1's actual GND perimeter pins 50 & 53 (at the antenna edge):
      // on Top rot=0, antenna extends +Y from U1 origin; on Bottom rot=180, antenna also extends +Y from U1 origin.
      const rad = ((esp32.rotation || 0) * Math.PI) / 180;
      const cosR = Math.cos(rad);
      const sinR = Math.sin(rad);
      const mirrorY = esp32.layer === 2 ? -1 : 1;
      const cornersLocal = [
        [-6.6, 5.2],
        [6.6, 5.2],
        [6.6, 11.2],
        [-6.6, 11.2],
      ];
      const cornersRel = cornersLocal.map(([lx, ly]) => {
        const my = ly * mirrorY;
        const rx = lx * cosR - my * sinR + esp32.xRelMm;
        const ry = lx * sinR + my * cosR + esp32.yRelMm;
        return [r3(rx), r3(ry)];
      });
      const axMin = Math.min(...cornersRel.map((c) => c[0]));
      const axMax = Math.max(...cornersRel.map((c) => c[0]));
      const ayMin = Math.min(...cornersRel.map((c) => c[1]));
      const ayMax = Math.max(...cornersRel.map((c) => c[1]));

      const linesInAntenna = [];
      for (const l of allLines) {
        const x1 = safeCall(l, 'getState_StartX') * MIL_TO_MM - boardCenterX;
        const y1 = safeCall(l, 'getState_StartY') * MIL_TO_MM - boardCenterY;
        const x2 = safeCall(l, 'getState_EndX') * MIL_TO_MM - boardCenterX;
        const y2 = safeCall(l, 'getState_EndY') * MIL_TO_MM - boardCenterY;
        const lMinX = Math.min(x1, x2), lMaxX = Math.max(x1, x2);
        const lMinY = Math.min(y1, y2), lMaxY = Math.max(y1, y2);
        if (lMaxX >= axMin && lMinX <= axMax && lMaxY >= ayMin && lMinY <= ayMax) {
          linesInAntenna.push({
            net: safeCall(l, 'getState_Net'),
            layer: safeCall(l, 'getState_Layer'),
            x1: r3(x1), y1: r3(y1), x2: r3(x2), y2: r3(y2),
          });
        }
      }
      const viasInAntenna = [];
      for (const v of allVias) {
        const vx = safeCall(v, 'getState_X') * MIL_TO_MM - boardCenterX;
        const vy = safeCall(v, 'getState_Y') * MIL_TO_MM - boardCenterY;
        if (vx >= axMin && vx <= axMax && vy >= ayMin && vy <= ayMax) {
          viasInAntenna.push({
            net: safeCall(v, 'getState_Net'),
            x: r3(vx), y: r3(vy),
          });
        }
      }
      const compsInAntenna = comps.filter((c) => {
        if (c.designator === esp32.designator) return false;
        return c.xRelMm >= axMin - 1.0 && c.xRelMm <= axMax + 1.0 && c.yRelMm >= ayMin - 1.0 && c.yRelMm <= ayMax + 1.0;
      });
      antennaAudit = {
        esp32: { designator: esp32.designator, layer: esp32.layer, xRelMm: esp32.xRelMm, yRelMm: esp32.yRelMm, rotation: esp32.rotation },
        keepoutBoxRelMm: { minX: r3(axMin), maxX: r3(axMax), minY: r3(ayMin), maxY: r3(ayMax) },
        linesInKeepout: linesInAntenna,
        viasInKeepout: viasInAntenna,
        compsNearKeepout: compsInAntenna.map((c) => ({ designator: c.designator, layer: c.layer, xRelMm: c.xRelMm, yRelMm: c.yRelMm })),
      };
    }

    // XIAO Castellated SMD & RF Keepout Audit (Board 4: AIO_XIAO_TypeC)
    let xiaoAudit = null;
    if (/XIAO/i.test(bName) || /XIAO/i.test((schInfo && schInfo.name) || '') || /XIAO/i.test((pcbInfo && pcbInfo.name) || '')) {
      const xiaoComp = comps.find((c) => c.designator === 'U1');
      // Helper: segment-vs-AABB intersection check
      function segIntersectsBox(x1, y1, x2, y2, minX, maxX, minY, maxY) {
        const eps = 1e-4;
        if (Math.max(x1, x2) < minX + eps || Math.min(x1, x2) > maxX - eps ||
            Math.max(y1, y2) < minY + eps || Math.min(y1, y2) > maxY - eps) return false;
        // Sample 20 points along segment for exact interior hit
        for (let k = 0; k <= 20; k++) {
          const t = k / 20;
          const px = x1 + (x2 - x1) * t;
          const py = y1 + (y2 - y1) * t;
          if (px > minX + eps && px < maxX - eps && py > minY + eps && py < maxY - eps) return true;
        }
        return false;
      }

      // 1) Strict B.Cu keepout under XIAO: X in [-7.50, +11.50], Y in [-9.50, +4.50]
      const bMinX = -7.5, bMaxX = 11.5, bMinY = -9.5, bMaxY = 4.5;
      const botLinesInXiaoKeepout = [];
      for (const l of allLines) {
        if (safeCall(l, 'getState_Layer') !== 2) continue;
        const x1 = safeCall(l, 'getState_StartX') * MIL_TO_MM - boardCenterX;
        const y1 = safeCall(l, 'getState_StartY') * MIL_TO_MM - boardCenterY;
        const x2 = safeCall(l, 'getState_EndX') * MIL_TO_MM - boardCenterX;
        const y2 = safeCall(l, 'getState_EndY') * MIL_TO_MM - boardCenterY;
        if (segIntersectsBox(x1, y1, x2, y2, bMinX, bMaxX, bMinY, bMaxY)) {
          botLinesInXiaoKeepout.push({ net: safeCall(l, 'getState_Net'), x1: r3(x1), y1: r3(y1), x2: r3(x2), y2: r3(y2) });
        }
      }
      const viasInXiaoKeepout = [];
      for (const v of allVias) {
        const vx = safeCall(v, 'getState_X') * MIL_TO_MM - boardCenterX;
        const vy = safeCall(v, 'getState_Y') * MIL_TO_MM - boardCenterY;
        if (vx > bMinX && vx < bMaxX && vy > bMinY && vy < bMaxY) {
          viasInXiaoKeepout.push({ net: safeCall(v, 'getState_Net'), x: r3(vx), y: r3(vy) });
        }
      }
      const botPadsInXiaoKeepout = standalonePads.filter((p) =>
        (p.layer === 2 || p.layer === 12) &&
        p.xRelMm > bMinX && p.xRelMm < bMaxX && p.yRelMm > bMinY && p.yRelMm < bMaxY
      );

      // 2) Left -X RF/IPEX clearance zone: X in [-12.50, -8.50], Y in [-11.40, +6.40]
      const rfMinX = -12.5, rfMaxX = -8.5, rfMinY = -11.4, rfMaxY = 6.4;
      const botLinesInRfKeepout = [];
      const topLinesInRfKeepout = [];
      for (const l of allLines) {
        const lay = safeCall(l, 'getState_Layer');
        const x1 = safeCall(l, 'getState_StartX') * MIL_TO_MM - boardCenterX;
        const y1 = safeCall(l, 'getState_StartY') * MIL_TO_MM - boardCenterY;
        const x2 = safeCall(l, 'getState_EndX') * MIL_TO_MM - boardCenterX;
        const y2 = safeCall(l, 'getState_EndY') * MIL_TO_MM - boardCenterY;
        if (segIntersectsBox(x1, y1, x2, y2, rfMinX, rfMaxX, rfMinY, rfMaxY)) {
          const item = { net: safeCall(l, 'getState_Net'), layer: lay, x1: r3(x1), y1: r3(y1), x2: r3(x2), y2: r3(y2) };
          if (lay === 2) botLinesInRfKeepout.push(item);
          else if (lay === 1) topLinesInRfKeepout.push(item);
        }
      }
      const viasInRfKeepout = [];
      for (const v of allVias) {
        const vx = safeCall(v, 'getState_X') * MIL_TO_MM - boardCenterX;
        const vy = safeCall(v, 'getState_Y') * MIL_TO_MM - boardCenterY;
        if (vx > rfMinX && vx < rfMaxX && vy > rfMinY && vy < rfMaxY) {
          viasInRfKeepout.push({ net: safeCall(v, 'getState_Net'), x: r3(vx), y: r3(vy) });
        }
      }

      // Extract U1's exact pads directly via getAllPinsByPrimitiveId if available
      let u1Pins = [];
      if (xiaoComp && xiaoComp.id) {
        try {
          const rawPins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(xiaoComp.id);
          u1Pins = (rawPins || []).map((p) => ({
            padNumber: safeCall(p, 'getState_PadNumber'),
            net: safeCall(p, 'getState_Net'),
            layer: safeCall(p, 'getState_Layer'),
            xRelMm: r3(safeCall(p, 'getState_X') * MIL_TO_MM - boardCenterX),
            yRelMm: r3(safeCall(p, 'getState_Y') * MIL_TO_MM - boardCenterY),
            pad: safeCall(p, 'getState_Pad'),
          }));
        } catch (e) {}
      }

      xiaoAudit = {
        xiaoComp,
        u1PinCount: u1Pins.length,
        u1Pins,
        bCuKeepoutBoxMm: { minX: bMinX, maxX: bMaxX, minY: bMinY, maxY: bMaxY },
        botLinesInXiaoKeepout,
        viasInXiaoKeepout,
        botPadsInXiaoKeepout,
        rfKeepoutBoxMm: { minX: rfMinX, maxX: rfMaxX, minY: rfMinY, maxY: rfMaxY },
        botLinesInRfKeepout,
        topLinesInRfKeepout,
        viasInRfKeepout,
      };
    }

    // Summarize DRC detailed errors cleanly
    let drcSummary = null;
    if (drcDetailed && typeof drcDetailed === 'object') {
      const items = drcDetailed.items || drcDetailed.errors || drcDetailed.violations || drcDetailed.list || null;
      const groups = drcDetailed.groups || null;
      const keys = Object.keys(drcDetailed);
      drcSummary = {
        keys,
        passed: drcDetailed.passed,
        totalCount: drcDetailed.totalCount ?? drcDetailed.count ?? (Array.isArray(items) ? items.length : null),
        errorCount: drcDetailed.errorCount,
        warningCount: drcDetailed.warningCount,
        groups: Array.isArray(groups)
          ? groups.map((g) => ({
              name: g.name || g.ruleName || g.type,
              count: g.count ?? (Array.isArray(g.items) ? g.items.length : null),
              sample: Array.isArray(g.items) ? g.items.slice(0, 3) : undefined,
            }))
          : groups,
        sampleItems: Array.isArray(items) ? items.slice(0, 30) : undefined,
        rawSnippet: !items && !groups ? JSON.stringify(drcDetailed).slice(0, 1500) : undefined,
      };
    }

    boardReport.pcb = {
      drcPassed,
      drcSummary,
      boardOutline: {
        count: outlines.length,
        widthMm: boardWidthMm,
        heightMm: boardHeightMm,
        centerAbsMm: { x: boardCenterX, y: boardCenterY },
        outlines,
      },
      componentCount: comps.length,
      components: comps,
      standalonePads,
      counts: {
        lines: allLines.length,
        arcs: allArcs.length,
        vias: allVias.length,
        pours: allPours.length,
        regions: allRegions.length,
        nets: (allNetNames || []).length,
      },
      pours,
      regions,
      diffPairs,
      usbAndCriticalNetMetrics: netMetrics,
      antennaAudit,
      xiaoAudit,
    };
  }

  result.boards[bName] = boardReport;
}

return result;
