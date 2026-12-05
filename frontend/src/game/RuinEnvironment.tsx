import { memo, useLayoutEffect, useMemo, useRef } from 'react';
import { Object3D, type InstancedMesh } from 'three';
import { Part, useSceneArt, type Art, type Material } from './SceneArt';
import { VisualOccluder } from './VisualOccluder';
import { SCENARIO } from './local/scenario';
import type { Vec3 } from './local/types';
const { rules } = SCENARIO;
const noRaycast = () => {};

function Arch({ at, span, height = 1.72, turn = 0 }: {
  at: Vec3; span: number; height?: number; turn?: number;
}) {
  const radius = span / 2 + .15;
  return <group position={at} rotation={[0, turn, 0]}>
    {[-1, 1].map(side => <group key={side} position={[side * radius, 0, 0]}>
      <Part tint="sandstone" at={[0, .13, 0]} size={[.42, .26, .58]} />
      {[0, 1, 2, 3].map(i => <Part key={i} tint={i % 2 ? 'stone' : 'chalk'}
        at={[0, (i + .5) * height / 4, 0]} size={[.33, height / 4 - .01, .46]} />)}
      <Part tint="chalk" at={[0, height, 0]} size={[.44, .17, .54]} />
    </group>)}
    {Array.from({ length: 11 }, (_, i) => {
      const angle = Math.PI * (i + .5) / 11;
      return <Part key={i} tint={i === 5 ? 'chalk' : i % 2 ? 'sandstone' : 'stone'}
        at={[Math.cos(angle) * radius, height + Math.sin(angle) * radius, 0]}
        size={[.37, radius * .29, .49]} turn={[0, 0, angle]} />;
    })}
  </group>;
}

function Fern({ at, size, turn = 0 }: { at: Vec3; size: number; turn?: number }) {
  return <group position={at} scale={size} rotation={[0, turn, 0]}>
    <Part shape="rock" tint="moss" at={[0, .03, 0]} size={[.95, .2, .9]} />
    {[0, 1.2, 2.5, 3.8, 5.1].map((angle, i) => <group key={angle} rotation={[0, angle, 0]}>
      <Part shape="ball" tint={i % 2 ? 'leaf' : 'leafTip'} at={[.22, .26, 0]}
        size={[.66, .135, .24]} turn={[0, 0, .54]} />
      <Part shape="ball" tint="leaf" at={[.15, .14, .12]} size={[.36, .1, .16]} turn={[0, -.6, .27]} />
    </group>)}
  </group>;
}

