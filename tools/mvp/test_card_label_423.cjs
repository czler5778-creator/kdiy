// ITEM-0066：关键牌渲染（cardLabel）三种输入形状的 node 层测试。
// 直接从 web/understanding.js 抽取真实函数源码执行（不复制实现），断言：
//   字符串 / 卡对象 {card_id,name,effect} / review 形状 {card_id,...} 都取到名称，且不出现 [object Object]。
const fs = require('fs');
const path = require('path');

const source = fs.readFileSync(path.join(__dirname, 'web', 'understanding.js'), 'utf8');
const match = source.match(/function cardLabel\(entry\)\{[\s\S]*?\n\}/);
if (!match) {
  console.error('FAIL: 未找到 cardLabel 函数（源码结构变了，测试需要更新）');
  process.exit(1);
}
const cardLabel = new Function('return (' + match[0] + ')')();

const cases = [
  ['program-chain 字符串', '狼群战术×2', '狼群战术×2'],
  ['卡对象（AI 链）', { card_id: 'wolfpack', name: '狼群战术', effect: '返回手牌' }, '狼群战术'],
  ['卡对象带张数', { card_id: 'wolfpack', name: '狼群战术', count: 2 }, '狼群战术×2'],
  ['review 形状', { card_id: 'wolfpack', name: '狼群战术', role: 'main' }, '狼群战术'],
  ['只有 card_id', { card_id: 'wolfpack' }, 'wolfpack'],
  ['空值', null, ''],
];
let failed = 0;
for (const [name, input, expected] of cases) {
  const actual = cardLabel(input);
  const ok = actual === expected && !String(actual).includes('[object Object]');
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}: ${JSON.stringify(actual)}`);
  if (!ok) failed += 1;
}
if (failed) {
  console.error(`${failed} 个用例失败`);
  process.exit(1);
}
console.log(`PASS: ${cases.length} 个输入形状全部取到名称，未出现 [object Object]`);
