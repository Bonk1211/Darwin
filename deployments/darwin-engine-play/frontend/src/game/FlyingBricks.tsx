import { useFrame } from '@react-three/fiber';
import { useLayoutEffect, useRef, type ReactNode } from 'react';
import type { Group } from 'three';
import { createBrickFlight } from './brickFlight';
import { Part } from './SceneArt';
import type { Vec3 } from './local/types';

export function FlyingAssembly({ active, replay = false, children }: {
  active: boolean; replay?: boolean; children: ReactNode;
}) {
  const group = useRef<Group>(null);
  const flight = useRef<ReturnType<typeof createBrickFlight> | null>(null);
  const reduced = useRef(false);
  const initial = useRef({ active, replay });
  useLayoutEffect(() => {
    const query = matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => { reduced.current = query.matches; };
    update(); query.addEventListener('change', update);
    flight.current = createBrickFlight(group.current!, initial.current.active, initial.current.replay);
    flight.current.update(0, initial.current.active, reduced.current);
    return () => { query.removeEventListener('change', update); flight.current?.restore(); flight.current = null; };
  }, []);
  useFrame((_, delta) => flight.current?.update(delta, active, reduced.current, document.hidden));
  return <group ref={group} name="flying-brick-assembly">{children}</group>;
}

export function PlanningBricks({ position }: { position: Vec3 }) {
  const anchor = useRef(position);
  return <group position={anchor.current} name="planning-bricks">
    <FlyingAssembly active={false}>
      {Array.from({ length: 12 }, (_, i) => <Part key={i} tint={i % 3 === 0 ? 'gold' : i % 2 ? 'chalk' : 'stone'}
        at={[(i % 4 - 1.5) * .6, .5, (Math.floor(i / 4) - 1) * .5]} size={[.6, .3, .4]} />)}
    </FlyingAssembly>
  </group>;
}