const Ruin = memo(function Ruin({ player, reducedMotion }: { player: Vec3; reducedMotion: React.RefObject<boolean> }) {
  return <group name="ruin-perimeter">
    <Part shape="ring" tint="sandstone" at={[10.5,2.017,12.5]} size={[3.2,3.2,1]} turn={[-Math.PI/2,0,0]} shadow={false} />
    <Part shape="ring" tint="chalk" at={[10.5,2.017,12.5]} size={[2.85,2.85,1]} turn={[-Math.PI/2,0,0]} shadow={false} />
    {SCENARIO.regions.filter(({ requiresBridge }) => !requiresBridge).map(({ id, x, z, heightAtZ0, gradeZ }) => {
      const width = x[1] - x[0];
      const depth = z[1] - z[0];
      const tiers = gradeZ ? rules.stairRisers : 1;
      const segment = depth / tiers;
      return <group key={id}>
        {Array.from({ length: tiers }, (_, i) => {
          const top = heightAtZ0 + gradeZ * i * segment - .19;
          return <Part key={i} tint="cliff" at={[(x[0] + x[1]) / 2, (top - 3.4) / 2, z[0] + (i + .5) * segment]}
            size={[width - .06, top + 3.4, segment]} />;
        })}
        {Array.from({ length: Math.ceil(depth) }, (_, i) => <Part key={i} shape="rock" tint={i % 2 ? 'cliff' : 'shale'}
          at={[x[1] - .26, heightAtZ0 + gradeZ * (i + .5) - 1.91, z[0] + i + .45]}
          size={[1.25, 3.1 + (i % 3) * .22, 1.35]} turn={[.1, i * .56, .15]} />)}
        {Array.from({ length: Math.ceil(width) }, (_, i) => <Part key={i} shape="rock" tint={i % 2 ? 'shale' : 'cliff'}
          at={[x[0] + i + .5, heightAtZ0 + gradeZ * depth - 1.96, z[1] - .25]}
          size={[1.43, 3.18, 1.24]} turn={[.15, i * .61, -.12]} />)}
      </group>;
    })}
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[1.5, 0, 6]} span={3.14} height={1.1} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[11.5, 2, 9.65]} span={2.64} height={2.3} /></VisualOccluder>
    {[8.45, 9.05, 13.08].map((x,i) => <VisualOccluder key={x} player={player} reducedMotion={reducedMotion}><group>
      {[0,1,2,3,4].map(row => <Part key={row} tint={row%2?'stone':'sandstone'}
        at={[x,2.3+row*.56,9.6]} size={[.57,.54,.52]} />)}
      <Fern at={[x,4.9,9.6]} size={.7+i*.1} />
    </group></VisualOccluder>)}
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[6.1, 2, 15.43]} span={2.64} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[11.5, 2, 15.43]} span={2.64} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[18.1, 2, 15.43]} span={2.66} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[20.43, 2, 11.65]} span={2.15} turn={Math.PI / 2} /></VisualOccluder>
    {[4.63, 12.97, 16.62].map(x => <group key={x} position={[x, 3.05, 15.7]}>
      <Part shape="post" tint="goldShade" at={[0, .43, .008]} size={[.065, .59, .065]} turn={[0, 0, Math.PI / 2]} />
      <Part tint="lining" at={[0, .1, .035]} size={[.46, .64, .045]} />
      <Part shape="cone" tint="lining" at={[0, -.318, .035]} size={[.47, .22, .045]} turn={[0, 0, Math.PI]} />
      <Part tint="gold" at={[0, .13, .068]} size={[.16, .16, .019]} turn={[0, 0, Math.PI / 4]} />
    </group>)}
    {Array.from({ length: 8 }, (_, i) => <group key={i}>
      <Part tint={i % 2 ? 'chalk' : 'stone'} at={[4.73, .12 + i * .25, 6.25 + i * .5]} size={[.45, .35, .48]} />
      <Part tint={i % 2 ? 'stone' : 'chalk'} at={[8.27, .13 + i * .25, 6.25 + i * .5]} size={[.45, .4, .48]} />
    </group>)}
    {[.85, 1.75, 3.72, 5.23].map((z, i) => <group key={z}>
      <Part tint="stone" at={[9.32, -.09, z]} size={[.57, .42, .82]} />
      <Part tint="sandstone" at={[9.3, .155, z]} size={[.57, .12, .77]} turn={[0, i * .042, .05]} />
    </group>)}
    {([[.29, .8], [.33, 3.1], [.41, 5.34], [8.68, 3.7], [4.83, 14.68], [8.71, 14.7], [11.8, 14.7]] as const).map(([x, z], i) =>
      <Part key={i} shape="rock" tint={i % 2 ? 'leafTip' : 'moss'} at={[x, z > 10 ? 2.02 : .02, z]}
        size={[.46 + i % 3 * .11, .021, .37]} turn={[0, i * 1.3, 0]} shadow={false} />)}
    <Part tint="water" at={[3.62, -.35, 7.7]} size={[1.16, .07, 4.7]} turn={[-.44, 0, 0]} />
    <Part tint="water" at={[-.63, -.48, 3.8]} size={[1.2, .08, 4.8]} />
    <Part tint="water" at={[-.63, -1.46, 6.24]} size={[.83, 2.05, .1]} />
    {[0, 1, 2, 3, 4].map(i => <Part key={i} tint="ripple" at={[-.58 + (i % 3) * .26, -.43, 2 + i * .79]}
      size={[.08, .018, .45]} />)}
    {([
      [-.42, 0, 1.1], [-.29, 0, 4.9], [3.3, .08, 6.4], [4.37, .9, 7.95],
      [3.45, 1.52, 9.4], [8.48, 1.34, 8.65], [8.74, .01, 5.95],
      [12.13, 2, 15.29], [10.09, 2, 15.28], [7.62, 2, 15.25], [4.52, 2, 15.21],
      [12.7, 2, 14.94], [19.65, 2, 14.93], [20.19, 2, 10.2],
    ] satisfies Vec3[]).map((at, i) => <Fern key={i} at={at} size={.54 + (i % 4) * .13} turn={i * 2.1} />)}
    {Array.from({ length: 6 }, (_, i) => <Part key={i} shape="rock" tint={i % 2 ? 'cliff' : 'shale'}
      at={[-5.8 + i * 6.1, -9 - (i % 3), 21.5 + i % 2 * 4]}
      size={[5.1, 8 + i % 3 * 2, 5.8]} turn={[.18, i, .1]} shadow={false} />)}
  </group>;
});

