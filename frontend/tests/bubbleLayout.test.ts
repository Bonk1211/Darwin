import assert from 'node:assert/strict';
import test from 'node:test';
import { bubbleLayout } from '../src/evolution/bubbleLayout.ts';

test('five clustered agent bubbles fit without overlap on desktop and tablet', () => {
  for (const width of [620, 932, 1400]) {
    const labels = bubbleLayout(Array.from({ length: 5 }, (_, id) => ({ id, x: 50, y: 40 })), width, 480);
    assert.equal(new Set(labels.map(p => p.id)).size, 5);
    for (const [i, p] of labels.entries()) {
      assert.ok(p.x > 0 && p.x < 100 && p.y >= 25 && p.y <= 90);
      for (const q of labels.slice(i + 1)) assert.ok(Math.abs(p.x - q.x) * width / 100 >= Math.min(156, width * .24) + 11 || Math.abs(p.y - q.y) * 480 / 100 >= 131);
    }
  }
});
