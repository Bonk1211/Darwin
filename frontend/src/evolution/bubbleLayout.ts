/** Place compact output cards near their agents without covering one another. */
export function bubbleLayout<T extends { x: number; y: number }>(labels: T[], width: number, height: number) {
  const cardWidth = Math.min(156, width * .24);
  const gapX = (cardWidth + 12) / width * 100;
  const gapY = 132 / height * 100;
  const placed: T[] = [];
  for (const label of labels) {
    const candidates = [];
    for (let y = gapY; y <= 90; y += gapY)
      for (let x = gapX / 2; x <= 100 - gapX / 2; x += gapX)
        candidates.push({ ...label, x, y });
    candidates.sort((a, b) => Math.hypot((a.x - label.x) * width, (a.y - label.y) * height) -
      Math.hypot((b.x - label.x) * width, (b.y - label.y) * height));
    placed.push(candidates.find(p => placed.every(other => Math.abs(p.x - other.x) >= gapX - .01 ||
      Math.abs(p.y - other.y) >= gapY - .01)) ?? label);
  }
  return placed;
}
