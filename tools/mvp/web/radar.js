// 卡组雷达图：解析卡组 / 生成卡组 / 修改前后 共用同一渲染器。
// 纯内联 SVG（页面 CSP 只允许本地脚本，不用 canvas 或外部图表库）。
const RADAR_SIZE = 340, RADAR_CENTER = RADAR_SIZE / 2, RADAR_RADIUS = 92;

function radarPoint(index, count, value, max){
  const angle = -Math.PI / 2 + index * 2 * Math.PI / count;
  const radius = RADAR_RADIUS * value / max;
  return [RADAR_CENTER + radius * Math.cos(angle), RADAR_CENTER + radius * Math.sin(angle)];
}
function radarPolygon(svg, values, max, style){
  const points = values.map((value, index) => radarPoint(index, values.length, value, max).join(',')).join(' ');
  const node = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
  node.setAttribute('points', points);
  for (const [key, value] of Object.entries(style)) node.setAttribute(key, value);
  svg.append(node);
  return node;
}
function radarSvg(before, after){
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 ${RADAR_SIZE} ${RADAR_SIZE}`);
  svg.setAttribute('width', RADAR_SIZE); svg.setAttribute('height', RADAR_SIZE);
  svg.setAttribute('role', 'img');
  const count = after.axes.length, max = after.scale.max;
  svg.setAttribute('aria-label', `卡组雷达图：${after.axes.map(a => a.axis + a.score).join('、')}`);
  for (let ring = max; ring >= 1; ring--){
    radarPolygon(svg, new Array(count).fill(ring), max,
      {fill: ring % 2 ? '#12202a' : '#0e1a22', stroke: '#2d3e46', 'stroke-width': 1});
  }
  for (let index = 0; index < count; index++){
    const [x, y] = radarPoint(index, count, max, max);
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('x1', RADAR_CENTER); line.setAttribute('y1', RADAR_CENTER);
    line.setAttribute('x2', x); line.setAttribute('y2', y);
    line.setAttribute('stroke', '#2d3e46'); svg.append(line);
    const label = radarPoint(index, count, max + 0.55, max);
    const node = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    // 左侧标签用 start 锚并把左边缘压在 6px，长标签向右伸展；否则会被画布左边裁掉。
    const leftSide = label[0] <= RADAR_CENTER + 6;
    node.setAttribute('x', leftSide ? 6 : Math.min(RADAR_SIZE - 6, label[0]));
    node.setAttribute('y', label[1]);
    node.setAttribute('fill', '#d2dee2'); node.setAttribute('font-size', '10');
    node.setAttribute('text-anchor', label[0] > RADAR_CENTER + 6 ? 'end' : 'start');
    node.textContent = `${after.axes[index].axis} ${after.axes[index].score}`;
    svg.append(node);
  }
  if (before) radarPolygon(svg, before.axes.map(a => a.score), before.scale.max,
    {fill: 'rgba(143,169,173,.28)', stroke: '#8fa9ad', 'stroke-width': 2, 'stroke-dasharray': '5 4'});
  radarPolygon(svg, after.axes.map(a => a.score), max,
    {fill: 'rgba(224,193,138,.26)', stroke: '#e0c18a', 'stroke-width': 2});
  return svg;
}
function renderDeckRadar(root, radar, before, comparison){
  if (!radar || !radar.axes) return;
  const section = text('details', ''); section.className = 'deck-radar';
  const head = comparison && (comparison.risen.length || comparison.fallen.length)
    ? `上升 ${comparison.risen.join('、') || '无'}｜下降 ${comparison.fallen.join('、') || '无'}`
    : `共 ${radar.axes.length} 轴，最高 ${Math.max(...radar.axes.map(a => a.score))}/${radar.scale.max}`;
  section.append(text('summary', `卡组雷达图 · ${radar.label || '本卡组'} · ${head}`));
  section.append(radarSvg(before, radar));
  const board = text('p', '');
  board.append(text('span', `实线＝${radar.label || '当前'} `));
  if (before) board.append(text('span', `虚线＝${before.label} `));
  board.append(text('small', radar.scope));
  section.append(board);
  if (comparison){
    const rows = text('p', '');
    rows.append(text('strong', '逐轴前后：'));
    for (const row of comparison.axes) rows.append(text('span', `${row.axis} ${row.before}→${row.after}（${row.direction}）　`));
    section.append(rows, text('small', comparison.scope));
  }
  for (const axis of radar.axes){
    const item = text('details', '');
    item.append(text('summary', `${axis.axis}：${axis.score}/${radar.scale.max}（${axis.level}）`),
      text('p', `算法锚点：${axis.anchor}`),
      text('p', `依据：${(axis.contributions || []).join('、') || '未识别到相关牌'}`),
      text('p', `反例／失效条件：${axis.counterexample}`));
    section.append(item);
  }
  root.append(section);
}

// value_report 是三条链（解析／换卡／生成）共用的载荷，雷达图搭同一班车。
const radarAwareRenderValueReport = renderValueReport;
renderValueReport = function(root, report){
  radarAwareRenderValueReport(root, report);
  if (!report || !report.radar) return;
  renderDeckRadar(root, report.radar, report.radar_before || null, report.radar_comparison || null);
};