// Scenery is visual only: it must never add navigation or intercept ground clicks.
function LandscapeBatch({ shape, tint, parts }: {
  shape: keyof Art['geometry']; tint: Material;
  parts: { at: Vec3; size: Vec3; turn: Vec3 }[];
}) {
  const art = useSceneArt();
  const mesh = useRef<InstancedMesh>(null);
  useLayoutEffect(() => {
    const transform = new Object3D();
    parts.forEach(({ at, size, turn }, i) => {
      transform.position.set(...at);
      transform.scale.set(...size);
      transform.rotation.set(...turn);
      transform.updateMatrix();
      mesh.current!.setMatrixAt(i, transform.matrix);
    });
    mesh.current!.instanceMatrix.needsUpdate = true;
    mesh.current!.computeBoundingSphere();
    const instances = mesh.current!;
    return () => instances.dispose();
  }, [parts]);
  return <instancedMesh dispose={null} ref={mesh} args={[art.geometry[shape], art.material[tint], parts.length]}
    raycast={noRaycast} receiveShadow />;
}

function makeLandscape() {
  const batches = new Map<string, { shape: keyof Art['geometry']; tint: Material;
    parts: { at: Vec3; size: Vec3; turn: Vec3 }[] }>();
  function add(shape: keyof Art['geometry'], tint: Material, at: Vec3, size: Vec3, turn: Vec3 = [0, 0, 0]) {
    const key = `${shape}:${tint}`;
    if (!batches.has(key)) batches.set(key, { shape, tint, parts: [] });
    batches.get(key)!.parts.push({ at, size, turn });
  }
  // A visible riverbed and continuous cliff roots anchor the playable plateau.
  add('block', 'water', [7, -12, 6], [160, .3, 160]);
  SCENARIO.regions.filter(r => !r.requiresBridge).forEach(({x, z}, i) => {
    add('rock', 'cliff', [(x[0]+x[1])/2, -9.2, (z[0]+z[1])/2],
      [x[1]-x[0]+2, 12, z[1]-z[0]+2], [0, i*.2, 0]);
  });
  function tree(x: number, y: number, z: number, scale: number, seed: number) {
    add('rock','shale',[x,(y-14)/2,z],[2.5*scale,y+14,3.1*scale],[.08,seed,.05]);
    for(let k=0;k<3;k++) {
      const angle=seed+k*2.1, ox=Math.cos(angle)*scale*.48, oz=Math.sin(angle)*scale*.55;
      add('rock','shale',[x+ox,y-.65-k*.15,z+oz],[1.9*scale,1.6*scale,1.5*scale],[.1,angle,.12]);
      add('rock','moss',[x+ox,y-.1-k*.12,z+oz],[1.5*scale,.2*scale,1.1*scale],[.03,angle,.08]);
    }
    add('post', 'bark', [x, y+scale*1.3, z], [.23*scale, 2.6*scale, .28*scale], [.07,seed,.13]);
    for (let j=0;j<3;j++) {
      const a=j*2.1+seed;
      add('post', 'bark', [x+Math.cos(a)*scale*.4,y+scale*2.2,z+Math.sin(a)*scale*.4],
        [.14*scale,1.5*scale,.16*scale], [Math.sin(a)*.7,0,Math.cos(a)*.7]);
    }
    for (let j=0;j<9;j++) {
      const a=j*2.4+seed, r=(j%3)*.45*scale;
      add('rock', j%3===0?'canopyGold':j%2?'canopy':'canopyLight',
        [x+Math.cos(a)*r, y+scale*(2.8+j%3*.22), z+Math.sin(a)*r],
        [scale*(1.5+j%2*.3),scale*.9,scale*1.5], [0,a,.15]);
    }
  }
  // Separate silhouettes and palette bands make depth readable without a flat sky card.
  for (let i = 0; i < 13; i++) {
    const x = -28 + i * 5, z = -25 - i%3*3;
    const top=-9+i%4*.5;
    add('rock', i%2 ? 'distantRock' : 'farRock', [x, -13, z], [9, 8+i%4, 12], [0,i*.61,.05]);
    add('rock', 'moss', [x,top-.15,z], [6,.5,7], [0,i,0]);
    tree(x,top,z,1.5+i%3*.25,i);
    const zz=-20+i*5;
    add('rock', i%2 ? 'farRock' : 'distantRock', [-26-i%3*2, -13, zz], [12, 8+i%3, 10], [.04,i*.7,0]);
    tree(-26-i%3*2,-9+i%3*.5,zz,1.1+i%2*.3,i+2);
  }
  // One broken distant ruin reads as a place, rather than repeated pillar islands.
  add('rock','distantRock',[-4.5,-9,-8],[12,8,6],[0,.2,.04]);
  add('rock','moss',[-5,-5.1,-8],[7,.2,3],[0,.2,0]);
  [-8,-5,-1].forEach((x,i)=>{
    const h=[2.5,1.4,3][i];
    add('block','sandstone',[x,-5+h/2,-8],[.65,h,.7]);
    add('block','chalk',[x,-5+h+.08,-8],[.82,.16,.86]);
  });
  add('block','sandstone',[-7.4,-2.45,-8],[1.8,.3,.75],[0,0,.08]);
  // Canopies frame the courtyard from beyond its traversable boundary.
  tree(-1.9,-1.3,-1.3,1.25,1);
  tree(10.8,-2.2,-2.3,1.3,3);
  tree(-1.8,.8,10.5,1.35,5);
  
  // Broken boundary masonry, stepped caps and creeping vegetation.
  for (let i=0;i<12;i++) {
    const x=i*.78-.1, h=.35+(i%4)*.17;
    add('block',i%2?'stone':'sandstone',[x,h/2,-.32],[.74,h,.52],[0,0,(i%3-1)*.035]);
    add('block','chalk',[x,h+.06,-.32],[.8,.12,.59]);
    add('rock','moss',[x,.02,-.05],[.63,.035,.36],[0,i,0]);
  }
  for (let i=0;i<8;i++) {
    const z=.4+i*.7;
    add('block','stone',[-.32,.26,z],[.5,.52,.65]);
  }
  // Hanging ivy lives on outer faces, never on an approach or walkable surface.
  const vines: Vec3[] = [[-.38,0,1.8],[-.38,0,4.6],[9.35,0,1],[9.35,0,3.4],
    [4.4,2,15.5],[7.8,2,15.5],[12.7,2,15.5],[20.35,2,12],[18.5,2,15.5]];
  vines.forEach(([x,y,z],i)=>{
    for(let j=0;j<18;j++) {
      const a=j*2.4+i, drop=j/18*(1.5+i%3*.5);
      add('ball',j%3?'vine':'leafTip',[x+Math.sin(a)*.22,y+.2-drop,z+Math.cos(a)*.18],
        [.34,.07,.22],[.3,a,.4]);
    }
    for(let j=0;j<5;j++) add('rock',j%2?'leaf':'moss',
      [x+Math.sin(j*2)*.3,y+.14,z+Math.cos(j*2)*.3],[.7,.28,.65],[0,j,0]);
  });
  // Small edge plants and fallen stone break the clean blockout's uniform surface.
  SCENARIO.regions.filter(r=>!r.requiresBridge && !r.gradeZ).forEach(({x,z,heightAtZ0})=>{
    for(let i=0;i<12;i++) {
      const xx=x[0]+.22+(x[1]-x[0]-.44)*(i/12), zz=z[1]-.13;
      for(let j=0;j<3;j++) add('cone', j%2?'leafTip':'moss',
        [xx+j*.055,heightAtZ0+.1,zz],[.09,.2+j*.04,.12],[.2,j,.3]);
      if(i%3===0) add('rock','moss',[xx,heightAtZ0+.016,zz-.18],[.35,.025,.5],[0,i,0]);
    }
    for(let i=0;i<8;i++) {
      const xx=x[0]+.4+(i*1.73)%(x[1]-x[0]-.8),zz=z[0]+.3+(i*2.37)%(z[1]-z[0]-.6);
      add('block','grout',[xx,heightAtZ0+.018,zz],[.018,.006,.12+i%3*.09],[0,i*.73,0]);
    }
  });
  // Stream cascades connect the gate's existing water channel to the river below.
  for(let i=0;i<5;i++) {
    add('block','water',[-.7+i*.16,-6.1,6.24],[.19,10.5,.12],[.015,0,.01]);
    add('block','ripple',[-.7+i*.16,-6.1,6.32],[.025,8.3-i*.6,.018]);
  }
  for(let i=0;i<6;i++) {
    add('block','water',[9.43,-5.7,3.7+i*.14],[.12,10.5,.17]);
    add('block','ripple',[9.51,-5.4,3.7+i*.14],[.018,7.8+i*.3,.024]);
  }
  add('rock','ripple',[9.45,-11.75,4.1],[2,.06,2.7]);
  for(let i=0;i<60;i++) {
    const x=-18+(i*7.3)%54,z=-12+(i*4.7)%49;
    add('ball',i%3?'water':'ripple',[x,-11.8,z],[1.3+i%4*.5,.025,.1],[0,-.2,0]);
  }
  add('block','mist',[7,-7,5],[150,.015,150]);
  add('block','mist',[7,-10,5],[150,.015,150]);
  return [...batches.entries()];
}

const Landscape = memo(function Landscape() {
  const batches = useMemo(makeLandscape, []);
  return <group name="ravine-environment">
    {batches.map(([key, batch]) => <LandscapeBatch key={key} {...batch} />)}
  </group>;
});

export function RuinEnvironment({ player, reducedMotion }: { player: Vec3; reducedMotion: React.RefObject<boolean> }) {
  return <><Landscape /><Ruin player={player} reducedMotion={reducedMotion} /></>;
}
