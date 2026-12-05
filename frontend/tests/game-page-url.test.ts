import assert from 'node:assert/strict';
import test from 'node:test';
import { gamePageUrl } from '../monitor/gamePageUrl.ts';

test('the dashboard opens its paired local game with the same session', () => {
  for (const [monitor, game] of [[5174, 5173], [5176, 5175]]) {
    assert.equal(gamePageUrl(`http://localhost:${monitor}/?session=s_test&sample=active`, undefined, true),
      `http://localhost:${game}/?session=s_test`);
  }
});

test('the game link preserves replay context and supports separate deployments', () => {
  assert.equal(gamePageUrl('https://monitor.example/?session=replay&original=first', 'https://game.example/play/'),
    'https://game.example/play/?session=replay&original=first');
  assert.equal(gamePageUrl('https://example.org/dashboard/'), 'https://example.org/');
});
